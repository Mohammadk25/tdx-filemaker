"""Browser counterpart of the ORIGINAL full TDX ⇄ Inventory desktop converter.

Original desktop files and converter_app engine are retained unchanged.
Mapping edits, settings, uploads and downloads are scoped to the current visitor's
Streamlit session; this app has no shared writable mapping or spreadsheet storage.
"""

from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import streamlit as st

from converter_app import __version__
from converter_app.errors import FriendlyError
from converter_app.mapping import FIELD_TYPES
from converter_app.settings import INVENTORY_TO_TDX, TDX_TO_INVENTORY, Settings
from web_logic import (
    config_from_data, content_fingerprint, data_as_json, data_from_json,
    format_value_lines, parse_aliases, parse_value_lines, run_workbook,
)

ROOT = Path(__file__).resolve().parent
DEFAULT_MAPPING = data_from_json((ROOT / 'mapping.json').read_bytes())
DEFAULT_SETTINGS = Settings.load(ROOT / 'settings.txt').values
SAMPLES = {
    'TDX sample': ROOT / 'samples' / 'Sample TDX Asset Report.xlsx',
    'FileMaker sample': ROOT / 'samples' / 'Sample Inventory Export.xlsx',
}
SETTING_KEYS = (
    'direction', 'header_row', 'sheet_name', 'output_format', 'add_timestamp_to_name',
    'date_format', 'datetime_format', 'keep_unmapped_columns', 'save_report',
    'trim_spaces', 'skip_empty_rows', 'unmatched_values', 'theme',
)

st.set_page_config(page_title='TDX ↔ Inventory Converter', page_icon='📊', layout='wide', initial_sidebar_state='expanded')


def init() -> None:
    s = st.session_state
    if 'active_mapping' not in s:
        s.active_mapping = copy.deepcopy(DEFAULT_MAPPING)
    if 'mapping_edit_nonce' not in s:
        s.mapping_edit_nonce = 0
    if 'history' not in s:
        s.history = []
    if 'active_sample' not in s:
        s.active_sample = None
    if 'app_view' not in s:
        s.app_view = 'Convert'
    for key in SETTING_KEYS:
        if f'cfg_{key}' not in s:
            s[f'cfg_{key}'] = DEFAULT_SETTINGS[key]


def opts() -> Dict[str, str]:
    return {key: st.session_state[f'cfg_{key}'] for key in SETTING_KEYS}


def update_field(index: int, values: Dict[str, Any]) -> None:
    current = copy.deepcopy(st.session_state.active_mapping)
    if index == len(current['fields']):
        current['fields'].append(values)
    else:
        current['fields'][index] = values
    config_from_data(current)
    st.session_state.active_mapping = current
    st.session_state.mapping_edit_nonce += 1
    st.session_state.pop('saved_result', None)
    st.session_state.pop('analysis_cache', None)


def change_mapping(mapping: Dict[str, Any]) -> None:
    config_from_data(mapping)
    st.session_state.active_mapping = copy.deepcopy(mapping)
    st.session_state.mapping_edit_nonce += 1
    st.session_state.pop('saved_result', None)
    st.session_state.pop('analysis_cache', None)
    st.session_state['preferred_field_index'] = 0


def record(message: str, severity: str = 'info') -> None:
    st.session_state.history.insert(0, (datetime.now().strftime('%I:%M %p'), severity, message))
    st.session_state.history = st.session_state.history[:30]


