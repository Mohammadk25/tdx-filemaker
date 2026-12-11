"""The converter itself: find the header row, match columns, convert every row, save the file."""

from __future__ import annotations

import re
import time as _time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .errors import FriendlyError
from .mapping import SYSTEM_NAMES, FieldPlan, MappingConfig, sides
from .paths import resolve
from .settings import Settings
from .spreadsheet_io import TEXT_EXTS, SheetData, engine_name, read_sheets, write_table
from .transforms import is_blank, norm_header, norm_value, to_date, to_datetime, to_number, to_text

ProgressCallback = Callable[[int, int], None]
HEADER_SCAN_ROWS = 30


# =========================================================================== results
@dataclass
class Analysis:
    """What the app found in the input file, before converting anything."""

    input_path: Path
    direction: str
    sheet_name: str
    sheet_names: List[str]
    header_row: int                          # row number as Excel shows it (1 = first row)
    headers: List[str]
    rows: List[Tuple[int, List[Any]]]        # (row number in the file, cell values)
    plans: List[FieldPlan]
    plan_columns: List[Optional[int]]        # which input column feeds each output field
    unused_columns: List[int]
    duplicate_headers: List[str]
    score_this: int                          # columns that only exist on the expected side
    score_other: int                         # columns that only exist on the opposite side
    found_known_headers: bool

    @property
    def matched(self) -> List[Tuple[FieldPlan, int]]:
        return [(p, c) for p, c in zip(self.plans, self.plan_columns) if c is not None]

    @property
    def missing(self) -> List[FieldPlan]:
        return [p for p, c in zip(self.plans, self.plan_columns) if c is None and p.source]

    @property
    def default_only(self) -> List[FieldPlan]:
        return [p for p in self.plans if not p.source]

    @property
    def looks_like_other_direction(self) -> bool:
        return self.score_other >= 3 and self.score_other >= self.score_this + 2

    @property
    def row_count(self) -> int:
        return len(self.rows)


@dataclass
class Issues:
    unmatched: Dict[str, Counter] = field(default_factory=dict)            # output field -> values
    unmatched_source: Dict[str, str] = field(default_factory=dict)         # output field -> input column
    bad_values: List[Tuple[int, str, str, str]] = field(default_factory=list)  # (row, field, value, problem)

    @property
    def unmatched_total(self) -> int:
        return sum(sum(c.values()) for c in self.unmatched.values())

    @property
    def count(self) -> int:
        return self.unmatched_total + len(self.bad_values)


@dataclass
class OutputTable:
    headers: List[str]
    types: List[str]
    rows: List[List[Any]]
    issues: Issues


@dataclass
class ConversionResult:
    analysis: Analysis
    output_path: Path
    report_path: Optional[Path]
    rows_written: int
    columns_written: List[str]
    issues: Issues
    seconds: float
    engine: str
    finished_at: datetime


