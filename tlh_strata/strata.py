"""Strata runtime adapter.

We do not copy or modify Strata.  TLH-strata starts the installed Strata
Terminal with the ordinary `strata launch` command and talks to its local
OpenAI-compatible HTTP server.  Model files, engine packages and updates stay
under Strata's own folders.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Mapping

from .config import APP_ROOT, Config


class StrataError(RuntimeError):
    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


def _error_detail(exc: urllib.error.HTTPError) -> str:
    fallback = f"HTTP {exc.code}"
    try:
        raw = exc.read()
    except Exception:  # noqa: BLE001
        return fallback
    try:
        payload = json.loads(raw.decode("utf-8", "replace"))
    except (TypeError, ValueError):
        text = raw.decode("utf-8", "replace").strip()
        return text[:400] or fallback
    if isinstance(payload, dict):
        err = payload.get("error")
        if isinstance(err, dict) and err.get("message"):
            return str(err["message"])
        if isinstance(err, str):
            return err
        if payload.get("detail"):
            return str(payload["detail"])[:500]
    return fallback


class StrataManager:
    def __init__(self, config: Config) -> None:
        self.config = config
        # A direct opener bypasses any Windows/system proxy for loopback calls.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[bytes] | None = None
        self._busy = False
        self._action = ""
        self._last_exit: int | None = None
        self._last_error = ""
        self._started_at: float | None = None
        self.log_path = config.data_dir / "logs" / "strata-launch.log"
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------- HTTP client
    @property
    def base_url(self) -> str:
        return str(self.config.section("strata").get("base_url") or "http://127.0.0.1:8080").rstrip("/")

    def _headers(self) -> dict[str, str]:
        key = str(self.config.section("strata").get("api_key") or "")
        return {"Authorization": f"Bearer {key}"} if key else {}

    def _json(self, method: str, path: str, payload: Mapping[str, Any] | None = None,
              timeout: float = 3.0) -> Any:
        body = None
        headers = {"Accept": "application/json", **self._headers()}
        if payload is not None:
            body = json.dumps(dict(payload), ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(self.base_url + path, data=body, headers=headers, method=method)
        try:
            with self._opener.open(request, timeout=timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raise StrataError(_error_detail(exc), exc.code) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise StrataError(f"无法连接 Strata：{exc}", 0) from exc
        try:
            return json.loads(raw.decode("utf-8", "replace"))
        except (TypeError, ValueError) as exc:
            raise StrataError("Strata 返回的不是 JSON", 0) from exc

    def health(self, timeout: float = 0.8) -> dict[str, Any] | None:
        try:
            data = self._json("GET", "/health", timeout=timeout)
        except StrataError:
            return None
        # llama-server also answers {"status":"ok"}.  Strata's health response
        # names its service, so check it to avoid binding to the wrong engine.
        if not isinstance(data, dict) or data.get("status") != "ok":
            return None
        return data if data.get("service") == "strata" else None

    def open_chat(self, payload: Mapping[str, Any], timeout: float = 900.0):
        """Open a streaming /v1/chat/completions request and return the response."""
        body = json.dumps(dict(payload), ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "text/event-stream", **self._headers()}
        request = urllib.request.Request(self.base_url + "/v1/chat/completions",
                                         data=body, headers=headers, method="POST")
        try:
            return self._opener.open(request, timeout=timeout)
        except urllib.error.HTTPError as exc:
            raise StrataError(_error_detail(exc), exc.code) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise StrataError(f"无法连接 Strata：{exc}", 0) from exc

    def status(self) -> dict[str, Any]:
        cfg = self.config.section("strata")
        health = self.health()
        result: dict[str, Any] = {
            "connected": bool(health),
            "busy": self._busy_now(),
            "action": self._action_now(),
            "last_error": self.last_error(),
            "model": str(cfg.get("model") or ""),
            "family": str(cfg.get("family") or ""),
            "context_requested": cfg.get("context"),
            "base_url": self.base_url,
            "cli": str(cfg.get("cli") or ""),
            "data_dir": str(cfg.get("data_dir") or ""),
                    }
        if health:
            result.update({
                "health_model": health.get("model"),
                "family": health.get("family") or result["family"],
                "context": health.get("max_context") or cfg.get("context"),
                "vision": bool(health.get("images")),
                "loaded": bool(health.get("loaded", True)),
                "service": health.get("service"),
            })
            try:
                models = self._json("GET", "/v1/models", timeout=1.5).get("data") or []
            except (StrataError, AttributeError):
                models = []
            primary = next((m for m in models if isinstance(m, dict) and not m.get("alias_of")), None)
            if primary is None and models and isinstance(models[0], dict):
                primary = models[0]
            if primary:
                result["upstream_model"] = primary.get("id")
                meta = primary.get("meta") if isinstance(primary.get("meta"), dict) else {}
                result["context"] = primary.get("context_length") or meta.get("n_ctx") or result.get("context")
                result["aliases"] = primary.get("aliases") or []
            try:
                props = self._json("GET", "/props", timeout=1.5)
                result["build_info"] = props.get("build_info") or ""
                defaults = ((props.get("default_generation_settings") or {}).get("params") or {})
                result["defaults"] = {k: defaults.get(k) for k in ("temperature", "top_p", "top_k") if k in defaults}
            except (StrataError, AttributeError):
                pass
        return result

    # ---------------------------------------------------------- runtime control
    def _busy_now(self) -> bool:
        with self._lock:
            return self._busy

    def _action_now(self) -> str:
        with self._lock:
            return self._action

    def last_error(self) -> str:
        with self._lock:
            return self._last_error

    def _set_action(self, action: str, error: str | None = None) -> None:
        with self._lock:
            self._action = action
            if error is not None:
                self._last_error = error

    def _command(self, args: list[str]) -> list[str]:
        """Build a robust argv for the Terminal's bundled interpreter."""
        cli = Path(str(self.config.section("strata").get("cli") or "strata"))
        root = cli.parent.parent
        bundled = root / "python" / ("python.exe" if os.name == "nt" else "python")
        app = root / "strata.py"
        if app.is_file() and bundled.is_file():
            return [str(bundled), str(app), *args]
        if os.name == "nt" and cli.suffix.lower() in (".cmd", ".bat"):
            return [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/s", "/c",
                    subprocess.list2cmdline([str(cli), *args])]
        return [str(cli), *args]

    def _env(self) -> dict[str, str]:
        cfg = self.config.section("strata")
        env = dict(os.environ)
        env["STRATA_DATA_DIR"] = str(cfg.get("data_home") or "")
        env["PYTHONUTF8"] = "1"
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONNOUSERSITE"] = "1"
        env.pop("PYTHONPATH", None)
        env.pop("PYTHONHOME", None)
        return env

    def launch_args(self, *, restart: bool = False) -> list[str]:
        cfg = self.config.section("strata")
        args = [
            "launch", "--family", str(cfg.get("family") or "qwen4-35b-a3b"),
            "--model", str(cfg.get("model") or "UD-IQ4_XS"),
            "--data-dir", str(cfg.get("data_dir") or ""),
            "--context", str(int(cfg.get("context") or 32768)),
            "--vision", str(cfg.get("vision") or "off"),
            "--tune", "skip",
            "--mtp", str(cfg.get("mtp") or "auto"),
            "--parallel", str(int(cfg.get("parallel") or 1)),
            "--access", "local", "--port", str(int(cfg.get("port") or 8080)),
        ]
        key = str(cfg.get("api_key") or "")
        args += ["--api-key", key] if key else ["--no-api-key"]
        args += ["--yes", "--no-tui", "--output", "json"]
        if restart:
            args.append("--restart")
        return args

    def start(self, *, restart: bool = False) -> bool:
        """Start (or restart) Strata in the background.  Returns False if busy."""
        with self._lock:
            if self._busy:
                return False
            self._busy = True
            self._action = "重启中" if restart else "启动中"
            self._last_error = ""
            self._last_exit = None
            self._started_at = time.time()
        thread = threading.Thread(target=self._start_worker, args=(restart,),
                                  name="strata-launch", daemon=True)
        thread.start()
        return True

    def _start_worker(self, restart: bool) -> None:
        code: int | None = None
        try:
            argv = self._command(self.launch_args(restart=restart))
            flags = 0
            if os.name == "nt":
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            with open(self.log_path, "wb") as log:
                stamp = time.strftime("%Y-%m-%d %H:%M:%S")
                log.write(f"\n===== {stamp} {'restart' if restart else 'start'} =====\n".encode("utf-8"))
                log.flush()
                proc = subprocess.Popen(argv, cwd=str(APP_ROOT), env=self._env(),
                                        stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                        creationflags=flags)
                with self._lock:
                    self._proc = proc
                code = proc.wait()
        except Exception as exc:  # noqa: BLE001
            code = -1
            self._set_action("失败", f"启动 Strata 失败：{exc}")
            with self._lock:
                self._busy = False
            return
        if code == 0:
            # `--no-tui` returns only after the server answers; allow a short
            # grace period for the health endpoint on a slow cold start.
            for _ in range(20):
                if self.health(timeout=1.0):
                    break
                time.sleep(0.5)
        error = ""
        if code != 0 or not self.health(timeout=1.0):
            error = self._log_tail() or f"Strata 启动进程退出码 {code}，没有生成可读日志"
            if len(error) > 1200:
                error = error[-1200:]
        with self._lock:
            self._busy = False
            self._last_exit = code
            self._last_error = error
            self._action = "运行中" if not error else "失败"

    def _log_tail(self, limit: int = 12000) -> str:
        try:
            data = self.log_path.read_bytes()
        except OSError:
            return ""
        text = data[-limit:].decode("utf-8", "replace").strip()
        # The Terminal writes progress with carriage returns; keep readable ends.
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        return text[-1800:]

    def stop(self) -> dict[str, Any]:
        """Stop the running Strata launch (ordinary Terminal command)."""
        try:
            out = subprocess.run(self._command(["launch", "--stop", "--output", "json"]),
                                 cwd=str(APP_ROOT), env=self._env(), stdin=subprocess.DEVNULL,
                                 capture_output=True, timeout=90,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
        except (OSError, subprocess.SubprocessError) as exc:
            return {"ok": False, "error": str(exc)}
        text = out.stdout.decode("utf-8", "replace").strip()
        try:
            payload = json.loads(text.splitlines()[-1]) if text else {}
        except (ValueError, IndexError):
            payload = {}
        if out.returncode != 0:
            return {"ok": False, "error": (out.stderr.decode("utf-8", "replace") or text or str(out.returncode))[-600:]}
        return {"ok": True, "result": payload}
