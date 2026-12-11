"""Window frame pieces: the maroon header, the tab bar, the status bar, the app icon, Windows touches."""

from __future__ import annotations

import sys
import tkinter as tk
from typing import Callable, Dict, List, Sequence, Tuple

from .theme import Theme
from .widgets import round_rect_points


def _rgb(color: str) -> Tuple[int, int, int]:
    color = color.lstrip("#")
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def blend(a: str, b: str, t: float) -> str:
    ra, ga, ba = _rgb(a)
    rb, gb, bb = _rgb(b)
    return "#%02x%02x%02x" % (round(ra + (rb - ra) * t), round(ga + (gb - ga) * t), round(ba + (bb - ba) * t))


# =========================================================================== header
class HeaderBar(tk.Canvas):
    def __init__(self, parent: tk.Misc, theme: Theme, title: str, subtitle: str, version: str) -> None:
        self.theme = theme
        self.title = title
        self.subtitle = subtitle
        self.version = version
        self.direction_text = ""
        super().__init__(parent, height=theme.px(86), bg=theme.c.header_bottom, highlightthickness=0, bd=0)
        self.bind("<Configure>", lambda _e: self._draw())

    def set_direction(self, text: str) -> None:
        self.direction_text = text
        self._draw()

    def _draw(self) -> None:
        c = self.theme.c
        px = self.theme.px
        self.delete("all")
        w = max(self.winfo_width(), 400)
        h = int(float(self.cget("height")))
        for y in range(h):
            self.create_line(0, y, w, y, fill=blend(c.header_top, c.header_bottom, y / max(1, h - 1)))
        self.create_rectangle(0, h - px(3), w, h, fill=c.accent, outline="")

        # logo tile
        size = px(48)
        x0 = px(26)
        y0 = (h - px(3) - size) / 2
        self.create_polygon(round_rect_points(x0, y0, x0 + size, y0 + size, px(12)), smooth=True,
                            fill=c.accent, outline="")
        cx, cy = x0 + size / 2, y0 + size / 2
        gold_dark = blend(c.header_bottom, "#000000", 0.1)
        arrow = (px(7), px(9), px(4))
        self.create_line(cx - px(12), cy - px(6), cx + px(13), cy - px(6), fill=gold_dark, width=px(3.4),
                         arrow="last", arrowshape=arrow, capstyle="round")
        self.create_line(cx + px(12), cy + px(7), cx - px(13), cy + px(7), fill="#FFFFFF", width=px(3.4),
                         arrow="last", arrowshape=arrow, capstyle="round")

        # titles
        tx = x0 + size + px(18)
        mid = (h - px(3)) / 2
        self.create_text(tx, mid - px(11), text=self.title, anchor="w", font=self.theme.font_title,
                         fill=c.header_text)
        self.create_text(tx, mid + px(15), text=self.subtitle, anchor="w", font=self.theme.font_subtitle,
                         fill=c.header_sub)

        # right-hand pills
        right = w - px(26)
        for text, strong in ((self.direction_text, True), (f"v{self.version}", False)):
            if not text:
                continue
            font = self.theme.font_small_bold
            pw = font.measure(text) + px(26)
            ph = px(28)
            py = mid - ph / 2
            fill = blend(c.header_top, "#FFFFFF", 0.16 if strong else 0.08)
            outline = c.accent_bright if strong else blend(c.header_top, "#FFFFFF", 0.22)
            self.create_polygon(round_rect_points(right - pw, py, right, py + ph, ph / 2), smooth=True,
                                fill=fill, outline=outline)
            self.create_text(right - pw / 2, mid, text=text, font=font,
                             fill="#FFFFFF" if strong else c.header_sub)
            right -= pw + px(10)


# =========================================================================== tabs
class NavBar(tk.Frame):
    def __init__(self, parent: tk.Misc, theme: Theme, tabs: Sequence[Tuple[str, str]],
                 on_select: Callable[[str], None]) -> None:
        c = theme.c
        super().__init__(parent, bg=c.surface)
        self.theme = theme
        self._on_select = on_select
        self._tabs: Dict[str, Tuple[tk.Label, tk.Frame]] = {}
        self._active = ""

        row = tk.Frame(self, bg=c.surface)
        row.pack(side="left", padx=(theme.px(18), 0))
        for key, label in tabs:
            holder = tk.Frame(row, bg=c.surface, cursor="hand2")
            holder.pack(side="left", padx=(0, theme.px(4)))
            text = tk.Label(holder, text=label, font=theme.font_nav, bg=c.surface, fg=c.text_muted,
                            padx=theme.px(14), pady=theme.px(11), cursor="hand2")
            text.pack()
            line = tk.Frame(holder, height=theme.px(3), bg=c.surface)
            line.pack(fill="x", padx=theme.px(8))
            for widget in (holder, text, line):
                widget.bind("<Button-1>", lambda _e, k=key: self._on_select(k))
                widget.bind("<Enter>", lambda _e, k=key: self._hover(k, True))
                widget.bind("<Leave>", lambda _e, k=key: self._hover(k, False))
            self._tabs[key] = (text, line)

        self.info_label = tk.Label(self, text="", font=theme.font_small, bg=c.surface, fg=c.text_faint)
        self.info_label.pack(side="right", padx=theme.px(24))
        tk.Frame(self, height=1, bg=c.border).place(relx=0, rely=1.0, relwidth=1.0, anchor="sw")

    def set_active(self, key: str) -> None:
        c = self.theme.c
        self._active = key
        for k, (text, line) in self._tabs.items():
            active = k == key
            text.configure(fg=c.text if active else c.text_muted,
                           font=self.theme.font_nav_active if active else self.theme.font_nav)
            line.configure(bg=c.primary if active else c.surface)

    def set_info(self, text: str) -> None:
        self.info_label.configure(text=text)

    def _hover(self, key: str, inside: bool) -> None:
        if key == self._active:
            return
        c = self.theme.c
        text, line = self._tabs[key]
        text.configure(fg=c.text if inside else c.text_muted)
        line.configure(bg=c.border if inside else c.surface)


