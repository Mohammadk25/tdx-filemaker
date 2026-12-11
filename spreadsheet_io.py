"""Reading and writing spreadsheets: Excel (.xlsx / .xlsm) and text files (.csv / .tsv / .tab / .txt).

Uses openpyxl when it is installed (fast and very complete) and the built-in
reader/writer in xlsx_lite.py when it is not.
"""

from __future__ import annotations

import csv
import io
import zipfile
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, List, Optional, Sequence

from . import xlsx_lite
from .errors import FriendlyError
from .transforms import clean_cell_text, strftime_to_excel, to_text

try:  # optional, faster Excel engine
    import openpyxl  # type: ignore
    from openpyxl.styles import Alignment, Font, PatternFill  # type: ignore
    from openpyxl.utils import get_column_letter  # type: ignore

    HAVE_OPENPYXL = True
except Exception:  # pragma: no cover - depends on the computer
    HAVE_OPENPYXL = False

EXCEL_EXTS = (".xlsx", ".xlsm")
TEXT_EXTS = (".csv", ".tsv", ".tab", ".txt")
SUPPORTED_EXTS = EXCEL_EXTS + TEXT_EXTS

HEADER_FILL = "FF501214"  # Texas State maroon


@dataclass
class SheetData:
    name: str
    rows: List[List[Any]]


def engine_name() -> str:
    return "openpyxl" if HAVE_OPENPYXL else "built-in"


# =========================================================================== reading
def read_sheets(path: Path, only_sheet: Optional[str] = None) -> List[SheetData]:
    """All sheets of a file (or just one), as lists of rows."""
    path = Path(path)
    if not path.exists():
        raise FriendlyError(f"The file could not be found:\n{path}", "File not found")

    ext = path.suffix.lower()
    if ext == ".xls":
        raise FriendlyError(
            "This is an old-style Excel file (.xls).\n\n"
            "Open it in Excel, choose File → Save As → \"Excel Workbook (*.xlsx)\", "
            "then pick the new .xlsx file here.",
            "Please save as .xlsx",
        )
    if ext == ".numbers" or ext == ".ods":
        raise FriendlyError(
            "Please export this file as an Excel workbook (.xlsx) or as CSV, then pick that file.",
            "File type not supported",
        )
    if ext in TEXT_EXTS:
        return [SheetData(path.stem, _read_delimited(path))]
    if ext not in EXCEL_EXTS:
        raise FriendlyError(
            f"\"{path.name}\" is not a file type this app can read.\n\n"
            "Use an Excel workbook (.xlsx) or a CSV file.",
            "File type not supported",
        )

    try:
        if HAVE_OPENPYXL:
            sheets = _read_with_openpyxl(path, only_sheet)
        else:
            sheets = [SheetData(n, r) for n, r in xlsx_lite.read_xlsx(path, only_sheet)]
    except PermissionError:
        raise FriendlyError(
            f"Windows will not let the app read \"{path.name}\".\n\n"
            "If it is open in Excel, close it and try again.",
            "File is locked",
        ) from None
    except (zipfile.BadZipFile, KeyError):
        raise FriendlyError(
            f"\"{path.name}\" could not be opened as an Excel workbook. It may be damaged, "
            "password protected, or a different kind of file renamed to .xlsx.\n\n"
            "Try opening it in Excel and saving it again as .xlsx.",
            "Could not open the file",
        ) from None

    if only_sheet is not None and not sheets:
        available = ", ".join(f"\"{n}\"" for n in list_sheet_names(path)) or "none"
        raise FriendlyError(
            f"There is no sheet called \"{only_sheet}\" in {path.name}.\nSheets in this file: {available}",
            "Sheet not found",
        )
    return sheets


def list_sheet_names(path: Path) -> List[str]:
    try:
        if Path(path).suffix.lower() in TEXT_EXTS:
            return [Path(path).stem]
        if HAVE_OPENPYXL:
            wb = openpyxl.load_workbook(path, read_only=True)
            try:
                return list(wb.sheetnames)
            finally:
                wb.close()
        return [n for n, _ in xlsx_lite.read_xlsx(path)]
    except Exception:
        return []