def style() -> None:
    dark = st.session_state.cfg_theme == 'dark'
    bg = '#151517' if dark else '#F4F1EC'
    surface = '#1F1F23' if dark else '#FFFFFF'
    ink = '#EEEAE4' if dark else '#221C1A'
    border = '#3B383D' if dark else '#E6DFD5'
    soft = '#29252A' if dark else '#FAF7F3'
    st.markdown(f'''<style>
      .stApp, [data-testid="stAppViewContainer"] {{background: {bg};color:{ink}}}
      .block-container {{max-width:1300px; padding-top:1.3rem; padding-bottom:3rem}}
      section[data-testid="stSidebar"] {{background:{surface};border-right:1px solid {border}}}
      div[data-testid="stVerticalBlockBorderWrapper"] {{border-color:{border}}}
      div[data-testid="stMetric"] {{background:{surface};padding:12px 15px;border:1px solid {border};border-radius:12px}}
      div[data-testid="stMetricLabel"] {{font-size:0.78rem}}
      .hero {{background:linear-gradient(120deg,#5F1619,#3E0C0E); border-radius:16px;
         color:white;padding:25px 32px 21px;box-shadow:0 5px 22px #00000016; margin-bottom:14px}}
      .hero h1 {{color:#fff!important;font-size:1.55rem;margin:0;font-weight:720}}
      .hero p {{color:#E7D6B4!important;font-size:0.92rem;margin:6px 0 0}}
      .overline {{font-size:.7rem;letter-spacing:.13em;font-weight:750;color:#987C5E;margin-top:1.25rem}}
      .step-title {{font-size:1.15rem;font-weight:750;margin:4px 0 6px}}
      .desc {{font-size:.9rem;opacity:.74;margin-bottom:15px}}
      .step-number {{display:inline-grid;place-items:center;width:29px;height:29px;border-radius:50%;
        background:#5F1619;color:#fff;margin-right:10px;font-size:0.83rem;font-weight:750}}
      .softpanel {{background:{soft};border:1px solid {border};padding:14px 18px;border-radius:12px;margin:6px 0 14px}}
      .footer-note {{font-size:.8rem;opacity:.7;padding-top:1.5rem}}
      .stButton > button[kind="primary"] {{background:#5F1619;color:#fff;border-color:#5F1619}}
      .stButton > button[kind="primary"]:hover {{background:#762023;color:#fff;border-color:#762023}}
      div[data-testid="stHorizontalBlock"] {{align-items:flex-start}}
      </style>''', unsafe_allow_html=True)


def heading(number: int, title: str, description: str) -> None:
    st.markdown(
        f'<div class="overline">STEP {number:02d}</div>'
        f'<div class="step-title"><span class="step-number">{number}</span>{title}</div>'
        f'<div class="desc">{description}</div>', unsafe_allow_html=True,
    )


def summary_sidebar() -> None:
    mapping = config_from_data(st.session_state.active_mapping)
    with st.sidebar:
        st.markdown('### Learning Spaces')
        st.caption('TDX (TeamDynamix) ⇄ Inventory (FileMaker Pro)')
        st.divider()
        st.metric('Field mappings', len(mapping.fields))
        st.metric('Switched on', mapping.enabled_count)
        st.caption(f'v{__version__} · Web interface')
        st.divider()
        st.markdown('**Your workspace**')
        st.caption('Mapping edits and settings are separate for every active browser session. Download a mapping.json to keep your edits for later.')
        if mapping.check():
            st.warning(f'{len(mapping.check())} mapping warning(s). See Field Mapping.')
        with st.expander('Recent activity'):
            if st.session_state.history:
                for when, level, message in st.session_state.history[:8]:
                    st.caption(f'{when} · {message}')
            else:
                st.caption('No conversions yet.')
        st.divider()
        st.caption('Only upload university asset data after confirming department approval for external hosting.')


def swap_direction() -> None:
    s = st.session_state
    s.cfg_direction = INVENTORY_TO_TDX if s.cfg_direction == TDX_TO_INVENTORY else TDX_TO_INVENTORY
    s.pop('saved_result', None)


def select_sample(name: str) -> None:
    s = st.session_state
    s.active_sample = name
    s.cfg_direction = TDX_TO_INVENTORY if name == 'TDX sample' else INVENTORY_TO_TDX
    s.pop('saved_result', None)


def reset_settings() -> None:
    for key in SETTING_KEYS:
        st.session_state[f'cfg_{key}'] = DEFAULT_SETTINGS[key]
    for transient in ['timestamp_checkbox', 'copy_extra_checkbox', 'save_report_checkbox', 'trim_checkbox', 'skip_checkbox']:
        st.session_state.pop(transient, None)
    record('Reset settings to original settings.txt.')


