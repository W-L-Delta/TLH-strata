"""Small, explicit configuration for TLH-strata.

The client deliberately exposes only a handful of settings.  A user may point
Strata at a local compatible model file, but validation, engine selection,
expert placement, kernels and everything else still belong to Strata.
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Mapping

APP_ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = APP_ROOT / "web"


def _default_data_dir() -> Path:
    raw = os.environ.get("TLH_STRATA_DATA")
    return Path(raw).expanduser().resolve() if raw else APP_ROOT / "data"


def find_strata_cli() -> str:
    """Find the installed Strata Terminal without depending on a fresh PATH."""
    override = os.environ.get("TLH_STRATA_CLI")
    if override:
        return str(Path(override).expanduser())
    candidates: list[Path] = []
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA")
        if local:
            candidates.append(Path(local) / "Strata/terminal/current/bin/strata.cmd")
        candidates.append(Path(r"D:\Strata\terminal\current\bin\strata.cmd"))
    else:
        candidates.append(Path.home() / ".local/bin/strata")
    for name in ("strata", "strata.cmd"):
        hit = shutil.which(name)
        if hit:
            candidates.append(Path(hit))
    for path in candidates:
        if path.is_file():
            return str(path)
    # Keep a predictable value even when Strata is not installed yet; the UI
    # will show the connection error and the README explains installation.
    return str(candidates[0]) if candidates else "strata"


def data_home_of(cli: str) -> Path:
    """Where Strata keeps its components and per-user state.

    Strata's installed layout is <home>/terminal/current/bin/strata.cmd.
    """
    p = Path(cli)
    for parent in p.parents:
        if parent.name == "terminal":
            return parent.parent
    local = os.environ.get("LOCALAPPDATA")
    if local and (Path(local) / "Strata").is_dir():
        return Path(local) / "Strata"
    return Path(r"D:\Strata") if os.name == "nt" else Path.home() / ".local/share/strata"


def _platform_command_names() -> tuple[str, ...]:
    if os.name == "nt":
        return ("python.exe", "pythonw.exe")
    return ("python3", "python")


def default_config(data_dir: Path | None = None) -> dict[str, Any]:
    cli = find_strata_cli()
    home = data_home_of(cli)
    data_root = data_dir or _default_data_dir()
    return {
        "strata": {
            "cli": cli,
            "data_home": str(home),
            # Deliberately not llama.cpp's usual 8080: TLH often keeps a
            # llama-server there and the two engines must not be confused.
            "base_url": "http://127.0.0.1:8091",
            "port": 8091,
            "family": "qwen4-35b-a3b",
            "model": "UD-IQ4_XS",
            # Optional local model files (Strata launch --model-path).  Empty
            # model_path means use the official family/model above.  For a
            # compatible fine-tune Strata still needs its base family and the
            # published size whose layout it matches; those are discovered by
            # `strata models import --plan` and stored separately.
            "model_path": "",
            "custom_label": "",
            "custom_family": "",
            "custom_model": "",
            "data_dir": str(home / "data"),
            "context": 32768,
            "vision": "off",
            "mtp": "auto",
            "parallel": 1,
            "api_key": "",
        },
        "chat": {
            "system_prompt": "",
            "temperature": None,
            "max_tokens": 4096,
            # Qwen4-35B-A3B levels understood by Strata.  None = follow the
            # server's configured default (High for this model).
            "reasoning_effort": None,
        },
        # Display-only identity for the user's own chat bubbles.  It is never
        # added to a model request.
        "profile": {
            "name": "",
            "avatar": "",
        },
        "ui": {
            "theme": "light",
        },
    }


def _merge(base: dict[str, Any], incoming: Mapping[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for key, value in incoming.items():
        if isinstance(value, Mapping) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


class Config:
    """JSON config stored beside runtime data (not in the source tree)."""

    def __init__(self, data_dir: Path | str | None = None) -> None:
        self.data_dir = Path(data_dir).resolve() if data_dir else _default_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.data_dir / "config.json"
        self._data = self._load()

    def _load(self) -> dict[str, Any]:
        defaults = default_config(self.data_dir)
        if not self.path.is_file():
            return defaults
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("config root is not an object")
        except (OSError, ValueError) as exc:
            backup = self.path.with_suffix(".json.bad")
            try:
                shutil.copyfile(self.path, backup)
            except OSError:
                pass
            print(f"[config] ignoring unreadable config ({exc}); using defaults", file=sys.stderr)
            return defaults
        return _merge(defaults, raw)

    def get(self) -> dict[str, Any]:
        return copy.deepcopy(self._data)

    def section(self, name: str) -> dict[str, Any]:
        value = self._data.get(name)
        return copy.deepcopy(value) if isinstance(value, dict) else {}

    def save(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self._data, ensure_ascii=False, indent=2) + "\n"
        fd, tmp = tempfile.mkstemp(prefix=".config-", suffix=".tmp", dir=self.data_dir)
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

    def patch(self, section: str, values: Mapping[str, Any]) -> None:
        current = self._data.setdefault(section, {})
        current.update(copy.deepcopy(dict(values)))
        self.save()
