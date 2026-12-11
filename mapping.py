"""mapping.json: which TDX column goes with which Inventory (FileMaker Pro) field.

Each entry in "fields" is one pair. The same file works for both directions:
TDX -> Inventory reads the "tdx" names and writes the "inventory" names,
Inventory -> TDX does the opposite (value lists are flipped automatically).
"""

from __future__ import annotations

import copy
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from .errors import FriendlyError
from .settings import INVENTORY_TO_TDX, TDX_TO_INVENTORY
from .transforms import norm_header, norm_value

FIELD_TYPES = ("text", "number", "date", "datetime")
_TYPE_ALIASES = {
    "string": "text", "str": "text", "varchar": "text",
    "integer": "number", "int": "number", "float": "number", "decimal": "number",
    "currency": "number", "money": "number", "numeric": "number",
    "timestamp": "datetime", "date-time": "datetime", "date_time": "datetime", "date time": "datetime",
}

SYSTEM_NAMES = {"tdx": "TDX", "inventory": "Inventory"}
SYSTEM_LONG_NAMES = {"tdx": "TDX (TeamDynamix)", "inventory": "Inventory (FileMaker Pro)"}

_KNOWN_KEYS = (
    "tdx", "inventory", "type", "enabled", "default", "value_map", "note",
    "tdx_aliases", "inventory_aliases",
)


def sides(direction: str) -> Tuple[str, str]:
    """(side we read from, side we write to) for a direction."""
    if direction == INVENTORY_TO_TDX:
        return "inventory", "tdx"
    return "tdx", "inventory"


def other_direction(direction: str) -> str:
    return TDX_TO_INVENTORY if direction == INVENTORY_TO_TDX else INVENTORY_TO_TDX


def direction_label(direction: str, arrow: str = "→") -> str:
    src, dst = sides(direction)
    return f"{SYSTEM_NAMES[src]} {arrow} {SYSTEM_NAMES[dst]}"


# =========================================================================== one pair
@dataclass
class FieldMapping:
    tdx: Optional[str] = None
    inventory: Optional[str] = None
    type: str = "text"
    enabled: bool = True
    default: str = ""
    value_map: Optional[Dict[str, str]] = None  # None = no value list; {} = list started but empty
    note: str = ""
    tdx_aliases: List[str] = field(default_factory=list)
    inventory_aliases: List[str] = field(default_factory=list)
    extra: Dict[str, Any] = field(default_factory=dict)  # keys we do not use are kept as they are

    def name(self, side: str) -> Optional[str]:
        return self.tdx if side == "tdx" else self.inventory

    def names(self, side: str) -> List[str]:
        """Main name followed by any alternative names, for finding the column in a file."""
        main = self.name(side)
        aliases = self.tdx_aliases if side == "tdx" else self.inventory_aliases
        return ([main] if main else []) + [a for a in aliases if a]

    def copy(self) -> "FieldMapping":
        return copy.deepcopy(self)

    def to_json(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "tdx": self.tdx,
            "inventory": self.inventory,
            "type": self.type,
            "enabled": self.enabled,
        }
        if self.default:
            data["default"] = self.default
        if self.value_map is not None:
            data["value_map"] = dict(self.value_map)
        if self.tdx_aliases:
            data["tdx_aliases"] = list(self.tdx_aliases)
        if self.inventory_aliases:
            data["inventory_aliases"] = list(self.inventory_aliases)
        if self.note:
            data["note"] = self.note
        data.update(self.extra)
        return data

    @classmethod
    def from_json(cls, data: Any, number: int) -> "FieldMapping":
        where = f"Entry #{number} in \"fields\""
        if not isinstance(data, dict):
            raise FriendlyError(
                f"{where} is not written as {{ ... }}.\n\n"
                "Each field must look like:\n"
                '  { "tdx": "Serial Number", "inventory": "Serial_Number", "type": "text", "enabled": true }',
                "mapping.json needs a fix",
            )

        def name_of(key: str) -> Optional[str]:
            value = data.get(key)
            if value is None:
                return None
            if not isinstance(value, (str, int, float)) or isinstance(value, bool):
                raise FriendlyError(
                    f"{where}: \"{key}\" must be a name in quotes, or null.", "mapping.json needs a fix"
                )
            text = str(value).strip()
            return text or None

        def alias_list(key: str) -> List[str]:
            value = data.get(key) or []
            if isinstance(value, str):
                value = [value]
            if not isinstance(value, list):
                raise FriendlyError(f"{where}: \"{key}\" must be a list like [\"Name 1\", \"Name 2\"].",
                                    "mapping.json needs a fix")
            return [str(v).strip() for v in value if str(v).strip()]

        tdx, inventory = name_of("tdx"), name_of("inventory")
        if tdx is None and inventory is None:
            raise FriendlyError(
                f"{where} has no name on either side. Fill in \"tdx\", \"inventory\" or both.",
                "mapping.json needs a fix",
            )

        raw_type = str(data.get("type") or "text").strip().lower()
        ftype = _TYPE_ALIASES.get(raw_type, raw_type)
        if ftype not in FIELD_TYPES:
            raise FriendlyError(
                f"{where} ({tdx or inventory}): type \"{raw_type}\" is not known.\n"
                f"Use one of: {', '.join(FIELD_TYPES)}.",
                "mapping.json needs a fix",
            )

        enabled_raw = data.get("enabled", True)
        if isinstance(enabled_raw, str):
            enabled = enabled_raw.strip().lower() in ("true", "yes", "y", "1", "on")
        else:
            enabled = bool(enabled_raw)

        value_map: Optional[Dict[str, str]] = None
        if "value_map" in data and data["value_map"] is not None:
            raw_map = data["value_map"]
            if not isinstance(raw_map, dict):
                raise FriendlyError(
                    f"{where} ({tdx or inventory}): \"value_map\" must look like "
                    '{ "TDX value": "Inventory value", ... }',
                    "mapping.json needs a fix",
                )
            value_map = {
                str(k).strip(): ("" if v is None else str(v).strip()) for k, v in raw_map.items()
            }

        default = data.get("default")
        return cls(
            tdx=tdx,
            inventory=inventory,
            type=ftype,
            enabled=enabled,
            default="" if default is None else str(default),
            value_map=value_map,
            note=str(data.get("note") or ""),
            tdx_aliases=alias_list("tdx_aliases"),
            inventory_aliases=alias_list("inventory_aliases"),
            extra={k: v for k, v in data.items() if k not in _KNOWN_KEYS},
        )


