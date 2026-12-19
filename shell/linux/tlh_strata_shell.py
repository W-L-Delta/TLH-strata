#!/usr/bin/env python3
"""TLH-strata Linux native shell — a small GTK3 + WebKit2 window.

Like TLH's own native shell it is only a window around the local web app:
  * ensure the normal Python backend is listening on 127.0.0.1:8097 (launch it
    detached if needed), then let the page show engine state;
  * keep the WebView on the app URL only; send external http(s) links to the
    desktop browser; block file:/javascript:/data: navigation;
  * single instance via an advisory file lock;
  * if GTK3/WebKit2 typelibs are missing, fall back to the default browser.

Run:
    python3 shell/linux/tlh_strata_shell.py
    python3 shell/linux/tlh_strata_shell.py --check
    python3 shell/linux/tlh_strata_shell.py --browser-only
"""
from __future__ import annotations

try:  # Linux only; the pure URL helpers are still importable/tests on Windows.
    import fcntl
except ImportError:  # pragma: no cover - exercise on Linux
    fcntl = None
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import traceback
import warnings
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PORT = 8097
BASE_URL = f"http://127.0.0.1:{PORT}/"
STATE_URL = BASE_URL + "api/state"
START_STRATA_URL = BASE_URL + "api/strata/start"
TITLE = "TLH-strata"
WMCLASS = "tlh-strata"
VERSION = "0.0.4"
HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_BAD_CHARS = re.compile(r"[\x00-\x20\x7f]")
_LOCK_HANDLE = None

# WebKitGTK in a few VMs/WSL sessions dislikes DMA-BUF/compositing.  Same
# pragmatic defaults as TLH's GTK shell; a normal desktop can override them.
os.environ.setdefault("WEBKIT_DISABLE_COMPOSITING_MODE", "1")
os.environ.setdefault("WEBKIT_DISABLE_DMABUF_RENDERER", "1")

# GNOME's manual proxy may intercept 127.0.0.1 inside WebKit.  Always append
# loopback to NO_PROXY for libsoup and the page's own network calls.
for _name in ("NO_PROXY", "no_proxy"):
    _parts = [p for p in os.environ.get(_name, "").split(",") if p]
    for _host in ("127.0.0.1", "localhost", "::1"):
        if _host not in _parts:
            _parts.append(_host)
    os.environ[_name] = ",".join(_parts)

# A checkout may live on a Windows/NTFS drive shared with the Windows build.
# Keep Linux's config, chats and logs in the Linux user's own data directory
# so Windows paths in <repo>/data/config.json never leak into Linux launches.
# Explicitly setting TLH_STRATA_DATA (portable/testing) still wins.
if os.name == "posix" and not os.environ.get("TLH_STRATA_DATA"):
    _xdg = os.environ.get("XDG_DATA_HOME", "")
    _base = Path(_xdg).expanduser() if _xdg and Path(_xdg).is_absolute() else Path.home() / ".local/share"
    os.environ["TLH_STRATA_DATA"] = str(_base / "tlh-strata")


def data_dir() -> Path:
    raw = os.environ.get("TLH_STRATA_DATA")
    return Path(raw).expanduser().resolve() if raw else ROOT / "data"


def log(message: str) -> None:
    try:
        p = data_dir() / "logs" / "linux-shell.log"
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + str(message).rstrip() + "\n")
    except OSError:
        pass


def _clean_uri(uri) -> str:
    if not isinstance(uri, str):
        return ""
    text = uri.strip()
    if not text or _BAD_CHARS.search(text) or "\\" in text:
        return ""
    return text


def is_app_url(uri: str, port: int = PORT) -> bool:
    """Strict: http(s), loopback host only, explicit matching port, no userinfo."""
    text = _clean_uri(uri)
    if not text:
        return False
    try:
        parts = urllib.parse.urlsplit(text)
        host = (parts.hostname or "").lower()
        got_port = parts.port
    except ValueError:
        return False
    if parts.scheme.lower() not in ("http", "https"):
        return False
    if parts.username is not None or parts.password is not None:
        return False
    return host in HOSTS and got_port == port


def uri_action(uri: str, port: int = PORT) -> str:
    """allow = app page/about:blank; external = hand to desktop browser; block = rest."""
    if is_app_url(uri, port):
        return "allow"
    text = _clean_uri(uri)
    if not text:
        return "block"
    if text.lower() == "about:blank":
        return "allow"
    try:
        parts = urllib.parse.urlsplit(text)
        scheme = parts.scheme.lower()
        if scheme in ("http", "https"):
            # Force validation of the authority (bad ports / empty host are not
            # handed to the desktop browser as if they were usable links).
            _ = parts.port
            if not parts.hostname:
                return "block"
    except ValueError:
        return "block"
    return "external" if scheme in ("http", "https") else "block"


def already_running() -> bool:
    global _LOCK_HANDLE
    base = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    path = Path(base) / f"tlh-strata-shell-{os.getuid()}.lock"
    try:
        fh = open(path, "a+")
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return True
    _LOCK_HANDLE = fh
    return False