def _read_with_openpyxl(path: Path, only_sheet: Optional[str]) -> List[SheetData]:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        result: List[SheetData] = []
        for ws in wb.worksheets:
            if only_sheet is not None and ws.title.strip().lower() != only_sheet.strip().lower():
                continue
            if hasattr(ws, "reset_dimensions"):
                ws.reset_dimensions()  # some exporters write a wrong sheet size
            rows = [list(r) for r in ws.iter_rows(values_only=True)]
            width = max((len(r) for r in rows), default=0)
            rows = [r + [None] * (width - len(r)) for r in rows]
            while rows and all(v is None or (isinstance(v, str) and not v.strip()) for v in rows[-1]):
                rows.pop()
            result.append(SheetData(ws.title, rows))
        return result
    finally:
        wb.close()


def _read_delimited(path: Path) -> List[List[Any]]:
    try:
        raw = path.read_bytes()
    except PermissionError:
        raise FriendlyError(f"\"{path.name}\" is locked. If it is open in Excel, close it and try again.",
                            "File is locked") from None
    text = None
    for encoding in ("utf-8-sig", "utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = raw.decode("latin-1")

    sample = text[:20000]
    ext = path.suffix.lower()
    delimiter = "\t" if ext in (".tsv", ".tab") else ","
    try:
        delimiter = csv.Sniffer().sniff(sample, delimiters=",\t;|").delimiter
    except csv.Error:
        if ext == ".txt" and sample.count("\t") > sample.count(","):
            delimiter = "\t"

    rows = [list(r) for r in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)]
    width = max((len(r) for r in rows), default=0)
    return [r + [""] * (width - len(r)) for r in rows]


# =========================================================================== writing
def _column_widths(headers: Sequence[str], rows: Sequence[Sequence[Any]], date_fmt: str, dt_fmt: str) -> List[float]:
    widths = []
    for i, header in enumerate(headers):
        longest = len(str(header)) + 4  # room for the filter button
        for row in rows[:500]:
            if i < len(row) and row[i] is not None:
                longest = max(longest, len(to_text(row[i], True, date_fmt, dt_fmt)))
        widths.append(float(min(max(longest + 2, 10), 60)))
    return widths


def write_table(
    path: Path,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    sheet_title: str = "Import",
    date_format: str = "%m/%d/%Y",
    datetime_format: str = "%m/%d/%Y %I:%M %p",
) -> None:
    """Save the converted table as .xlsx or .csv (picked from the file extension)."""
    path = Path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix.lower() == ".csv":
            _write_csv(path, headers, rows, date_format, datetime_format)
            return
        widths = _column_widths(headers, rows, date_format, datetime_format)
        date_code = strftime_to_excel(date_format)
        datetime_code = strftime_to_excel(datetime_format)
        if HAVE_OPENPYXL:
            _write_with_openpyxl(path, headers, rows, sheet_title, widths, date_code, datetime_code)
        else:
            xlsx_lite.write_xlsx(path, sheet_title, headers, rows, widths, date_code, datetime_code)
    except PermissionError:
        raise FriendlyError(
            f"Could not save \"{path.name}\".\n\n"
            "If a file with this name is open in Excel, close it and convert again. "
            "Otherwise, choose a different output folder in Settings.",
            "Could not save the file",
        ) from None


def _write_csv(path: Path, headers: Sequence[str], rows: Sequence[Sequence[Any]], date_fmt: str, dt_fmt: str) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(list(headers))
        for row in rows:
            writer.writerow([to_text(v, False, date_fmt, dt_fmt) for v in row])


def _write_with_openpyxl(
    path: Path,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    sheet_title: str,
    widths: Sequence[float],
    date_code: str,
    datetime_code: str,
) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    title = "".join(ch for ch in sheet_title if ch not in "[]*?/\\:").strip()[:31] or "Sheet1"
    ws.title = title

    ws.append(list(headers))
    header_font = Font(bold=True, color="FFFFFFFF")
    header_fill = PatternFill("solid", fgColor=HEADER_FILL)
    for cell in ws[1]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 22

    for row in rows:
        clean = [clean_cell_text(v) if isinstance(v, str) else v for v in row]
        ws.append(clean)

    for row_cells in ws.iter_rows(min_row=2):
        for cell in row_cells:
            value = cell.value
            if isinstance(value, datetime):
                cell.number_format = datetime_code
            elif isinstance(value, date):
                cell.number_format = date_code
            elif isinstance(value, str) and value.startswith("="):
                cell.data_type = "s"  # keep text like "=ABC" as text, never a formula

    for i, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.freeze_panes = "A2"
    if headers:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"
    wb.save(path)
