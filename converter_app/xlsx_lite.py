"""A small built-in Excel (.xlsx) reader and writer that needs nothing but Python itself.

The app prefers the 'openpyxl' package when it is installed. When it is not,
this module is used instead, so the converter works on a fresh Python install.
It reads values (text, numbers, dates, TRUE/FALSE) and writes one formatted sheet.
"""

from __future__ import annotations

import posixpath
import re
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path
from typing import IO, Any, Dict, List, Optional, Sequence, Set, Tuple
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

from .transforms import clean_cell_text, excel_serial_to_datetime

_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"

# Excel's built-in number formats that show dates or times
_BUILTIN_DATE_FORMATS = set(range(14, 23)) | set(range(27, 37)) | {45, 47} | set(range(50, 59))


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _children(node: ET.Element, name: str) -> List[ET.Element]:
    return [c for c in node if _local(c.tag) == name]


def _first(node: ET.Element, name: str) -> Optional[ET.Element]:
    for c in node:
        if _local(c.tag) == name:
            return c
    return None


def _is_date_code(code: str) -> bool:
    cleaned = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', "", code).lower()
    if "general" in cleaned:
        return False
    cleaned = cleaned.split(";")[0]
    return bool(re.search(r"[dmyhs]", cleaned))


def _column_index(ref: str) -> int:
    letters = "".join(ch for ch in ref if ch.isalpha()).upper()
    index = 0
    for ch in letters:
        index = index * 26 + (ord(ch) - 64)
    return index - 1


def _column_letter(index: int) -> str:
    letters = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


# =========================================================================== reading
def _text_of(node: ET.Element) -> str:
    """Text of a shared/inline string, skipping phonetic hints."""
    parts: List[str] = []
    for child in node:
        name = _local(child.tag)
        if name == "t":
            parts.append(child.text or "")
        elif name == "r":
            t = _first(child, "t")
            if t is not None:
                parts.append(t.text or "")
    return "".join(parts)


def read_xlsx(path: Path, only_sheet: Optional[str] = None) -> List[Tuple[str, List[List[Any]]]]:
    """Return [(sheet name, rows)] where each row is a list of cell values."""
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())

        workbook = ET.fromstring(z.read("xl/workbook.xml"))
        date1904 = False
        pr = _first(workbook, "workbookPr")
        if pr is not None and str(pr.get("date1904", "")).lower() in ("1", "true"):
            date1904 = True

        rels: Dict[str, str] = {}
        if "xl/_rels/workbook.xml.rels" in names:
            for rel in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")):
                target = rel.get("Target", "")
                if target.startswith("/"):
                    target = target.lstrip("/")
                else:
                    target = posixpath.normpath(posixpath.join("xl", target))
                rels[rel.get("Id", "")] = target

        shared: List[str] = []
        if "xl/sharedStrings.xml" in names:
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")):
                if _local(si.tag) == "si":
                    shared.append(_text_of(si))

        date_styles: Set[int] = set()
        if "xl/styles.xml" in names:
            styles = ET.fromstring(z.read("xl/styles.xml"))
            custom: Dict[int, str] = {}
            numfmts = _first(styles, "numFmts")
            if numfmts is not None:
                for nf in _children(numfmts, "numFmt"):
                    custom[int(nf.get("numFmtId", "0"))] = nf.get("formatCode", "")
            xfs = _first(styles, "cellXfs")
            if xfs is not None:
                for i, xf in enumerate(_children(xfs, "xf")):
                    fmt_id = int(xf.get("numFmtId", "0"))
                    if fmt_id in _BUILTIN_DATE_FORMATS or (fmt_id in custom and _is_date_code(custom[fmt_id])):
                        date_styles.add(i)

        sheets_node = _first(workbook, "sheets")
        result: List[Tuple[str, List[List[Any]]]] = []
        for sheet in (_children(sheets_node, "sheet") if sheets_node is not None else []):
            name = sheet.get("name", "Sheet")
            if only_sheet is not None and name.strip().lower() != only_sheet.strip().lower():
                continue
            rid = next((v for k, v in sheet.attrib.items() if _local(k) == "id"), "")
            target = rels.get(rid, "")
            if target not in names:
                continue
            with z.open(target) as stream:
                rows = _read_sheet(stream, shared, date_styles, date1904)
            result.append((name, rows))
        return result