# =========================================================================== one output column
@dataclass
class FieldPlan:
    """One column of the new file, for one direction."""

    target: str
    source: Optional[str]          # main column name to read (None = this side has no such column)
    source_names: List[str]        # main name + alternatives
    type: str
    value_map: Optional[Dict[str, str]]  # normalized input value -> output value
    default: str
    mapping: FieldMapping


# =========================================================================== the whole file
class MappingConfig:
    def __init__(
        self,
        fields: List[FieldMapping],
        meta: Optional[Dict[str, Any]] = None,
        path: Optional[Path] = None,
    ) -> None:
        self.fields = fields
        self.meta: Dict[str, Any] = meta or {}
        self.path = path

    # ------------------------------------------------------------------ load / save
    @classmethod
    def load(cls, path: Path) -> "MappingConfig":
        path = Path(path)
        if not path.exists():
            raise FriendlyError(
                f"The mapping file was not found:\n{path}\n\n"
                "Check the mapping_file setting, or put mapping.json back in the app folder.",
                "Mapping file not found",
            )
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", errors="replace")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as err:
            raise FriendlyError(_explain_json_error(text, err, path.name), "mapping.json needs a fix") from None

        if isinstance(data, list):  # a bare list of fields is fine too
            data = {"fields": data}
        if not isinstance(data, dict) or not isinstance(data.get("fields"), list):
            raise FriendlyError(
                f"{path.name} must contain a \"fields\" list:  {{ \"fields\": [ ... ] }}",
                "mapping.json needs a fix",
            )

        fields = [FieldMapping.from_json(item, n) for n, item in enumerate(data["fields"], start=1)]
        meta = {k: v for k, v in data.items() if k != "fields"}
        return cls(fields, meta, path)

    def to_json(self) -> Dict[str, Any]:
        data: Dict[str, Any] = dict(self.meta)
        data["fields"] = [f.to_json() for f in self.fields]
        return data

    def save(self, path: Optional[Path] = None) -> Path:
        target = Path(path or self.path or "mapping.json")
        text = json.dumps(self.to_json(), indent=2, ensure_ascii=False) + "\n"
        tmp = target.with_name(target.name + ".tmp")
        try:
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, target)
        except PermissionError:
            raise FriendlyError(
                f"Could not save {target.name}. It may be open in another program that locks it, "
                "or the folder is read-only.",
                "Could not save the mapping",
            ) from None
        self.path = target
        return target

    def clone(self) -> "MappingConfig":
        return MappingConfig([f.copy() for f in self.fields], copy.deepcopy(self.meta), self.path)

    # ------------------------------------------------------------------ queries
    @property
    def title(self) -> str:
        return str(self.meta.get("title") or "")

    @property
    def enabled_count(self) -> int:
        return sum(1 for f in self.fields if f.enabled)

    def all_names(self, side: str) -> Set[str]:
        """Every name (normalized) used on one side, including switched-off fields."""
        return {norm_header(n) for f in self.fields for n in f.names(side) if norm_header(n)}

    def plans(self, direction: str) -> List[FieldPlan]:
        """The output columns for a direction, in the order of mapping.json."""
        src_side, dst_side = sides(direction)
        reverse = direction == INVENTORY_TO_TDX
        plans: List[FieldPlan] = []
        seen_targets: Set[str] = set()
        for fm in self.fields:
            target = fm.name(dst_side)
            if not fm.enabled or not target:
                continue
            key = norm_header(target)
            if key in seen_targets:
                continue  # reported by check()
            seen_targets.add(key)
            plans.append(
                FieldPlan(
                    target=target,
                    source=fm.name(src_side),
                    source_names=fm.names(src_side),
                    type=fm.type,
                    value_map=_orient_value_map(fm.value_map, reverse),
                    default=fm.default,
                    mapping=fm,
                )
            )
        return plans

    def check(self) -> List[str]:
        """Things worth a second look. None of them stop a conversion."""
        notes: List[str] = []
        for direction in (TDX_TO_INVENTORY, INVENTORY_TO_TDX):
            _, dst_side = sides(direction)
            seen: Dict[str, str] = {}
            for fm in self.fields:
                target = fm.name(dst_side)
                if not fm.enabled or not target:
                    continue
                key = norm_header(target)
                if key in seen:
                    notes.append(
                        f"\"{target}\" is used by more than one switched-on field for "
                        f"{direction_label(direction)}. Only the first one is used."
                    )
                seen.setdefault(key, target)
        for fm in self.fields:
            if not fm.value_map:
                continue
            reverse: Dict[str, str] = {}
            for tdx_value, inv_value in fm.value_map.items():
                key = norm_value(inv_value)
                if key in reverse and norm_value(reverse[key]) != norm_value(tdx_value):
                    notes.append(
                        f"{fm.inventory or fm.tdx}: Inventory value \"{inv_value}\" comes from both "
                        f"\"{reverse[key]}\" and \"{tdx_value}\". Going Inventory → TDX, "
                        f"\"{reverse[key]}\" is used."
                    )
                reverse.setdefault(key, tdx_value)
        return notes


