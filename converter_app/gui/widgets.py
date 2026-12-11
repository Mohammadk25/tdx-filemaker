"""Custom widgets drawn by hand so the app looks modern: rounded buttons, switches, cards, chips..."""

from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import ttk
from typing import Callable, List, Optional, Sequence, Tuple

from .theme import Theme

Command = Optional[Callable[[], object]]


# =========================================================================== helpers
def round_rect_points(x1: float, y1: float, x2: float, y2: float, r: float) -> List[float]:
    """Points for a smooth polygon that draws a rectangle with rounded corners."""
    r = max(0.0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    return [
        x1 + r, y1, x1 + r, y1, x2 - r, y1, x2 - r, y1, x2, y1,
        x2, y1 + r, x2, y1 + r, x2, y2 - r, x2, y2 - r, x2, y2,
        x2 - r, y2, x2 - r, y2, x1 + r, y2, x1 + r, y2, x1, y2,
        x1, y2 - r, x1, y2 - r, x1, y1 + r, x1, y1 + r, x1, y1,
    ]


def bg_of(widget: tk.Misc, fallback: str) -> str:
    try:
        return str(widget.cget("bg"))
    except tk.TclError:
        return fallback


def is_inside(widget: tk.Misc) -> bool:
    """True when the mouse pointer is over this widget or one of its children."""
    try:
        x, y = widget.winfo_pointerxy()
        under = widget.winfo_containing(x, y)
    except (tk.TclError, KeyError):
        return False
    while under is not None:
        if under == widget:
            return True
        try:
            under = under.master
        except AttributeError:
            return False
    return False


def fit_text(text: str, font, max_width: int) -> str:
    """Shorten text with an ellipsis in the middle so it fits in max_width pixels."""
    if max_width <= 0 or font.measure(text) <= max_width:
        return text
    keep = len(text)
    while keep > 4:
        keep -= 1
        head = text[: (keep + 1) // 2]
        tail = text[len(text) - keep // 2:]
        candidate = f"{head}…{tail}"
        if font.measure(candidate) <= max_width:
            return candidate
    return text[:3] + "…"


def bind_tree(widget: tk.Misc, sequence: str, func) -> None:
    """Bind an event on a widget and all of its children."""
    widget.bind(sequence, func, add="+")
    for child in widget.winfo_children():
        bind_tree(child, sequence, func)


# =========================================================================== buttons
class RoundedButton(tk.Canvas):
    """A rounded, hover-aware button. Variants: primary, accent, secondary, ghost, danger."""

    def __init__(
        self,
        parent: tk.Misc,
        theme: Theme,
        text: str,
        command: Command = None,
        variant: str = "primary",
        icon: str = "",
        height: int = 36,
        min_width: int = 0,
        font=None,
        bg: Optional[str] = None,
        padx: int = 18,
        radius: int = 8,
        tooltip: str = "",
    ) -> None:
        self.theme = theme
        self._text = text
        self._icon = icon
        self._variant = variant
        self._command = command
        self._font = font or theme.font_button
        self._padx = theme.px(padx)
        self._min_width = theme.px(min_width)
        self._height = theme.px(height)
        self._radius = theme.px(radius)
        self._enabled = True
        self._hover = False
        self._pressed = False
        self._focused = False
        super().__init__(
            parent, width=self._measure(), height=self._height,
            bg=bg if bg is not None else bg_of(parent, theme.c.surface),
            highlightthickness=0, bd=0, takefocus=1, cursor="hand2",
        )
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<KeyPress-Return>", lambda _e: self.invoke())
        self.bind("<KeyPress-space>", lambda _e: self.invoke())
        self.bind("<FocusIn>", lambda _e: self._set_focus(True))
        self.bind("<FocusOut>", lambda _e: self._set_focus(False))
        if tooltip:
            Tooltip(self, theme, tooltip)
        self._draw()

    # ------------------------------------------------------------------ public
    def invoke(self) -> None:
        if self._enabled and self._command is not None:
            self._command()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")
        self._draw()

    def update_button(self, text: Optional[str] = None, icon: Optional[str] = None,
                      variant: Optional[str] = None, command: Command = None) -> None:
        if text is not None:
            self._text = text
        if icon is not None:
            self._icon = icon
        if variant is not None:
            self._variant = variant
        if command is not None:
            self._command = command
        self.configure(width=self._measure())
        self._draw()

    # ------------------------------------------------------------------ drawing
    def _label(self) -> str:
        return f"{self._icon}  {self._text}" if self._icon and self._text else (self._icon or self._text)

    def _measure(self) -> int:
        return max(self._min_width, self._font.measure(self._label()) + 2 * self._padx)

    def _colors(self) -> Tuple[str, str, str]:
        c = self.theme.c
        v = self._variant
        if not self._enabled:
            if v in ("primary", "accent"):
                return c.border, c.border, c.text_faint
            return c.surface_alt, c.border, c.text_faint
        if v == "primary":
            fill = c.primary_active if self._pressed else (c.primary_hover if self._hover else c.primary)
            return fill, fill, c.on_primary
        if v == "accent":
            fill = c.accent if not self._hover else c.accent_bright
            return fill, fill, ("#1E1608" if self.theme.dark else "#FFFFFF")
        if v == "ghost":
            base = bg_of(self, c.surface)
            fill = c.accent_soft if (self._hover or self._pressed) else base
            return fill, fill, (c.accent_bright if self.theme.dark else c.primary)
        if v == "danger":
            fill = c.danger_soft if (self._hover or self._pressed) else c.surface
            return fill, (c.danger if self._hover else c.border_strong), c.danger
        # secondary
        fill = c.border if self._pressed else (c.surface_alt if self._hover else c.surface)
        return fill, (c.text_muted if self._hover else c.border_strong), c.text

    def _draw(self) -> None:
        self.delete("all")
        w = int(float(self.cget("width")))
        h = self._height
        fill, outline, fg = self._colors()
        self.create_polygon(round_rect_points(1, 1, w - 1, h - 1, self._radius),
                            smooth=True, fill=fill, outline=outline)
        if self._focused and self._enabled:
            inset = self.theme.px(3)
            self.create_polygon(round_rect_points(inset, inset, w - inset, h - inset, self._radius - 2),
                                smooth=True, fill="", outline=fg, dash=(2, 2))
        self.create_text(w / 2, h / 2 + (1 if self._pressed else 0), text=self._label(),
                         fill=fg, font=self._font)

    # ------------------------------------------------------------------ events
    def _on_enter(self, _event=None) -> None:
        self._hover = True
        self._draw()

    def _on_leave(self, _event=None) -> None:
        self._hover = False
        self._pressed = False
        self._draw()

    def _on_press(self, _event=None) -> None:
        if self._enabled:
            self._pressed = True
            self._draw()

    def _on_release(self, _event=None) -> None:
        was_pressed = self._pressed
        self._pressed = False
        self._draw()
        if was_pressed and self._hover:
            self.invoke()

    def _set_focus(self, focused: bool) -> None:
        self._focused = focused
        self._draw()


class ToggleSwitch(tk.Canvas):
    """An on/off switch bound to a BooleanVar."""

    def __init__(self, parent: tk.Misc, theme: Theme, variable: tk.BooleanVar,
                 command: Command = None, bg: Optional[str] = None) -> None:
        self.theme = theme
        self.variable = variable
        self._command = command
        self._sw_width, self._sw_height = theme.px(44), theme.px(24)
        super().__init__(parent, width=self._sw_width, height=self._sw_height,
                         bg=bg if bg is not None else bg_of(parent, theme.c.surface),
                         highlightthickness=0, bd=0, cursor="hand2", takefocus=1)
        self._trace = variable.trace_add("write", lambda *_: self._draw())
        self.bind("<Button-1>", lambda _e: self.toggle())
        self.bind("<KeyPress-space>", lambda _e: self.toggle())
        self.bind("<Destroy>", self._on_destroy, add="+")
        self._draw()

    def toggle(self) -> None:
        self.variable.set(not self.variable.get())
        if self._command is not None:
            self._command()

    def _on_destroy(self, event) -> None:
        if event.widget is self:
            try:
                self.variable.trace_remove("write", self._trace)
            except (tk.TclError, ValueError):
                pass

    def _draw(self) -> None:
        if not self.winfo_exists():
            return
        c = self.theme.c
        on = bool(self.variable.get())
        w, h = self._sw_width, self._sw_height
        self.delete("all")
        self.create_polygon(round_rect_points(1, 1, w - 1, h - 1, h / 2), smooth=True,
                            fill=c.primary if on else c.border_strong, outline="")
        r = h / 2 - self.theme.px(3)
        cx = w - h / 2 if on else h / 2
        cy = h / 2
        self.create_oval(cx - r, cy - r + 1, cx + r, cy + r + 1, fill=c.shadow, outline="")
        self.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#FFFFFF", outline="")


# =========================================================================== containers
class Card(tk.Frame):
    """A white panel with a thin border. Put content in .body."""

    def __init__(self, parent: tk.Misc, theme: Theme, padding: int = 18) -> None:
        c = theme.c
        super().__init__(parent, bg=c.surface, highlightthickness=1,
                         highlightbackground=c.border, highlightcolor=c.border, bd=0)
        self.body = tk.Frame(self, bg=c.surface)
        self.body.pack(fill="both", expand=True, padx=theme.px(padding), pady=theme.px(padding))


class StepHeader(tk.Frame):
    """Numbered step title: (1) Choose a direction."""

    def __init__(self, parent: tk.Misc, theme: Theme, number: Optional[int], title: str,
                 subtitle: str = "", bg: Optional[str] = None) -> None:
        c = theme.c
        bg = str(bg or c.surface)
        super().__init__(parent, bg=bg)
        col = 0
        if number is not None:
            size = theme.px(28)
            badge = tk.Canvas(self, width=size, height=size, bg=bg, highlightthickness=0, bd=0)
            badge.create_oval(1, 1, size - 1, size - 1, fill=c.primary, outline="")
            badge.create_text(size / 2, size / 2, text=str(number), fill=c.on_primary, font=theme.font_step)
            badge.grid(row=0, column=0, rowspan=2, sticky="n", padx=(0, theme.px(12)), pady=(theme.px(1), 0))
            col = 1
        self.title = tk.Label(self, text=title, font=theme.font_h2, bg=bg, fg=c.text, anchor="w")
        self.title.grid(row=0, column=col, sticky="w")
        self.subtitle = tk.Label(self, text=subtitle, font=theme.font_small, bg=bg, fg=c.text_muted,
                                 anchor="w", justify="left")
        if subtitle:
            self.subtitle.grid(row=1, column=col, sticky="w")
        self.right = tk.Frame(self, bg=bg)
        self.right.grid(row=0, column=col + 1, rowspan=2, sticky="e")
        self.columnconfigure(col, weight=1)


class ScrollFrame(tk.Frame):
    """A frame that scrolls vertically with the mouse wheel. Put content in .inner."""

    def __init__(self, parent: tk.Misc, theme: Theme, bg: Optional[str] = None) -> None:
        bg = str(bg or theme.c.bg)
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._window = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")
        self.inner.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._window, width=e.width))
        self.bind("<Enter>", lambda _e: self._bind_wheel(True))
        # Tk also sends <Leave> when the pointer moves onto a child widget; only stop when truly outside
        self.bind("<Leave>", lambda _e: None if is_inside(self) else self._bind_wheel(False))

    def _bind_wheel(self, on: bool) -> None:
        if on:
            self.bind_all("<MouseWheel>", self._on_wheel)
            self.bind_all("<Button-4>", lambda _e: self.canvas.yview_scroll(-3, "units"))
            self.bind_all("<Button-5>", lambda _e: self.canvas.yview_scroll(3, "units"))
        else:
            self.unbind_all("<MouseWheel>")
            self.unbind_all("<Button-4>")
            self.unbind_all("<Button-5>")

    def _on_wheel(self, event) -> None:
        if not self.winfo_ismapped() or self.inner.winfo_height() <= self.canvas.winfo_height():
            return
        delta = event.delta
        steps = -int(delta / 120) if abs(delta) >= 120 else (-1 if delta > 0 else 1)
        self.canvas.yview_scroll(steps * 3, "units")


# =========================================================================== small pieces
class Chip(tk.Canvas):
    """A small rounded label like  ✓ 12 matched ."""

    KINDS = ("success", "warning", "danger", "info", "neutral", "accent")

    def __init__(self, parent: tk.Misc, theme: Theme, text: str = "", kind: str = "neutral",
                 bg: Optional[str] = None) -> None:
        self.theme = theme
        self._text = text
        self._kind = kind
        self._chip_height = theme.px(24)
        super().__init__(parent, height=self._chip_height, width=10, bd=0, highlightthickness=0,
                         bg=bg if bg is not None else bg_of(parent, theme.c.surface))
        self.set(text, kind)

    def set(self, text: str, kind: Optional[str] = None) -> None:
        self._text = text
        if kind:
            self._kind = kind
        c = self.theme.c
        colors = {
            "success": (c.success_soft, c.success),
            "warning": (c.warning_soft, c.warning),
            "danger": (c.danger_soft, c.danger),
            "info": (c.info_soft, c.info),
            "accent": (c.accent_soft, c.accent),
            "neutral": (c.surface_alt, c.text_muted),
        }
        fill, fg = colors.get(self._kind, colors["neutral"])
        font = self.theme.font_small_bold
        w = font.measure(text) + self.theme.px(22)
        self.configure(width=w)
        self.delete("all")
        self.create_polygon(round_rect_points(0, 0, w, self._chip_height, self._chip_height / 2), smooth=True, fill=fill, outline="")
        self.create_text(w / 2, self._chip_height / 2, text=text, fill=fg, font=font)


class Banner(tk.Frame):
    """A colored message strip with optional buttons. The parent grids it once; use show()/hide()."""

    ICONS = {"success": "✓", "warning": "⚠", "danger": "✕", "info": "i"}

    def __init__(self, parent: tk.Misc, theme: Theme) -> None:
        super().__init__(parent, bg=theme.c.info_soft)
        self.theme = theme
        self.icon = tk.Label(self, font=theme.font_body_bold, width=2)
        self.icon.pack(side="left", padx=(theme.px(12), theme.px(4)), pady=theme.px(10))
        self.message = tk.Label(self, font=theme.font_body, justify="left", anchor="w")
        self.message.pack(side="left", fill="x", expand=True, pady=theme.px(10))
        self.actions = tk.Frame(self)
        self.actions.pack(side="right", padx=theme.px(10))
        self.bind("<Configure>", self._rewrap, add="+")

    def _rewrap(self, _event=None) -> None:
        width = self.winfo_width() - self.actions.winfo_width() - self.theme.px(70)
        if width > 100:
            self.message.configure(wraplength=width)

    def show(self, kind: str, text: str, actions: Sequence[Tuple[str, Callable[[], None]]] = ()) -> None:
        c = self.theme.c
        soft = {"success": c.success_soft, "warning": c.warning_soft, "danger": c.danger_soft}.get(kind, c.info_soft)
        strong = {"success": c.success, "warning": c.warning, "danger": c.danger}.get(kind, c.info)
        for widget in (self, self.icon, self.message, self.actions):
            widget.configure(bg=soft)
        self.icon.configure(text=self.ICONS.get(kind, "i"), fg=strong)
        self.message.configure(text=text, fg=c.text)
        for child in self.actions.winfo_children():
            child.destroy()
        for label, command in actions:
            RoundedButton(self.actions, self.theme, label, command, variant="secondary",
                          height=30, padx=12, bg=soft).pack(side="left", padx=(self.theme.px(6), 0))
        self.grid()
        self.after_idle(self._rewrap)

    def hide(self) -> None:
        self.grid_remove()


class Segmented(tk.Frame):
    """A row of joined buttons where exactly one is selected (like a radio group)."""

    def __init__(self, parent: tk.Misc, theme: Theme, options: Sequence[Tuple[str, str]],
                 variable: tk.StringVar, command: Command = None) -> None:
        c = theme.c
        super().__init__(parent, bg=c.border_strong, padx=1, pady=1)
        self.theme = theme
        self.variable = variable
        self._command = command
        self._labels: List[Tuple[str, tk.Label]] = []
        for i, (value, text) in enumerate(options):
            label = tk.Label(self, text=text, font=theme.font_body, padx=theme.px(14), pady=theme.px(5),
                             cursor="hand2", bd=0)
            label.grid(row=0, column=i, padx=(0 if i == 0 else 1, 0), sticky="nsew")
            label.bind("<Button-1>", lambda _e, v=value: self._choose(v))
            label.bind("<Enter>", lambda _e, w=label, v=value: self._hover(w, v, True))
            label.bind("<Leave>", lambda _e, w=label, v=value: self._hover(w, v, False))
            self._labels.append((value, label))
        self._trace = variable.trace_add("write", lambda *_: self.refresh())
        self.bind("<Destroy>", self._on_destroy, add="+")
        self.refresh()

    def _choose(self, value: str) -> None:
        if self.variable.get() != value:
            self.variable.set(value)
            if self._command is not None:
                self._command()

    def _hover(self, label: tk.Label, value: str, inside: bool) -> None:
        if value != self.variable.get():
            label.configure(bg=self.theme.c.surface_alt if inside else self.theme.c.surface)

    def refresh(self) -> None:
        c = self.theme.c
        current = self.variable.get()
        for value, label in self._labels:
            if value == current:
                label.configure(bg=c.primary, fg=c.on_primary, font=self.theme.font_body_bold)
            else:
                label.configure(bg=c.surface, fg=c.text, font=self.theme.font_body)

    def _on_destroy(self, event) -> None:
        if event.widget is self:
            try:
                self.variable.trace_remove("write", self._trace)
            except (tk.TclError, ValueError):
                pass


class Tooltip:
    """Small hint that appears when the mouse rests on a widget."""

    def __init__(self, widget: tk.Misc, theme: Theme, text: str, delay: int = 550) -> None:
        self.widget, self.theme, self.text, self.delay = widget, theme, text, delay
        self._job: Optional[str] = None
        self._tip: Optional[tk.Toplevel] = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _event=None) -> None:
        self._cancel()
        self._job = self.widget.after(self.delay, self._show)

    def _cancel(self) -> None:
        if self._job is not None:
            try:
                self.widget.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    def _show(self) -> None:
        if self._tip is not None or not self.text:
            return
        c = self.theme.c
        x = self.widget.winfo_rootx() + self.theme.px(8)
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + self.theme.px(6)
        tip = tk.Toplevel(self.widget)
        tip.wm_overrideredirect(True)
        tip.configure(bg=c.text)
        tk.Label(tip, text=self.text, bg=c.text, fg=c.surface, font=self.theme.font_small,
                 padx=self.theme.px(9), pady=self.theme.px(5), justify="left",
                 wraplength=self.theme.px(320)).pack()
        tip.wm_geometry(f"+{x}+{y}")
        self._tip = tip

    def _hide(self, _event=None) -> None:
        self._cancel()
        if self._tip is not None:
            self._tip.destroy()
            self._tip = None


