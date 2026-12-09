"""Small, crash-safe JSON helpers used by profile data."""
from __future__ import annotations

import json
import os
import tempfile
from copy import deepcopy
from pathlib import Path
from typing import Any


def load_json(path: Path, default: Any) -> Any:
    try:
        with path.open("r", encoding="utf-8") as stream:
            value = json.load(stream)
        if not isinstance(value, type(default)):
            raise ValueError(f"Expected {type(default).__name__}, got {type(value).__name__}")
        return value
    except FileNotFoundError:
        print(f"MiniBrowser: {path} is missing; using safe defaults")
        return deepcopy(default)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"MiniBrowser: could not read {path}: {exc}")
        return deepcopy(default)


def save_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
