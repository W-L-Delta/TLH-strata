"""HTTP server for TLH-strata.

Pure Python standard library: static frontend, a small JSON API, optional
conversation persistence, and a server-side SSE relay to Strata's OpenAI API.
The browser never needs an API key and never talks to the engine directly.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import codecs
import json
import mimetypes
import os
import socket
import sys
import threading
import time
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping

from . import __version__
from .config import APP_ROOT, WEB_DIR, Config
from .store import ConversationStore
from .strata import StrataError, StrataManager, clean_model_label
from .workspaces import WorkspaceBusy, WorkspaceError, list_filesystem

HOST = "127.0.0.1"
DEFAULT_PORT = 8097
MAX_BODY = 2 * 1024 * 1024
CONTEXT_CHOICES = (8192, 16384, 32768, 65536, 131072)
EFFORT_CHOICES = (None, "none", "low", "high", "xhigh")

MIME_OVERRIDES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ttf": "font/ttf",
    ".ico": "image/x-icon",
}


class App:
    def __init__(self, data_dir: Path | str | None = None) -> None:
        self.config = Config(data_dir)
        self.store = ConversationStore(self.config.data_dir)
        self.strata = StrataManager(self.config)
        self._active_lock = threading.Lock()
        self._active: set[str] = set()

    # --------------------------------------------------------------- API state
    def state(self) -> dict[str, Any]:
        cfg = self.config.get()
        workspaces = self.store.list_workspaces()
        root_workspace = self.store.root_workspace
        conversations = self.store.list_summaries()
        return {
            "ok": True,
            "app": {"name": "TLH-strata", "version": __version__},
            # Hierarchy: total workspace -> workspaces -> conversations.  A v1
            # conversation awaits attachment with workspace_id == "" until the
            # first-use chooser selects a total workspace.
            "root_workspace": root_workspace,
            "workspaces": workspaces,
            "onboarding_required": not bool(root_workspace and workspaces),
            "unfiled_conversations": sum(1 for c in conversations if not c.get("workspace_id")),
            "chat": cfg.get("chat") or {},
            "profile": {"name": "", "avatar": "", **((cfg.get("profile") or {}))},
            "runtime": {k: (cfg.get("strata") or {}).get(k) for k in (
                "context", "model", "family", "data_dir", "model_path", "custom_label",
                "custom_family", "custom_model")},
            "context_choices": list(CONTEXT_CHOICES),
            "effort_choices": list(EFFORT_CHOICES),
            "ui": cfg.get("ui") or {},
            "strata": self.strata.status(),
            "conversations": conversations,
        }

    def set_root_workspace(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        result = self.store.set_root_workspace(payload.get("path"))
        result["ok"] = True
        result["state"] = self.state()
        return result

    def create_workspace(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        workspace = self.store.create_workspace(payload.get("name"))
        return {"ok": True, "workspace": workspace, "state": self.state()}

    def rename_workspace(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        workspace = self.store.rename_workspace(str(payload.get("id") or ""), payload.get("name"))
        if workspace is None:
            raise WorkspaceError("工作区不存在")
        return {"ok": True, "workspace": workspace, "state": self.state()}

    def delete_workspace(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        ws_id = str(payload.get("id") or "")
        if any(self._is_active(cid) for cid in self.store.workspace_conversation_ids(ws_id)):
            raise WorkspaceBusy("该工作区有会话正在生成，请先停止")
        removed = self.store.delete_workspace(ws_id)
        return {"ok": True, "removed_conversations": removed, "state": self.state()}

    def update_profile(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Display-only name/avatar for the user's own bubbles.

        Kept deliberately tiny: a 128px avatar uploaded by the browser as a
        data URL, stored in the local config.  Neither value is ever included
        in an upstream model request.
        """
        current = {"name": "", "avatar": "", **self.config.section("profile")}
        if "name" not in payload and "avatar" not in payload:
            raise ValueError("没有可保存的资料")
        if "name" in payload:
            raw_name = payload.get("name")
            if raw_name is not None and not isinstance(raw_name, str):
                raise ValueError("名字必须是文字")
            name = " ".join((raw_name or "").split()).strip()
            if len(name) > 20:
                raise ValueError("名字最多 20 个字符")
            current["name"] = name
        if "avatar" in payload:
            avatar = payload.get("avatar")
            if avatar is None:
                avatar = ""
            if not isinstance(avatar, str):
                raise ValueError("头像格式不正确")
            avatar = avatar.strip()
            if avatar:
                if len(avatar) > 400_000:
                    raise ValueError("头像图片过大，请换一张较小的图片")
                header, sep, encoded = avatar.partition(",")
                if (not sep or not isinstance(header, str)
                        or not header.startswith("data:image/")
                        or header.split(";", 1)[0] not in ("data:image/png", "data:image/jpeg", "data:image/webp", "data:image/gif")
                        or not header.endswith(";base64")):
                    raise ValueError("头像必须是 PNG、JPG、WebP 或 GIF 图片")
                try:
                    decoded = base64.b64decode(encoded, validate=True)
                except (binascii.Error, ValueError) as exc:
                    raise ValueError("头像数据损坏，请重新选择图片") from exc
                if not decoded or len(decoded) > 256 * 1024:
                    raise ValueError("头像图片过大，请换一张较小的图片")
            current["avatar"] = avatar
        self.config.patch("profile", current)
        return {"ok": True, "profile": {"name": current["name"], "avatar": current["avatar"]}}

    def update_chat_settings(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        current = self.config.section("chat")
        updates: dict[str, Any] = {}
        if "temperature" in payload:
            raw = payload.get("temperature")
            if raw is None or raw == "":
                updates["temperature"] = None
            else:
                try:
                    value = float(raw)
                except (TypeError, ValueError) as exc:
                    raise ValueError("温度必须是 0 到 2 之间的数字") from exc
                if not 0.0 <= value <= 2.0:
                    raise ValueError("温度必须在 0 到 2 之间")
                updates["temperature"] = round(value, 3)
        if "max_tokens" in payload:
            try:
                value = int(payload.get("max_tokens"))
            except (TypeError, ValueError) as exc:
                raise ValueError("最大输出必须是整数") from exc
            if not 64 <= value <= 32768:
                raise ValueError("最大输出需在 64 到 32768 之间")
            updates["max_tokens"] = value
        if "reasoning_effort" in payload:
            raw = payload.get("reasoning_effort")
            if raw in (None, "", "auto"):
                value = None
            else:
                value = str(raw).strip().lower()
                if value == "off":
                    value = "none"
                if value not in EFFORT_CHOICES:
                    raise ValueError("不支持的思考强度")
            updates["reasoning_effort"] = value
        if "system_prompt" in payload:
            text = str(payload.get("system_prompt") or "").strip()
            if len(text) > 16000:
                raise ValueError("系统提示词最多 16000 个字符")
            updates["system_prompt"] = text
        if not updates:
            raise ValueError("没有可保存的设置")
        self.config.patch("chat", updates)
        merged = {**current, **updates}
        return {"ok": True, "chat": merged}

    def inspect_model_file(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Read-only preflight for the control panel's local model file chooser."""
        try:
            info = self.strata.inspect_model_file(payload.get("path"))
        except StrataError as exc:
            raise ValueError(str(exc)) from exc
        return {"ok": True, **info}

    def update_model_settings(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Use a local model file (or reset to the official one) and restart Strata.

        Only Strata's own import plan decides the base family/size and whether
        the files are usable.  We store those discovered values, never arbitrary
        model identifiers from the browser.
        """
        fields = ("model_path", "custom_label", "custom_family", "custom_model")
        cfg = self.config.section("strata")
        old = {key: str(cfg.get(key) or "") for key in fields}
        raw = payload.get("model_path")
        if raw is None:
            raise ValueError("缺少模型文件路径")
        if str(raw).strip():
            # A CLI preflight can take several seconds; refuse early if a
            # restart would not be allowed anyway.
            with self._active_lock:
                if self._active:
                    return {"ok": False, "busy": True, "error": "有会话正在生成，请先停止再切换模型"}
            if self.strata._busy_now():
                return {"ok": False, "busy": True, "error": "Strata 正在启动或重启，请稍后再试"}
            try:
                info = self.strata.inspect_model_file(raw)
            except StrataError as exc:
                raise ValueError(str(exc)) from exc
            if not info.get("accepted") or not info.get("candidate"):
                reason = (info.get("messages") or ["Strata 不能使用这个本地模型"])[0]
                raise ValueError("Strata 不能使用所选模型文件：" + str(reason))
            candidate = info["candidate"]
            label = (clean_model_label(payload.get("custom_label"))
                     or clean_model_label(candidate.get("suggested_label"))
                     or clean_model_label(Path(info["path"]).stem) or "本地模型")
            try:
                plan = self.strata.plan_custom_model(
                    path=info["path"], family=str(candidate["family"]),
                    model=str(candidate["model"]), label=label,
                )
            except StrataError as exc:
                raise ValueError(str(exc)) from exc
            updates = {
                "model_path": info["path"], "custom_label": label,
                "custom_family": str(candidate["family"]), "custom_model": str(candidate["model"]),
            }
        else:
            info = None
            plan = None
            label = ""
            updates = {key: "" for key in fields}
        if updates == old:
            return {"ok": True, "changed": False, "restart_started": False,
                    "model_path": old["model_path"], "custom_label": old["custom_label"]}
        with self._active_lock:
            if self._active:
                return {"ok": False, "busy": True, "error": "有会话正在生成，请先停止再切换模型"}
        if self.strata._busy_now():
            return {"ok": False, "busy": True, "error": "Strata 正在启动或重启，请稍后再试"}
        health = self.strata.health(timeout=1.0)
        self.config.patch("strata", updates)
        started = self.strata.start(restart=True) if health else self.strata.start(restart=False)
        if not started:
            self.config.patch("strata", old)
            return {"ok": False, "busy": True, "error": "Strata 正在启动或重启，请稍后再试"}
        return {
            "ok": True, "changed": True, "restart_started": True,
            "model_path": updates["model_path"], "custom_label": label,
            "custom_family": updates["custom_family"], "custom_model": updates["custom_model"],
            "plan": plan,
        }

    def update_runtime_settings(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        if "context" not in payload:
            raise ValueError("缺少上下文长度")
        try:
            value = int(payload.get("context"))
        except (TypeError, ValueError) as exc:
            raise ValueError("上下文长度必须是整数") from exc
        if value not in CONTEXT_CHOICES:
            raise ValueError("不支持的上下文长度")
        old = int(self.config.section("strata").get("context") or 32768)
        if value == old:
            return {"ok": True, "changed": False, "context": value, "restart_started": False}
        health = self.strata.health(timeout=1.0)
        self.config.patch("strata", {"context": value})
        started = self.strata.start(restart=True) if health else self.strata.start(restart=False)
        if not started:
            # Do not leave the saved context out of sync with the engine that
            # is still running when another start/restart already owns the lock.
            self.config.patch("strata", {"context": old})
            return {"ok": False, "busy": True, "error": "Strata 正在启动或重启，请稍后再试",
                    "context": old}
        return {"ok": True, "changed": True, "context": value, "restart_started": True}

    # ---------------------------------------------------------- streaming chat
    def _claim(self, conv_id: str) -> bool:
        with self._active_lock:
            if conv_id in self._active:
                return False
            self._active.add(conv_id)
            return True

    def _release(self, conv_id: str) -> None:
        with self._active_lock:
            self._active.discard(conv_id)

    def _is_active(self, conv_id: str) -> bool:
        with self._active_lock:
            return conv_id in self._active

    def _chat_payload(self, messages: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
        chat = self.config.section("chat")
        status = self.strata.status()
        upstream_model = status.get("upstream_model") or status.get("health_model") or status.get("model") or "tlh-strata"
        history: list[dict[str, Any]] = []
        system_prompt = str(chat.get("system_prompt") or "").strip()
        if system_prompt:
            history.append({"role": "system", "content": system_prompt})
        for m in messages:
            role = m.get("role")
            if role == "user":
                history.append({"role": "user", "content": str(m.get("content") or "")})
            elif role == "assistant":
                if m.get("error") and not (m.get("content") or "").strip():
                    continue
                content = str(m.get("content") or "")
                if content.strip():
                    history.append({"role": "assistant", "content": content})
        payload: dict[str, Any] = {
            "model": upstream_model,
            "messages": history,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if chat.get("max_tokens"):
            payload["max_tokens"] = int(chat["max_tokens"])
        if chat.get("temperature") is not None:
            payload["temperature"] = float(chat["temperature"])
        if chat.get("reasoning_effort"):
            payload["reasoning_effort"] = str(chat["reasoning_effort"])
        return upstream_model, payload


class _SseLines:
    """Incremental UTF-8 SSE line splitter.  Data lines are returned as text."""

    def __init__(self) -> None:
        self._decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self._buf = ""

    def feed(self, chunk: bytes) -> Iterator[str]:
        self._buf += self._decoder.decode(chunk, False)
        yield from self._drain(final=False)

    def close(self) -> Iterator[str]:
        self._buf += self._decoder.decode(b"", True)
        yield from self._drain(final=True)

    def _drain(self, *, final: bool) -> Iterator[str]:
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            payload = self._payload(line)
            if payload is not None:
                yield payload
        if final and self._buf.strip():
            payload = self._payload(self._buf)
            self._buf = ""
            if payload is not None:
                yield payload

    @staticmethod
    def _payload(line: str) -> str | None:
        line = line.rstrip("\ufeff\r").strip()
        if not line.startswith("data:"):
            return None
        data = line[5:].strip()
        if not data or data == "[DONE]":
            return None
        return data


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "TLH-strata"
    sys_version = ""
    app: App  # injected on the subclass created in serve()

    # ------------------------------------------------------------- primitives
    def log_message(self, fmt: str, *args: Any) -> None:  # quiet stdlib access logs
        return

    def _security_headers(self, *, html: bool = False) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        if html:
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; "
                "object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
            )

    def _json(self, status: int, payload: Mapping[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._security_headers()
        self.end_headers()
        self.wfile.write(body)

    def _origin_ok(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin:
            return True
        try:
            parsed = urllib.parse.urlsplit(origin)
            host = self.headers.get("Host", "")
            return parsed.netloc == host and parsed.hostname in ("127.0.0.1", "localhost", "::1")
        except ValueError:
            return False

    def _read_json(self) -> Mapping[str, Any] | None:
        if not str(self.headers.get("Content-Type", "")).lower().startswith("application/json"):
            self._json(415, {"ok": False, "error": "请求必须使用 application/json"})
            return None
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_BODY:
            self._json(413 if length > MAX_BODY else 400, {"ok": False, "error": "请求体为空或过大"})
            return None
        try:
            raw = self.rfile.read(length)
            data = json.loads(raw.decode("utf-8"))
        except (OSError, UnicodeDecodeError, ValueError):
            self._json(400, {"ok": False, "error": "请求不是有效的 JSON"})
            return None
        if not isinstance(data, dict):
            self._json(400, {"ok": False, "error": "请求体必须是 JSON 对象"})
            return None
        return data

    # -------------------------------------------------------------------- GET
    def do_GET(self) -> None:  # noqa: N802
        try:
            path = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
            if path == "/api/state":
                self._json(200, self.app.state())
                return
            if path == "/api/fs":
                query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                raw_path = (query.get("path") or [""])[0]
                want_models = (query.get("files") or [""])[0].lower() in ("model", "models")
                try:
                    listing = list_filesystem(raw_path, model_files=want_models)
                except WorkspaceError as exc:
                    self._json(400, {"ok": False, "error": str(exc)})
                    return
                self._json(200, {"ok": True, **listing})
                return
            if path.startswith("/api/conversations/"):
                conv_id = path[len("/api/conversations/"):].strip("/")
                conv = self.app.store.get(conv_id)
                if conv is None:
                    self._json(404, {"ok": False, "error": "会话不存在"})
                    return
                conv["active"] = self.app._is_active(conv_id)
                self._json(200, {"ok": True, "conversation": conv})
                return
            if path == "/favicon.ico":
                self.send_response(204)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if path == "/":
                path = "/index.html"
            self._static(path)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            try:
                self._json(500, {"ok": False, "error": "服务器内部错误"})
            except OSError:
                pass

    def _static(self, path: str) -> None:
        rel = path.lstrip("/")
        if not rel or "\x00" in rel:
            self._json(404, {"ok": False, "error": "not found"})
            return
        root = WEB_DIR.resolve()
        try:
            target = (root / rel).resolve()
            if not target.is_relative_to(root) or not target.is_file():
                self._json(404, {"ok": False, "error": "not found"})
                return
        except (OSError, ValueError):
            self._json(404, {"ok": False, "error": "not found"})
            return
        try:
            body = target.read_bytes()
        except OSError:
            self._json(404, {"ok": False, "error": "not found"})
            return
        ctype = MIME_OVERRIDES.get(target.suffix.lower()) or mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self._security_headers(html=target.suffix.lower() == ".html")
        self.end_headers()
        self.wfile.write(body)

    # ------------------------------------------------------------------- POST
    def do_POST(self) -> None:  # noqa: N802
        try:
            if not self._origin_ok():
                self._json(403, {"ok": False, "error": "跨源请求被拒绝"})
                return
            path = urllib.parse.urlsplit(self.path).path
            body = self._read_json()
            if body is None:
                return
            if path == "/api/chat":
                self._chat(body)
            elif path == "/api/workspaces/root":
                self._workspaces_action(self.app.set_root_workspace, body)
            elif path == "/api/workspaces/new":
                self._workspaces_action(self.app.create_workspace, body)
            elif path == "/api/workspaces/rename":
                self._workspaces_action(self.app.rename_workspace, body)
            elif path == "/api/workspaces/delete":
                self._workspaces_action(self.app.delete_workspace, body)
            elif path == "/api/conversations/new":
                try:
                    conv = self.app.store.create(workspace_id=body.get("workspace_id"))
                except WorkspaceError as exc:
                    self._json(400, {"ok": False, "error": str(exc)})
                    return
                self._json(200, {"ok": True, "conversation": conv})
            elif path == "/api/conversations/rename":
                conv = self.app.store.rename(str(body.get("id") or ""), str(body.get("title") or ""))
                self._json(200, {"ok": True, "conversation": conv} if conv else {"ok": False, "error": "标题为空或会话不存在"})
            elif path == "/api/conversations/delete":
                conv_id = str(body.get("id") or "")
                if self.app._is_active(conv_id):
                    self._json(409, {"ok": False, "error": "该会话正在生成，请先停止"})
                    return
                ok = self.app.store.delete(conv_id)
                self._json(200 if ok else 404, {"ok": ok})
            elif path == "/api/settings/chat":
                try:
                    result = self.app.update_chat_settings(body)
                except ValueError as exc:
                    self._json(400, {"ok": False, "error": str(exc)})
                    return
                self._json(200, result)
            elif path == "/api/models/inspect":
                try:
                    result = self.app.inspect_model_file(body)
                except ValueError as exc:
                    self._json(400, {"ok": False, "error": str(exc)})
                    return
                self._json(200, result)
            elif path == "/api/settings/model":
                try:
                    result = self.app.update_model_settings(body)
                except ValueError as exc:
                    self._json(400, {"ok": False, "error": str(exc)})
                    return
                self._json(200 if result.get("ok") else 409, result)
            elif path == "/api/settings/runtime":
                try:
                    result = self.app.update_runtime_settings(body)
                except ValueError as exc:
                    self._json(400, {"ok": False, "error": str(exc)})
                    return
                self._json(200 if result.get("ok") else 409, result)
            elif path == "/api/settings/profile":
                try:
                    result = self.app.update_profile(body)
                except ValueError as exc:
                    self._json(400, {"ok": False, "error": str(exc)})
                    return
                self._json(200, result)
            elif path == "/api/strata/start":
                self._strata_start(restart=False)
            elif path == "/api/strata/restart":
                self._strata_start(restart=True)
            elif path == "/api/strata/stop":
                if self.app.strata._busy_now():
                    self._json(409, {"ok": False, "error": "正在启动或重启，请稍后再试"})
                    return
                result = self.app.strata.stop()
                self._json(200 if result.get("ok") else 502, result)
            else:
                self._json(404, {"ok": False, "error": "not found"})
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            try:
                self._json(500, {"ok": False, "error": "服务器内部错误"})
            except OSError:
                pass

    def _workspaces_action(self, action, body: Mapping[str, Any]) -> None:
        """Run one workspace operation and map expected failures to 4xx JSON."""
        try:
            result = action(body)
        except WorkspaceBusy as exc:
            self._json(409, {"ok": False, "error": str(exc)})
            return
        except (WorkspaceError, OSError) as exc:
            self._json(400, {"ok": False, "error": str(exc)})
            return
        self._json(200, result)

    def _strata_start(self, *, restart: bool) -> None:
        health = self.app.strata.health(timeout=1.0)
        if health and not restart:
            self._json(200, {"ok": True, "already_running": True})
            return
        started = self.app.strata.start(restart=restart)
        if not started:
            self._json(409, {"ok": False, "busy": True, "error": "Strata 正在启动或重启，请稍候"})
            return
        self._json(200, {"ok": True, "started": True, "restart": restart})

    # ---------------------------------------------------------------- SSE chat
    def _event(self, payload: Mapping[str, Any]) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.wfile.write(b"data: " + data + b"\n\n")
        self.wfile.flush()

    def _chat(self, body: Mapping[str, Any]) -> None:
        conv_id = str(body.get("conversation_id") or "").strip()
        conv = None
        if conv_id:
            conv = self.app.store.get(conv_id)
            if conv is None:
                self._json(404, {"ok": False, "error": "会话不存在，请新建会话"})
                return
        text = str(body.get("message") or "")
        if not text.strip():
            self._json(400, {"ok": False, "error": "消息不能为空"})
            return
        if len(text) > 200000:
            self._json(413, {"ok": False, "error": "消息过长，请缩短后重试"})
            return
        if not self.app.strata.health(timeout=1.2):
            self._json(503, {"ok": False, "error": "Strata 尚未就绪，请先在控制台启动引擎。"})
            return
        if not conv_id:
            try:
                conv = self.app.store.create(workspace_id=body.get("workspace_id"))
            except WorkspaceError as exc:
                self._json(400, {"ok": False, "error": str(exc)})
                return
            conv_id = conv["id"]
        if not self.app._claim(conv_id):
            self._json(409, {"ok": False, "error": "这个会话正在生成，请等待完成或先停止。"})
            return

        user_msg = self.app.store.append_message(conv_id, {"role": "user", "content": text})
        assistant = self.app.store.append_message(conv_id, {"role": "assistant", "content": "", "reasoning": ""})
        current = self.app.store.get(conv_id) or conv
        if user_msg is None or assistant is None:
            self.app._release(conv_id)
            self._json(404, {"ok": False, "error": "会话不存在"})
            return
        assistant_id = assistant["id"]
        try:
            upstream_model, payload = self.app._chat_payload(current.get("messages") or [])
        except Exception as exc:  # noqa: BLE001
            self.app._release(conv_id)
            self.app.store.update_message(conv_id, assistant_id, {"error": f"组装请求失败：{exc}", "finish_reason": "error"})
            self._json(500, {"ok": False, "error": str(exc)})
            return

        content_parts: list[str] = []
        reasoning_parts: list[str] = []
        usage: dict[str, Any] | None = None
        timings: dict[str, Any] | None = None
        finish_reason: str | None = None
        interrupted = False
        error_text = ""
        started = time.monotonic()
        last_persist = started
        response = None

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store, no-transform")
        self.send_header("X-Accel-Buffering", "no")
        self._security_headers()
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        stream_ok = True

        try:
            self._event({
                "type": "start", "conversation_id": conv_id, "user_id": user_msg["id"],
                "assistant_id": assistant_id,
                "conversation": self.app.store.get(conv_id),
            })
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            stream_ok = False

        if stream_ok:
            try:
                response = self.app.strata.open_chat(payload)
                lines = _SseLines()
                while True:
                    try:
                        read1 = getattr(response, "read1", None)
                        chunk = read1(4096) if read1 is not None else response.read(1024)
                    except (socket.timeout, TimeoutError) as exc:
                        raise StrataError("等待 Strata 响应超时", 0) from exc
                    if not chunk:
                        break
                    for data in lines.feed(chunk):
                        try:
                            parsed = json.loads(data)
                        except (TypeError, ValueError):
                            continue
                        if not isinstance(parsed, dict):
                            continue
                        if parsed.get("error"):
                            err = parsed["error"]
                            message = err.get("message") if isinstance(err, dict) else str(err)
                            raise StrataError(str(message or "Strata 返回了错误"), 0)
                        choices = parsed.get("choices") or []
                        choice = choices[0] if isinstance(choices, list) and choices and isinstance(choices[0], dict) else {}
                        delta = choice.get("delta") if isinstance(choice.get("delta"), dict) else {}
                        pieces: list[tuple[str, str]] = []
                        reasoning = delta.get("reasoning_content")
                        if reasoning is None:
                            reasoning = delta.get("reasoning")
                        if isinstance(reasoning, str) and reasoning:
                            reasoning_parts.append(reasoning)
                            pieces.append(("reasoning", reasoning))
                        content = delta.get("content")
                        if isinstance(content, str) and content:
                            content_parts.append(content)
                            pieces.append(("content", content))
                        if isinstance(parsed.get("timings"), dict):
                            timings = parsed["timings"]
                        if isinstance(parsed.get("usage"), dict):
                            usage = parsed["usage"]
                        finish = choice.get("finish_reason")
                        if finish:
                            finish_reason = str(finish)
                        for kind, piece in pieces:
                            try:
                                self._event({"type": kind, "delta": piece, "assistant_id": assistant_id})
                            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                                interrupted = True
                                raise _ClientGone() from None
                        now = time.monotonic()
                        if pieces and now - last_persist >= 0.8:
                            self.app.store.update_message(conv_id, assistant_id, {
                                "content": "".join(content_parts),
                                "reasoning": "".join(reasoning_parts),
                            })
                            last_persist = now
                    if interrupted:
                        break
                if not interrupted:
                    for data in lines.close():
                        try:
                            parsed = json.loads(data)
                        except (TypeError, ValueError):
                            continue
                        if not isinstance(parsed, dict):
                            continue
                        choices = parsed.get("choices") or []
                        choice = choices[0] if isinstance(choices, list) and choices and isinstance(choices[0], dict) else {}
                        delta = choice.get("delta") if isinstance(choice.get("delta"), dict) else {}
                        for field, target in (("reasoning_content", "reasoning"), ("reasoning", "reasoning"), ("content", "content")):
                            piece = delta.get(field)
                            if isinstance(piece, str) and piece:
                                target_list = reasoning_parts if target == "reasoning" else content_parts
                                if not (target == "reasoning" and field == "reasoning" and delta.get("reasoning_content")):
                                    target_list.append(piece)
                                    try:
                                        self._event({"type": target, "delta": piece, "assistant_id": assistant_id})
                                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                                        interrupted = True
                                        break
                        if isinstance(parsed.get("timings"), dict):
                            timings = parsed["timings"]
                        if isinstance(parsed.get("usage"), dict):
                            usage = parsed["usage"]
                        finish = choice.get("finish_reason")
                        if finish:
                            finish_reason = str(finish)
            except _ClientGone:
                interrupted = True
            except StrataError as exc:
                error_text = str(exc)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError) as exc:
                if isinstance(exc, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
                    interrupted = True
                else:
                    error_text = f"连接 Strata 时出错：{exc}"
            except Exception as exc:  # noqa: BLE001
                traceback.print_exc()
                error_text = f"生成失败：{exc}"
            finally:
                if response is not None:
                    try:
                        response.close()
                    except Exception:  # noqa: BLE001
                        pass

        elapsed_ms = round((time.monotonic() - started) * 1000.0, 1)
        content = "".join(content_parts)
        reasoning = "".join(reasoning_parts)
        if interrupted:
            finish_reason = "aborted"
        elif error_text:
            finish_reason = "error"
        elif not finish_reason:
            finish_reason = "stop"
        patch: dict[str, Any] = {
            "content": content, "reasoning": reasoning, "finish_reason": finish_reason,
            "elapsed_ms": elapsed_ms,
        }
        if usage is not None:
            patch["usage"] = usage
        if timings is not None:
            patch["timings"] = timings
        if error_text:
            patch["error"] = error_text
        if interrupted:
            patch["interrupted"] = True
        final = self.app.store.update_message(conv_id, assistant_id, patch) or {}
        self.app._release(conv_id)

        if not interrupted:
            try:
                if error_text:
                    self._event({"type": "error", "error": error_text, "assistant_id": assistant_id,
                                 "message": final})
                else:
                    self._event({"type": "done", "message": final, "finish_reason": finish_reason})
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass


class _ClientGone(Exception):
    pass


class _Server(ThreadingHTTPServer):
    """A browser closing a tab is normal; don't print a traceback for it."""

    def handle_error(self, request: Any, client_address: Any) -> None:
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


def make_server(host: str = HOST, port: int = DEFAULT_PORT, data_dir: Path | str | None = None) -> ThreadingHTTPServer:
    app = App(data_dir)
    handler = type("BoundHandler", (Handler,), {"app": app})
    server = _Server((host, port), handler)
    server.daemon_threads = True
    server.app = app  # type: ignore[attr-defined]
    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TLH-strata local chat client")
    parser.add_argument("--host", default=HOST, help="bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=int(os.environ.get("TLH_STRATA_PORT") or DEFAULT_PORT))
    parser.add_argument("--data-dir", default=os.environ.get("TLH_STRATA_DATA") or None)
    parser.add_argument("--version", action="version", version=f"TLH-strata {__version__}")
    args = parser.parse_args(argv)
    server = make_server(args.host, args.port, args.data_dir)
    url = f"http://{args.host}:{args.port}/"
    print(f"TLH-strata {__version__} listening on {url}", flush=True)
    print("Press Ctrl+C to stop the web client (Strata keeps its own lifecycle).", flush=True)
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\nStopping TLH-strata web client...", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
