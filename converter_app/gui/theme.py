"""Colors, fonts and ttk styles. Maroon and gold, in a light and a dark version."""

from __future__ import annotations

import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
from types import SimpleNamespace
from typing import Dict, Iterable

PALETTES: Dict[str, Dict[str, str]] = {
    "light": {
        "bg": "#F4F1EC",
        "surface": "#FFFFFF",
        "surface_alt": "#FAF7F3",
        "border": "#E6DFD5",
        "border_strong": "#CDC3B6",
        "text": "#221C1A",
        "text_muted": "#6E655D",
        "text_faint": "#A0968C",
        "primary": "#501214",
        "primary_hover": "#6B1B1E",
        "primary_active": "#3B0D0F",
        "on_primary": "#FFFFFF",
        "accent": "#8D734A",
        "accent_bright": "#B89A63",
        "accent_soft": "#F4EDE1",
        "selected_bg": "#FBF4F1",
        "header_top": "#5F1619",
        "header_bottom": "#3E0C0E",
        "header_text": "#FFFFFF",
        "header_sub": "#E7D6B4",
        "success": "#2E7D4F",
        "success_soft": "#E7F4EC",
        "warning": "#A15C00",
        "warning_soft": "#FFF3DE",
        "danger": "#B3261E",
        "danger_soft": "#FCE9E7",
        "info": "#2D5B8A",
        "info_soft": "#EAF1F8",
        "tree_stripe": "#FCFAF7",
        "tree_select": "#F1E3E1",
        "input_bg": "#FFFFFF",
        "shadow": "#E9E3DA",
        "excel": "#1D6F42",
        "csv": "#2D5B8A",
    },
    "dark": {
        "bg": "#151517",
        "surface": "#1F1F23",
        "surface_alt": "#26262B",
        "border": "#33333A",
        "border_strong": "#4A4A52",
        "text": "#EEEAE4",
        "text_muted": "#ABA49B",
        "text_faint": "#77716A",
        "primary": "#A8353B",
        "primary_hover": "#BD444A",
        "primary_active": "#8E2B30",
        "on_primary": "#FFFFFF",
        "accent": "#C9A86A",
        "accent_bright": "#DDBF84",
        "accent_soft": "#2E2920",
        "selected_bg": "#2A1F21",
        "header_top": "#4A1013",
        "header_bottom": "#250709",
        "header_text": "#FFFFFF",
        "header_sub": "#D9C49A",
        "success": "#5CC48A",
        "success_soft": "#1C2E24",
        "warning": "#F0B35A",
        "warning_soft": "#33291A",
        "danger": "#F07167",
        "danger_soft": "#3A1F1D",
        "info": "#7FB0E0",
        "info_soft": "#1C2631",
        "tree_stripe": "#232327",
        "tree_select": "#3A2629",
        "input_bg": "#26262B",
        "shadow": "#101012",
        "excel": "#3BA56B",
        "csv": "#5B8FC9",
    },
}


def _first_available(families: Iterable[str], wanted: Iterable[str], fallback: str) -> str:
    available = {f.lower(): f for f in families}
    for name in wanted:
        if name.lower() in available:
            return available[name.lower()]
    return fallback


