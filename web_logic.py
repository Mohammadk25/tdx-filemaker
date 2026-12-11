"""Web-only glue for the original TDX / FileMaker converter.

The original converter_app/ engine remains unmodified.  This module never saves a
visitor's mapping or uploaded workbook in the shared application directory.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from converter_app.engine import Engine
from converter_app.errors import FriendlyError
from converter_app.mapping import FieldMapping, MappingConfig
from converter_app.settings import Settings, DIRECTIONS

MAX_UPLOAD_BYTES = 30 * 1024 * 1024
VALID_EXTENSIONS = {".xlsx", ".xlsm", ".csv", ".tsv", ".txt"}


def safe_name(name: str) -> str:
    """Use a safe basename for temporarily saved uploads."""
    name = str(name).replace('\\', '/').split('/')[-1]
    if len(name) > 180:
        root, ext = Path(name).stem[:155], Path(name).suffix[:12]
        name = root + ext
    name = ''.join(c if (c.isascii() and (c.isalnum() or c in ' ._()-')) else '_' for c in name)
    return name if name not in ('', '.', '..') else 'upload.xlsx'


def validate_upload(name: str, blob: bytes) -> None:
    if Path(name).suffix.lower() not in VALID_EXTENSIONS:
        raise ValueError('Supported file formats: .xlsx, .xlsm, .csv, .tsv and .txt.')
    if not blob:
        raise ValueError('The uploaded file is empty.')
    if len(blob) > MAX_UPLOAD_BYTES:
        raise ValueError('The file is larger than the 30 MB web upload limit.')


def config_from_data(data: Dict[str, Any]) -> MappingConfig:
    if not isinstance(data, dict) or not isinstance(data.get('fields'), list):
        raise FriendlyError('Mapping must be an object containing a fields list.', 'Invalid mapping')
    fields = [FieldMapping.from_json(row, i + 1) for i, row in enumerate(data['fields'])]
    return MappingConfig(fields, {k: copy.deepcopy(v) for k, v in data.items() if k != 'fields'})


def data_from_json(raw: bytes | str) -> Dict[str, Any]:
    value = raw.decode('utf-8-sig') if isinstance(raw, bytes) else raw
    obj = json.loads(value)
    if isinstance(obj, list):
        obj = {'fields': obj}
    config_from_data(obj)
    return obj


def data_as_json(data: Dict[str, Any]) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + '\n'


def settings_for_session(folder: Path, values: Dict[str, str]) -> Settings:
    settings = Settings(folder / 'web_session_settings.txt')
    for key, value in values.items():
        if key in settings.values and isinstance(value, str):
            settings.values[key] = value
    settings.values['output_folder'] = str(folder)
    settings.values['open_folder_when_done'] = 'no'
    if settings.values['direction'] not in DIRECTIONS:
        settings.values['direction'] = DIRECTIONS[0]
    return settings


def run_workbook(
    name: str, content: bytes, mapping: Dict[str, Any], settings_values: Dict[str, str],
    sheet_override: Optional[str] = None, convert: bool = False,
) -> Dict[str, Any]:
    """Analyze or convert with the original engine; return safe in-memory outputs.

    Each invocation receives its own disposable directory, preventing one visitor
    from replacing another's source or output files.
    """
    validate_upload(name, content)
    config = config_from_data(mapping)
    with tempfile.TemporaryDirectory(prefix='tdx_converter_web_') as scratch:
        folder = Path(scratch)
        path = folder / safe_name(name)
        path.write_bytes(content)
        opts = settings_for_session(folder, settings_values)
        engine = Engine(config, opts)
        analysis = engine.analyze(path, sheet_override=sheet_override)
        preview = engine.build_output(analysis, limit=8)
        rows = []
        for p, col in zip(analysis.plans, analysis.plan_columns):
            rows.append({
                'TDX column': p.mapping.tdx or '—',
                'Inventory field': p.mapping.inventory or '—',
                'Source': analysis.headers[col] if col is not None else (p.source or '—'),
                'Destination': p.target,
                'Type': p.type,
                'Status': 'Ready' if col is not None else ('Default / blank' if not p.source else 'Not in your file'),
                'Value list': len(p.mapping.value_map or {}),
            })
        for col in analysis.unused_columns:
            rows.append({
                'TDX column': analysis.headers[col] if analysis.direction == 'tdx_to_inventory' else '—',
                'Inventory field': analysis.headers[col] if analysis.direction == 'inventory_to_tdx' else '—',
                'Source': analysis.headers[col], 'Destination': '—', 'Type': '—',
                'Status': 'Not used', 'Value list': 0,
            })
        result = {
            'name': name,
            'direction': analysis.direction,
            'row_count': analysis.row_count,
            'sheet_name': analysis.sheet_name,
            'sheet_names': analysis.sheet_names,
            'header_row': analysis.header_row,
            'matched_count': len(analysis.matched),
            'missing_count': len(analysis.missing),
            'unused_count': len(analysis.unused_columns),
            'duplicate_headers': analysis.duplicate_headers,
            'looks_like_other_direction': analysis.looks_like_other_direction,
            'found_known_headers': analysis.found_known_headers,
            'mapping_rows': rows,
            'preview_headers': preview.headers,
            'preview_rows': [
                {header: _display(value) for header, value in zip(preview.headers, row)}
                for row in preview.rows
            ],
            'preview_issue_count': preview.issues.count,
            'mapping_warnings': config.check(),
        }
        if convert:
            converted = engine.convert(analysis)
            result.update({
                'output_name': converted.output_path.name,
                'output_data': converted.output_path.read_bytes(),
                'report_name': converted.report_path.name if converted.report_path else None,
                'report_data': (converted.report_path.read_bytes() if converted.report_path else None),
                'rows_written': converted.rows_written,
                'column_count': len(converted.columns_written),
                'issue_count': converted.issues.count,
                'seconds': converted.seconds,
            })
        return result


def _display(value: Any) -> str:
    if value is None:
        return ''
    if hasattr(value, 'isoformat'):
        return value.isoformat(sep=' ') if hasattr(value, 'hour') else value.isoformat()
    return str(value)


def content_fingerprint(name: str, blob: bytes, mapping: Dict[str, Any], opts: Dict[str, str], sheet: str = '') -> str:
    digest = hashlib.sha256()
    digest.update(name.encode('utf-8', 'replace'))
    digest.update(blob)
    digest.update(data_as_json(mapping).encode('utf-8'))
    digest.update(json.dumps(opts, sort_keys=True).encode('utf-8'))
    digest.update(sheet.encode('utf-8'))
    return digest.hexdigest()


def parse_value_lines(text: str) -> Dict[str, str]:
    """Same `TDX value = Inventory value` syntax as the original Field Dialog."""
    parsed: Dict[str, str] = {}
    for i, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        if '=' not in line:
            raise ValueError(f'Value list line {i} needs an equals sign: TDX value = Inventory value')
        key, value = line.split('=', 1)
        if not key.strip():
            raise ValueError(f'Value list line {i} has no TDX value.')
        parsed[key.strip()] = value.strip()
    return parsed


def format_value_lines(values: Optional[Dict[str, str]]) -> str:
    return '\n'.join(f'{a} = {b}' for a, b in (values or {}).items())


def parse_aliases(text: str) -> List[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]
