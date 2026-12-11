TDX <-> Inventory Converter
===========================

This app converts asset spreadsheets between TDX (TeamDynamix) and Inventory
(FileMaker Pro), using the field pairs agreed in the Learning Spaces field
reconciliation (Nov 17, 2026).

- TDX -> Inventory: turns a TDX Asset Report into a file you can import into
  FileMaker Pro.
- Inventory -> TDX: turns an Inventory export from FileMaker Pro into a file you
  can import into TDX.

Your original file is never changed. The app always saves a new file.


One-time setup
--------------
The app runs on Python, a free program. You only set this up once.

1. Check whether Python is already installed: press the Windows key, type
   python and look for "Python 3.something" in the results. If it is there,
   skip to "Opening the app".
2. If not, go to https://www.python.org/downloads/ and click the big yellow
   Download button.
3. Run the installer. On the first screen tick "Add python.exe to PATH",
   then click "Install Now". Keep the other options as they are.

Nothing else is needed.

(Optional, only for very large files: a faster Excel reader called openpyxl.
Open Command Prompt and type  pip install openpyxl  and press Enter. The app
uses it automatically when it is installed.)


Opening the app
---------------
1. Unzip the folder somewhere easy to find, such as Documents. Do not run the
   app from inside the zip file.
2. Double-click  TDX Inventory Converter.pyw

Keep every file in this folder together. The app needs mapping.json,
settings.txt and the converter_app folder next to it.

Tip: right-click "TDX Inventory Converter.pyw", choose Show more options, then
Send to > Desktop (create shortcut) to get an icon on your desktop.


Converting a file
-----------------
1. Choose a direction (step 1). Click the card for what you have:
   TDX -> Inventory, or Inventory -> TDX. The swap button in the middle flips it.
2. Choose your file (step 2). Click the big box and pick the Excel (.xlsx) or
   CSV file.
   - From TDX: run the Asset Report and export it to Excel.
   - From FileMaker Pro: File > Export Records, choose Excel Workbooks (.xlsx),
     and keep "Use field names as column names in first row" ticked.
3. Check the columns (step 3). Every column of your file is listed next to the
   field it becomes.
   - "Ready" means it will be converted.
   - "Not in your file" means the mapping expects a column the file does not
     have. That field is left empty in the new file.
   - "Not used" means the column is in your file but not in the mapping.
4. Optional: click Preview to see the first rows of the new file.
5. Click Convert. The folder with the new file opens by itself.

New files are saved in the "output" folder. The name ends with
"- for Inventory" or "- for TDX" plus the date and time, so nothing is ever
overwritten.

If the app says "This looks like an Inventory file" (or a TDX file), the
direction is probably the wrong way round. Click Switch direction.

Want to practise first? Click "Try it with a sample file" under step 2. The
files in the samples folder contain made-up example data.


Importing the new file
----------------------
Into FileMaker Pro (Inventory):
1. Open the Inventory database, then choose File > Import Records > File.
2. Pick the converted .xlsx file.
3. In the Import Field Mapping window, set "Arrange by" to "matching names".
   The column names in the file already match the FileMaker field names.
4. Check the arrows, then click Import.

Into TDX:
Use the asset import the way you normally do and choose the converted .xlsx
file. The column names already match the TDX field names.


The report
----------
Every conversion also saves a short report (.txt) next to the new file. It lists:
- which columns were converted, and which were missing or not used
- values that are not on a value list, for example building names that do not
  have an abbreviation yet
- values that could not be converted, for example "TBD" in the Cost column.
  These are kept as text so nothing is lost.

The message under the Convert button says when there is something to check.
Click Report to open it.


Changing which fields go where
------------------------------
The field pairs are stored in mapping.json. The easiest way to change them is
the Field Mapping tab:
- Click the tick in the ON column to switch a pair on or off.
- Double-click a row to edit it.
- Add field, Delete and the up/down arrows change the list. The order of the
  rows is the order of the columns in the new file.
- Click Save changes when you are done. (The app asks before closing if you
  forget.)

Each pair has:
- TDX column: the column name in TDX. Empty if TDX has no such column.
- Inventory field: the field name in FileMaker Pro. Empty if there is none.
- Type: Text, Number, Date, or Date + time.
- Default value: written when the cell is empty. Usually left empty.
- Value list: translates values, one per line, always written as
  TDX value = Inventory value
  For example, for buildings:
      Alkek Library = ALK
  Going Inventory -> TDX, the list is flipped automatically.

Upper/lower case, spaces and underscores do not matter when matching names:
"Serial_Number" and "serial number" are the same column.


