"""settings.txt: a plain 'name = value' file that can be edited in the app or in Notepad.

When the app saves, only the values change. Comments and the order of lines are kept,
so notes people write in the file are not lost.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .paths import SETTINGS_FILE

TDX_TO_INVENTORY = "tdx_to_inventory"
INVENTORY_TO_TDX = "inventory_to_tdx"
DIRECTIONS = (TDX_TO_INVENTORY, INVENTORY_TO_TDX)

YES_NO = ("yes", "no")
_TRUE_WORDS = {"yes", "y", "true", "1", "on"}
_FALSE_WORDS = {"no", "n", "false", "0", "off"}


@dataclass(frozen=True)
class Option:
    key: str
    default: str
    section: str
    comment: str
    choices: Tuple[str, ...] = ()


OPTIONS: List[Option] = [
    Option(
        "direction", TDX_TO_INVENTORY, "Conversion",
        "Which way to convert:\n"
        "  tdx_to_inventory  = TDX Asset Report  ->  Inventory (FileMaker Pro) import file\n"
        "  inventory_to_tdx  = Inventory (FileMaker Pro) export  ->  TDX import file",
        DIRECTIONS,
    ),
    Option(
        "mapping_file", "mapping.json", "Conversion",
        "The file that says which TDX column goes with which Inventory field.\n"
        "A plain name means the file is in the same folder as the app.",
    ),
    Option(
        "header_row", "auto", "Conversion",
        "Which row of the input file has the column names.\n"
        "  auto = find it automatically (recommended), or a row number such as 1 or 3",
    ),
    Option(
        "sheet_name", "auto", "Conversion",
        "Which sheet (tab) of an Excel file to read.\n"
        "  auto = pick the sheet whose columns match best, or type the sheet name",
    ),
    Option(
        "output_folder", "output", "Output",
        "Where converted files are saved.\n"
        "  output         = the 'output' folder next to the app\n"
        "  same_as_input  = the folder the input file is in\n"
        "  or a full folder path, for example  C:\\Users\\me\\Documents\\Imports",
    ),
    Option(
        "output_format", "xlsx", "Output",
        "File type of the converted file:\n"
        "  xlsx           = Excel workbook (works for FileMaker Pro and TDX imports)\n"
        "  csv            = comma-separated text\n"
        "  same_as_input  = .csv in gives .csv out, everything else gives .xlsx",
        ("xlsx", "csv", "same_as_input"),
    ),
    Option(
        "add_timestamp_to_name", "yes", "Output",
        "Add the date and time to the new file's name so older files are never overwritten (yes / no).",
        YES_NO,
    ),
    Option(
        "date_format", "%m/%d/%Y", "Output",
        "How dates are written in CSV files and in text columns.  %m/%d/%Y gives 12/01/2026\n"
        "(Excel files store real dates and show them in this same style.)",
    ),
    Option(
        "datetime_format", "%m/%d/%Y %I:%M %p", "Output",
        "How date-and-time values are written.  %m/%d/%Y %I:%M %p gives 12/01/2026 03:45 PM",
    ),
    Option(
        "keep_unmapped_columns", "no", "Output",
        "Also copy columns that are not in mapping.json to the end of the new file (yes / no).",
        YES_NO,
    ),
    Option(
        "save_report", "yes", "Output",
        "Save a short report (.txt) next to the converted file listing anything to double-check (yes / no).",
        YES_NO,
    ),
    Option(
        "open_folder_when_done", "yes", "Output",
        "Open the folder with the new file after converting (yes / no).",
        YES_NO,
    ),
    Option(
        "trim_spaces", "yes", "Cleaning",
        "Remove extra spaces at the start and end of every value (yes / no).",
        YES_NO,
    ),
    Option(
        "skip_empty_rows", "yes", "Cleaning",
        "Leave out rows that are completely empty (yes / no).",
        YES_NO,
    ),
    Option(
        "unmatched_values", "keep", "Cleaning",
        "What to do when a field has a value list in mapping.json and a value is not on it:\n"
        "  keep   = copy the value as it is (it is listed in the report)\n"
        "  blank  = leave that cell empty (it is listed in the report)",
        ("keep", "blank"),
    ),
    Option(
        "theme", "light", "Appearance",
        "Look of the app:  light  or  dark",
        ("light", "dark"),
    ),
    Option(
        "last_folder", "", "Appearance",
        "The folder the file picker opens in. The app fills this in by itself.",
    ),
]

_BY_KEY: Dict[str, Option] = {o.key: o for o in OPTIONS}

_HEADER = """\
# =====================================================================
#   TDX <-> Inventory Converter  -  SETTINGS
# =====================================================================
#   Change these in the app (Settings tab) or right here in Notepad.
#
#   How to write a setting:    name = value
#   Lines that start with  #  are notes and are ignored.
#   After editing in Notepad: save the file, then close and reopen the app.
# ====================================================================="""


def default_file_text() -> str:
    """The complete settings.txt with every option at its default value."""
    lines: List[str] = list(str(_HEADER).splitlines())
    section = None
    for opt in OPTIONS:
        if opt.section != section:
            section = opt.section
            lines += ["", "", "# " + "-" * 69, "#   " + section.upper(), "# " + "-" * 69]
        lines.append("")
        lines += [("# " + c) if c else "#" for c in opt.comment.splitlines()]
        lines.append(f"{opt.key} = {opt.default}")
    return "\n".join(lines) + "\n"