def _read_sheet(stream: IO[bytes], shared: List[str], date_styles: Set[int], date1904: bool) -> List[List[Any]]:
    """Stream through the sheet XML so large sheets do not use much memory."""
    table: Dict[int, Dict[int, Any]] = {}
    cells: Dict[int, Any] = {}
    row_index = 0
    next_row = 0
    next_col = 0
    max_col = -1
    for event, elem in ET.iterparse(stream, events=("start", "end")):
        name = _local(elem.tag)
        if event == "start":
            if name == "row":
                r_attr = elem.get("r")
                row_index = int(r_attr) - 1 if r_attr and r_attr.isdigit() else next_row
                next_row = row_index + 1
                next_col = 0
                cells = {}
            continue
        if name == "c":
            ref = elem.get("r")
            col = _column_index(ref) if ref else next_col
            next_col = col + 1
            value = _cell_value(elem, shared, date_styles, date1904)
            if value is not None:
                cells[col] = value
                max_col = max(max_col, col)
            elem.clear()
        elif name == "row":
            if cells:
                table[row_index] = cells
            elem.clear()
    if not table:
        return []
    return [[table.get(r, {}).get(c) for c in range(max_col + 1)] for r in range(max(table) + 1)]


def _cell_value(cell: ET.Element, shared: List[str], date_styles: Set[int], date1904: bool) -> Any:
    kind = cell.get("t", "n")
    v = _first(cell, "v")
    text = v.text if v is not None else None
    if kind == "inlineStr":
        inline = _first(cell, "is")
        return _text_of(inline) if inline is not None else None
    if text is None:
        return None
    if kind == "s":
        try:
            return shared[int(text)]
        except (ValueError, IndexError):
            return None
    if kind == "str":
        return text
    if kind == "b":
        return text.strip() == "1"
    if kind == "e":
        return None
    if kind == "d":
        try:
            return datetime.fromisoformat(text.rstrip("Z"))
        except ValueError:
            return text
    try:
        number = float(text)
    except ValueError:
        return text
    style = int(cell.get("s", "0") or 0)
    if style in date_styles:
        try:
            return excel_serial_to_datetime(number, date1904)
        except ValueError:
            return number
    if number.is_integer() and abs(number) < 1e15 and "." not in text and "e" not in text.lower():
        return int(number)
    return number


# =========================================================================== writing
def _serial(value: Any) -> float:
    if isinstance(value, datetime):
        delta = value.replace(tzinfo=None) - datetime(1899, 12, 30)
    else:
        delta = datetime.combine(value, datetime.min.time()) - datetime(1899, 12, 30)
    return delta.days + delta.seconds / 86400.0


def _xml_text(value: str) -> str:
    return escape(clean_cell_text(value), {'"': "&quot;"})


