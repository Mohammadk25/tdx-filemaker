"""The Convert page: 1) direction, 2) file, 3) column check, then Convert."""

from __future__ import annotations

import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import ttk
from typing import TYPE_CHECKING, Dict, Optional, Tuple

from ..engine import Analysis, ConversionResult
from ..mapping import SYSTEM_NAMES, sides
from ..paths import open_path, resolve, reveal_in_folder
from ..settings import INVENTORY_TO_TDX, TDX_TO_INVENTORY
from .cards import ChoiceCard, FileDropZone, describe_size, file_badge_label
from .widgets import Banner, Card, Chip, LogView, RoundedButton, StepHeader, Tooltip

if TYPE_CHECKING:
    from .app_window import ConverterApp


class ConvertPage(tk.Frame):
    def __init__(self, parent: tk.Misc, app: "ConverterApp") -> None:
        t = app.theme
        c = t.c
        px = t.px
        super().__init__(parent, bg=c.bg)
        self.app = app
        self.t = t
        compact = t.compact
        pad = px(14 if compact else 20)
        gap = px(7 if compact else 10)
        card_pad = 14 if compact else 18

        self.columnconfigure(0, weight=5, uniform="cols")
        self.columnconfigure(1, weight=7, uniform="cols")
        self.rowconfigure(1, weight=1)

        # ------------------------------------------------------------- 1. direction
        card1 = Card(self, t, padding=card_pad)
        card1.grid(row=0, column=0, columnspan=2, sticky="nsew", padx=pad, pady=(pad, gap))
        StepHeader(card1.body, t, 1, "Choose a direction", "What do you have, and what do you need?").pack(fill="x")
        row = tk.Frame(card1.body, bg=c.surface)
        row.pack(fill="x", pady=(px(10 if compact else 14), 0))
        row.columnconfigure(0, weight=1, uniform="dir")
        row.columnconfigure(2, weight=1, uniform="dir")
        self.card_tdx = ChoiceCard(
            row, t, "TDX", "Inventory",
            "Turn a TDX Asset Report into a file you can import into FileMaker Pro (Inventory).",
            lambda: app.set_direction(TDX_TO_INVENTORY),
        )
        self.card_tdx.grid(row=0, column=0, sticky="nsew")
        swap = RoundedButton(row, t, "", app.swap_direction, variant="secondary", icon="⇄",
                             height=42, padx=13, radius=21, font=t.font_symbol, tooltip="Swap the direction")
        swap.grid(row=0, column=1, padx=px(14))
        self.card_inv = ChoiceCard(
            row, t, "Inventory", "TDX",
            "Turn an Inventory export from FileMaker Pro into a file you can import into TDX.",
            lambda: app.set_direction(INVENTORY_TO_TDX),
        )
        self.card_inv.grid(row=0, column=2, sticky="nsew")

        # ------------------------------------------------------------- 2. file
        card2 = Card(self, t, padding=card_pad)
        card2.grid(row=1, column=0, sticky="nsew", padx=(pad, gap), pady=gap)
        body2 = card2.body
        self.step2 = StepHeader(body2, t, 2, "Choose your file", "Your original file is never changed.")
        self.step2.pack(fill="x")
        self.dropzone = FileDropZone(body2, t, app.browse_for_file, height=118 if compact else 150)
        self.dropzone.pack(fill="x", pady=(px(12), px(10)))
        Tooltip(self.dropzone, t, "Shortcut: Ctrl+O")

        self.info_grid = tk.Frame(body2, bg=c.surface)
        self.info_grid.pack(fill="x")
        self.info_grid.columnconfigure(1, weight=1)
        self.info_values: Dict[str, tk.Label] = {}
        for i, (key, label) in enumerate((("sheet", "Sheet"), ("rows", "Rows"), ("file", "File"))):
            tk.Label(self.info_grid, text=label, font=t.font_small, bg=c.surface, fg=c.text_faint,
                     anchor="w").grid(row=i, column=0, sticky="w", pady=px(2), padx=(0, px(14)))
            value = tk.Label(self.info_grid, text="—", font=t.font_body, bg=c.surface, fg=c.text_muted, anchor="w")
            value.grid(row=i, column=1, sticky="w", pady=px(2))
            self.info_values[key] = value
        self.sheet_var = tk.StringVar()
        self.sheet_combo = ttk.Combobox(self.info_grid, textvariable=self.sheet_var, state="readonly", width=28)
        self.sheet_combo.bind("<<ComboboxSelected>>", lambda _e: app.choose_sheet(self.sheet_var.get()))

        self.sample_button = RoundedButton(body2, t, "Try it with a sample file", app.open_sample,
                                           variant="ghost", icon="★", height=32, padx=10)
        self.sample_button.pack(anchor="w", pady=(px(10), 0))

        # ------------------------------------------------------------- 3. check
        card3 = Card(self, t, padding=card_pad)
        card3.grid(row=1, column=1, sticky="nsew", padx=(gap, pad), pady=gap)
        body3 = card3.body
        body3.columnconfigure(0, weight=1)
        body3.rowconfigure(3, weight=1)
        StepHeader(body3, t, 3, "Check the columns",
                   "Each column in your file, and the field it becomes in the new file.").grid(row=0, column=0,
                                                                                               sticky="ew")
        self.chips = tk.Frame(body3, bg=c.surface)
        self.chips.grid(row=1, column=0, sticky="w", pady=(px(10), 0))
        self.chip_rows = Chip(self.chips, t, "", "info")
        self.chip_ok = Chip(self.chips, t, "", "success")
        self.chip_missing = Chip(self.chips, t, "", "warning")
        self.chip_unused = Chip(self.chips, t, "", "neutral")

        self.banner = Banner(body3, t)
        self.banner.grid(row=2, column=0, sticky="ew", pady=(px(10), 0))
        self.banner.hide()

        table = tk.Frame(body3, bg=c.surface, highlightthickness=1, highlightbackground=c.border,
                         highlightcolor=c.border)
        table.grid(row=3, column=0, sticky="nsew", pady=(px(10), 0))
        table.rowconfigure(0, weight=1)
        table.columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(table, columns=("source", "arrow", "target", "status"), show="headings",
                                 selectmode="browse")
        for col, text, width, stretch in (
            ("source", "IN YOUR FILE", 190, True),
            ("arrow", "", 34, False),
            ("target", "IN THE NEW FILE", 190, True),
            ("status", "STATUS", 210, True),
        ):
            self.tree.heading(col, text=text, anchor="w")
            self.tree.column(col, width=px(width), minwidth=px(30), stretch=stretch,
                             anchor="center" if col == "arrow" else "w")
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self.tree.tag_configure("ok", foreground=c.text)
        self.tree.tag_configure("missing", foreground=c.warning)
        self.tree.tag_configure("default", foreground=c.info)
        self.tree.tag_configure("unused", foreground=c.text_faint)
        self.tree.tag_configure("stripe", background=c.tree_stripe)
        self.placeholder = tk.Label(table, text="Choose a file to see how its columns line up.",
                                    font=t.font_body, bg=c.surface, fg=c.text_faint)

        # ------------------------------------------------------------- action bar
        card4 = Card(self, t, padding=14 if compact else 16)
        card4.grid(row=2, column=0, columnspan=2, sticky="ew", padx=pad, pady=gap)
        body4 = card4.body
        body4.columnconfigure(0, weight=1)
        out = tk.Frame(body4, bg=c.surface)
        out.grid(row=0, column=0, sticky="w")
        tk.Label(out, text="SAVES TO", font=t.font_tiny_bold, bg=c.surface, fg=c.text_faint).pack(anchor="w")
        out_row = tk.Frame(out, bg=c.surface)
        out_row.pack(anchor="w")
        self.out_label = tk.Label(out_row, text="", font=t.font_body, bg=c.surface, fg=c.text, cursor="hand2")
        self.out_label.pack(side="left")
        self.out_label.bind("<Button-1>", lambda _e: self._open_output_folder())
        Tooltip(self.out_label, t, "Click to open this folder. Change it on the Settings tab.")
        self.out_chip = Chip(out_row, t, "", "accent")
        self.out_chip.pack(side="left", padx=(px(10), 0))

        self.preview_button = RoundedButton(body4, t, "Preview", app.preview, variant="secondary",
                                            icon="▤", height=44, padx=18,
                                            tooltip="See the first rows of the new file before saving")
        self.preview_button.grid(row=0, column=1, padx=(0, px(10)))
        self.convert_button = RoundedButton(body4, t, "Convert", app.convert, variant="primary",
                                            icon="▶", height=44, min_width=190, font=t.font_button_big,
                                            tooltip="Shortcut: Ctrl+Enter")
        self.convert_button.grid(row=0, column=2)

        self.progress = ttk.Progressbar(body4, style="Accent.Horizontal.TProgressbar", mode="determinate")
        self.progress.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(px(12), 0))
        self.progress.grid_remove()
        self.result_banner = Banner(body4, t)
        self.result_banner.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(px(12), 0))
        self.result_banner.hide()

        # ------------------------------------------------------------- activity
        card5 = Card(self, t, padding=10)
        card5.grid(row=3, column=0, columnspan=2, sticky="ew", padx=pad, pady=(gap, pad))
        head = tk.Frame(card5.body, bg=c.surface)
        head.pack(fill="x")
        tk.Label(head, text="ACTIVITY", font=t.font_tiny_bold, bg=c.surface, fg=c.text_faint).pack(side="left")
        self.last_line = tk.Label(head, text="", font=t.font_small, bg=c.surface, fg=c.text_muted, anchor="w")
        self.last_line.pack(side="left", fill="x", expand=True, padx=(px(12), 0))
        self.toggle_log = tk.Label(head, text="Show all ▾", font=t.font_small_bold, bg=c.surface,
                                   fg=c.primary if not t.dark else c.accent_bright, cursor="hand2")
        self.toggle_log.pack(side="right")
        self.toggle_log.bind("<Button-1>", lambda _e: self._toggle_log())
        self.log_view = LogView(card5.body, t, height=6)
        self._log_open = False

        for entry in app.log_entries:
            self.add_log(entry)
        self.refresh_direction()
        self.refresh_output_info()
        self.restore()

    # ================================================================= state
    def restore(self) -> None:
        app = self.app
        if app.input_path is not None and app.analysis is not None:
            self.show_analysis(app.analysis)
        elif app.input_path is not None and app.analysis_error:
            self.show_file_error(app.input_path, app.analysis_error)
        else:
            self.show_empty()
        self.refresh_mapping_state()
        if app.last_result is not None:
            self.show_result(app.last_result)

    def refresh_direction(self) -> None:
        direction = self.app.settings.direction
        self.card_tdx.set_selected(direction == TDX_TO_INVENTORY)
        self.card_inv.set_selected(direction == INVENTORY_TO_TDX)
        src, _ = sides(direction)
        self.step2.subtitle.configure(text=f"The {SYSTEM_NAMES[src]} file you want to convert. "
                                           "Your original file is never changed.")
        self.refresh_output_info()

    def refresh_output_info(self) -> None:
        self.out_label.configure(text=self.app.output_folder_text())
        fmt = self.app.settings.get("output_format")
        label = {"xlsx": "Excel .xlsx", "csv": "CSV .csv", "same_as_input": "same type as input"}.get(fmt, fmt)
        self.out_chip.set(label)

    def refresh_mapping_state(self) -> None:
        err = self.app.mapping_error
        if err is not None:
            self.banner.show("danger", f"{err.title}: {err.message.splitlines()[0]}",
                             [("Open mapping.json", self.app.open_mapping_file),
                              ("Reload", lambda: self.app.reload_mapping(ask=False))])
            self._set_actions(False)
        elif self.app.analysis is None:
            self.banner.hide()

    def _set_actions(self, enabled: bool) -> None:
        self.convert_button.set_enabled(enabled and not self.app.busy)
        self.preview_button.set_enabled(enabled and not self.app.busy)

    # ================================================================= showing a file
    def _clear_tree(self) -> None:
        self.tree.delete(*self.tree.get_children())

    def _show_placeholder(self, text: Optional[str]) -> None:
        if text:
            self.placeholder.configure(text=text)
            self.placeholder.place(relx=0.5, rely=0.45, anchor="center")
        else:
            self.placeholder.place_forget()

    def _hide_chips(self) -> None:
        for chip in (self.chip_rows, self.chip_ok, self.chip_missing, self.chip_unused):
            chip.pack_forget()

    def show_empty(self) -> None:
        self.dropzone.set_empty()
        for value in self.info_values.values():
            value.configure(text="—")
        self.sheet_combo.grid_remove()
        self.info_values["sheet"].grid()
        self._clear_tree()
        self._hide_chips()
        self._show_placeholder("Choose a file to see how its columns line up.")
        if self.app.mapping_error is None:
            self.banner.hide()
        self._set_actions(False)

    def show_loading(self, path: Path) -> None:
        self.dropzone.set_loading(path.name, file_badge_label(path.suffix))
        self._set_actions(False)

    def show_file_error(self, path: Path, message: str) -> None:
        self.dropzone.set_error(path.name, message.splitlines()[0], file_badge_label(path.suffix))
        self._clear_tree()
        self._hide_chips()
        self._show_placeholder("This file could not be read.")
        self.banner.show("danger", message, [("Choose another file", self.app.browse_for_file)])
        self._set_actions(False)

    def show_analysis(self, a: Analysis) -> None:
        t = self.t
        px = t.px
        settings = self.app.settings
        path = a.input_path
        try:
            stat = path.stat()
            changed = datetime.fromtimestamp(stat.st_mtime).strftime("%b %d, %Y  %I:%M %p")
            size: Optional[int] = stat.st_size
        except OSError:
            changed, size = "", None

        detail = f"{describe_size(size)}  ·  {path.parent}"
        self.dropzone.set_file(path.name, detail, file_badge_label(path.suffix))

        # info lines
        if len(a.sheet_names) > 1:
            self.info_values["sheet"].grid_remove()
            self.sheet_combo.configure(values=a.sheet_names)
            self.sheet_var.set(a.sheet_name)
            self.sheet_combo.grid(row=0, column=1, sticky="w", pady=px(2))
        else:
            self.sheet_combo.grid_remove()
            self.info_values["sheet"].grid()
            self.info_values["sheet"].configure(text=f"{a.sheet_name}   ·   column names on row {a.header_row}",
                                                fg=t.c.text)
        if len(a.sheet_names) > 1:
            self.sheet_combo.set(a.sheet_name)
        self.info_values["rows"].configure(text=f"{a.row_count:,} row{'s' if a.row_count != 1 else ''} to convert"
                                           + (f"   ·   headers on row {a.header_row}"
                                              if len(a.sheet_names) > 1 else ""), fg=t.c.text)
        self.info_values["file"].configure(text=f"Last changed {changed}" if changed else path.name, fg=t.c.text)

        # chips
        self._hide_chips()
        self.chip_rows.set(f"{a.row_count:,} rows")
        self.chip_rows.pack(side="left", padx=(0, px(6)))
        self.chip_ok.set(f"✓ {len(a.matched)} matched")
        self.chip_ok.pack(side="left", padx=(0, px(6)))
        if a.missing:
            self.chip_missing.set(f"⚠ {len(a.missing)} not found")
            self.chip_missing.pack(side="left", padx=(0, px(6)))
        if a.unused_columns:
            self.chip_unused.set(f"{len(a.unused_columns)} not used")
            self.chip_unused.pack(side="left")

        # table
        self._clear_tree()
        n = 0

        def add(values: Tuple[str, str, str, str], tag: str) -> None:
            nonlocal n
            tags = (tag, "stripe") if n % 2 else (tag,)
            self.tree.insert("", "end", values=values, tags=tags)
            n += 1

        for plan, column in zip(a.plans, a.plan_columns):
            extras = []
            if plan.type != "text":
                extras.append(plan.type)
            if plan.value_map is not None:
                extras.append("value list")
            extra = ("   ·   " + ", ".join(extras)) if extras else ""
            if column is not None:
                add((a.headers[column], "→", plan.target, f"✓  Ready{extra}"), "ok")
            elif not plan.source:
                fill = f"filled with “{plan.default}”" if plan.default else "left empty"
                add(("—", "→", plan.target, f"+  No column on this side, {fill}"), "default")
            else:
                fill = f"filled with “{plan.default}”" if plan.default else "left empty"
                add((plan.source, "→", plan.target, f"⚠  Not in your file, {fill}"), "missing")
        keep = settings.flag("keep_unmapped_columns")
        for index in a.unused_columns:
            add((a.headers[index], "", "—" if not keep else a.headers[index],
                 "Copied as it is" if keep else "Not used"), "unused")
        self._show_placeholder(None if n else "No columns found.")

        # banner
        src, dst = sides(a.direction)
        if self.app.mapping_error is not None:
            self.refresh_mapping_state()
        elif a.looks_like_other_direction:
            self.banner.show(
                "warning",
                f"This looks like {('an ' if dst == 'inventory' else 'a ')}{SYSTEM_NAMES[dst]} file "
                f"({a.score_other} {SYSTEM_NAMES[dst]} column names found). "
                f"Did you mean {SYSTEM_NAMES[dst]} → {SYSTEM_NAMES[src]}?",
                [("Switch direction", self.app.swap_direction)],
            )
        elif not a.matched:
            self.banner.show(
                "danger",
                f"None of the columns match the {SYSTEM_NAMES[src]} names in the mapping. Check that this is the "
                f"right file, or add its column names on the Field Mapping tab.",
                [("Open Field Mapping", lambda: self.app.show_page("mapping"))],
            )
        elif a.duplicate_headers:
            self.banner.show("info", "Some column names appear twice in the file; the first one is used: "
                             + ", ".join(a.duplicate_headers[:5]))
        elif not a.found_known_headers:
            self.banner.show("warning", "No known column names were found in the first rows of this file.")
        else:
            self.banner.hide()
        self._set_actions(bool(a.matched) and self.app.mapping is not None)

    # ================================================================= convert feedback
    def set_busy(self, busy: bool) -> None:
        if busy:
            self.progress.configure(value=0, maximum=100)
            self.progress.grid()
            self.result_banner.hide()
            self.convert_button.update_button(text="Converting…", icon="")
        else:
            self.progress.grid_remove()
            self.convert_button.update_button(text="Convert", icon="▶")
        self._set_actions(not busy and self.app.analysis is not None and bool(self.app.analysis.matched))

    def set_progress(self, done: int, total: int) -> None:
        self.progress.configure(value=(done / total * 100) if total else 100)

    def clear_result(self) -> None:
        self.result_banner.hide()

    def show_result(self, result: ConversionResult) -> None:
        issues = result.issues.count
        actions = [("Open file", lambda: open_path(result.output_path)),
                   ("Show in folder", lambda: reveal_in_folder(result.output_path))]
        report = result.report_path
        if report is not None:
            actions.append(("Report", lambda: open_path(report)))
        rows = f"{result.rows_written:,} row{'s' if result.rows_written != 1 else ''}"
        if issues:
            text = (f"Saved {rows} to “{result.output_path.name}”. "
                    f"{issues} value{'s' if issues != 1 else ''} need a second look - see the report.")
            self.result_banner.show("warning", text, actions)
        else:
            text = f"Done! Saved {rows} to “{result.output_path.name}”."
            self.result_banner.show("success", text, actions)

    def _open_output_folder(self) -> None:
        value = self.app.settings.get("output_folder")
        if value.lower().replace(" ", "_") in ("same_as_input", "input"):
            folder = self.app.input_path.parent if self.app.input_path else None
        else:
            folder = resolve(value)
            folder.mkdir(parents=True, exist_ok=True)
        if folder is not None and folder.exists():
            open_path(folder)

    # ================================================================= activity log
    def add_log(self, entry: Tuple[datetime, str, str]) -> None:
        when, message, level = entry
        self.log_view.add(message, level, when)
        c = self.t.c
        color = {"success": c.success, "warning": c.warning, "error": c.danger}.get(level, c.text_muted)
        self.last_line.configure(text=f"{when.strftime('%H:%M:%S')}   {message}", fg=color)

    def _toggle_log(self) -> None:
        self._log_open = not self._log_open
        if self._log_open:
            self.log_view.pack(fill="both", expand=True, pady=(self.t.px(8), 0))
            self.toggle_log.configure(text="Hide ▴")
            self.last_line.pack_forget()
        else:
            self.log_view.pack_forget()
            self.toggle_log.configure(text="Show all ▾")
            self.last_line.pack(side="left", fill="x", expand=True, padx=(self.t.px(12), 0))