def import_settings() -> None:
    uploaded = st.session_state.get('settings_json_upload')
    if uploaded is None:
        return
    try:
        loaded = json.loads(uploaded.getvalue().decode('utf-8-sig'))
        if not isinstance(loaded, dict):
            raise ValueError('Settings JSON should contain an object.')
        for key, value in loaded.items():
            if key in SETTING_KEYS and isinstance(value, str):
                st.session_state[f'cfg_{key}'] = value
        for transient in ['timestamp_checkbox', 'copy_extra_checkbox', 'save_report_checkbox', 'trim_checkbox', 'skip_checkbox']:
            st.session_state.pop(transient, None)
        record('Imported personal web settings.')
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as ex:
        st.session_state['settings_import_error'] = str(ex)


def conversion_data() -> tuple[str, bytes] | None:
    """Select an uploaded file or one of the unchanged original sample workbooks."""
    uploaded = st.file_uploader(
        'Choose spreadsheet', type=['xlsx', 'xlsm', 'csv', 'tsv', 'txt'],
        help='Your original file is never modified. 30 MB maximum.', key='convert_upload',
    )
    if st.session_state.active_sample:
        name = st.session_state.active_sample
        src = SAMPLES[name]
        if src.exists():
            st.info(f'Using example file: {src.name} (made-up data)')
            if st.button('Remove sample', key='clear_example'):
                st.session_state.active_sample = None
                st.rerun()
            return src.name, src.read_bytes()
    if uploaded is not None:
        return uploaded.name, uploaded.getvalue()
    return None


