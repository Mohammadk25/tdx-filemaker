"""A window that shows the first rows of the new file before anything is saved."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from ..engine import Analysis, OutputTable
from ..mapping import direction_label
from ..transforms import to_text
from .widgets import Chip, RoundedButton

if TYPE_CHECKING:
    from .app_window import ConverterApp


class PreviewWindow(tk.Toplevel):
    def __init__(self, master: tk.Misc, app: "ConverterApp", analysis: Analysis, table: OutputTable) -> None:
        t = app.theme
        c = t.c
        px = t.px
        super().__init__(master)
        self.app = app
        self.title(f"Preview – {analysis.input_path.name}")
        self.configure(bg=c.bg)
        self.transient(master)  # type: ignore[arg-type]
        try:
            self.iconphoto(False, *app.icons)
        except (tk.TclError, AttributeError):
            pass

        head = tk.Frame(self, bg=c.bg)
        head.pack(fill="x", padx=px(20), pady=(px(18), px(10)))
        tk.Label(head, text="Preview of the new file", font=t.font_h1, bg=c.bg, fg=c.text).pack(side="left")
        shown = len(table.rows)
        total = analysis.row_count
        Chip(head, t, direction_label(analysis.direction), "accent", bg=c.bg).pack(side="left", padx=(px(14), 0))
        Chip(head, t, f"first {shown} of {total:,} rows" if shown < total else f"all {total:,} rows", "info",
             bg=c.bg).pack(side="left", padx=(px(6), 0))
        if table.issues.count:
            Chip(head, t, f"⚠ {table.issues.count} to double-check", "warning", bg=c.bg).pack(
                side="left", padx=(px(6), 0))
        tk.Label(self, text="Nothing has been saved yet. Click Convert to create the file.", font=t.font_small,
                 bg=c.bg, fg=c.text_muted).pack(anchor="w", padx=px(20))

        frame = tk.Frame(self, bg=c.surface, highlightthickness=1, highlightbackground=c.border)
        frame.pack(fill="both", expand=True, padx=px(20), pady=px(12))
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        columns = [f"c{i}" for i in range(len(table.headers))]
        tree = ttk.Treeview(frame, columns=columns, show="headings")
        date_fmt = app.settings.get("date_format")
        dt_fmt = app.settings.get("datetime_format")
        font = t.font_body
        for i, header in enumerate(table.headers):
            longest = font.measure(header) + px(30)
            for row in table.rows[:60]:
                if i < len(row):
                    longest = max(longest, font.measure(to_text(row[i], True, date_fmt, dt_fmt)) + px(20))
            tree.heading(columns[i], text=header, anchor="w")
            tree.column(columns[i], width=min(longest, px(320)), minwidth=px(60), stretch=False, anchor="w")
        tree.tag_configure("stripe", background=c.tree_stripe)
        for n, row in enumerate(table.rows):
            values = [to_text(v, True, date_fmt, dt_fmt) for v in row]
            tree.insert("", "end", values=values, tags=("stripe",) if n % 2 else ())
        ys = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        xs = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        tree.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")

        foot = tk.Frame(self, bg=c.bg)
        foot.pack(fill="x", padx=px(20), pady=(0, px(18)))
        RoundedButton(foot, t, "Convert now", self._convert, variant="primary", icon="▶", height=40,
                      bg=c.bg).pack(side="right")
        RoundedButton(foot, t, "Close", self.destroy, variant="secondary", height=40, bg=c.bg).pack(
            side="right", padx=(0, px(8)))
        self.bind("<Escape>", lambda _e: self.destroy())

        width = min(self.winfo_screenwidth() - px(80), px(1100))
        height = min(self.winfo_screenheight() - px(120), px(620))
        x = master.winfo_rootx() + px(40)
        y = master.winfo_rooty() + px(40)
        self.geometry(f"{width}x{height}+{x}+{y}")

    def _convert(self) -> None:
        self.destroy()
        self.app.convert()