_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def http_json(url: str, timeout: float = 2.0, *, method: str = "GET", payload=None):
    body = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with _OPENER.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def get_backend_state(timeout: float = 0.9):
    try:
        state = http_json(STATE_URL, timeout)
    except Exception:
        return None
    if not isinstance(state, dict):
        return None
    app = state.get("app") or {}
    return state if isinstance(app, dict) and app.get("name") == "TLH-strata" else None


def ensure_backend(timeout: float = 15.0) -> bool:
    """Start the normal web backend detached if it isn't already ours."""
    if get_backend_state():
        return True
    python = os.environ.get("TLH_STRATA_PYTHON") or sys.executable
    log_path = data_dir() / "logs" / "linux-shell-backend.log"
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ)
        env["PYTHONUTF8"] = "1"
        with open(log_path, "ab") as out:
            proc = subprocess.Popen(
                [python, "-m", "tlh_strata", "--port", str(PORT)],
                cwd=str(ROOT), env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                start_new_session=True, close_fds=True,
            )
        log(f"started backend {python} -m tlh_strata --port {PORT} (pid {proc.pid}) cwd {ROOT}")
    except Exception as exc:  # noqa: BLE001
        log("could not start backend: " + repr(exc))
        print(f"TLH-strata: could not start the local backend: {exc}", file=sys.stderr)
        return False
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if get_backend_state():
            return True
        if proc.poll() is not None:
            break
        time.sleep(0.25)
    log("backend did not become ready; see " + str(log_path))
    print(f"TLH-strata: local backend did not become ready on port {PORT}. See {log_path}", file=sys.stderr)
    return False


def nudge_strata() -> None:
    """Ask the backend to launch Strata when it is down (non-blocking for UI)."""
    try:
        state = get_backend_state(2.5)
        if not state:
            return
        strata = state.get("strata") or {}
        if not isinstance(strata, dict):
            return
        if not strata.get("connected") and not strata.get("busy"):
            http_json(START_STRATA_URL, 10.0, method="POST", payload={})
    except Exception as exc:  # noqa: BLE001
        log("nudge strata: " + repr(exc))


def _load_gi():
    import gi  # noqa: PLC0415
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: PLC0415

    webkit = None
    for version in ("4.1", "4.0"):
        try:
            gi.require_version("WebKit2", version)
            from gi.repository import WebKit2 as webkit  # noqa: PLC0415
            return gi, Gtk, Gdk, GLib, Gio, webkit, version
        except Exception:  # noqa: BLE001
            continue
    return gi, Gtk, Gdk, GLib, Gio, None, ""


def check() -> int:
    try:
        _gi, Gtk, _Gdk, _GLib, _Gio, WebKit, version = _load_gi()
    except Exception as exc:  # noqa: BLE001
        print(f"GTK3: unavailable ({exc})")
        return 2
    print("GTK 3.0: available")
    if WebKit is None:
        print("WebKit2: unavailable (install gir1.2-webkit2-4.1 or gir1.2-webkit2-4.0)")
        return 2
    print(f"WebKit2 {version}: available")
    state = get_backend_state(1.5)
    print(f"TLH-strata backend on {BASE_URL}: {'running ' + str((state.get('app') or {}).get('version', '')) if state else 'not running (the shell will start it)'}")
    if state:
        strata = state.get("strata") or {}
        print(f"Strata: {'connected' if strata.get('connected') else 'not connected'}; context {strata.get('context') or strata.get('context_requested') or '?'}")
    return 0


def open_external(uri: str) -> None:
    """Open an external link with the desktop default handler; never in WebView."""
    try:
        from gi.repository import Gio  # noqa: PLC0415
        Gio.AppInfo.launch_default_for_uri(uri, None)
    except Exception as exc:  # noqa: BLE001
        log("could not open external link: " + repr(exc))