def convert_page() -> None:
    st.subheader('Convert')
    st.caption('Four steps to a ready-to-import spreadsheet. The original file is never changed.')
    heading(1, 'Choose a direction', 'Select the system you are exporting FROM and converting TO.')
    col1, col2 = st.columns([5, 1])
    with col1:
        st.radio('Convert direction',
                 options=[TDX_TO_INVENTORY, INVENTORY_TO_TDX],
                 format_func=lambda x: 'TDX  →  Inventory (FileMaker Pro)' if x == TDX_TO_INVENTORY else 'Inventory (FileMaker Pro)  →  TDX',
                 horizontal=True, key='cfg_direction', label_visibility='collapsed')
    with col2:
        st.button('⇄ Swap', use_container_width=True, on_click=swap_direction)

    heading(2, 'Choose a file', 'Excel and CSV supported. Alternatively, test with the original sample files.')
    pair = conversion_data()
    p1, p2, p3 = st.columns([2, 2, 2])
    with p1:
        st.button('Try TDX sample', use_container_width=True, on_click=select_sample, args=('TDX sample',))
    with p2:
        st.button('Try FileMaker sample', use_container_width=True, on_click=select_sample, args=('FileMaker sample',))
    with p3:
        st.caption('Samples are bundled unchanged from your desktop converter.')
    if pair is None:
        st.info('Upload a file or choose one of the samples to see how its columns line up.')
        with st.expander('Activity', expanded=False):
            show_activity()
        return
    name, blob = pair
    current_mapping = st.session_state.active_mapping
    current_opts = opts()
    sheet_setting = current_opts.get('sheet_name', 'auto')
    sheet = sheet_setting if sheet_setting.lower() != 'auto' else None
    fp = content_fingerprint(name, blob, current_mapping, current_opts, sheet or '')
    try:
        if st.session_state.get('analysis_cache_fingerprint') != fp:
            with st.spinner('Reading the workbook and matching its columns...'):
                result = run_workbook(name, blob, current_mapping, current_opts, sheet_override=sheet)
            st.session_state.analysis_cache = result
            st.session_state.analysis_cache_fingerprint = fp
        else:
            result = st.session_state.analysis_cache
    except (FriendlyError, OSError, ValueError, json.JSONDecodeError) as ex:
        st.error(f'Could not read file: {error_text(ex)}')
        return

    if len(result['sheet_names']) > 1:
        st.info(f"Auto-selected sheet **{result['sheet_name']}**. To choose a different sheet, open **Settings → Input → Sheet name**.")
    st.markdown(
        f"**{name}** · {result['sheet_name']} · Headers on row {result['header_row']} · {result['row_count']:,} records"
    )
    heading(3, 'Check the columns', 'Green-ready mappings are converted. Missing and unused columns are listed so you can review them.')
    c1, c2, c3, c4 = st.columns(4)
    c1.metric('Rows', f"{result['row_count']:,}")
    c2.metric('Matched', result['matched_count'])
    c3.metric('Not found', result['missing_count'])
    c4.metric('Not used', result['unused_count'])
    if result['looks_like_other_direction']:
        st.warning('This looks like a file from the other direction. Try the ⇄ Swap button.')
    if not result['found_known_headers']:
        st.error('None of the expected headers were recognized. Check the direction, input sheet or mappings.')
    if result['duplicate_headers']:
        st.warning('Duplicate input headers: ' + ', '.join(result['duplicate_headers']))
    if result['mapping_warnings']:
        st.warning('Mapping issues: ' + ' · '.join(result['mapping_warnings'][:2]))
    st.dataframe(result['mapping_rows'], use_container_width=True, hide_index=True, height=380)
    with st.expander('Preview — first 8 converted rows', expanded=True):
        if result['preview_rows']:
            st.dataframe(result['preview_rows'], hide_index=True, use_container_width=True, height=300)
        else:
            st.info('No data rows to preview.')
        if result['preview_issue_count']:
            st.caption(f"{result['preview_issue_count']:,} review flags in these preview rows. The full report follows conversion.")

    heading(4, 'Convert and download', 'The new file and optional report download directly from your browser.')
    left, middle, right = st.columns([2, 2, 2])
    with left:
        st.caption('Output format')
        st.write({'xlsx': 'Excel (.xlsx)', 'csv': 'CSV (.csv)', 'same_as_input': 'Same type as input'}[current_opts['output_format']])
    with middle:
        st.caption('Conversion report')
        st.write('Enabled' if current_opts['save_report'] == 'yes' else 'Disabled')
    with right:
        can_convert = bool(result['matched_count'])
        clicked = st.button('▶ Convert', type='primary', use_container_width=True, disabled=not can_convert)
    if clicked:
        try:
            with st.spinner('Converting the workbook...'):
                converted = run_workbook(name, blob, current_mapping, current_opts, sheet_override=sheet, convert=True)
            st.session_state.saved_result = (fp, converted)
            record(f"Converted {name} · {converted['rows_written']:,} rows, {converted['issue_count']:,} review flags", 'success')
        except (FriendlyError, ValueError, OSError, json.JSONDecodeError) as ex:
            st.error(f'Conversion failed: {error_text(ex)}')
            record(f'Failed conversion: {error_text(ex)}', 'error')
    saved = st.session_state.get('saved_result')
    if saved and saved[0] == fp:
        out = saved[1]
        st.success(f"Converted {out['rows_written']:,} rows into {out['column_count']} columns. {out['issue_count']:,} values flagged for review.")
        a, b = st.columns(2)
        with a:
            st.download_button('↓ Download converted spreadsheet', data=out['output_data'],
                               file_name=out['output_name'], use_container_width=True, type='primary',
                               mime='text/csv' if out['output_name'].endswith('.csv') else 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        with b:
            if out['report_data'] is not None:
                st.download_button('↓ Download conversion report', data=out['report_data'],
                                   file_name=out['report_name'], use_container_width=True, mime='text/plain')
    with st.expander('Activity', expanded=False):
        show_activity()


def error_text(ex: Exception) -> str:
    return f'{ex.title}: {ex.message}' if isinstance(ex, FriendlyError) else str(ex)


def show_activity() -> None:
    if not st.session_state.history:
        st.caption('The activity log will show your conversions and mapping changes.')
    for when, level, msg in st.session_state.history:
        st.caption(f'{when} · {msg}')


def field_name(row: Dict[str, Any], index: int) -> str:
    return (f"{index+1:02d} {'✓' if row.get('enabled', True) else '○'}  "
            f"{row.get('tdx') or '—'}  →  {row.get('inventory') or '—'}")


def mapping_action(name: str, current: int) -> None:
    mapping = copy.deepcopy(st.session_state.active_mapping)
    fields = mapping['fields']
    if current >= len(fields) or current < 0:
        return
    if name == 'toggle':
        fields[current]['enabled'] = not fields[current].get('enabled', True)
    elif name == 'up' and current > 0:
        fields[current-1], fields[current] = fields[current], fields[current-1]
        current -= 1
    elif name == 'down' and current < len(fields) - 1:
        fields[current+1], fields[current] = fields[current], fields[current+1]
        current += 1
    elif name == 'delete':
        fields.pop(current)
        current = min(current, len(fields)-1)
    else:
        return
    change_mapping(mapping)
    if fields:
        st.session_state.preferred_field_index = current
    record('Mapping updated in this browser session.')


def field_form(index: int, existing: Dict[str, Any] | None) -> None:
    new = existing is None
    fm = existing or {'tdx': None, 'inventory': None, 'type': 'text', 'enabled': True, 'note': ''}
    nonce = st.session_state.mapping_edit_nonce
    st.markdown(f"#### {'Add field' if new else 'Edit selected field'}")
    with st.form(key=f"field_editor_{index}_{nonce}"):
        col1, col2 = st.columns(2)
        tdx = col1.text_input('TDX column', value=fm.get('tdx') or '', help='Use the exact TDX column name; blank if no TDX field.')
        inv = col2.text_input('Inventory field (FileMaker Pro)', value=fm.get('inventory') or '', help='Use the exact FileMaker field name; blank if no Inventory field.')
        c1, c2, c3 = st.columns([1, 1, 2])
        kind = c1.selectbox('Type', list(FIELD_TYPES), index=list(FIELD_TYPES).index(fm.get('type','text')))
        enabled = c2.checkbox('Convert this field', value=fm.get('enabled', True))
        default = c3.text_input('Default value', value=fm.get('default', ''))
        values = st.text_area('Value list — TDX value = Inventory value (one per line)',
                              value=format_value_lines(fm.get('value_map')),
                              height=120, help='Value maps are automatically reversed for Inventory → TDX.')
        make_empty_map = st.checkbox('Keep empty value list (warn about values not yet translated)',
                                    value=fm.get('value_map') is not None and not fm.get('value_map'))
        alias1, alias2 = st.columns(2)
        tdx_aliases = alias1.text_area('Alternative TDX column names (one per line)',
                                       value='\n'.join(fm.get('tdx_aliases', [])), height=74)
        inv_aliases = alias2.text_area('Alternative Inventory field names (one per line)',
                                       value='\n'.join(fm.get('inventory_aliases', [])), height=74)
        note = st.text_area('Note (not used in conversion)', value=fm.get('note',''), height=82)
        submitted = st.form_submit_button('✓ Save field', type='primary')
    if submitted:
        try:
            if not tdx.strip() and not inv.strip():
                raise ValueError('Enter at least one field name.')
            value_map = parse_value_lines(values)
            entry = copy.deepcopy(fm)
            entry.update({'tdx': tdx.strip() or None, 'inventory': inv.strip() or None,
                          'type': kind, 'enabled': enabled, 'note': note,
                          'tdx_aliases': parse_aliases(tdx_aliases),
                          'inventory_aliases': parse_aliases(inv_aliases)})
            if default:
                entry['default'] = default
            else:
                entry.pop('default', None)
            if value_map or make_empty_map:
                entry['value_map'] = value_map
            else:
                entry.pop('value_map', None)
            update_field(index, entry)
            st.session_state.show_new_field = False
            if new:
                st.session_state.preferred_field_index = index
            record(f"{'Added' if new else 'Edited'} field {tdx or inv} (session only).")
            st.rerun()
        except (ValueError, FriendlyError) as ex:
            st.error(error_text(ex))


def mapping_page() -> None:
    st.subheader('Field Mapping')
    st.caption('The same field list works in both directions. Switch rows on or off, edit names, types, default values, value lists and notes — just like the desktop version.')
    st.info('**Private to this session:** mapping changes affect your conversions immediately, but are not written to the shared repository. Download your mapping.json to keep them for another visit.')
    config = config_from_data(st.session_state.active_mapping)
    m1, m2, m3 = st.columns(3)
    m1.metric('Total fields', len(config.fields))
    m2.metric('Enabled', config.enabled_count)
    m3.metric('Disabled', len(config.fields) - config.enabled_count)
    for issue in config.check():
        st.warning(issue)

    import_file = st.file_uploader('Load a personal mapping.json', type=['json'], key='import_map')
    if import_file is not None:
        upload_digest = hashlib.sha256(import_file.getvalue()).hexdigest()
        if st.session_state.get('imported_mapping_digest') != upload_digest:
            try:
                change_mapping(data_from_json(import_file.getvalue()))
                st.session_state.imported_mapping_digest = upload_digest
                record('Imported personal mapping.json (session only).')
                st.rerun()
            except (UnicodeDecodeError, json.JSONDecodeError, FriendlyError, ValueError) as ex:
                st.error(f'Invalid mapping.json: {error_text(ex)}')

    btn1, btn2, btn3 = st.columns(3)
    with btn1:
        st.download_button('↓ Save changes · Download mapping.json',
                           data=data_as_json(st.session_state.active_mapping), file_name='mapping.json',
                           mime='application/json', use_container_width=True, type='primary')
    with btn2:
        if st.button('＋ Add field', use_container_width=True):
            st.session_state.show_new_field = True
            st.rerun()
    with btn3:
        if st.button('↻ Reset to original mapping', use_container_width=True):
            change_mapping(DEFAULT_MAPPING)
            st.session_state.show_new_field = False
            record('Reset mapping to the original uploaded mapping.json.')
            st.rerun()

    if st.session_state.get('show_new_field', False):
        st.button('Cancel adding field', on_click=lambda: st.session_state.update(show_new_field=False))
        field_form(len(config.fields), None)
        st.divider()

    filters = st.columns([3, 2])
    query = filters[0].text_input('Search field names or notes', placeholder='Serial, Department, Status ...', key='field_search')
    filter_mode = filters[1].radio('Show', ['All', 'On', 'Off'], horizontal=True, key='field_filter')
    show_rows = []
    filtered_indices = []
    for i, fm in enumerate(st.session_state.active_mapping['fields']):
        if filter_mode == 'On' and not fm.get('enabled', True):
            continue
        if filter_mode == 'Off' and fm.get('enabled', True):
            continue
        if query.casefold() not in ' '.join(str(fm.get(k) or '') for k in ['tdx', 'inventory', 'note']).casefold():
            continue
        filtered_indices.append(i)
        show_rows.append({
            '#': i+1, 'ON': '✓' if fm.get('enabled', True) else '○',
            'TDX COLUMN': fm.get('tdx') or '—', 'INVENTORY FIELD (FILEMAKER PRO)': fm.get('inventory') or '—',
            'TYPE': fm.get('type','text'),
            'VALUE LIST': (f"{len(fm['value_map'])} values" if fm.get('value_map') else ('empty list' if fm.get('value_map') == {} else '—')),
            'NOTE': fm.get('note',''),
        })
    st.dataframe(show_rows, use_container_width=True, hide_index=True, height=370)
    if not filtered_indices:
        st.caption('No mappings match the current search/filter.')
        return
    preferred = st.session_state.pop('preferred_field_index', None)
    if preferred in filtered_indices:
        st.session_state.field_pick = preferred
    elif st.session_state.get('field_pick') not in filtered_indices:
        st.session_state.field_pick = filtered_indices[0]
    current = st.selectbox('Select field to edit', filtered_indices, format_func=lambda x: field_name(st.session_state.active_mapping['fields'][x], x), key='field_pick')
    a, b, c, d, e = st.columns([1.25, 1, 1, 1.5, 1])
    if a.button('◐ On / Off', use_container_width=True):
        mapping_action('toggle', current); st.rerun()
    if b.button('▲ Move up', use_container_width=True, disabled=current == 0):
        mapping_action('up', current); st.rerun()
    if c.button('▼ Move down', use_container_width=True, disabled=current == len(config.fields)-1):
        mapping_action('down', current); st.rerun()
    if d.button('Delete field', use_container_width=True):
        st.session_state.delete_asked = True
    if e.button('Cancel selection', use_container_width=True):
        st.session_state.delete_asked = False
    if st.session_state.get('delete_asked'):
        st.warning(f"Confirm deletion of **{field_name(st.session_state.active_mapping['fields'][current], current)}**. This only affects your session mapping.")
        if st.button('Confirm delete selected field'):
            st.session_state.delete_asked = False
            mapping_action('delete', current)
            st.rerun()
    field_form(current, st.session_state.active_mapping['fields'][current])

    with st.expander('Advanced · Edit raw JSON'):
        digest = hashlib.sha256(data_as_json(st.session_state.active_mapping).encode()).hexdigest()
        if st.session_state.get('raw_mapping_sync') != digest:
            st.session_state.raw_mapping_text = data_as_json(st.session_state.active_mapping)
            st.session_state.raw_mapping_sync = digest
        st.text_area('Mapping JSON', key='raw_mapping_text', height=300)
        if st.button('Apply JSON changes'):
            try:
                change_mapping(data_from_json(st.session_state.raw_mapping_text))
                record('Applied JSON changes to session mapping.')
                st.rerun()
            except (ValueError, FriendlyError, json.JSONDecodeError, UnicodeDecodeError) as ex:
                st.error(f'JSON not applied: {error_text(ex)}')


def settings_page() -> None:
    st.subheader('Settings')
    st.caption('Same conversion, output and cleaning controls as the desktop application. These settings are private to the current browser session.')
    if st.session_state.pop('settings_import_error', None):
        st.warning('The uploaded settings JSON could not be read. Please check its format.')
    for widget, setting in [('timestamp_checkbox','add_timestamp_to_name'),
                            ('copy_extra_checkbox','keep_unmapped_columns'),
                            ('save_report_checkbox','save_report'),
                            ('trim_checkbox','trim_spaces'),
                            ('skip_checkbox','skip_empty_rows')]:
        st.session_state[widget] = st.session_state[f'cfg_{setting}'] == 'yes'
    st.markdown('#### 1 · Conversion')
    st.radio('Direction', [TDX_TO_INVENTORY, INVENTORY_TO_TDX], key='cfg_direction',
             format_func=lambda x: 'TDX → Inventory' if x == TDX_TO_INVENTORY else 'Inventory → TDX', horizontal=True)
    c1, c2 = st.columns(2)
    with c1:
        st.text_input('Column names are on row', key='cfg_header_row', help='auto or a row number such as 1 or 3')
    with c2:
        st.text_input('Excel sheet', key='cfg_sheet_name', help='auto or an exact worksheet name')
    st.caption('Mapping file: your private session mapping, editable on the Field Mapping page.')
    st.divider()
    st.markdown('#### 2 · Output')
    st.radio('File type', options=['xlsx', 'csv', 'same_as_input'], key='cfg_output_format', horizontal=True,
             format_func=lambda x: {'xlsx':'Excel (.xlsx)', 'csv':'CSV', 'same_as_input':'Same type as input'}[x])
    a, b, c = st.columns(3)
    with a:
        st.checkbox('Date/time in filename',
                    key='timestamp_checkbox', on_change=lambda: st.session_state.update(cfg_add_timestamp_to_name='yes' if st.session_state.timestamp_checkbox else 'no'))
    with b:
        st.checkbox('Copy extra columns',
                    key='copy_extra_checkbox', on_change=lambda: st.session_state.update(cfg_keep_unmapped_columns='yes' if st.session_state.copy_extra_checkbox else 'no'))
    with c:
        st.checkbox('Save a conversion report',
                    key='save_report_checkbox', on_change=lambda: st.session_state.update(cfg_save_report='yes' if st.session_state.save_report_checkbox else 'no'))
    a, b = st.columns(2)
    a.text_input('Date format', key='cfg_date_format', help='Example: %m/%d/%Y')
    b.text_input('Date + time format', key='cfg_datetime_format', help='Example: %m/%d/%Y %I:%M %p')
    st.caption('Web difference: there is no output folder setting. Your browser downloads the output to its configured Downloads folder.')
    st.divider()
    st.markdown('#### 3 · Cleaning')
    a, b = st.columns(2)
    with a:
        st.checkbox('Trim spaces',
                    key='trim_checkbox', on_change=lambda: st.session_state.update(cfg_trim_spaces='yes' if st.session_state.trim_checkbox else 'no'))
    with b:
        st.checkbox('Skip completely empty rows',
                    key='skip_checkbox', on_change=lambda: st.session_state.update(cfg_skip_empty_rows='yes' if st.session_state.skip_checkbox else 'no'))
    st.radio('Value not on a value list', ['keep', 'blank'], key='cfg_unmatched_values', horizontal=True,
             format_func=lambda x: 'Keep original text' if x == 'keep' else 'Leave blank')
    st.divider()
    st.markdown('#### 4 · Appearance')
    st.radio('Theme', ['light', 'dark'], key='cfg_theme', horizontal=True, format_func=str.title)
    st.divider()
    st.caption('Your changes apply immediately and do not modify settings.txt in the repository.')
    data = json.dumps(opts(), ensure_ascii=False, indent=2) + '\n'
    st.download_button('↓ Download my settings.json', data=data, file_name='settings.json', mime='application/json')
    st.file_uploader('Load saved settings.json', type=['json'], key='settings_json_upload', on_change=import_settings)
    st.button('Reset to original settings', on_click=reset_settings)



def help_page() -> None:
    st.subheader('Help')
    st.caption('How to use the TDX ⇄ Inventory Converter — same four main workflows as the original desktop application.')
    st.markdown('''
**Convert** — choose a direction, upload a TDX or FileMaker export, check Ready / Not in your file / Not used columns, preview, and convert. Download the new Excel or CSV and its report. Sample spreadsheets are included for testing.

**Field Mapping** — turn mappings on or off, add and delete field pairs, change their order, edit a pair (names, type, default, value list, note and optional aliases), and download your current `mapping.json`. Value lists always use `TDX value = Inventory value` and flip automatically when reversing direction.

**Settings** — adjust header row, worksheet, output format, date formats, timestamp, extra columns, reports, cleanup, and light/dark appearance.

**Activity** — shows the actions and conversions performed in this browser session.
    ''')
    st.warning('Browser differences: the original desktop app opens File Explorer and writes local files automatically; the web app uses browser downloads. Mapping edits and settings are not yet permanently saved to your account.')
    with st.expander('Field mapping example', expanded=True):
        st.code('Alkek Library = ALK\nSan Marcos Campus = San Marcos', language='text')
    with st.expander('Original desktop README.txt (complete)'):
        st.text((ROOT / 'README.txt').read_text(encoding='utf-8-sig'))
    st.download_button('↓ Download original desktop README.txt',
                       data=(ROOT / 'README.txt').read_bytes(), file_name='README.txt', mime='text/plain')
    st.markdown('**FileMaker import reminder:** verify matching column names, building abbreviations, ownership values, and `kf_CTS_ID` before a live import.')


init()
style()
st.markdown('''<div class="hero"><h1>TDX ↔ Inventory Converter</h1>
<p>Learning Spaces assets · TDX (TeamDynamix) ⇄ Inventory (FileMaker Pro)</p></div>''', unsafe_allow_html=True)
summary_sidebar()
st.radio('Pages', ['Convert', 'Field Mapping', 'Settings', 'Help'],
         key='app_view', horizontal=True, label_visibility='collapsed')
st.divider()
try:
    if st.session_state.app_view == 'Convert':
        convert_page()
    elif st.session_state.app_view == 'Field Mapping':
        mapping_page()
    elif st.session_state.app_view == 'Settings':
        settings_page()
    else:
        help_page()
except (FriendlyError, json.JSONDecodeError, ValueError) as err:
    st.error(f'Could not display this page: {error_text(err)}')
st.markdown('<p class="footer-note">TDX ↔ Inventory Converter · Original desktop engine preserved · Session-only web changes</p>', unsafe_allow_html=True)