class LogView(tk.Frame):
    """A read-only activity list with colored entries."""

    LEVEL_ICONS = {"info": "•", "success": "✓", "warning": "!", "error": "✕"}

    def __init__(self, parent: tk.Misc, theme: Theme, height: int = 5) -> None:
        c = theme.c
        super().__init__(parent, bg=c.surface)
        self.text = tk.Text(
            self, height=height, bg=c.surface, fg=c.text, relief="flat", bd=0, wrap="word",
            font=theme.font_small, padx=theme.px(2), pady=theme.px(2), highlightthickness=0,
            cursor="arrow", spacing1=theme.px(2), spacing3=theme.px(2), insertwidth=0,
        )
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)
        self.text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.text.tag_configure("time", foreground=c.text_faint)
        self.text.tag_configure("info", foreground=c.text_muted)
        self.text.tag_configure("success", foreground=c.success)
        self.text.tag_configure("warning", foreground=c.warning)
        self.text.tag_configure("error", foreground=c.danger)
        self.text.tag_configure("message", foreground=c.text)
        self.text.configure(state="disabled")

    def add(self, message: str, level: str = "info", when: Optional[datetime] = None) -> None:
        stamp = (when or datetime.now()).strftime("%H:%M:%S")
        self.text.configure(state="normal")
        if self.text.get("1.0", "end-1c"):
            self.text.insert("end", "\n")
        self.text.insert("end", f"{stamp}  ", "time")
        self.text.insert("end", f"{self.LEVEL_ICONS.get(level, '-')}  ", level)
        self.text.insert("end", message, "message" if level == "info" else level)
        self.text.configure(state="disabled")
        self.text.see("end")


def show_toast(root: tk.Misc, theme: Theme, text: str, kind: str = "success", ms: int = 2600) -> None:
    """A short message that pops up at the bottom right and fades away by itself."""
    c = theme.c
    bg = c.text
    icon_color = {"success": c.success_soft, "warning": c.warning_soft, "danger": c.danger_soft}.get(kind, c.accent_soft)
    icon = {"success": "✓", "warning": "⚠", "danger": "✕"}.get(kind, "i")
    toast = tk.Frame(root, bg=bg)
    tk.Label(toast, text=icon, bg=bg, fg=icon_color, font=theme.font_body_bold).pack(
        side="left", padx=(theme.px(14), theme.px(6)), pady=theme.px(10))
    tk.Label(toast, text=text, bg=bg, fg=c.surface, font=theme.font_body).pack(
        side="left", padx=(0, theme.px(16)), pady=theme.px(10))
    toast.place(relx=1.0, rely=1.0, x=-theme.px(22), y=-theme.px(42), anchor="se")
    toast.lift()

    def close() -> None:
        try:
            toast.destroy()
        except tk.TclError:
            pass

    toast.after(ms, close)
