"""Shared UI and report language stored with application state."""

import os
import tempfile
from pathlib import Path
from typing import Literal, Optional

SystemLanguage = Literal["zh", "en"]
_FILENAME = "system-language"


def read_system_language(state_dir: str) -> Optional[SystemLanguage]:
    path = Path(state_dir) / _FILENAME
    try:
        value = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    if value not in ("zh", "en"):
        raise ValueError(f"Invalid system language in {path}")
    return value


def write_system_language(state_dir: str, language: SystemLanguage) -> None:
    directory = Path(state_dir)
    directory.mkdir(parents=True, exist_ok=True)
    temp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=directory, delete=False
        ) as file:
            temp_path = Path(file.name)
            file.write(language + "\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp_path, directory / _FILENAME)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