def _orient_value_map(value_map: Optional[Dict[str, str]], reverse: bool) -> Optional[Dict[str, str]]:
    if value_map is None:
        return None
    oriented: Dict[str, str] = {}
    for tdx_value, inv_value in value_map.items():
        key, out = (inv_value, tdx_value) if reverse else (tdx_value, inv_value)
        oriented.setdefault(norm_value(key), out)
    return oriented


def _explain_json_error(text: str, err: json.JSONDecodeError, filename: str) -> str:
    lines = text.splitlines()
    shown = []
    for n in range(max(1, err.lineno - 2), min(len(lines), err.lineno) + 1):
        marker = "▶" if n == err.lineno else " "
        shown.append(f"  {marker} {n:>4} | {lines[n - 1].rstrip()}")

    tip = "Check the quotes, commas and brackets near that line."
    msg = err.msg.lower()
    if "trailing comma" in msg:
        tip = "Remove the comma after the last item, just before the closing } or ]."
    elif "delimiter" in msg:
        tip = ("A comma is probably missing at the end of the line before, "
               "for example after a closing } or after a value.")
    elif "property name" in msg:
        tip = ("There may be an extra comma before a closing } or ], "
               "or a name written with 'single' quotes instead of \"double\" quotes.")
    elif "control character" in msg:
        tip = "A line break or tab is inside quotes. Keep each text on one line."
    elif "expecting value" in msg:
        tip = ("A value is missing or written without quotes. Text needs \"double quotes\"; "
               "use true / false / null without quotes.")
    elif "extra data" in msg:
        tip = "There is something after the final closing }. Remove it."

    return (
        f"{filename} has a typo on line {err.lineno}, column {err.colno} ({err.msg}).\n\n"
        + "\n".join(shown)
        + f"\n\nTip: {tip}\n\nFix it in Notepad, save, then click Reload."
    )
