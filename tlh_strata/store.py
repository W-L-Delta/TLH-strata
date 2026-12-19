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
        self._load()

    def _load(self) -> None:
        if not self.path.is_file():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            items = raw.get("conversations") if isinstance(raw, dict) else None
            if isinstance(items, list):
                self._items = [c for c in items if isinstance(c, dict) and c.get("id")]
        except (OSError, ValueError) as exc:
            bad = self.path.with_suffix(".json.bad")
            try:
                os.replace(self.path, bad)
            except OSError:
                pass
            print(f"[store] unreadable conversations moved to {bad}: {exc}")

    def _save(self) -> None:
        payload = json.dumps({"version": 1, "conversations": self._items},
                             ensure_ascii=False, indent=2) + "\n"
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

    # ------------------------------------------------------------------ public
    def list_summaries(self) -> list[dict[str, Any]]:
        with self._lock:
            result = []
            for c in sorted(self._items, key=lambda x: x.get("updated", 0), reverse=True):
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
                })
            return result

    def get(self, conv_id: str) -> dict[str, Any] | None:
        with self._lock:
            found = self._find(conv_id)
            return copy.deepcopy(found) if found else None

    def create(self, title: str = "新会话") -> dict[str, Any]:
        with self._lock:
            now = _now()
            conv = {"id": uuid.uuid4().hex[:16], "title": str(title or "新会话")[:60],
                    "created": now, "updated": now, "messages": []}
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
