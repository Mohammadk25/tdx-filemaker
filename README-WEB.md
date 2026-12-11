# TDX ↔ Inventory Converter — full web interface

This is a **browser counterpart of the original Windows desktop app**, using its original conversion engine. It preserves the original `converter_app` source, including the **entire desktop Tkinter GUI** under `converter_app/gui/` and the desktop launcher `TDX Inventory Converter.pyw`. The new browser app is `app.py`; browser-only glue lives in `web_logic.py`. The original `mapping.json`, `settings.txt`, `README.txt`, and sample workbooks are retained unchanged.

**Do not confuse this with the earlier minimal two-tab Streamlit prototype.** This version has all four original sections:

- **Convert:** choose TDX → Inventory or Inventory → TDX, swap, upload spreadsheets, test with the original example files, see rows/matched/missing/unused columns, preview 8 rows, generate a new Excel/CSV workbook and download a conversion report, and view recent activity.
- **Field Mapping:** search/filter mappings, see enabled/disabled mappings and notes, add/edit/delete/enable/disable/reorder fields, edit default values, type, alias names, notes and value lists, view conflicts, import a personal mapping JSON, download the current JSON, reset to the original JSON. Also offers advanced raw JSON editing.
- **Settings:** conversion direction, header row, worksheet, output file type, timestamp, date formats, optional extra columns, reports, trimming and skipping blank rows, unknown value handling, theme, settings JSON export/import/reset.
- **Help:** web help, original desktop README, and import reminders.

Original desktop-only OS actions (browse local filesystem, open output folder, Notepad and local settings files) use their browser equivalents (file upload/download). The browser layout is inspired by the original maroon-and-gold theme but cannot render the original Tkinter window pixel-for-pixel.

## Deploy (without touching your old repository)

**Recommended:** Create a NEW private GitHub repository, such as `tdx-filemaker-full-web`, to preserve the existing `Mohammadk25/tdx-filemaker` repository exactly as it is.

1. Extract the ZIP onto your computer.
2. Upload **the extracted directory contents**, maintaining the directory tree. `converter_app` **must be a folder** under the repository root, with `engine.py` and `gui/` inside it. Do not upload just the contents of `converter_app` to the repository root.
3. Prefer [GitHub Desktop](https://desktop.github.com/) if the GitHub browser upload page flattens folders: **File → Add local repository → Create a repository here** if prompted, then **Publish repository**.
4. In [Streamlit Community Cloud](https://share.streamlit.io/), create an app: select the new repository, branch `main`, main file path **`app.py`**, and Deploy.
5. Test on synthetic sample spreadsheets. Do not upload real university asset data to an unapproved external service.

## Run locally (web)

```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

## Run locally (original desktop)

On a Windows computer with Python installed, double-click `TDX Inventory Converter.pyw`. The original desktop GUI source is intact. See `README.txt` for desktop instructions.

## Individual mappings and data retention

- Each browser session loads the original `mapping.json`, and edits stay in that visitor's **session only**. Editing mappings in a browser never changes another visitor's mapping, `mapping.json` in GitHub, or the original desktop version.
- To preserve edits between browser sessions or on another computer, click **Save changes · Download mapping.json** and re-upload that file later.
- Browser settings are also per-session and can be exported/imported as `settings.json`.
- Uploads are processed within a temporary folder and cleaned up; downloadable files are kept only in the active Streamlit session. The current implementation does not implement login or persistent per-user storage.
- **Do not represent this as enterprise data isolation or approval**; confirm university policies and hosted-app access controls before uploading real reports. A private GitHub repository does not automatically restrict access to the live web app.

## Project structure

```text
tdx-filemaker-full-web/
├── app.py                        # NEW: complete browser UI
├── web_logic.py                  # NEW: temporary-file/session bridge
├── mapping.json                  # ORIGINAL: unchanged
├── settings.txt                  # ORIGINAL: unchanged
├── README.txt                    # ORIGINAL: unchanged
├── README-WEB.md                 # NEW: these deployment notes
├── requirements.txt             # EXTENDED: Streamlit + openpyxl
├── TDX Inventory Converter.pyw  # ORIGINAL: unchanged desktop launcher
├── .streamlit/config.toml        # NEW: maroon/gold web theme
├── samples/                      # ORIGINAL: unchanged sample workbooks
└── converter_app/                # ORIGINAL: all engine + GUI modules unchanged
    ├── engine.py
    ├── mapping.py
    ├── settings.py
    ├── spreadsheet_io.py
    ├── ...
    └── gui/
        ├── app_window.py
        ├── convert_page.py
        ├── mapping_page.py
        ├── settings_page.py
        ├── help_page.py
        └── ...
```

## Tests performed in preparation

Python source files compile. Original engine and web bridge successfully analyzed and converted both included sample XLSX files and the 1,840-row uploaded TDX asset report. The original desktop source, mapping, and samples were compared byte-for-byte against the user's uploaded ZIP and are unchanged. The Streamlit visual runtime couldn't be launched in the preparation environment because the Streamlit package was not locally available; deployment still needs to be checked on Streamlit Community Cloud.
