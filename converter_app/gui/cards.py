"""The two big interactive pieces on the Convert page: direction cards and the file picker area."""

from __future__ import annotations

import tkinter as tk
from typing import Callable, List, Optional

from .theme import Theme
from .widgets import fit_text, is_inside, round_rect_points


class ChoiceCard(tk.Frame):
    """A large selectable card showing  [ TDX ] → [ Inventory ]  with a short description."""

    def __init__(self, parent: tk.Misc, theme: Theme, source: str, target: str,
                 description: str, command: Callable[[], None]) -> None:
        c = theme.c
        self.theme = theme
        self.source = source
        self.target = target
        self._command = command
        self._selected = False
        self._hover = False
        border = theme.px(2)
        super().__init__(parent, bg=c.surface, highlightthickness=border,
                         highlightbackground=c.border, highlightcolor=c.border, cursor="hand2")
        self.inner = tk.Frame(self, bg=c.surface)
        self.inner.pack(fill="both", expand=True, padx=theme.px(16), pady=(theme.px(14), theme.px(12)))
        self.graphic = tk.Canvas(self.inner, height=theme.px(36), bg=c.surface, highlightthickness=0, bd=0)
        self.graphic.pack(fill="x")
        self.description = tk.Label(self.inner, text=description, font=theme.font_small, bg=c.surface,
                                    fg=c.text_muted, justify="left", anchor="w")
        self.description.pack(fill="x", pady=(theme.px(8), 0))

        self._parts: List[tk.Misc] = [self, self.inner, self.graphic, self.description]
        for part in self._parts:
            part.bind("<Button-1>", lambda _e: self._command(), add="+")
            part.bind("<Enter>", self._on_enter, add="+")
            part.bind("<Leave>", self._on_leave, add="+")
        self.graphic.bind("<Configure>", lambda _e: self._draw(), add="+")
        self.bind("<Configure>", self._rewrap, add="+")

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        self._restyle()

    def _rewrap(self, _event=None) -> None:
        width = self.winfo_width() - self.theme.px(40)
        if width > 60:
            self.description.configure(wraplength=width)

    def _on_enter(self, _event=None) -> None:
        self._hover = True
        self._restyle()

    def _on_leave(self, _event=None) -> None:
        if not is_inside(self):
            self._hover = False
            self._restyle()

    def _restyle(self) -> None:
        c = self.theme.c
        if self._selected:
            border, bg = c.primary, c.selected_bg
        else:
            border, bg = (c.border_strong if self._hover else c.border), c.surface
        self.configure(highlightbackground=border, highlightcolor=border)
        for part in (self, self.inner, self.graphic, self.description):
            part.configure(bg=bg)
        self.description.configure(fg=c.text if self._selected else c.text_muted)
        self._draw()

    def _draw(self) -> None:
        cv = self.graphic
        c = self.theme.c
        px = self.theme.px
        cv.delete("all")
        width = cv.winfo_width()
        height = int(float(cv.cget("height")))
        font = self.theme.font_h3
        pill_h = px(30)
        top = (height - pill_h) / 2

        # source pill
        w1 = font.measure(self.source) + px(28)
        cv.create_polygon(round_rect_points(1, top, 1 + w1, top + pill_h, pill_h / 2), smooth=True,
                          fill=c.surface_alt if not self._selected else c.surface, outline=c.border_strong)
        cv.create_text(1 + w1 / 2, height / 2, text=self.source, font=font, fill=c.text)

        # arrow
        ax1 = 1 + w1 + px(10)
        ax2 = ax1 + px(34)
        cv.create_line(ax1, height / 2, ax2, height / 2, fill=c.accent, width=px(2.5),
                       arrow="last", arrowshape=(px(9), px(11), px(4)), capstyle="round")

        # target pill
        x2 = ax2 + px(10)
        w2 = font.measure(self.target) + px(28)
        target_fill = c.primary if self._selected else c.surface_alt
        cv.create_polygon(round_rect_points(x2, top, x2 + w2, top + pill_h, pill_h / 2), smooth=True,
                          fill=target_fill, outline=c.primary if self._selected else c.border_strong)
        cv.create_text(x2 + w2 / 2, height / 2, text=self.target, font=font,
                       fill=c.on_primary if self._selected else c.text)

        # radio dot on the right
        r = px(10)
        cx = width - r - px(2)
        cy = height / 2
        if self._selected:
            cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=c.primary, outline=c.primary)
            cv.create_oval(cx - px(4), cy - px(4), cx + px(4), cy + px(4), fill="#FFFFFF", outline="")
        else:
            cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=c.surface, outline=c.border_strong, width=px(1.5))


