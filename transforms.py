"""Small, well-tested helpers that turn cell values into clean text, numbers and dates."""

from __future__ import annotations

import math
import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

NBSP = "\u00a0"
_ILLEGAL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_EXCEL_EPOCH = datetime(1899, 12, 30)
_EXCEL_EPOCH_1904 = datetime(1904, 1, 1)


# --------------------------------------------------------------------------- names & values
def norm_header(value: Any) -> str:
    """Compare column names loosely: 'Serial_Number', 'serial number' and 'SERIAL-NUMBER' all match."""
    text = "" if value is None else str(value)
    return re.sub(r"[^0-9a-z]+", "", text.casefold())


def norm_value(value: Any) -> str:
    """Compare values loosely for value lists: ignores upper/lower case and extra spaces."""
    text = "" if value is None else str(value)
    return " ".join(text.replace(NBSP, " ").split()).casefold()


def is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.replace(NBSP, " ").strip() == ""
    return False


def clean_cell_text(text: str) -> str:
    """Remove characters that Excel files cannot store (invisible control characters)."""
    return _ILLEGAL_CHARS.sub("", text)


def to_text(
    value: Any,
    trim: bool = True,
    date_format: str = "%m/%d/%Y",
    datetime_format: str = "%m/%d/%Y %I:%M %p",
) -> str:
    """Any cell value as text. Whole numbers lose the '.0' that Excel adds (12345.0 -> '12345')."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, datetime):
        if value.time() == time(0, 0):
            return value.strftime(date_format)
        return value.strftime(datetime_format)
    if isinstance(value, date):
        return value.strftime(date_format)
    if isinstance(value, time):
        return value.strftime("%H:%M:%S" if value.second else "%H:%M")
    if isinstance(value, float):
        if math.isfinite(value) and value.is_integer() and abs(value) < 1e15:
            return str(int(value))
        return format(value, ".15g")
    if isinstance(value, (int, Decimal)):
        return str(value)
    text = clean_cell_text(str(value).replace(NBSP, " "))
    return text.strip() if trim else text


# --------------------------------------------------------------------------- numbers
def to_number(value: Any) -> Any:
    """'$1,299.00' -> 1299, '(25.50)' -> -25.5. Raises ValueError when it is not a number."""
    if isinstance(value, bool):
        raise ValueError("is TRUE/FALSE, not a number")
    if isinstance(value, Decimal):
        value = float(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("is not a number")
        return int(value) if value.is_integer() and abs(value) < 1e15 else value

    text = str(value).replace(NBSP, " ").strip()
    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative, text = True, text[1:-1]
    text = re.sub(r"(?i)usd|[\s,$€£]", "", text)
    if text.endswith("-") and len(text) > 1:
        negative, text = True, text[:-1]
    try:
        number = float(text)
    except ValueError:
        raise ValueError("is not a number") from None
    if not math.isfinite(number):
        raise ValueError("is not a number")
    if negative:
        number = -number
    if number.is_integer() and "e" not in text.lower() and abs(number) < 1e15:
        return int(number)
    return number


# --------------------------------------------------------------------------- dates
_DATE_PATTERNS = (
    "%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d", "%Y/%m/%d", "%m-%d-%Y", "%m-%d-%y", "%m.%d.%Y",
    "%d-%b-%Y", "%d-%b-%y", "%d %b %Y", "%d %B %Y",
    "%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%B %d %Y",
    "%a, %b %d, %Y", "%A, %B %d, %Y", "%Y%m%d",
)
_TIME_PATTERNS = (
    "", " %I:%M %p", " %I:%M:%S %p", " %I:%M%p", " %I %p", " %H:%M", " %H:%M:%S", " %H:%M:%S.%f",
    "T%H:%M", "T%H:%M:%S", "T%H:%M:%S.%f",
)


def excel_serial_to_datetime(serial: float, date1904: bool = False) -> datetime:
    """Excel stores dates as a count of days; turn that into a real date-time."""
    if not 0 < serial < 2958466:
        raise ValueError("is not a date")
    base = _EXCEL_EPOCH_1904 if date1904 else _EXCEL_EPOCH
    result = base + timedelta(days=float(serial))
    # round away floating point dust (e.g. 10:29:59.999 -> 10:30:00)
    if result.microsecond >= 500_000:
        result += timedelta(microseconds=1_000_000 - result.microsecond)
    return result.replace(microsecond=0)


def _parse_date_text(text: str) -> datetime:
    t = " ".join(text.replace(NBSP, " ").split())
    if not t:
        raise ValueError("is empty")
    iso = t[:-1] if t.endswith(("Z", "z")) else t
    try:
        parsed = datetime.fromisoformat(iso)
        return parsed.replace(tzinfo=None)
    except ValueError:
        pass
    for day_pattern in _DATE_PATTERNS:
        for time_pattern in _TIME_PATTERNS:
            try:
                return datetime.strptime(t, day_pattern + time_pattern)
            except ValueError:
                continue
    # a bare Excel serial number written as text, e.g. "46357" or "46357.4375"
    if re.fullmatch(r"\d{5}(\.\d+)?", t):
        return excel_serial_to_datetime(float(t))
    raise ValueError("is not a date this app recognizes")


def to_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    if isinstance(value, date):
        return datetime.combine(value, time(0, 0))
    if isinstance(value, bool):
        raise ValueError("is TRUE/FALSE, not a date")
    if isinstance(value, (int, float)):
        return excel_serial_to_datetime(float(value))
    return _parse_date_text(str(value))


def to_date(value: Any) -> date:
    return to_datetime(value).date()


# --------------------------------------------------------------------------- formats
_EXCEL_CODES = {
    "%Y": "yyyy", "%y": "yy", "%m": "mm", "%d": "dd", "%B": "mmmm", "%b": "mmm",
    "%A": "dddd", "%a": "ddd", "%H": "hh", "%I": "hh", "%M": "mm", "%S": "ss",
    "%p": "AM/PM", "%%": "%",
}


def strftime_to_excel(fmt: str) -> str:
    """Translate a Python date format such as %m/%d/%Y into Excel's mm/dd/yyyy."""
    out = []
    i = 0
    while i < len(fmt):
        if fmt[i] == "%" and i + 1 < len(fmt):
            out.append(_EXCEL_CODES.get(fmt[i:i + 2], ""))
            i += 2
            continue
        ch = fmt[i]
        out.append(ch if ch in " /-:.,()" else "\\" + ch)
        i += 1
    return "".join(out).strip() or "mm/dd/yyyy"


def format_example(fmt: str, sample: datetime = datetime(2026, 12, 1, 15, 45)) -> str:
    """Show what a date format looks like, for the Settings page."""
    try:
        return sample.strftime(fmt)
    except (ValueError, TypeError):
        return "?"
