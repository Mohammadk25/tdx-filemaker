"""The Settings page. Every change is saved straight to settings.txt."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from typing import TYPE_CHECKING, Callable, Dict, Optional, Sequence, Tuple, Union

from ..paths import BASE_DIR, SETTINGS_FILE, open_path, resolve
from ..settings import INVENTORY_TO_TDX, TDX_TO_INVENTORY
from ..transforms import format_example
from .widgets import Card, RoundedButton, ScrollFrame, Segmented, ToggleSwitch

if TYPE_CHECKING:
    from .app_window import ConverterApp

Var = Union[tk.StringVar, tk.BooleanVar]


class SettingsPage(tk.Frame):
    def __init__(self, parent: tk.Misc, app: "ConverterApp") -> None:
        t = app.theme
        c = t.c
        px = t.px
        super().__init__(parent, bg=c.bg)
        self.app = app
        self.t = t
        self.vars: Dict[str, Var] = {}
        self.errors: Dict[str, tk.Label] = {}
        self.examples: Dict[str, tk.Label] = {}
        self._jobs: Dict[str, str] = {}
        self._loading = False
        pad = px(14 if t.compact else 20)

        scroll = ScrollFrame(self, t)
        scroll.pack(fill="both", expand=True)
        page = scroll.inner
        page.columnconfigure(0, weight=1)

        # ------------------------------------------------------------- title
        head = tk.Frame(page, bg=c.bg)
        head.grid(row=0, column=0, sticky="ew", padx=pad, pady=(pad, px(6)))
        tk.Label(head, text="Settings", font=t.font_h1, bg=c.bg, fg=c.text).pack(side="left")
        tk.Label(head, text="  ✓ Changes are saved to settings.txt automatically", font=t.font_small,
                 bg=c.bg, fg=c.success).pack(side="left", padx=(px(12), 0))
        RoundedButton(head, t, "Restore defaults", app.reset_settings, variant="danger", height=34,
                      padx=14).pack(side="right")
        RoundedButton(head, t, "Open settings.txt", lambda: open_path(SETTINGS_FILE), variant="secondary",
                      height=34, padx=14).pack(side="right", padx=(0, px(8)))

        # ------------------------------------------------------------- cards
        conv = self._card(page, 1, "Conversion", "What to convert and how to read the input file.")
        self._segmented_row(conv, "direction", "Direction",
                            "Which way files are converted. Also set on the Convert page.",
                            ((TDX_TO_INVENTORY, "TDX → Inventory"), (INVENTORY_TO_TDX, "Inventory → TDX")))
        self._entry_row(conv, "mapping_file", "Mapping file",
                        "The list of field pairs. A plain name means the app folder.",
                        browse=self._browse_mapping)
        self._entry_row(conv, "header_row", "Column names are on row",
                        "auto finds the row with the column names by itself. Or type a row number.", width=10)
        self._entry_row(conv, "sheet_name", "Sheet",
                        "auto picks the best-matching sheet in an Excel file. Or type a sheet name.", width=24)

        out = self._card(page, 2, "Output", "Where the new file goes and what it looks like.")
        self._entry_row(out, "output_folder", "Save new files in",
                        "output = the 'output' folder next to the app. same_as_input = next to the input file.",
                        browse=self._browse_output,
                        extra=("Next to input file", lambda: self._set_entry("output_folder", "same_as_input")))
        self._segmented_row(out, "output_format", "File type",
                            "Excel works for both FileMaker Pro and TDX imports.",
                            (("xlsx", "Excel (.xlsx)"), ("csv", "CSV (.csv)"), ("same_as_input", "Same as input")))
        self._toggle_row(out, "add_timestamp_to_name", "Add date and time to the file name",
                         "Every conversion gets its own file, so nothing is overwritten.")
        self._entry_row(out, "date_format", "Date format",
                        "%m month, %d day, %Y year. Used in CSV files and text columns; "
                        "Excel files show real dates in this style.", width=18, live=True, example=True)
        self._entry_row(out, "datetime_format", "Date + time format",
                        "%I hour (12h), %H hour (24h), %M minutes, %p AM/PM.", width=24, live=True, example=True)
        self._toggle_row(out, "keep_unmapped_columns", "Copy extra columns",
                         "Columns that are not in the mapping are added at the end of the new file.")
        self._toggle_row(out, "save_report", "Save a report",
                         "A short .txt next to the new file listing anything to double-check.")
        self._toggle_row(out, "open_folder_when_done", "Open the folder when done",
                         "Shows the new file in File Explorer after converting.")

        clean = self._card(page, 3, "Cleaning", "Small fixes applied to every value.")
        self._toggle_row(clean, "trim_spaces", "Trim spaces", "Removes extra spaces at the start and end of values.")
        self._toggle_row(clean, "skip_empty_rows", "Skip empty rows", "Rows with nothing in them are left out.")
        self._segmented_row(clean, "unmatched_values", "Value not on a value list",
                            "When a field has a value list (like Status) and a value is not on it. "
                            "Either way it is listed in the report.",
                            (("keep", "Keep it as it is"), ("blank", "Leave the cell empty")))

        look = self._card(page, 4, "Appearance", "")
        self._segmented_row(look, "theme", "Theme", "Light or dark colors.",
                            (("light", "☀  Light"), ("dark", "☾  Dark")))

        tk.Label(page, text=f"App folder: {BASE_DIR}", font=t.font_small, bg=c.bg, fg=c.text_faint).grid(
            row=10, column=0, sticky="w", padx=pad, pady=(px(4), pad))

    # ================================================================= layout helpers
    def _card(self, page: tk.Frame, row: int, title: str, subtitle: str) -> tk.Frame:
        t = self.t
        c = t.c
        pad = t.px(14 if t.compact else 20)
        card = Card(page, t, padding=18)
        card.grid(row=row, column=0, sticky="ew", padx=pad, pady=t.px(8))
        body = card.body
        body.columnconfigure(0, weight=1)
        tk.Label(body, text=title, font=t.font_h2, bg=c.surface, fg=c.text).grid(row=0, column=0, sticky="w")
        if subtitle:
            tk.Label(body, text=subtitle, font=t.font_small, bg=c.surface, fg=c.text_muted).grid(
                row=1, column=0, sticky="w")
        body._next_row = 2  # type: ignore[attr-defined]
        return body

    def _row(self, body: tk.Frame, title: str, hint: str) -> Tuple[tk.Frame, int]:
        """A divider line, the title + hint on the left, and a frame on the right for the control."""
        t = self.t
        c = t.c
        row = body._next_row  # type: ignore[attr-defined]
        tk.Frame(body, height=1, bg=c.border).grid(row=row, column=0, columnspan=2, sticky="ew",
                                                    pady=(t.px(12), t.px(12)))
        texts = tk.Frame(body, bg=c.surface)
        texts.grid(row=row + 1, column=0, sticky="w")
        tk.Label(texts, text=title, font=t.font_body_bold, bg=c.surface, fg=c.text).pack(anchor="w")
        if hint:
            hint_label = tk.Label(texts, text=hint, font=t.font_small, bg=c.surface, fg=c.text_muted,
                                  justify="left", anchor="w", wraplength=t.px(430))
            hint_label.pack(anchor="w")
        control = tk.Frame(body, bg=c.surface)
        control.grid(row=row + 1, column=1, sticky="e", padx=(t.px(20), 0))
        body._next_row = row + 2  # type: ignore[attr-defined]
        return control, row + 1

    def _toggle_row(self, body: tk.Frame, key: str, title: str, hint: str) -> None:
        control, _ = self._row(body, title, hint)
        var = tk.BooleanVar(value=self.app.settings.flag(key))
        self.vars[key] = var
        ToggleSwitch(control, self.t, var, command=lambda: self._apply(key, var.get())).pack(anchor="e")

    def _segmented_row(self, body: tk.Frame, key: str, title: str, hint: str,
                       options: Sequence[Tuple[str, str]]) -> None:
        control, _ = self._row(body, title, hint)
        var = tk.StringVar(value=self.app.settings.get(key))
        self.vars[key] = var
        Segmented(control, self.t, options, var, command=lambda: self._apply(key, var.get())).pack(anchor="e")

    def _entry_row(self, body: tk.Frame, key: str, title: str, hint: str, width: int = 36,
                   browse: Optional[Callable[[], None]] = None, live: bool = False, example: bool = False,
                   extra: Optional[Tuple[str, Callable[[], None]]] = None) -> None:
        t = self.t
        c = t.c
        control, _ = self._row(body, title, hint)
        var = tk.StringVar(value=self.app.settings.get(key))
        self.vars[key] = var
        line = tk.Frame(control, bg=c.surface)
        line.pack(anchor="e")
        entry = ttk.Entry(line, textvariable=var, width=width)
        entry.pack(side="left")
        if browse is not None:
            RoundedButton(line, t, "Browse…", browse, variant="secondary", height=32, padx=12).pack(
                side="left", padx=(t.px(8), 0))
        if extra is not None:
            RoundedButton(line, t, extra[0], extra[1], variant="ghost", height=32, padx=10).pack(
                side="left", padx=(t.px(4), 0))
        if example:
            label = tk.Label(control, text="", font=t.font_small, bg=c.surface, fg=c.text_muted)
            label.pack(anchor="e", pady=(t.px(3), 0))
            self.examples[key] = label
        error = tk.Label(control, text="", font=t.font_small_bold, bg=c.surface, fg=c.danger)
        error.pack(anchor="e")
        self.errors[key] = error

        if live:
            var.trace_add("write", lambda *_: self._debounce(key))
        entry.bind("<FocusOut>", lambda _e: self._apply(key, var.get()))
        entry.bind("<Return>", lambda _e: self._apply(key, var.get()))
        self._update_example(key)

    # ================================================================= behaviour
    def on_show(self) -> None:
        """Bring the controls in line with settings changed elsewhere (e.g. the direction)."""
        self._loading = True
        try:
            for key, var in self.vars.items():
                if isinstance(var, tk.BooleanVar):
                    var.set(self.app.settings.flag(key))
                elif var.get() != self.app.settings.get(key):
                    var.set(self.app.settings.get(key))
                self._update_example(key)
        finally:
            self._loading = False

    def _debounce(self, key: str) -> None:
        if self._loading:
            return
        self._update_example(key)
        job = self._jobs.pop(key, None)
        if job is not None:
            self.after_cancel(job)
        self._jobs[key] = self.after(700, lambda: self._apply(key, self.vars[key].get()))

    def _apply(self, key: str, value: object) -> None:
        if self._loading:
            return
        job = self._jobs.pop(key, None)
        if job is not None:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
        if not self.winfo_exists():
            return
        error = self.app.update_setting(key, value)
        label = self.errors.get(key)
        if label is not None and label.winfo_exists():
            label.configure(text=error or "")
        self._update_example(key)

    def _update_example(self, key: str) -> None:
        label = self.examples.get(key)
        var = self.vars.get(key)
        if label is None or var is None:
            return
        text = str(var.get())
        label.configure(text=f"Example: {format_example(text)}" if "%" in text else "Needs codes like %m/%d/%Y")

    def _set_entry(self, key: str, value: str) -> None:
        var = self.vars[key]
        if isinstance(var, tk.StringVar):
            var.set(value)
        self._apply(key, value)

    def _browse_mapping(self) -> None:
        current = resolve(self.app.settings.get("mapping_file"))
        chosen = filedialog.askopenfilename(
            parent=self.app.root, title="Choose a mapping file", initialdir=str(current.parent),
            filetypes=[("Mapping file", "*.json"), ("All files", "*.*")],
        )
        if chosen:
            path = Path(chosen)
            try:
                value = str(path.resolve().relative_to(BASE_DIR))
            except ValueError:
                value = str(path)
            self._set_entry("mapping_file", value)

    def _browse_output(self) -> None:
        current = self.app.settings.get("output_folder")
        start = resolve(current) if current not in ("same_as_input",) else BASE_DIR
        chosen = filedialog.askdirectory(parent=self.app.root, title="Save converted files in…",
                                         initialdir=str(start if start.exists() else BASE_DIR))
        if chosen:
            path = Path(chosen)
            try:
                value = str(path.resolve().relative_to(BASE_DIR)) or "."
            except ValueError:
                value = str(path)
            self._set_entry("output_folder", value)