def normalize_direction(text: str) -> Optional[str]:
    """Accept friendly spellings like 'TDX -> Inventory', 'filemaker to tdx', 'FMP_to_TDX'."""
    key = re.sub(r"[^a-z]", "", str(text).lower())
    if not key:
        return None
    if key.startswith("tdx"):
        return TDX_TO_INVENTORY
    if key.startswith(("inventory", "filemaker", "fmp", "fm", "lsinventory")):
        return INVENTORY_TO_TDX
    return None


def _normalize_key(key: str) -> str:
    return re.sub(r"[\s\-]+", "_", key.strip().lower())


def _clean_value(opt: Option, value: str) -> Optional[str]:
    """Return the cleaned value, or None if it is not allowed for this option."""
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1].strip()

    if opt.key == "direction":
        return normalize_direction(value)
    if opt.choices == YES_NO:
        low = value.lower()
        if low in _TRUE_WORDS:
            return "yes"
        if low in _FALSE_WORDS:
            return "no"
        return None
    if opt.choices:
        low = re.sub(r"[\s\-]+", "_", value.lower()).lstrip(".")
        return low if low in opt.choices else None
    if opt.key == "header_row":
        low = value.lower()
        if low in ("", "auto", "automatic"):
            return "auto"
        return low if low.isdigit() and int(low) >= 1 else None
    if opt.key == "sheet_name":
        return value if value else "auto"
    if opt.key in ("date_format", "datetime_format"):
        return value if "%" in value else None
    if opt.key in ("mapping_file", "output_folder"):
        return value if value else opt.default
    return value


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


class Settings:
    """All options from settings.txt, with safe defaults for anything missing or mistyped."""

    def __init__(self, path: Path = SETTINGS_FILE) -> None:
        self.path = Path(path)
        self.values: Dict[str, str] = {o.key: o.default for o in OPTIONS}
        self.problems: List[str] = []

    # ------------------------------------------------------------------ loading
    @classmethod
    def load(cls, path: Path = SETTINGS_FILE) -> "Settings":
        settings = cls(path)
        if not settings.path.exists():
            try:
                settings._write(default_file_text())
            except OSError:
                pass  # read-only folder: run with defaults
            return settings

        for number, raw in enumerate(_read_text(settings.path).splitlines(), start=1):
            line = raw.strip()
            if not line or line.startswith(("#", ";")):
                continue
            if "=" not in line:
                settings.problems.append(
                    f"Line {number}: \"{line}\" has no '=' sign, so it was skipped."
                )
                continue
            key, value = line.split("=", 1)
            key = _normalize_key(key)
            opt = _BY_KEY.get(key)
            if opt is None:
                settings.problems.append(f"Line {number}: \"{key}\" is not a known setting, so it was skipped.")
                continue
            clean = _clean_value(opt, value)
            if clean is None:
                allowed = " / ".join(opt.choices) if opt.choices else "see the note above it in settings.txt"
                settings.problems.append(
                    f"Line {number}: \"{value.strip()}\" is not a valid value for {key} "
                    f"(allowed: {allowed}). Using \"{opt.default}\" instead."
                )
                continue
            settings.values[key] = clean
        return settings

    # ------------------------------------------------------------------ access
    def get(self, key: str) -> str:
        return self.values.get(key, _BY_KEY[key].default)

    def flag(self, key: str) -> bool:
        return self.get(key) == "yes"

    @property
    def direction(self) -> str:
        return self.get("direction")

    def set(self, key: str, value: object) -> str:
        """Set a value (validated). Raises ValueError with a friendly message if it is not allowed."""
        opt = _BY_KEY[key]
        if isinstance(value, bool):
            value = "yes" if value else "no"
        clean = _clean_value(opt, str(value))
        if clean is None:
            if opt.key == "header_row":
                raise ValueError("Header row must be 'auto' or a row number such as 1.")
            if opt.key in ("date_format", "datetime_format"):
                raise ValueError("A date format needs codes like %m/%d/%Y.")
            raise ValueError(f"\"{value}\" is not allowed for {key}.")
        self.values[key] = clean
        return clean

    # ------------------------------------------------------------------ saving
    def save(self) -> None:
        """Write the current values into settings.txt, keeping every comment and blank line."""
        if self.path.exists():
            lines = _read_text(self.path).splitlines()
        else:
            lines = default_file_text().splitlines()

        written = set()
        pattern = re.compile(r"^(\s*)([A-Za-z][A-Za-z0-9_ \-]*?)\s*=(.*)$")
        for i, raw in enumerate(lines):
            if raw.lstrip().startswith(("#", ";")):
                continue
            match = pattern.match(raw)
            if not match:
                continue
            key = _normalize_key(match.group(2))
            if key in self.values and key not in written:
                lines[i] = f"{match.group(1)}{key} = {self.values[key]}"
                written.add(key)

        missing = [o for o in OPTIONS if o.key not in written]
        if missing:
            lines.append("")
            for opt in missing:
                lines += [("# " + c) if c else "#" for c in opt.comment.splitlines()]
                lines.append(f"{opt.key} = {self.values[opt.key]}")
                lines.append("")
        self._write("\n".join(lines).rstrip("\n") + "\n")

    def reset_to_defaults(self) -> None:
        self.values = {o.key: o.default for o in OPTIONS}
        self.problems = []
        self._write(default_file_text())

    def _write(self, text: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, self.path)


def option(key: str) -> Option:
    return _BY_KEY[key]
