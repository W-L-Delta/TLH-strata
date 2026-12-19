"""Filesystem helpers for TLH-strata's three-level workspace hierarchy.

Adapted from TLH's small, predictable workspace rules:
    总工作区（one root directory） → 工作区（workspaces under it） → 会话

Only directory creation/listing is needed here.  Conversations stay in the
normal data file; workspace folders are plain directories the user owns.
"""
from __future__ import annotations

import os
import re
import string
from pathlib import Path

_INVALID_FOLDER_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_RESERVED_WINDOWS = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


class WorkspaceError(ValueError):
    """A user-facing workspace validation error."""


class WorkspaceBusy(WorkspaceError):
    """The workspace cannot change because one of its conversations is streaming."""


def clean_root(raw: object) -> str:
    """Validate a total-workspace path and return its canonical absolute real path.

    The path does not have to exist yet; set_root_workspace creates it.  It must
    be absolute and must not be a filesystem/drive root (all workspaces are
    subdirectories beneath the total workspace).
    """
    if not isinstance(raw, str):
        raise WorkspaceError("总工作区需要是文件夹路径")
    text = raw.strip()
    if not text:
        raise WorkspaceError("请先选择总工作区")
    try:
        candidate = Path(text).expanduser()
        # Check before resolve(): on Windows Path("relative").resolve() would
        # silently turn a relative input into an absolute path under the cwd.
        if not candidate.is_absolute():
            raise WorkspaceError("总工作区需要绝对路径")
        path = candidate.resolve(strict=False)
    except WorkspaceError:
        raise
    except (RuntimeError, OSError, ValueError) as exc:
        raise WorkspaceError(f"无法解析总工作区路径：{text}（{exc}）") from exc
    if path.parent == path:
        raise WorkspaceError("总工作区不能是盘符根或文件系统根，请选一个子目录")
    if path.exists() and not path.is_dir():
        raise WorkspaceError(f"这个路径是文件，不是文件夹：{path}")
    return str(path)


def ensure_root_dir(root: str) -> str:
    """Create the selected total workspace if needed and return its canonical path."""
    path = Path(clean_root(root))
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise WorkspaceError(f"无法创建总工作区目录 {path}：{exc}") from exc
    if not path.is_dir():
        raise WorkspaceError(f"总工作区不是文件夹：{path}")
    try:
        return str(path.resolve())
    except OSError as exc:
        raise WorkspaceError(f"无法解析总工作区目录 {path}：{exc}") from exc


def folder_name(name: object, fallback: str = "工作区") -> str:
    """Turn a display name into one safe path component (no separators)."""
    text = " ".join(str(name or "").split())
    text = _INVALID_FOLDER_CHARS.sub("_", text)
    text = text.strip(" .")
    if not text or text in (".", ".."):
        text = _INVALID_FOLDER_CHARS.sub("_", fallback).strip(" .") or "workspace"
    # Plenty for a readable folder, while staying below every common filesystem limit.
    if len(text) > 80:
        text = text[:80].rstrip(" .")
    if text.upper() in _RESERVED_WINDOWS:
        text = "_" + text
    return text


def is_under_root(folder: str, root: str) -> bool:
    """True if folder equals root or is below it (case-insensitive on Windows)."""
    if not folder or not root:
        return False
    try:
        p = os.path.normcase(os.path.realpath(os.path.expanduser(folder)))
        r = os.path.normcase(os.path.realpath(os.path.expanduser(root)))
    except (OSError, RuntimeError):
        return False
    _, sep = os.path.splitdrive(r)
    r = r.rstrip("\\/")
    if not r:
        return False
    return p == r or p.startswith(r + os.sep)


def create_workspace_dir(root: str, name: object, fallback: str = "工作区") -> str:
    """Create a unique direct subdirectory of root for a workspace name."""
    root_path = Path(ensure_root_dir(root))
    base = folder_name(name, fallback)
    try:
        existing = {entry.name.casefold() for entry in os.scandir(root_path)}
    except OSError as exc:
        raise WorkspaceError(f"无法读取总工作区目录 {root_path}：{exc}") from exc
    candidate = base
    index = 2
    while candidate.casefold() in existing:
        candidate = f"{base}-{index}"
        index += 1
    target = root_path / candidate
    try:
        os.mkdir(target)
    except FileExistsError:
        # A racing creator won the name; try again with a suffix.
        return create_workspace_dir(root, f"{base}-{index}", fallback)
    except OSError as exc:
        raise WorkspaceError(f"无法在工作区目录中创建子目录 {target}：{exc}") from exc
    return str(target.resolve())


def _safe_text(value: object) -> str:
    text = str(value)
    try:
        text.encode("utf-8")
        return text
    except UnicodeEncodeError:
        return text.encode("utf-8", "backslashreplace").decode("utf-8", "replace")


def _filesystem_roots() -> list[str]:
    if os.name == "nt":
        drives = []
        try:
            drives = [d.rstrip("\\/") + "\\" for d in os.listdrives()]  # type: ignore[attr-defined]
        except (AttributeError, OSError):
            drives = [f"{c}:\\" for c in string.ascii_uppercase if os.path.exists(f"{c}:\\")]
        return drives
    roots = ["/"]
    home = str(Path.home())
    if home and home not in roots:
        roots.append(home)
    return roots


def list_filesystem(raw_path: object, *, model_files: bool = False) -> dict:
    """Read-only browser for the workspace folder chooser and model file chooser.

    By default only directories are returned.  With ``model_files=True`` visible
    ``.gguf`` / ``.strata`` files are listed too (names and sizes only, never
    contents).  Model weights are never copied or uploaded by this endpoint.
    Empty path returns roots (drives on Windows; / and home on POSIX).
    """
    raw = str(raw_path or "").strip()
    if not raw:
        return {"path": "", "parent": "", "roots": _filesystem_roots(), "entries": []}
    try:
        path = Path(raw).expanduser()
    except RuntimeError as exc:
        raise WorkspaceError(f"无法展开用户目录：{raw}") from exc
    if not path.is_absolute():
        raise WorkspaceError("浏览目录需要绝对路径")
    if not path.exists():
        raise WorkspaceError(f"目录不存在：{path}")
    if not path.is_dir():
        raise WorkspaceError(f"这不是文件夹：{path}")
    try:
        path = path.resolve()
    except OSError as exc:
        raise WorkspaceError(f"无法解析目录 {path}：{exc}") from exc
    entries = []
    try:
        with os.scandir(path) as iterator:
            for item in iterator:
                try:
                    if item.is_dir():
                        entries.append({"name": _safe_text(item.name), "dir": True})
                    elif model_files and item.is_file() and Path(item.name).suffix.lower() in (".gguf", ".strata"):
                        try:
                            size = item.stat().st_size
                        except OSError:
                            size = 0
                        entries.append({"name": _safe_text(item.name), "dir": False, "size": size})
                    else:
                        continue
                except OSError:
                    continue
                if len(entries) >= 1000:
                    break
    except PermissionError as exc:
        raise WorkspaceError(f"没有权限读取这个目录：{path}") from exc
    except OSError as exc:
        raise WorkspaceError(f"无法读取目录 {path}：{exc}") from exc
    entries.sort(key=lambda item: (not item["dir"], item["name"].casefold()))
    parent = str(path.parent) if path.parent != path else ""
    return {"path": _safe_text(path), "parent": _safe_text(parent) if parent else "",
            "roots": [], "entries": entries}
