"""The Help page: shows README.txt nicely formatted inside the app."""

from __future__ import annotations

import re
import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING

from ..paths import BASE_DIR, ERROR_LOG, README_FILE, open_path
from .widgets import Card, RoundedButton

if TYPE_CHECKING:
    from .app_window import ConverterApp


class HelpPage(tk.Frame):
    def __init__(self, parent: tk.Misc, app: "ConverterApp") -> None:
        t = app.theme
        c = t.c
        px = t.px
        super().__init__(parent, bg=c.bg)
        self.app = app
        self.t = t
        pad = px(14 if t.compact else 20)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        top = Card(self, t, padding=16)
        top.grid(row=0, column=0, sticky="ew", padx=pad, pady=(pad, px(10)))
        tb = top.body
        tk.Label(tb, text="Help", font=t.font_h1, bg=c.surface, fg=c.text).pack(side="left")
        tk.Label(tb, text="   The same guide is in README.txt in the app folder.", font=t.font_small,
                 bg=c.surface, fg=c.text_muted).pack(side="left")
        if ERROR_LOG.exists():
            RoundedButton(tb, t, "Error log", lambda: open_path(ERROR_LOG), variant="secondary",
                          height=34, padx=12).pack(side="right", padx=(px(8), 0))
        RoundedButton(tb, t, "Open app folder", lambda: open_path(BASE_DIR), variant="secondary",
                      height=34, padx=12).pack(side="right", padx=(px(8), 0))
        RoundedButton(tb, t, "Open README.txt", lambda: open_path(README_FILE), variant="secondary",
                      height=34, padx=12).pack(side="right")

        card = Card(self, t, padding=6)
        card.grid(row=1, column=0, sticky="nsew", padx=pad, pady=(px(10), pad))
        self.text = tk.Text(
            card.body, wrap="word", bg=c.surface, fg=c.text, relief="flat", bd=0, highlightthickness=0,
            font=t.font_body, padx=px(26), pady=px(18), spacing1=px(1), spacing3=px(3), cursor="arrow",
            insertwidth=0,
        )
        scroll = ttk.Scrollbar(card.body, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)
        self.text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        accent = c.primary if not t.dark else c.accent_bright
        self.text.tag_configure("h1", font=t.font_title, foreground=accent, spacing1=px(6), spacing3=px(10))
        self.text.tag_configure("h2", font=t.font_h2, foreground=accent, spacing1=px(16), spacing3=px(6))
        self.text.tag_configure("bullet", lmargin1=px(14), lmargin2=px(30))
        self.text.tag_configure("subbullet", lmargin1=px(34), lmargin2=px(50))
        self.text.tag_configure("step", lmargin1=px(6), lmargin2=px(28))
        self.text.tag_configure("code", font=t.font_mono, background=c.surface_alt, lmargin1=px(24),
                                lmargin2=px(24))
        self.text.tag_configure("muted", foreground=c.text_muted)
        self._load()

    def _load(self) -> None:
        try:
            lines = README_FILE.read_text(encoding="utf-8-sig").splitlines()
        except OSError:
            lines = ["README.txt was not found in the app folder."]
        text = self.text
        text.configure(state="normal")
        text.delete("1.0", "end")
        for kind, content in self._blocks(lines):
            if kind == "blank":
                text.insert("end", "\n")
            elif kind in ("bullet", "subbullet"):
                text.insert("end", "•  " + content + "\n", kind)
            elif kind == "para":
                text.insert("end", content + "\n", "muted" if content.startswith("(") else ())
            else:
                text.insert("end", content + "\n", kind)
        text.configure(state="disabled")

    @staticmethod
    def _blocks(lines):
        """Turn the hand-wrapped README into blocks so paragraphs reflow to the window width."""
        blocks = []
        i = 0
        while i < len(lines):
            line = lines[i].rstrip()
            stripped = line.strip()
            following = lines[i + 1].strip() if i + 1 < len(lines) else ""
            if stripped and following and re.fullmatch(r"=+", following):
                blocks.append(["h1", stripped])
                i += 2
                continue
            if stripped and following and re.fullmatch(r"-{3,}", following):
                blocks.append(["h2", stripped])
                i += 2
                continue
            if not stripped:
                if blocks and blocks[-1][0] != "blank":
                    blocks.append(["blank", ""])
            elif stripped.startswith(("- ", "* ")):
                nested = len(line) - len(line.lstrip()) >= 3
                blocks.append(["subbullet" if nested else "bullet", stripped[2:]])
            elif re.match(r"^\d+[.)] ", stripped):
                blocks.append(["step", stripped])
            elif line.startswith("      "):
                blocks.append(["code", stripped])
            elif blocks and blocks[-1][0] in ("para", "bullet", "subbullet", "step"):
                blocks[-1][1] += " " + stripped  # continuation of the line above
            else:
                blocks.append(["para", stripped])
            i += 1
        return blocks