Where the mapping stands today
------------------------------
The list follows the Nov 17, 2026 reconciliation by Atkins Fleming:
- 12 pairs are switched on ("Map as shown").
- Location -> Building Abbreviation needs follow-up. TDX has full building
  names; FileMaker stores abbreviations. Its value list is empty for now, so
  names are copied as they are and listed in the report. Add each building to
  the value list once the abbreviations are confirmed.
- Status needs follow-up. Its value list starts with the TDX statuses
  (Received, Inventory, Staged, Deployed, In Repair, Retired, Disposed,
  Stolen/Missing), each mapped to itself. Change the right-hand side to the
  values FileMaker expects.
- Fields marked "Ignore" are kept in the list, switched off, with the reason
  in the note.
- Inventory-only fields that need follow-up (kf_CTS_ID, Department, Ownership,
  Part Number, MAC Address) are switched off until there is a TDX column for
  them or a default value. The notes point to matching fields on the TDX asset
  form, such as Owning Acct/Dept and MAC Address.


Editing mapping.json in Notepad
-------------------------------
You can also open mapping.json in Notepad (Field Mapping tab > Open
mapping.json). A few rules:
- Text goes in "double quotes".
- Blocks are separated by commas, and there is no comma after the last one.
- true, false and null are written without quotes.
- Save the file, then click Reload in the app.

If there is a typo, the app shows the line number and what to fix.


Settings
--------
Change settings on the Settings tab. They are saved to settings.txt straight
away. You can also edit settings.txt in Notepad; reopen the app afterwards.

- Direction: TDX -> Inventory or Inventory -> TDX.
- Mapping file: normally mapping.json.
- Column names are on row: auto finds the header row by itself, even if the
  sheet has a title above it.
- Sheet: auto picks the sheet whose columns match best.
- Save new files in: the output folder, the same folder as the input file, or
  any folder you choose.
- File type: Excel (.xlsx), CSV, or the same type as the input file.
- Add date and time to the file name: on by default.
- Date format and Date + time format: how dates are written in CSV files.
  %m/%d/%Y gives 12/01/2026.
- Copy extra columns: also copy columns that are not in the mapping.
- Save a report, and Open the folder when done.
- Trim spaces and Skip empty rows: small clean-ups, on by default.
- Value not on a value list: keep it as it is, or leave the cell empty.
- Theme: light or dark.


Keyboard shortcuts
------------------
- Ctrl+O: choose a file
- Ctrl+Enter: convert
- Ctrl+S: save changes to the field mapping
- F5: read the file again
- Ctrl+1, Ctrl+2, Ctrl+3, Ctrl+4: switch tabs


If something goes wrong
-----------------------
- Nothing happens when I double-click the .pyw file: Python is probably not
  installed (see One-time setup). If it is, right-click the file, choose
  Open with, and pick Python.
- "This is an old-style Excel file (.xls)": open it in Excel, choose
  File > Save As, pick "Excel Workbook (*.xlsx)", then use the new file.
- "Could not save the file": a file with that name is open in Excel. Close it
  and click Convert again.
- Many columns say "Not in your file": check the direction and that you picked
  the right file. If TDX or FileMaker renamed a column, update the name on the
  Field Mapping tab.
- Dates look wrong: dates written as text are read as US dates
  (month/day/year).
- "mapping.json has a typo": the message shows the line. Fix it in Notepad,
  save, and click Reload.
- Anything else: details are saved in error_log.txt in this folder. Send that
  file to the person who gave you this app.


Files in this folder
--------------------
- TDX Inventory Converter.pyw: double-click to open the app
- mapping.json: the field pairs (edit in the app or in Notepad)
- settings.txt: the settings (edit in the app or in Notepad)
- README.txt: this guide
- requirements.txt: optional extra for Python (not needed)
- samples: example files to try the app with
- output: converted files and reports are saved here
- converter_app: the program itself. No need to open it.


For the technical person
------------------------
Python 3.8+ and the standard library only (tkinter for the window). openpyxl
is optional; without it the built-in reader/writer in xlsx_lite.py is used.

Code layout (converter_app):
- settings.py: reads and writes settings.txt, keeping comments
- mapping.py: loads, checks and saves mapping.json; builds per-direction plans
- transforms.py: text, number and date conversion
- spreadsheet_io.py and xlsx_lite.py: reading and writing .xlsx and .csv
- engine.py: header detection, column matching, conversion, output naming
- report.py: the .txt report
- gui: the window (theme, widgets, pages, dialogs)

Run with a console to see errors:  python "TDX Inventory Converter.pyw"

Use the engine without the window:
      from converter_app.settings import Settings
      from converter_app.mapping import MappingConfig
      from converter_app.engine import Engine
      engine = Engine(MappingConfig.load("mapping.json"), Settings.load())
      result = engine.convert(engine.analyze("Asset Report.xlsx"))
      print(result.output_path)