def run_native() -> int:
    try:
        _gi, Gtk, Gdk, GLib, Gio, WebKit, webkit_version = _load_gi()
    except Exception as exc:  # noqa: BLE001
        log("GTK3 unavailable: " + repr(exc))
        print("TLH-strata: GTK3 (python3-gi / gir1.2-gtk-3.0) is not available.", file=sys.stderr)
        return 2
    if WebKit is None:
        log("WebKit2 typelib unavailable")
        print("TLH-strata: WebKit2 is not available. On Debian/Ubuntu install gir1.2-webkit2-4.1 (or gir1.2-webkit2-4.0) and python3-gi, or use --browser-only.", file=sys.stderr)
        return 2

    log(f"starting native shell; WebKit2 {webkit_version}; DISPLAY={os.environ.get('DISPLAY')} WAYLAND={os.environ.get('WAYLAND_DISPLAY')}")
    # Prefer the local loopback path and don't cache stale HTML.
    try:
        ctx = WebKit.WebContext.get_default()
        ctx.set_cache_model(WebKit.CacheModel.DOCUMENT_VIEWER)
    except Exception as exc:  # noqa: BLE001
        log("WebKit cache model ignored: " + repr(exc))
    try:
        # WebKitGTK 4.1 (2.52) has a constructible Settings; older 4.0 builds
        # exposed get_default() instead.  Neither is required for correctness.
        settings = WebKit.Settings()
        settings.set_enable_page_cache(False)
    except Exception:
        try:
            settings = WebKit.Settings.get_default()
            if settings is not None:
                settings.set_enable_page_cache(False)
        except Exception:
            pass
    try:
        ctx = WebKit.WebContext.get_default()
        mode = None
        for enum_name in ("NetworkProxyMode", "NetworkProxySettingsMode"):
            mode = getattr(getattr(WebKit, enum_name, None), "NO_PROXY", None)
            if mode is not None:
                break
        if mode is not None:
            setter = getattr(ctx, "set_network_proxy_mode", None)
            if setter is not None:
                try:
                    setter(mode)
                except Exception:  # noqa: BLE001
                    pass
    except Exception as exc:  # noqa: BLE001
        log("WebKit proxy settings ignored: " + repr(exc))

    GLib.set_prgname(WMCLASS)
    GLib.set_application_name(TITLE)
    win = Gtk.Window(title=TITLE)
    win.set_default_size(1280, 860)
    win.set_size_request(900, 600)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            win.set_wmclass(WMCLASS, WMCLASS)
    except Exception:
        pass
    icon = HERE / "assets" / "TLH-strata.png"
    if icon.is_file():
        try:
            win.set_icon_from_file(str(icon))
        except Exception as exc:  # noqa: BLE001
            log("icon: " + repr(exc))

    header = Gtk.HeaderBar()
    header.set_show_close_button(True)
    header.set_title(TITLE)
    header.set_subtitle("本地对话 · Strata 引擎")

    def make_view():
        v = WebKit.WebView()
        tries = {"n": 0}

        def on_create(_view, action):
            try:
                req = action.get_request()
                uri = req.get_uri() if req else ""
            except Exception:
                uri = ""
            verdict = uri_action(uri)
            if verdict == "external":
                open_external(uri)
            elif verdict == "allow":
                GLib.idle_add(lambda: (_view.load_uri(uri), False)[1])
            return None

        def on_fail(_view, _event, uri, error):
            log("load failed %s: %s" % (uri, getattr(error, "message", error)))
            tries["n"] += 1
            if tries["n"] <= 20:
                GLib.timeout_add_seconds(2, lambda: (_view.load_uri(uri), False)[1])

        def on_decide(view, decision, decision_type):
            try:
                if decision_type != WebKit.PolicyDecisionType.NAVIGATION_ACTION:
                    return False
                action = decision.get_navigation_action()
                req = action.get_request() if action else None
                uri = (req.get_uri() if req else "") or ""
                if not uri:
                    return False
                verdict = uri_action(uri)
                if verdict == "allow":
                    return False
                decision.ignore()
                if verdict == "external":
                    open_external(uri)
                else:
                    log("blocked navigation: " + uri)
                return True
            except Exception as exc:  # noqa: BLE001
                log("decide-policy: " + repr(exc))
                return False

        try:
            v.connect("create", on_create)
            v.connect("load-failed", on_fail)
            v.connect("decide-policy", on_decide)
        except Exception as exc:  # noqa: BLE001
            log("view signals: " + repr(exc))
        return v

    view = make_view()
    refresh = Gtk.Button(label="刷新")
    refresh.set_tooltip_text("刷新页面 (F5)")
    refresh.connect("clicked", lambda *_: view.reload())
    header.pack_start(refresh)
    browser = Gtk.Button(label="在浏览器打开")
    browser.set_tooltip_text("用默认浏览器打开同一个本地地址")
    browser.connect("clicked", lambda *_: open_external(BASE_URL))
    header.pack_end(browser)
    win.set_titlebar(header)
    win.add(view)
    win.connect("destroy", lambda *_: Gtk.main_quit())
    win.connect("key-press-event", lambda _w, event: _on_key(event, view, Gdk))
    win.show_all()
    nudge_strata()
    view.load_uri(BASE_URL)
    Gtk.main()
    log("window closed")
    return 0


def _on_key(event, view, Gdk):
    try:
        key = getattr(event, "keyval", 0)
        if key in (Gdk.KEY_F5,):
            view.reload()
            return True
        if key == Gdk.KEY_F12:
            inspector = getattr(view, "get_inspector", None)
            if inspector is not None:
                inspector().show()
                return True
    except Exception:
        pass
    return False


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--version" in argv:
        print(f"TLH-strata Linux shell {VERSION}")
        return 0
    if "--help" in argv or "-h" in argv:
        print(__doc__)
        return 0
    if "--check" in argv:
        return check()
    if already_running():
        log("another shell instance already holds the lock; exiting")
        return 0
    try:
        if not ensure_backend():
            return 1
        if "--browser-only" in argv:
            import webbrowser
            webbrowser.open(BASE_URL)
            return 0
        try:
            return run_native()
        except Exception:
            log("native shell crashed:\n" + traceback.format_exc())
            print("TLH-strata: GTK/WebKit failed; falling back to the default browser.", file=sys.stderr)
            # If GTK cannot start (no display, typelib issue), the web app still works.
            import webbrowser
            return 0 if webbrowser.open(BASE_URL) else 2
    except Exception:
        log("fatal:\n" + traceback.format_exc())
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
