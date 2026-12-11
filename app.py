"""Browser interface for the existing TDX ↔ Inventory conversion engine.

Mapping edits and generated files remain scoped to the active Streamlit session.
No user-uploaded spreadsheets are saved to the shared application folder.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

import streamlit as st

from converter_app.engine import Engine
from converter_app.errors import FriendlyError
from converter_app.mapping import MappingConfig
from converter_app.settings import INVENTORY_TO_TDX, TDX_TO_INVENTORY, Settings

APP_DIR = Path(__file__).resolve().parent
DEFAULT_MAPPING_TEXT = (APP_DIR / "mapping.json").read_text(encoding="utf-8-sig")
MAX_UPLOAD_BYTES = 30 * 1024 * 1024  # avoid excessive use of the free-tier server

st.set_page_config(page_title="TDX ↔ Inventory Converter", page_icon="📋", layout="wide")


def safe_filename(filename: str) -> str:
    # Browsers normally send only a file name; strip any attempt to include paths.
    filename = filename.replace("\\", "/").split("/")[-1]
    return "".join(c if (c.isalnum() or c in " ._-()") else "_" for c in filename) or "upload.xlsx"


def read_mapping(text: str, folder: Path) -> MappingConfig:
    file_path = folder / "session_mapping.json"
    file_path.write_text(text, encoding="utf-8")
    return MappingConfig.load(file_path)


def make_settings(
    folder: Path, direction: str, output_format: str, keep_extra: bool, unmatched: str
) -> Settings:
    settings = Settings(folder / "session_settings.txt")
    settings.set("direction", direction)
    settings.set("output_folder", str(folder))
    settings.set("output_format", output_format)
    settings.set("save_report", True)
    settings.set("keep_unmapped_columns", keep_extra)
    settings.set("unmatched_values", unmatched)
    return settings


def fingerprint(data: bytes, mapping_text: str, options: tuple) -> str:
    h = hashlib.sha256(data)
    h.update(mapping_text.encode("utf-8"))
    h.update(repr(options).encode("utf-8"))
    return h.hexdigest()


st.title("TDX ↔ Inventory Converter")
st.caption("Convert TeamDynamix asset reports and FileMaker Inventory exports using your mapping.json.")

with st.sidebar:
    st.header("Conversion settings")
    direction_label = st.radio(
        "Direction", ["TDX → Inventory", "Inventory → TDX"], index=0
    )
    direction = (
        TDX_TO_INVENTORY if direction_label == "TDX → Inventory" else INVENTORY_TO_TDX
    )
    output_label = st.selectbox("Download format", ["Excel (.xlsx)", "CSV (.csv)"])
    output_format = "xlsx" if output_label.startswith("Excel") else "csv"
    keep_extra = st.checkbox("Keep unmapped source columns", value=False)
    unmatched = st.selectbox(
        "Unrecognized value-list values", ["keep", "blank"], index=0,
        help="Keep original text or replace values not found in a mapping's value_map with blanks.",
    )
    st.divider()
    st.info("This version does not save anyone's mapping edits to the server. Download your JSON to reuse it later.")

convert_tab, mapping_tab = st.tabs(["Convert spreadsheet", "Edit mapping"])

if "mapping_text" not in st.session_state:
    st.session_state.mapping_text = DEFAULT_MAPPING_TEXT

with mapping_tab:
    st.subheader("Your session's field mapping")
    st.caption("Changes here affect your conversions in this browser session only; other visitors' mapping files are not modified.")
    uploaded_mapping = st.file_uploader(
        "Load a personal mapping.json (optional)", type=["json"], key="mapping_upload"
    )
    if uploaded_mapping is not None:
        data = uploaded_mapping.getvalue()
        digest = hashlib.sha256(data).hexdigest()
        if st.session_state.get("last_mapping_upload") != digest:
            try:
                st.session_state.mapping_text = data.decode("utf-8-sig")
                st.session_state.last_mapping_upload = digest
                st.session_state.pop("download_result", None)
            except UnicodeDecodeError:
                st.error("The uploaded mapping must be a UTF-8 JSON file.")

    st.text_area("Edit JSON", key="mapping_text", height=360)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            active_mapping = read_mapping(st.session_state.mapping_text, Path(tmp))
        issues = active_mapping.check()
        a, b = st.columns(2)
        a.metric("Total field mappings", len(active_mapping.fields))
        b.metric("Enabled mappings", active_mapping.enabled_count)
        if issues:
            for issue in issues:
                st.warning(issue)
        else:
            st.success("Mapping JSON is valid; no duplicate target fields detected.")
    except (FriendlyError, ValueError, json.JSONDecodeError) as ex:
        st.error(f"Mapping needs correction: {ex}")

    st.download_button(
        "Download my mapping.json",
        data=st.session_state.mapping_text.encode("utf-8"),
        file_name="mapping.json", mime="application/json",
    )
    if st.button("Reset to default mapping"):
        st.session_state.mapping_text = DEFAULT_MAPPING_TEXT
        st.session_state.pop("last_mapping_upload", None)
        st.session_state.pop("download_result", None)
        st.rerun()

with convert_tab:
    upload = st.file_uploader(
        "Upload a TDX Asset Report or FileMaker Inventory export",
        type=["xlsx", "xlsm", "csv", "tsv", "txt"],
        help="Excel (.xlsx/.xlsm) or delimited text (.csv/.tsv/.txt), up to 30 MB.",
    )
    if upload is None:
        st.info("Select an Excel or CSV file to preview the mapping and convert it.")
    else:
        data = upload.getvalue()
        if len(data) > MAX_UPLOAD_BYTES:
            st.error("This file exceeds the 30 MB limit for this free-hosting app.")
            st.stop()
        settings_key = (direction, output_format, keep_extra, unmatched)
        current_fingerprint = fingerprint(data, st.session_state.mapping_text, settings_key)

        try:
            with tempfile.TemporaryDirectory(prefix="tdx_web_preview_") as folder:
                tmp = Path(folder)
                config = read_mapping(st.session_state.mapping_text, tmp)
                settings = make_settings(tmp, *settings_key)
                engine = Engine(config, settings)
                path = tmp / safe_filename(upload.name)
                path.write_bytes(data)
                analysis = engine.analyze(path)
                preview = engine.build_output(analysis, limit=8)

                c1, c2, c3 = st.columns(3)
                c1.metric("Records", analysis.row_count)
                c2.metric("Matched columns", len(analysis.matched))
                c3.metric("Output columns", len(preview.headers))
                st.caption(
                    f"Sheet: {analysis.sheet_name} · Header row: {analysis.header_row} · "
                    f"File: {upload.name}"
                )

                if analysis.looks_like_other_direction:
                    st.warning("This file looks like it belongs to the opposite conversion direction.")
                if analysis.missing:
                    st.warning(
                        "Mapped columns not found: "
                        + ", ".join(p.source for p in analysis.missing if p.source)
                    )
                if not analysis.matched:
                    st.error("No enabled source columns matched. Check your direction and mapping.")
                else:
                    with st.expander("Matched fields", expanded=False):
                        st.dataframe(
                            [{"Source": analysis.headers[c], "Destination": p.target}
                             for p, c in analysis.matched],
                            use_container_width=True,
                            hide_index=True,
                        )
                    st.subheader("Preview (first 8 rows)")
                    st.dataframe(
                        [dict(zip(preview.headers, row)) for row in preview.rows],
                        use_container_width=True,
                        hide_index=True,
                    )
                    if preview.issues.count:
                        st.caption(f"Preview values to review: {preview.issues.count}. Full report provided after conversion.")

                    if st.button("Convert and prepare download", type="primary"):
                        with st.spinner("Converting spreadsheet..."):
                            result = engine.convert(analysis)
                            st.session_state.download_result = {
                                "fingerprint": current_fingerprint,
                                "name": result.output_path.name,
                                "data": result.output_path.read_bytes(),
                                "report": (result.report_path.read_bytes()
                                           if result.report_path and result.report_path.exists() else None),
                                "report_name": (result.report_path.name if result.report_path else None),
                                "rows": result.rows_written,
                                "issues": result.issues.count,
                            }

            saved = st.session_state.get("download_result")
            if saved and saved["fingerprint"] == current_fingerprint:
                st.success(f"Converted {saved['rows']:,} records. {saved['issues']:,} values flagged for review.")
                st.download_button(
                    "Download converted spreadsheet",
                    data=saved["data"], file_name=saved["name"],
                    mime=("text/csv" if output_format == "csv"
                          else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
                    type="primary",
                )
                if saved["report"] is not None:
                    st.download_button(
                        "Download conversion report",
                        data=saved["report"], file_name=saved["report_name"],
                        mime="text/plain",
                    )
        except FriendlyError as ex:
            st.error(f"{ex.title}: {ex.message}")
        except (ValueError, OSError, json.JSONDecodeError) as ex:
            st.error(f"Could not process the file: {ex}")

st.divider()
st.caption("Review converted values and match-field rules before importing into FileMaker or TDX. Do not upload sensitive university reports without approval.")
