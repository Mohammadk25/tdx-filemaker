"""The plain-text report saved next to every converted file."""

from __future__ import annotations

import json
from typing import List

from . import APP_NAME, __version__
from .engine import ConversionResult
from .mapping import SYSTEM_LONG_NAMES, MappingConfig, sides
from .paths import display_path
from .settings import Settings

RULE = "=" * 72
THIN = "-" * 72


def _dots(label: str, value: object, width: int = 28) -> str:
    return f"  {label} {'.' * max(2, width - len(label))} {value}"


def build_report(result: ConversionResult, mapping: MappingConfig, settings: Settings) -> str:
    a = result.analysis
    src, dst = sides(a.direction)
    issues = result.issues
    lines: List[str] = [
        RULE,
        f"  {APP_NAME}  -  Conversion report".replace("⇄", "<->"),
        RULE,
        "",
        _dots("Date", result.finished_at.strftime("%A, %B %d, %Y at %I:%M %p")),
        _dots("Direction", f"{SYSTEM_LONG_NAMES[src]}  ->  {SYSTEM_LONG_NAMES[dst]}"),
        _dots("Input file", a.input_path),
        _dots("Sheet / header row", f"\"{a.sheet_name}\" / row {a.header_row}"),
        _dots("Output file", result.output_path),
        _dots("Mapping file", display_path(mapping.path) if mapping.path else "(not saved)"),
        "",
        "SUMMARY",
        THIN,
        _dots("Rows converted", result.rows_written),
        _dots("Columns in the new file", len(result.columns_written)),
        _dots("Values to double-check", issues.count if issues.count else "none"),
        _dots("Time taken", f"{result.seconds:.2f} seconds"),
        "",
        "COLUMNS",
        THIN,
    ]

    for plan, column in zip(a.plans, a.plan_columns):
        if column is not None:
            lines.append(f"  [OK]   {a.headers[column]}  ->  {plan.target}")
    for plan in a.default_only:
        filled = f'filled with "{plan.default}"' if plan.default else "left empty"
        lines.append(f"  [--]   (no {SYSTEM_LONG_NAMES[src].split(' (')[0]} column)  ->  {plan.target}   ({filled})")
    for plan in a.missing:
        filled = f'filled with "{plan.default}"' if plan.default else "left empty"
        lines.append(f"  [!!]   \"{plan.source}\" was not found in the file  ->  {plan.target}   ({filled})")

    if a.unused_columns:
        keep = settings.flag("keep_unmapped_columns")
        lines += ["", "  Columns in the input file that are not in the mapping"
                  + (" (copied to the end of the new file):" if keep else " (not copied):")]
        lines += [f"         - {a.headers[i]}" for i in a.unused_columns]
    if a.duplicate_headers:
        lines += ["", "  Column names that appear twice in the input (only the first one was used):"]
        lines += [f"         - {h}" for h in a.duplicate_headers]

    if issues.unmatched:
        action = "left empty" if settings.get("unmatched_values") == "blank" else "copied as they are"
        lines += [
            "",
            "VALUES THAT ARE NOT ON A VALUE LIST",
            THIN,
            f"  These fields have a value list in the mapping, and these values were not on it.",
            f"  They were {action}.",
        ]
        for target, counter in issues.unmatched.items():
            source = issues.unmatched_source.get(target, "")
            lines += ["", f"  {target}" + (f'  (from "{source}")' if source else "")]
            for value, count in counter.most_common():
                lines.append(f"      {count:>5} x  \"{value}\"")
        lines += [
            "",
            "  To fix this for next time, add the values to that field's value list",
            "  (Field Mapping tab -> double-click the field). In mapping.json the list is",
            "  always written TDX value first, Inventory value second, for example:",
            "",
        ]
        _, first_counter = next(iter(issues.unmatched.items()))
        pairs = [((value, "?") if src == "tdx" else ("?", value)) for value, _ in first_counter.most_common(3)]
        lines.append('      "value_map": {')
        for i, (tdx_value, inv_value) in enumerate(pairs):
            comma = "," if i < len(pairs) - 1 else ""
            lines.append(f"        {json.dumps(tdx_value, ensure_ascii=False)}: "
                         f"{json.dumps(inv_value, ensure_ascii=False)}{comma}")
        lines += ["      }", "      (replace each ? with the matching value)"]

    if issues.bad_values:
        lines += [
            "",
            "VALUES THAT COULD NOT BE CONVERTED",
            THIN,
            "  The original text was kept in the cell so nothing is lost.",
            "",
        ]
        for row_number, target, value, problem in issues.bad_values[:500]:
            lines.append(f"  Row {row_number:<6} {target:<26} \"{value}\"  {problem}")
        if len(issues.bad_values) > 500:
            lines.append(f"  ... and {len(issues.bad_values) - 500} more.")

    if not issues.count and not a.missing:
        lines += ["", "Everything converted cleanly. Nothing to double-check."]

    lines += ["", THIN, f"  {APP_NAME.replace(chr(0x21c4), '<->')} {__version__}  |  Excel engine: {result.engine}", ""]
    return "\n".join(lines)
