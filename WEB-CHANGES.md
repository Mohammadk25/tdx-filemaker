Preservation checklist
======================
- All original converter_app/*.py and converter_app/gui/*.py files: UNCHANGED
- Original TDX Inventory Converter.pyw launcher: UNCHANGED
- Original mapping.json: UNCHANGED (38 fields; 15 enabled)
- Original settings.txt, README.txt, and sample workbooks: UNCHANGED
- Original outputs with real inventory data: NOT INCLUDED in web deployable ZIP
- Original uploaded desktop ZIP: NOT MODIFIED

NEW:
  app.py (full web interface)
  web_logic.py (temporary file/session conversion bridge)
  README-WEB.md and WEB-CHANGES.md
  .streamlit/config.toml
  .gitignore
UPDATED ONLY:
  requirements.txt (adds streamlit for browser runtime)

Not included in browser version:
  OS-specific GUI functions such as opening File Explorer/Notepad,
  since the browser uses upload/download widgets instead.

Per-user permanent mappings with login/database are FUTURE WORK.