# =========================================================================== status bar
class StatusBar(tk.Frame):
    def __init__(self, parent: tk.Misc, theme: Theme) -> None:
        c = theme.c
        super().__init__(parent, bg=c.surface)
        tk.Frame(self, height=1, bg=c.border).pack(side="top", fill="x")
        self.left = tk.Label(self, text="", font=theme.font_small, bg=c.surface, fg=c.text_muted, anchor="w")
        self.left.pack(side="left", padx=theme.px(18), pady=theme.px(5))
        self.right = tk.Label(self, text="", font=theme.font_small, bg=c.surface, fg=c.text_faint, anchor="e")
        self.right.pack(side="right", padx=theme.px(18), pady=theme.px(5))

    def set(self, left: str, right: str) -> None:
        self.left.configure(text=left)
        self.right.configure(text=right)


# =========================================================================== icon
def make_app_icon(root: tk.Misc, size: int = 64) -> tk.PhotoImage:
    """Draw the app icon (maroon tile, two gold arrows) pixel by pixel - no image files needed."""
    maroon, gold, light = _rgb("#501214"), _rgb("#D7B56D"), _rgb("#FFFFFF")
    s = float(size)
    radius = s * 0.22

    def inside_tile(x: float, y: float) -> bool:
        cx = min(max(x, radius), s - radius)
        cy = min(max(y, radius), s - radius)
        return (x - cx) ** 2 + (y - cy) ** 2 <= radius ** 2

    def in_triangle(px_: float, py_: float, a: Tuple[float, float], b: Tuple[float, float],
                    c: Tuple[float, float]) -> bool:
        def sign(p1, p2, p3):
            return (p1[0] - p3[0]) * (p2[1] - p3[1]) - (p2[0] - p3[0]) * (p1[1] - p3[1])
        p = (px_, py_)
        d1, d2, d3 = sign(p, a, b), sign(p, b, c), sign(p, c, a)
        has_neg = d1 < 0 or d2 < 0 or d3 < 0
        has_pos = d1 > 0 or d2 > 0 or d3 > 0
        return not (has_neg and has_pos)

    bar = s * 0.055

    def color_at(x: float, y: float) -> Tuple[int, int, int]:
        # top arrow pointing right (gold)
        if (s * 0.22 <= x <= s * 0.62 and abs(y - s * 0.37) <= bar) or in_triangle(
                x, y, (s * 0.58, s * 0.24), (s * 0.80, s * 0.37), (s * 0.58, s * 0.50)):
            return gold
        # bottom arrow pointing left (white)
        if (s * 0.38 <= x <= s * 0.78 and abs(y - s * 0.65) <= bar) or in_triangle(
                x, y, (s * 0.42, s * 0.52), (s * 0.20, s * 0.65), (s * 0.42, s * 0.78)):
            return light
        return maroon

    image = tk.PhotoImage(master=root, width=size, height=size)
    sub = 3
    for y in range(size):
        run: List[str] = []
        start = None
        for x in range(size):
            if not inside_tile(x + 0.5, y + 0.5):
                if run and start is not None:
                    image.put("{" + " ".join(run) + "}", to=(start, y))
                run, start = [], None
                continue
            r = g = b = 0
            for sy in range(sub):
                for sx in range(sub):
                    cr, cg, cb = color_at(x + (sx + 0.5) / sub, y + (sy + 0.5) / sub)
                    r, g, b = r + cr, g + cg, b + cb
            n = sub * sub
            if start is None:
                start = x
            run.append("#%02x%02x%02x" % (r // n, g // n, b // n))
        if run and start is not None:
            image.put("{" + " ".join(run) + "}", to=(start, y))
    return image


# =========================================================================== Windows extras
def windows_prepare() -> None:
    """Sharp text on high-DPI screens and our own taskbar button. Does nothing on Mac/Linux."""
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # type: ignore[attr-defined]
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()  # type: ignore[attr-defined]
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(  # type: ignore[attr-defined]
            "TXST.ITALM.TDXInventoryConverter")
    except Exception:
        pass


def style_windows_title_bar(root: tk.Tk, theme: Theme) -> None:
    """Windows 11: maroon title bar; dark title bar in dark mode. Silently skipped elsewhere."""
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes

        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())  # type: ignore[attr-defined]
        dwm = ctypes.windll.dwmapi  # type: ignore[attr-defined]

        def set_attr(attribute: int, value: int) -> None:
            data = ctypes.c_int(value)
            dwm.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(data), ctypes.sizeof(data))

        set_attr(20, 1 if theme.dark else 0)  # immersive dark mode
        r, g, b = _rgb(theme.c.header_top)
        set_attr(35, r | (g << 8) | (b << 16))  # caption color (Windows 11)
        set_attr(36, 0x00FFFFFF)  # caption text color
    except Exception:
        pass