def write_xlsx(
    path: Path,
    sheet_title: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    widths: Sequence[float],
    date_code: str = "mm/dd/yyyy",
    datetime_code: str = "mm/dd/yyyy hh:mm AM/PM",
) -> None:
    """Write one sheet: bold maroon header row, frozen header, filter buttons, sized columns."""
    ncols = max(1, len(headers))
    last_col = _column_letter(ncols - 1)
    last_row = len(rows) + 1
    ref = f"A1:{last_col}{last_row}"

    def cell_xml(col: int, row_number: int, value: Any, header: bool = False) -> str:
        r = f"{_column_letter(col)}{row_number}"
        if value is None or (isinstance(value, str) and value == ""):
            return f'<c r="{r}" s="1"/>' if header else ""
        if isinstance(value, bool):
            return f'<c r="{r}" t="b"><v>{1 if value else 0}</v></c>'
        if isinstance(value, datetime):
            return f'<c r="{r}" s="3"><v>{_serial(value)!r}</v></c>'
        if isinstance(value, date):
            return f'<c r="{r}" s="2"><v>{int(_serial(value))}</v></c>'
        if isinstance(value, (int, float)):
            return f'<c r="{r}"><v>{value!r}</v></c>'
        style = ' s="1"' if header else ""
        return f'<c r="{r}"{style} t="inlineStr"><is><t xml:space="preserve">{_xml_text(str(value))}</t></is></c>'

    sheet_rows = ['<row r="1" ht="22" customHeight="1">'
                  + "".join(cell_xml(i, 1, h, header=True) for i, h in enumerate(headers))
                  + "</row>"]
    for n, row in enumerate(rows, start=2):
        sheet_rows.append(f'<row r="{n}">' + "".join(cell_xml(i, n, v) for i, v in enumerate(row)) + "</row>")

    cols = "".join(
        f'<col min="{i + 1}" max="{i + 1}" width="{w:.1f}" customWidth="1"/>' for i, w in enumerate(widths)
    )
    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<worksheet xmlns="{_MAIN_NS}" xmlns:r="{_REL_NS}">'
        f'<dimension ref="{ref}"/>'
        '<sheetViews><sheetView tabSelected="1" workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        '<selection pane="bottomLeft" activeCell="A2" sqref="A2"/>'
        '</sheetView></sheetViews>'
        '<sheetFormatPr defaultRowHeight="15"/>'
        + (f"<cols>{cols}</cols>" if cols else "")
        + "<sheetData>" + "".join(sheet_rows) + "</sheetData>"
        + f'<autoFilter ref="{ref}"/>'
        + '<pageMargins left="0.7" right="0.7" top="0.75" bottom="0.75" header="0.3" footer="0.3"/>'
        "</worksheet>"
    )

    safe_title = re.sub(r"[\[\]\*\?/\\:]", " ", sheet_title).strip()[:31] or "Sheet1"
    quoted = "'" + safe_title.replace("'", "''") + "'"
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<workbook xmlns="{_MAIN_NS}" xmlns:r="{_REL_NS}">'
        '<bookViews><workbookView xWindow="0" yWindow="0" windowWidth="28800" windowHeight="15000"/></bookViews>'
        f'<sheets><sheet name="{_xml_text(safe_title)}" sheetId="1" r:id="rId1"/></sheets>'
        '<definedNames><definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">'
        f"{_xml_text(quoted)}!$A$1:${last_col}${last_row}</definedName></definedNames>"
        "</workbook>"
    )

    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<styleSheet xmlns="{_MAIN_NS}">'
        '<numFmts count="2">'
        f'<numFmt numFmtId="164" formatCode="{_xml_text(date_code)}"/>'
        f'<numFmt numFmtId="165" formatCode="{_xml_text(datetime_code)}"/>'
        "</numFmts>"
        '<fonts count="2">'
        '<font><sz val="11"/><color theme="1"/><name val="Calibri"/><family val="2"/><scheme val="minor"/></font>'
        '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/><family val="2"/><scheme val="minor"/></font>'
        "</fonts>"
        '<fills count="3">'
        '<fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF501214"/><bgColor indexed="64"/></patternFill></fill>'
        "</fills>"
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="4">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1">'
        '<alignment vertical="center"/></xf>'
        '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
        '<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
        "</cellXfs>"
        '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
        "</styleSheet>"
    )

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        '<Override PartName="/docProps/core.xml" '
        'ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
        '<Override PartName="/docProps/app.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
        "</Types>"
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
        "</Relationships>"
    )
    workbook_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        "</Relationships>"
    )
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    core = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        "<dc:creator>TDX Inventory Converter</dc:creator>"
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>'
        f'<dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified>'
        "</cp:coreProperties>"
    )
    app = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        "<Application>Microsoft Excel</Application></Properties>"
    )

    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", root_rels)
        z.writestr("docProps/core.xml", core)
        z.writestr("docProps/app.xml", app)
        z.writestr("xl/workbook.xml", workbook_xml)
        z.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        z.writestr("xl/styles.xml", styles_xml)
        z.writestr("xl/worksheets/sheet1.xml", sheet_xml)
