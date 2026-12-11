"""Where the app's files live, and helpers to open files and folders."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Union

PathLike = Union[str, Path]

# The folder that holds the .pyw file, mapping.json, settings.txt and README.txt
BASE_DIR = Path(__file__).resolve().parent.parent

SETTINGS_FILE = BASE_DIR / "settings.txt"
DEFAULT_MAPPING_FILE = BASE_DIR / "mapping.json"
README_FILE = BASE_DIR / "README.txt"
ERROR_LOG = BASE_DIR / "error_log.txt"
SAMPLES_DIR = BASE_DIR / "samples"


def resolve(path_text: PathLike, base: Path = BASE_DIR) -> Path:
    """Turn a path from settings.txt into a full path. Relative paths start at the app folder."""
    text = str(path_text).strip().strip('"').strip("'")
    path = Path(os.path.expandvars(os.path.expanduser(text)))
    return path if path.is_absolute() else (base / path)


def display_path(path: PathLike) -> str:
    """Short, friendly version of a path: relative to the app folder when it lives inside it."""
    p = Path(path)
    try:
        return str(p.resolve().relative_to(BASE_DIR))
    except ValueError:
        return str(p)


def open_path(path: PathLike) -> None:
    """Open a file or folder with the computer's default program."""
    target = str(path)
    if sys.platform.startswith("win"):
        os.startfile(target)  # type: ignore[attr-defined]  # Windows only
    elif sys.platform == "darwin":
        subprocess.Popen(["open", target])
    else:
        subprocess.Popen(["xdg-open", target])


def reveal_in_folder(path: PathLike) -> None:
    """Open the folder that contains a file, with the file highlighted where the OS supports it."""
    p = Path(path)
    if sys.platform.startswith("win") and p.exists():
        subprocess.Popen(["explorer", "/select,", str(p)])
    elif sys.platform == "darwin" and p.exists():
        subprocess.Popen(["open", "-R", str(p)])
    else:
        open_path(p.parent if p.is_file() else p)