# =========================================================================== engine
class Engine:
    def __init__(self, mapping: MappingConfig, settings: Settings) -> None:
        self.mapping = mapping
        self.settings = settings

    # ------------------------------------------------------------------ analyze
    def analyze(
        self,
        path: Path,
        sheets: Optional[List[SheetData]] = None,
        direction: Optional[str] = None,
        sheet_override: Optional[str] = None,
    ) -> Analysis:
        path = Path(path)
        direction = direction or self.settings.direction
        src_side, dst_side = sides(direction)

        wanted_sheet = sheet_override
        if wanted_sheet is None and self.settings.get("sheet_name").lower() != "auto":
            wanted_sheet = self.settings.get("sheet_name")

        if sheets is None:
            sheets = read_sheets(path)
        all_sheet_names = [s.name for s in sheets]
        candidates = sheets
        if wanted_sheet is not None:
            candidates = [s for s in sheets if s.name.strip().lower() == wanted_sheet.strip().lower()]
            if not candidates:
                raise FriendlyError(
                    f"There is no sheet called \"{wanted_sheet}\" in {path.name}.\n"
                    f"Sheets in this file: {', '.join(all_sheet_names) or 'none'}\n\n"
                    "Change sheet_name in Settings (or set it to auto).",
                    "Sheet not found",
                )
        if not any(s.rows for s in candidates):
            raise FriendlyError(f"\"{path.name}\" looks empty - no rows were found.", "The file is empty")

        # Find the header row: the row with the most names we know (from either side)
        known_all = self.mapping.all_names("tdx") | self.mapping.all_names("inventory")
        header_setting = self.settings.get("header_row")
        fixed_row = int(header_setting) - 1 if header_setting.isdigit() else None

        best: Tuple[int, int, int] = (-1, 0, 0)  # (score, sheet index, row index)
        for si, sheet in enumerate(candidates):
            rows_to_try = [fixed_row] if fixed_row is not None else range(min(len(sheet.rows), HEADER_SCAN_ROWS))
            for ri in rows_to_try:
                if ri is None or ri >= len(sheet.rows):
                    continue
                names = {norm_header(to_text(v)) for v in sheet.rows[ri] if not is_blank(v)}
                score = len(names & known_all)
                if score > best[0]:
                    best = (score, si, ri)

        score, si, ri = best
        found_known = score > 0
        if not found_known:  # nothing recognised: first sheet with data, first non-empty row
            si = next(i for i, s in enumerate(candidates) if s.rows)
            rows = candidates[si].rows
            if fixed_row is not None:
                ri = fixed_row
            else:
                ri = next((i for i, r in enumerate(rows) if any(not is_blank(v) for v in r)), 0)

        sheet = candidates[si]
        if ri >= len(sheet.rows):
            raise FriendlyError(
                f"Header row {ri + 1} is past the end of the sheet \"{sheet.name}\" "
                f"({len(sheet.rows)} rows). Set header_row to auto in Settings.",
                "Header row not found",
            )
        headers = [to_text(v) for v in sheet.rows[ri]]

        # Data rows below the header
        data: List[Tuple[int, List[Any]]] = []
        for offset, row in enumerate(sheet.rows[ri + 1:], start=ri + 2):
            data.append((offset, list(row)))
        while data and all(is_blank(v) for v in data[-1][1]):
            data.pop()
        if self.settings.flag("skip_empty_rows"):
            data = [(n, r) for n, r in data if not all(is_blank(v) for v in r)]

        # Match columns
        lookup: Dict[str, int] = {}
        duplicates: List[str] = []
        for index, header in enumerate(headers):
            key = norm_header(header)
            if not key:
                continue
            if key in lookup:
                duplicates.append(header)
            else:
                lookup[key] = index

        plans = self.mapping.plans(direction)
        plan_columns: List[Optional[int]] = []
        for plan in plans:
            column = None
            for name in plan.source_names:
                column = lookup.get(norm_header(name))
                if column is not None:
                    break
            plan_columns.append(column)

        used = {c for c in plan_columns if c is not None}
        unused = [i for i, h in enumerate(headers) if i not in used and h.strip()]

        this_names = self.mapping.all_names(src_side)
        other_names = self.mapping.all_names(dst_side)
        header_keys = {norm_header(h) for h in headers if h.strip()}

        return Analysis(
            input_path=path,
            direction=direction,
            sheet_name=sheet.name,
            sheet_names=all_sheet_names,
            header_row=ri + 1,
            headers=headers,
            rows=data,
            plans=plans,
            plan_columns=plan_columns,
            unused_columns=unused,
            duplicate_headers=duplicates,
            score_this=len(header_keys & (this_names - other_names)),
            score_other=len(header_keys & (other_names - this_names)),
            found_known_headers=found_known,
        )

    # ------------------------------------------------------------------ convert
    def build_output(
        self,
        analysis: Analysis,
        limit: Optional[int] = None,
        progress: Optional[ProgressCallback] = None,
    ) -> OutputTable:
        keep_extra = self.settings.flag("keep_unmapped_columns")
        headers = [p.target for p in analysis.plans]
        types = [p.type for p in analysis.plans]
        extra_columns: List[int] = []
        if keep_extra:
            taken = {norm_header(h) for h in headers}
            for index in analysis.unused_columns:
                name = analysis.headers[index]
                if norm_header(name) in taken:
                    name = f"{name} (original)"
                taken.add(norm_header(name))
                headers.append(name)
                types.append("text")
                extra_columns.append(index)

        issues = Issues()
        rows_in = analysis.rows if limit is None else analysis.rows[:limit]
        total = len(rows_in)
        trim = self.settings.flag("trim_spaces")
        out_rows: List[List[Any]] = []
        for n, (row_number, row) in enumerate(rows_in):
            out: List[Any] = []
            for plan, column in zip(analysis.plans, analysis.plan_columns):
                raw = row[column] if column is not None and column < len(row) else None
                out.append(self._convert_value(raw, plan, row_number, analysis, column, issues))
            for column in extra_columns:
                raw = row[column] if column < len(row) else None
                if isinstance(raw, str):
                    raw = to_text(raw, trim) or None
                out.append(raw)
            out_rows.append(out)
            if progress is not None and n % 200 == 0:
                progress(n, total)
        if progress is not None:
            progress(total, total)
        return OutputTable(headers, types, out_rows, issues)

    def _convert_value(
        self,
        raw: Any,
        plan: FieldPlan,
        row_number: int,
        analysis: Analysis,
        column: Optional[int],
        issues: Issues,
    ) -> Any:
        trim = self.settings.flag("trim_spaces")
        date_fmt = self.settings.get("date_format")
        dt_fmt = self.settings.get("datetime_format")

        from_default = False
        if is_blank(raw):
            if plan.default == "":
                return None
            raw, from_default = plan.default, True

        if plan.value_map is not None and not from_default:
            text = to_text(raw, True, date_fmt, dt_fmt)
            mapped = plan.value_map.get(norm_value(text))
            if mapped is not None:
                raw = mapped
                if raw == "":
                    return None
            else:
                counter = issues.unmatched.setdefault(plan.target, Counter())
                counter[text] += 1
                if column is not None:
                    issues.unmatched_source[plan.target] = analysis.headers[column]
                if self.settings.get("unmatched_values") == "blank":
                    return None

        try:
            if plan.type == "number":
                return to_number(raw)
            if plan.type == "date":
                return to_date(raw)
            if plan.type == "datetime":
                return to_datetime(raw)
        except (ValueError, OverflowError) as err:
            shown = to_text(raw, True, date_fmt, dt_fmt)
            issues.bad_values.append((row_number, plan.target, shown, f"{err} - kept as text"))
            return shown
        return to_text(raw, trim, date_fmt, dt_fmt) or None

    # ------------------------------------------------------------------ save
    def output_path_for(self, analysis: Analysis, when: Optional[datetime] = None) -> Path:
        when = when or datetime.now()
        folder_setting = self.settings.get("output_folder").strip()
        if folder_setting.lower().replace(" ", "_") in ("same_as_input", "input", "same_as_input_file"):
            folder = analysis.input_path.parent
        else:
            folder = resolve(folder_setting)

        fmt = self.settings.get("output_format")
        input_is_text = analysis.input_path.suffix.lower() in TEXT_EXTS
        ext = ".csv" if fmt == "csv" or (fmt == "same_as_input" and input_is_text) else ".xlsx"

        _, dst_side = sides(analysis.direction)
        stem = re.sub(r'[<>:"/\\|?*]+', "_", analysis.input_path.stem).strip() or "converted"
        stem = f"{stem} - for {SYSTEM_NAMES[dst_side]}"
        if self.settings.flag("add_timestamp_to_name"):
            stem += when.strftime(" (%Y-%m-%d %H%M)")
            candidate = folder / f"{stem}{ext}"
            n = 2
            while candidate.exists():
                candidate = folder / f"{stem} {n}{ext}"
                n += 1
            return candidate
        return folder / f"{stem}{ext}"

    def convert(self, analysis: Analysis, progress: Optional[ProgressCallback] = None) -> ConversionResult:
        if not analysis.matched and not any(p.default for p in analysis.default_only):
            src, dst = sides(analysis.direction)
            hint = ""
            if analysis.looks_like_other_direction:
                hint = (f"\n\nThis file looks like a {SYSTEM_NAMES[dst]} file. "
                        f"Switch the direction to {SYSTEM_NAMES[dst]} → {SYSTEM_NAMES[src]}.")
            raise FriendlyError(
                f"None of the columns in \"{analysis.input_path.name}\" match the {SYSTEM_NAMES[src]} "
                f"names in the mapping, so there is nothing to convert.{hint}",
                "No matching columns",
            )
        started = _time.perf_counter()
        table = self.build_output(analysis, progress=progress)
        output_path = self.output_path_for(analysis)

        _, dst_side = sides(analysis.direction)
        write_table(
            output_path,
            table.headers,
            table.rows,
            sheet_title=f"{SYSTEM_NAMES[dst_side]} Import",
            date_format=self.settings.get("date_format"),
            datetime_format=self.settings.get("datetime_format"),
        )

        result = ConversionResult(
            analysis=analysis,
            output_path=output_path,
            report_path=None,
            rows_written=len(table.rows),
            columns_written=table.headers,
            issues=table.issues,
            seconds=_time.perf_counter() - started,
            engine=engine_name(),
            finished_at=datetime.now(),
        )
        if self.settings.flag("save_report"):
            from .report import build_report  # local import keeps module loading light

            report_path = output_path.with_name(output_path.stem + " - report.txt")
            try:
                report_path.write_text(build_report(result, self.mapping, self.settings), encoding="utf-8-sig")
                result.report_path = report_path
            except OSError:
                result.report_path = None
        return result

