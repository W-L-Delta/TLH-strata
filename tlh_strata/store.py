"""Conversation persistence: one atomic JSON file, no database dependency."""

from __future__ import annotations

import copy
import json
import os
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from .workspaces import WorkspaceError, create_workspace_dir, ensure_root_dir, is_under_root


def _now() -> float:
    return round(time.time(), 3)


def _msg_id() -> str:
    return uuid.uuid4().hex[:12]


def _title_from(text: str) -> str:
    line = " ".join(str(text or "").split()).strip()
    if not line:
        return "新会话"
    return line[:30] + ("…" if len(line) > 30 else "")


class ConversationStore:
    def __init__(self, data_dir: Path | str) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.data_dir / "conversations.json"
        self._lock = threading.RLock()
        self._items: list[dict[str, Any]] = []
        self._root = ""
        self._workspaces: list[dict[str, Any]] = []
        self._load()

    def _load(self) -> None:
        if not self.path.is_file():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return
            items = raw.get("conversations")
            if isinstance(items, list):
                self._items = [c for c in items if isinstance(c, dict) and c.get("id")]
            # v1 files only had conversations.  They load as unfiled items and
            # are attached to the default workspace when the user chooses a
            # total workspace for the first time.
            self._root = str(raw.get("root_workspace") or "").strip()
            workspaces = raw.get("workspaces")
            if isinstance(workspaces, list):
                for item in workspaces:
                    if not isinstance(item, dict):
                        continue
                    ws_id = str(item.get("id") or "").strip()
                    if not ws_id or any(w["id"] == ws_id for w in self._workspaces):
                        continue
                    self._workspaces.append({
                        "id": ws_id,
                        "name": str(item.get("name") or "工作区")[:40],
                        "folder": str(item.get("folder") or ""),
                        "created": item.get("created", 0),
                    })
            self._link_conversations()
        except (OSError, ValueError, TypeError) as exc:
            bad = self.path.with_suffix(".json.bad")
            try:
                os.replace(self.path, bad)
            except OSError:
                pass
            print(f"[store] unreadable conversations moved to {bad}: {exc}")
            self._items = []
            self._workspaces = []
            self._root = ""

    def _link_conversations(self) -> None:
        """Keep each conversation in an existing workspace when workspaces exist."""
        ids = [w["id"] for w in self._workspaces]
        idset = set(ids)
        for conv in self._items:
            ws_id = str(conv.get("workspace_id") or "")
            if ws_id not in idset:
                conv["workspace_id"] = ids[0] if ids else ""
            else:
                conv["workspace_id"] = ws_id

    def _save(self) -> None:
        payload = json.dumps({
            "version": 2,
            "root_workspace": self._root,
            "workspaces": self._workspaces,
            "conversations": self._items,
        }, ensure_ascii=False, indent=2) + "\n"
        fd, tmp = tempfile.mkstemp(prefix=".conversations-", suffix=".tmp", dir=self.data_dir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
        finally:
            try:
                os.unlink(tmp)
            except OSError:
                pass

    def _find(self, conv_id: str) -> dict[str, Any] | None:
        for item in self._items:
            if item.get("id") == conv_id:
                return item
        return None

    # ------------------------------------------------------------- workspaces
    def _workspace(self, ws_id: str) -> dict[str, Any] | None:
        for item in self._workspaces:
            if item.get("id") == ws_id:
                return item
        return None

    def _public_workspace(self, item: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": item["id"], "name": item["name"], "folder": item["folder"],
            "created": item.get("created", 0),
            "legacy": bool(self._root and item["folder"] and not is_under_root(item["folder"], self._root)),
            "conversation_count": sum(1 for c in self._items if c.get("workspace_id") == item["id"]),
        }

    @property
    def root_workspace(self) -> str:
        with self._lock:
            return self._root

    def list_workspaces(self) -> list[dict[str, Any]]:
        with self._lock:
            return [self._public_workspace(item) for item in self._workspaces]

    def set_root_workspace(self, raw_path: object) -> dict[str, Any]:
        """Choose/change the total workspace and create the default workspace once.

        Existing workspaces are never moved.  If the new root no longer contains
        them they simply become legacy workspaces (the API marks ``legacy``).
        Unfiled v1 conversations are attached to the first/default workspace.
        """
        # Path validation/creation is done before taking the lock (filesystem I/O).
        root = ensure_root_dir(str(raw_path or ""))
        with self._lock:
            previous = self._root
            self._root = root
            created = None
            if not self._workspaces:
                folder = create_workspace_dir(root, "默认工作区", fallback="默认工作区")
                created = {
                    "id": "w" + uuid.uuid4().hex[:12],
                    "name": "默认工作区", "folder": folder, "created": _now(),
                }
                self._workspaces.append(created)
            ids = {w["id"] for w in self._workspaces}
            first = self._workspaces[0]["id"]
            assigned = 0
            for conv in self._items:
                if str(conv.get("workspace_id") or "") not in ids:
                    conv["workspace_id"] = first
                    assigned += 1
            self._save()
            return {"root_workspace": root, "changed": previous != root,
                    "workspace": self._public_workspace(created) if created else None,
                    "assigned_unfiled": assigned}

    def create_workspace(self, name: object) -> dict[str, Any]:
        clean = " ".join(str(name or "").split()).strip()
        if not clean:
            raise WorkspaceError("工作区名称不能为空")
        if len(clean) > 40:
            raise WorkspaceError("工作区名称最多 40 个字符")
        with self._lock:
            if not self._root:
                raise WorkspaceError("请先选择总工作区")
            folder = create_workspace_dir(self._root, clean, fallback="工作区")
            item = {"id": "w" + uuid.uuid4().hex[:12], "name": clean, "folder": folder,
                    "created": _now()}
            self._workspaces.append(item)
            self._save()
            return self._public_workspace(item)

    def rename_workspace(self, ws_id: str, name: object) -> dict[str, Any] | None:
        clean = " ".join(str(name or "").split()).strip()
        if not clean:
            raise WorkspaceError("工作区名称不能为空")
        if len(clean) > 40:
            raise WorkspaceError("工作区名称最多 40 个字符")
        with self._lock:
            item = self._workspace(str(ws_id or ""))
            if item is None:
                return None
            item["name"] = clean
            self._save()
            return self._public_workspace(item)

    def workspace_conversation_ids(self, ws_id: str) -> list[str]:
        with self._lock:
            return [c["id"] for c in self._items if c.get("workspace_id") == ws_id]

    def delete_workspace(self, ws_id: str) -> int:
        """Remove a workspace and its conversations from app data (folder stays on disk)."""
        with self._lock:
            item = self._workspace(str(ws_id or ""))
            if item is None:
                raise WorkspaceError("工作区不存在")
            if len(self._workspaces) <= 1:
                raise WorkspaceError("至少保留一个工作区")
            removed = sum(1 for c in self._items if c.get("workspace_id") == ws_id)
            self._workspaces = [w for w in self._workspaces if w["id"] != ws_id]
            self._items = [c for c in self._items if c.get("workspace_id") != ws_id]
            self._save()
            return removed

    # ------------------------------------------------------------------ public
    def list_summaries(self, workspace_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            result = []
            for c in sorted(self._items, key=lambda x: x.get("updated", 0), reverse=True):
                if workspace_id is not None and c.get("workspace_id") != workspace_id:
                    continue
                messages = c.get("messages") or []
                last_text = ""
                for m in reversed(messages):
                    value = m.get("content") or m.get("reasoning") or ""
                    if value:
                        last_text = " ".join(str(value).split())[:72]
                        break
                result.append({
                    "id": c["id"],
                    "title": c.get("title") or "新会话",
                    "created": c.get("created", 0),
                    "updated": c.get("updated", 0),
                    "message_count": len(messages),
                    "preview": last_text,
                    "workspace_id": c.get("workspace_id") or "",
                })
            return result

    def get(self, conv_id: str) -> dict[str, Any] | None:
        with self._lock:
            found = self._find(conv_id)
            return copy.deepcopy(found) if found else None

    def create(self, title: str = "新会话", workspace_id: str | None = None) -> dict[str, Any]:
        with self._lock:
            ws_id = str(workspace_id or "").strip() or (self._workspaces[0]["id"] if self._workspaces else "")
            if self._workspaces and self._workspace(ws_id) is None:
                raise WorkspaceError("目标工作区不存在")
            if not self._workspaces:
                ws_id = ""
            now = _now()
            conv = {"id": uuid.uuid4().hex[:16], "title": str(title or "新会话")[:60],
                    "created": now, "updated": now, "messages": [], "workspace_id": ws_id}
            self._items.append(conv)
            self._save()
            return copy.deepcopy(conv)

    def rename(self, conv_id: str, title: str) -> dict[str, Any] | None:
        clean = " ".join(str(title or "").split()).strip()[:60]
        if not clean:
            return None
        with self._lock:
            conv = self._find(conv_id)
            if conv is None:
                return None
            conv["title"] = clean
            conv["updated"] = _now()
            self._save()
            return copy.deepcopy(conv)

    def delete(self, conv_id: str) -> bool:
        with self._lock:
            before = len(self._items)
            self._items = [c for c in self._items if c.get("id") != conv_id]
            if len(self._items) == before:
                return False
            self._save()
            return True

    def append_message(self, conv_id: str, message: dict[str, Any]) -> dict[str, Any] | None:
        with self._lock:
            conv = self._find(conv_id)
            if conv is None:
                return None
            msg = copy.deepcopy(message)
            msg.setdefault("id", _msg_id())
            msg.setdefault("created", _now())
            conv.setdefault("messages", []).append(msg)
            conv["updated"] = _now()
            if msg.get("role") == "user" and len(conv["messages"]) == 1:
                conv["title"] = _title_from(msg.get("content") or "")
            self._save()
            return copy.deepcopy(msg)

    def update_message(self, conv_id: str, message_id: str,
                       patch: dict[str, Any]) -> dict[str, Any] | None:
        with self._lock:
            conv = self._find(conv_id)
            if conv is None:
                return None
            for msg in conv.get("messages") or []:
                if msg.get("id") == message_id:
                    msg.update(copy.deepcopy(patch))
                    conv["updated"] = _now()
                    self._save()
                    return copy.deepcopy(msg)
            return None