class Theme:
    """Everything visual in one place. Create a new Theme to switch between light and dark."""

    def __init__(self, root: tk.Misc, name: str = "light") -> None:
        self.name = name if name in PALETTES else "light"
        self.c = SimpleNamespace(**PALETTES[self.name])
        self.dark = self.name == "dark"
        self.compact = False  # set by the window on short screens: slightly tighter layout

        try:
            self.scale = max(1.0, float(root.winfo_fpixels("1i")) / 96.0)
        except tk.TclError:
            self.scale = 1.0

        families = tkfont.families(root)
        default = tkfont.nametofont("TkDefaultFont").actual("family")
        body = _first_available(
            families,
            ("Segoe UI", "SF Pro Text", "Helvetica Neue", "Inter",
             "Ubuntu", "Cantarell", "Noto Sans", "DejaVu Sans", "Arial"),
            default,
        )
        heading = _first_available(
            families,
            ("Segoe UI Semibold", "SF Pro Display", "Helvetica Neue",
             "Inter", "Ubuntu", "Noto Sans", "DejaVu Sans"),
            body,
        )
        mono = _first_available(families, ("Cascadia Mono", "Consolas", "SF Mono", "Menlo", "DejaVu Sans Mono"),
                                "Courier")
        symbol = _first_available(families, ("Segoe UI Symbol", "Segoe UI", "Apple Symbols", "DejaVu Sans"), body)
        bold_heading = "bold" if heading == body else "normal"
        mac = sys.platform == "darwin"
        up = 2 if mac else 0  # macOS points render smaller

        self.font_title = tkfont.Font(root, family=heading, size=19 + up, weight="bold")
        self.font_subtitle = tkfont.Font(root, family=body, size=10 + up)
        self.font_h1 = tkfont.Font(root, family=heading, size=15 + up, weight=bold_heading)
        self.font_h2 = tkfont.Font(root, family=heading, size=12 + up, weight=bold_heading)
        self.font_h3 = tkfont.Font(root, family=body, size=10 + up, weight="bold")
        self.font_body = tkfont.Font(root, family=body, size=10 + up)
        self.font_body_bold = tkfont.Font(root, family=body, size=10 + up, weight="bold")
        self.font_small = tkfont.Font(root, family=body, size=9 + up)
        self.font_small_bold = tkfont.Font(root, family=body, size=9 + up, weight="bold")
        self.font_tiny_bold = tkfont.Font(root, family=body, size=8 + up, weight="bold")
        self.font_button = tkfont.Font(root, family=body, size=10 + up, weight="bold")
        self.font_button_big = tkfont.Font(root, family=heading, size=12 + up, weight="bold")
        self.font_nav = tkfont.Font(root, family=body, size=10 + up)
        self.font_nav_active = tkfont.Font(root, family=body, size=10 + up, weight="bold")
        self.font_mono = tkfont.Font(root, family=mono, size=9 + up)
        self.font_symbol = tkfont.Font(root, family=symbol, size=12 + up)
        self.font_symbol_big = tkfont.Font(root, family=symbol, size=18 + up)
        self.font_step = tkfont.Font(root, family=body, size=10 + up, weight="bold")

    def px(self, value: float) -> int:
        """Pixels adjusted for the screen's scaling (125%, 150%...)."""
        return int(round(value * self.scale))

    # ------------------------------------------------------------------ ttk
    def apply(self, root: tk.Tk) -> None:
        c = self.c
        root.configure(bg=c.bg)
        style = ttk.Style(root)
        style.theme_use("clam")

        style.configure(
            ".",
            background=c.bg, foreground=c.text, font=self.font_body,
            bordercolor=c.border, lightcolor=c.surface, darkcolor=c.surface,
            troughcolor=c.surface_alt, focuscolor=c.primary,
            selectbackground=c.tree_select, selectforeground=c.text,
            fieldbackground=c.input_bg, insertcolor=c.text,
        )

        # Tables
        style.configure(
            "Treeview",
            background=c.surface, fieldbackground=c.surface, foreground=c.text,
            rowheight=self.px(30), borderwidth=0, relief="flat", font=self.font_body,
        )
        style.map("Treeview", background=[("selected", c.tree_select)], foreground=[("selected", c.text)])
        style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        style.configure(
            "Treeview.Heading",
            background=c.surface_alt, foreground=c.text_muted, font=self.font_small_bold,
            relief="flat", borderwidth=0, padding=(self.px(10), self.px(7)),
            bordercolor=c.border, lightcolor=c.surface_alt, darkcolor=c.surface_alt,
        )
        style.map("Treeview.Heading", background=[("active", c.border)], foreground=[("active", c.text)])

        # Text boxes and drop-downs
        pad = (self.px(9), self.px(6))
        style.configure(
            "TEntry",
            fieldbackground=c.input_bg, foreground=c.text, bordercolor=c.border_strong,
            lightcolor=c.input_bg, darkcolor=c.input_bg, padding=pad, insertcolor=c.text,
        )
        style.map(
            "TEntry",
            bordercolor=[("focus", c.primary)], lightcolor=[("focus", c.primary)],
            fieldbackground=[("readonly", c.surface_alt), ("disabled", c.surface_alt)],
            foreground=[("disabled", c.text_faint)],
        )
        style.configure(
            "TCombobox",
            fieldbackground=c.input_bg, background=c.input_bg, foreground=c.text,
            arrowcolor=c.text_muted, bordercolor=c.border_strong, lightcolor=c.input_bg,
            darkcolor=c.input_bg, padding=pad, arrowsize=self.px(13),
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", c.input_bg)],
            background=[("readonly", c.input_bg), ("active", c.surface_alt)],
            foreground=[("readonly", c.text)],
            selectbackground=[("readonly", c.input_bg)],
            selectforeground=[("readonly", c.text)],
            bordercolor=[("focus", c.primary)],
            arrowcolor=[("active", c.primary)],
        )
        root.option_add("*TCombobox*Listbox.background", c.surface)
        root.option_add("*TCombobox*Listbox.foreground", c.text)
        root.option_add("*TCombobox*Listbox.selectBackground", c.primary)
        root.option_add("*TCombobox*Listbox.selectForeground", c.on_primary)
        root.option_add("*TCombobox*Listbox.font", self.font_body)
        root.option_add("*TCombobox*Listbox.borderWidth", 0)

        # Scrollbars: slim and quiet
        for orient in ("Vertical", "Horizontal"):
            style.configure(
                f"{orient}.TScrollbar",
                background=c.border, troughcolor=c.surface, bordercolor=c.surface,
                lightcolor=c.border, darkcolor=c.border, arrowcolor=c.text_muted,
                gripcount=0, arrowsize=self.px(12), relief="flat",
            )
            style.map(f"{orient}.TScrollbar", background=[("active", c.border_strong)])

        style.configure(
            "Accent.Horizontal.TProgressbar",
            troughcolor=c.surface_alt, background=c.accent, bordercolor=c.surface_alt,
            lightcolor=c.accent_bright, darkcolor=c.accent, thickness=self.px(6),
        )
