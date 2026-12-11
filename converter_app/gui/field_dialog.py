"""The pop-up window used to add or edit one TDX ⇄ Inventory pair."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING, Callable, Dict, List, Optional, Tuple

from ..mapping import FIELD_TYPES, FieldMapping
from .widgets import RoundedButton, Segmented, ToggleSwitch

if TYPE_CHECKING:
    from .app_window import ConverterApp

TYPE_HELP = {
    "text": "Copied as text. Numbers keep their digits exactly (no '.0' added).",
    "number": "Turned into a number: $1,299.00 becomes 1299. Anything that is not a number is reported.",
    "date": "Turned into a date. A date-time like 11/17/2026 10:22 AM becomes 11/17/2026.",
    "datetime": "Turned into a date with the time kept.",
}

SEPARATORS = ("=>", "→", "=")


def parse_value_list(text: str) -> Tuple[Dict[str, str], List[str]]:
    """'TDX value = Inventory value' lines -> dict, plus a list of problems."""
    values: Dict[str, str] = {}
    problems: List[str] = []
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        for sep in SEPARATORS:
            if sep in line:
                left, right = line.split(sep, 1)
                break
        else:
            problems.append(f"Value list line {number} needs an = sign:  TDX value = Inventory value")
            continue
        left, right = left.strip().strip('"'), right.strip().strip('"')
        if not left:
            problems.append(f"Value list line {number} has nothing before the = sign.")
            continue
        values[left] = right
    return values, problems


class FieldDialog(tk.Toplevel):
    def __init__(self, master: tk.Misc, app: "ConverterApp", field: FieldMapping, title: str,
                 on_save: Callable[[FieldMapping], None]) -> None:
        t = app.theme
        c = t.c
        px = t.px
        super().__init__(master)
        self.withdraw()
        self.app = app
        self.t = t
        self.field = field
        self.on_save = on_save
        self.title(title)
        self.configure(bg=c.bg)
        self.transient(master)  # type: ignore[arg-type]
        self.resizable(True, True)
        try:
            self.iconphoto(False, *app.icons)
        except (tk.TclError, AttributeError):
            pass

        outer = tk.Frame(self, bg=c.surface, highlightthickness=1, highlightbackground=c.border)
        outer.pack(fill="both", expand=True, padx=px(16), pady=px(16))
        body = tk.Frame(outer, bg=c.surface)
        body.pack(fill="both", expand=True, padx=px(22), pady=px(20))
        body.columnconfigure(1, weight=1)

        tk.Label(body, text=title, font=t.font_h1, bg=c.surface, fg=c.text).grid(
            row=0, column=0, columnspan=2, sticky="w")
        tk.Label(body, text="Names must match the column / field names exactly (upper/lower case and spaces "
                            "do not matter).", font=t.font_small, bg=c.surface, fg=c.text_muted,
                 wraplength=px(560), justify="left").grid(row=1, column=0, columnspan=2, sticky="w",
                                                          pady=(px(2), px(14)))

        self.tdx_var = tk.StringVar(value=field.tdx or "")
        self.inv_var = tk.StringVar(value=field.inventory or "")
        self.type_var = tk.StringVar(value=field.type)
        self.enabled_var = tk.BooleanVar(value=field.enabled)
        self.default_var = tk.StringVar(value=field.default)

        row = 2
        row = self._label(body, row, "TDX column", "Leave empty if TDX has no such column.")
        self.tdx_entry = ttk.Entry(body, textvariable=self.tdx_var)
        self.tdx_entry.grid(row=row - 2, column=1, rowspan=2, sticky="ew", pady=px(4))

        row = self._label(body, row, "Inventory field", "FileMaker Pro field name. Leave empty if none.")
        ttk.Entry(body, textvariable=self.inv_var).grid(row=row - 2, column=1, rowspan=2, sticky="ew", pady=px(4))

        row = self._label(body, row, "Type", "")
        type_box = tk.Frame(body, bg=c.surface)
        type_box.grid(row=row - 2, column=1, rowspan=2, sticky="w", pady=px(4))
        Segmented(type_box, t, [(v, v.capitalize() if v != "datetime" else "Date + time") for v in FIELD_TYPES],
                  self.type_var, command=self._type_changed).pack(anchor="w")
        self.type_help = tk.Label(type_box, text="", font=t.font_small, bg=c.surface, fg=c.text_muted,
                                  wraplength=px(420), justify="left")
        self.type_help.pack(anchor="w", pady=(px(4), 0))

        row = self._label(body, row, "Convert this field", "Off = kept in the list, but skipped.")
        ToggleSwitch(body, t, self.enabled_var).grid(row=row - 2, column=1, rowspan=2, sticky="w", pady=px(4))

        row = self._label(body, row, "Default value", "Written when the cell is empty or the column is "
                                                      "missing. Usually left empty.")
        ttk.Entry(body, textvariable=self.default_var).grid(row=row - 2, column=1, rowspan=2, sticky="ew",
                                                            pady=px(4))

        row = self._label(body, row, "Value list", "Optional. One per line:\nTDX value = Inventory value\n"
                                                   "Flipped automatically for Inventory → TDX.")
        self.values_text = self._text_box(body, height=7)
        self.values_text.grid(row=row - 2, column=1, rowspan=2, sticky="nsew", pady=px(4))
        if field.value_map:
            self.values_text.insert("1.0", "\n".join(f"{k} = {v}" for k, v in field.value_map.items()))
        body.rowconfigure(row - 2, weight=1)

        row = self._label(body, row, "Note", "Just for people. The converter ignores it.")
        self.note_text = self._text_box(body, height=3)
        self.note_text.grid(row=row - 2, column=1, rowspan=2, sticky="nsew", pady=px(4))
        self.note_text.insert("1.0", field.note)

        footer = tk.Frame(body, bg=c.surface)
        footer.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(px(16), 0))
        self.error = tk.Label(footer, text="", font=t.font_small_bold, bg=c.surface, fg=c.danger,
                              justify="left", wraplength=px(330))
        self.error.pack(side="left", fill="x", expand=True)
        RoundedButton(footer, t, "Save field", self._save, variant="primary", icon="✓",
                      height=38).pack(side="right")
        RoundedButton(footer, t, "Cancel", self.destroy, variant="secondary", height=38).pack(
            side="right", padx=(0, px(8)))

        self._type_changed()
        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Control-Return>", lambda _e: self._save())
        self._center(master)
        self.deiconify()
        self.grab_set()
        self.tdx_entry.focus_set()

    # ------------------------------------------------------------------ building blocks
    def _label(self, body: tk.Frame, row: int, title: str, hint: str) -> int:
        t = self.t
        c = t.c
        tk.Label(body, text=title, font=t.font_body_bold, bg=c.surface, fg=c.text, anchor="w").grid(
            row=row, column=0, sticky="nw", padx=(0, t.px(18)), pady=(t.px(8), 0))
        tk.Label(body, text=hint, font=t.font_small, bg=c.surface, fg=c.text_faint, anchor="nw",
                 justify="left", wraplength=t.px(190)).grid(row=row + 1, column=0, sticky="nw",
                                                            padx=(0, t.px(18)))
        return row + 2

    def _text_box(self, parent: tk.Misc, height: int) -> tk.Text:
        t = self.t
        c = t.c
        return tk.Text(
            parent, height=height, width=48, wrap="word", font=t.font_body, bg=c.input_bg, fg=c.text,
            insertbackground=c.text, relief="flat", bd=0, highlightthickness=1,
            highlightbackground=c.border_strong, highlightcolor=c.primary, padx=t.px(8), pady=t.px(6),
            undo=True,
        )

    def _type_changed(self) -> None:
        self.type_help.configure(text=TYPE_HELP.get(self.type_var.get(), ""))

    def _center(self, master: tk.Misc) -> None:
        self.update_idletasks()
        width = max(self.winfo_reqwidth(), self.t.px(700))
        height = self.winfo_reqheight()
        try:
            mx, my = master.winfo_rootx(), master.winfo_rooty()
            mw, mh = master.winfo_width(), master.winfo_height()
        except tk.TclError:
            mx = my = 0
            mw, mh = self.winfo_screenwidth(), self.winfo_screenheight()
        x = mx + max(0, (mw - width) // 2)
        y = my + max(0, (mh - height) // 3)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.minsize(self.t.px(560), min(height, self.t.px(520)))

    # ------------------------------------------------------------------ save
    def _save(self) -> None:
        tdx = self.tdx_var.get().strip() or None
        inventory = self.inv_var.get().strip() or None
        if tdx is None and inventory is None:
            self.error.configure(text="Fill in the TDX column, the Inventory field, or both.")
            return
        values, problems = parse_value_list(self.values_text.get("1.0", "end"))
        if problems:
            self.error.configure(text=problems[0])
            return
        value_map: Optional[Dict[str, str]]
        if values:
            value_map = values
        else:
            # keep an intentionally empty list ({}), so its values are still reported
            value_map = {} if self.field.value_map == {} else None

        fm = self.field.copy()
        fm.tdx = tdx
        fm.inventory = inventory
        fm.type = self.type_var.get()
        fm.enabled = bool(self.enabled_var.get())
        fm.default = self.default_var.get()
        fm.value_map = value_map
        fm.note = self.note_text.get("1.0", "end").strip()
        self.grab_release()
        self.destroy()
        self.on_save(fm)