class FileDropZone(tk.Canvas):
    """The big dashed area that opens the file picker. Shows the chosen file once picked."""

    def __init__(self, parent: tk.Misc, theme: Theme, command: Callable[[], None], height: int = 150) -> None:
        c = theme.c
        self.theme = theme
        self._command = command
        self._hover = False
        self._state = "empty"
        self._file_name = ""
        self._detail = ""
        self._ext = ""
        super().__init__(parent, height=theme.px(height), bg=c.surface, highlightthickness=0, bd=0,
                         cursor="hand2", takefocus=1)
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<Button-1>", lambda _e: self._command())
        self.bind("<KeyPress-Return>", lambda _e: self._command())
        self.bind("<KeyPress-space>", lambda _e: self._command())

    # ------------------------------------------------------------------ public
    def set_empty(self) -> None:
        self._state, self._file_name, self._detail, self._ext = "empty", "", "", ""
        self._draw()

    def set_loading(self, name: str, ext: str) -> None:
        self._state, self._file_name, self._detail, self._ext = "loading", name, "Reading the file…", ext
        self._draw()

    def set_file(self, name: str, detail: str, ext: str) -> None:
        self._state, self._file_name, self._detail, self._ext = "file", name, detail, ext
        self._draw()

    def set_error(self, name: str, detail: str, ext: str) -> None:
        self._state, self._file_name, self._detail, self._ext = "error", name, detail, ext
        self._draw()

    # ------------------------------------------------------------------ drawing
    def _set_hover(self, hover: bool) -> None:
        self._hover = hover
        self._draw()

    def _draw(self) -> None:
        c = self.theme.c
        px = self.theme.px
        self.delete("all")
        w = max(self.winfo_width(), px(200))
        h = max(self.winfo_height(), int(float(self.cget("height"))))
        inset = px(2)
        empty = self._state == "empty"
        if self._hover:
            fill, outline = c.selected_bg, c.primary
        elif self._state == "error":
            fill, outline = c.danger_soft, c.danger
        else:
            fill, outline = (c.surface_alt, c.border_strong) if empty else (c.surface_alt, c.border)
        shape = round_rect_points(inset, inset, w - inset, h - inset, px(14))
        if empty:
            self.create_polygon(shape, smooth=True, fill=fill, outline=outline, width=px(1.5), dash=(6, 4))
        else:
            self.create_polygon(shape, smooth=True, fill=fill, outline=outline, width=px(1.5))

        if empty:
            self._draw_document(w / 2, h * 0.36, px(46), "", c.accent, plus=True)
            self.create_text(w / 2, h * 0.68, text="Click to choose a file", font=self.theme.font_h2,
                             fill=c.primary if not self.theme.dark else c.accent_bright)
            self.create_text(w / 2, h * 0.83, text="Excel (.xlsx) or CSV, exported from TDX or FileMaker Pro",
                             font=self.theme.font_small, fill=c.text_muted)
            return

        band = c.excel if self._ext in ("XLSX", "XLSM") else c.csv
        icon_x = px(54)
        self._draw_document(icon_x, h / 2, px(54), self._ext, band)
        text_x = icon_x + px(46)
        max_w = int(w - text_x - px(20))
        name = fit_text(self._file_name, self.theme.font_h2, max_w)
        self.create_text(text_x, h * 0.34, text=name, anchor="w", font=self.theme.font_h2, fill=c.text)
        detail_color = c.danger if self._state == "error" else c.text_muted
        detail = fit_text(self._detail, self.theme.font_small, max_w)
        self.create_text(text_x, h * 0.53, text=detail, anchor="w", font=self.theme.font_small, fill=detail_color)
        hint = "Click to choose a different file"
        self.create_text(text_x, h * 0.72, text=hint, anchor="w", font=self.theme.font_small,
                         fill=c.primary if self._hover else c.text_faint)

    def _draw_document(self, cx: float, cy: float, size: float, label: str, band: str, plus: bool = False) -> None:
        c = self.theme.c
        px = self.theme.px
        w = size * 0.78
        x0, y0 = cx - w / 2, cy - size / 2
        x1, y1 = cx + w / 2, cy + size / 2
        fold = w * 0.32
        paper = "#FFFFFF" if not self.theme.dark else c.surface
        self.create_polygon(x0, y0, x1 - fold, y0, x1, y0 + fold, x1, y1, x0, y1,
                            fill=paper, outline=c.border_strong, width=px(1.2), joinstyle="round")
        self.create_polygon(x1 - fold, y0, x1 - fold, y0 + fold, x1, y0 + fold,
                            fill=c.border, outline=c.border_strong, width=px(1), joinstyle="round")
        for i in range(3):
            ly = y0 + fold + px(6) + i * px(6)
            self.create_line(x0 + px(7), ly, x1 - px(7) - (px(8) if i == 2 else 0), ly,
                             fill=c.border, width=px(2), capstyle="round")
        if plus:
            r = size * 0.2
            bx, by = x1 - px(2), y1 - px(2)
            self.create_oval(bx - r, by - r, bx + r, by + r, fill=band, outline="")
            self.create_line(bx - r * 0.5, by, bx + r * 0.5, by, fill="#FFFFFF", width=px(2), capstyle="round")
            self.create_line(bx, by - r * 0.5, bx, by + r * 0.5, fill="#FFFFFF", width=px(2), capstyle="round")
        elif label:
            band_h = size * 0.27
            by0 = y1 - band_h - size * 0.12
            self.create_rectangle(x0 - px(6), by0, x1 - px(4), by0 + band_h, fill=band, outline="")
            self.create_text((x0 - px(6) + x1 - px(4)) / 2, by0 + band_h / 2, text=label,
                             font=self.theme.font_tiny_bold, fill="#FFFFFF")


def file_badge_label(suffix: str) -> str:
    return suffix.lstrip(".").upper()[:4] or "FILE"


def describe_size(num_bytes: Optional[int]) -> str:
    if num_bytes is None:
        return ""
    size = float(num_bytes)
    for unit in ("bytes", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "bytes" else f"{size:.1f} {unit}"
        size /= 1024
    return ""
