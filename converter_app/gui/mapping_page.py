"""The Field Mapping page: see and edit which TDX column goes with which Inventory field."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING, List, Optional

from ..mapping import FieldMapping
from ..paths import display_path, resolve
from .field_dialog import FieldDialog
from .widgets import Banner, Card, Chip, RoundedButton, Segmented, Tooltip

if TYPE_CHECKING:
    from .app_window import ConverterApp

COLUMNS = (
    ("on", "ON", 54, False, "center"),
    ("tdx", "TDX COLUMN", 200, True, "w"),
    ("arrow", "", 34, False, "center"),
    ("inventory", "INVENTORY FIELD (FILEMAKER PRO)", 220, True, "w"),
    ("type", "TYPE", 84, False, "w"),
    ("values", "VALUE LIST", 110, False, "w"),
    ("note", "NOTE", 330, True, "w"),
)


class MappingPage(tk.Frame):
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

        # ------------------------------------------------------------- title card
        top = Card(self, t, padding=16)
        top.grid(row=0, column=0, sticky="ew", padx=pad, pady=(pad, px(10)))
        tb = top.body
        tb.columnconfigure(0, weight=1)
        tk.Label(tb, text="Field Mapping", font=t.font_h1, bg=c.surface, fg=c.text).grid(row=0, column=0, sticky="w")
        self.subtitle = tk.Label(
            tb, font=t.font_small, bg=c.surface, fg=c.text_muted, justify="left", anchor="w",
            text="Each row links one TDX column to one Inventory (FileMaker Pro) field. The same list works in "
                 "both directions. Rows switched off are kept for reference but not converted.",
        )
        self.subtitle.grid(row=1, column=0, sticky="w", pady=(px(2), 0))
        self.file_label = tk.Label(tb, text="", font=t.font_small, bg=c.surface, fg=c.text_faint, anchor="w")
        self.file_label.grid(row=2, column=0, sticky="w", pady=(px(4), 0))

        actions = tk.Frame(tb, bg=c.surface)
        actions.grid(row=0, column=1, rowspan=3, sticky="e")
        self.dirty_chip = Chip(actions, t, "● Unsaved changes", "warning")
        RoundedButton(actions, t, "Reload", lambda: app.reload_mapping(ask=True), variant="secondary",
                      icon="↻", height=36, padx=14,
                      tooltip="Read mapping.json again (use after editing it in Notepad)").pack(
            side="right", padx=(px(8), 0))
        RoundedButton(actions, t, "Open mapping.json", app.open_mapping_file, variant="secondary",
                      height=36, padx=14, tooltip="Open the file in your text editor").pack(side="right",
                                                                                            padx=(px(8), 0))
        self.save_button = RoundedButton(actions, t, "Save changes", app.save_mapping, variant="primary",
                                         icon="✓", height=36, padx=16, tooltip="Shortcut: Ctrl+S")
        self.save_button.pack(side="right", padx=(px(8), 0))
        self.dirty_chip.pack(side="right", padx=(0, px(4)))
        tb.bind("<Configure>", lambda e: self.subtitle.configure(wraplength=max(200, e.width - px(520))), add="+")

        # ------------------------------------------------------------- table card
        card = Card(self, t, padding=16)
        card.grid(row=1, column=0, sticky="nsew", padx=pad, pady=(px(10), pad))
        body = card.body
        body.columnconfigure(0, weight=1)
        body.rowconfigure(2, weight=1)

        bar = tk.Frame(body, bg=c.surface)
        bar.grid(row=0, column=0, sticky="ew")
        buttons = [
            ("Add field", "+", self.add_field, "primary", "Add a new TDX ⇄ Inventory pair"),
            ("Edit", "✎", self.edit_selected, "secondary", "Edit the selected row (or double-click it)"),
            ("On / Off", "◐", self.toggle_selected, "secondary", "Switch the selected row on or off"),
            ("Delete", "✕", self.delete_selected, "danger", "Remove the selected row"),
        ]
        for text, icon, command, variant, tip in buttons:
            RoundedButton(bar, t, text, command, variant=variant, icon=icon, height=34, padx=13,
                          tooltip=tip).pack(side="left", padx=(0, px(8)))
        RoundedButton(bar, t, "", self.move_up, variant="secondary", icon="▲", height=34, padx=11,
                      tooltip="Move up (the order of rows is the order of columns in the new file)").pack(
            side="left", padx=(px(6), px(4)))
        RoundedButton(bar, t, "", self.move_down, variant="secondary", icon="▼", height=34, padx=11,
                      tooltip="Move down").pack(side="left")

        self.filter_var = tk.StringVar(value="all")
        Segmented(bar, t, (("all", "All"), ("on", "On"), ("off", "Off")), self.filter_var,
                  command=self.refresh).pack(side="right")
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.refresh())
        search = ttk.Entry(bar, textvariable=self.search_var, width=22)
        search.pack(side="right", padx=(px(6), px(14)))
        Tooltip(search, t, "Type part of a name or note")
        tk.Label(bar, text="Search", font=t.font_small, bg=c.surface, fg=c.text_muted).pack(side="right")

        self.banner = Banner(body, t)
        self.banner.grid(row=1, column=0, sticky="ew", pady=(px(10), 0))
        self.banner.hide()

        table = tk.Frame(body, bg=c.surface, highlightthickness=1, highlightbackground=c.border,
                         highlightcolor=c.border)
        table.grid(row=2, column=0, sticky="nsew", pady=(px(12), 0))
        table.rowconfigure(0, weight=1)
        table.columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(table, columns=[col[0] for col in COLUMNS], show="headings", selectmode="browse")
        for key, text, width, stretch, anchor in COLUMNS:
            self.tree.heading(key, text=text, anchor="center" if anchor == "center" else "w")
            self.tree.column(key, width=px(width), minwidth=px(30), stretch=stretch, anchor=anchor)  # type: ignore[arg-type]
        ys = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        xs = ttk.Scrollbar(table, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        self.tree.tag_configure("on", foreground=c.text)
        self.tree.tag_configure("off", foreground=c.text_faint)
        self.tree.tag_configure("stripe", background=c.tree_stripe)
        self.tree.bind("<Double-1>", self._on_double_click)
        self.tree.bind("<Button-1>", self._on_click, add="+")
        self.tree.bind("<Delete>", lambda _e: self.delete_selected())
        self.tree.bind("<Return>", lambda _e: self.edit_selected())
        self.tree.bind("<space>", lambda _e: self.toggle_selected())

        self.footer = tk.Label(
            body, font=t.font_small, bg=c.surface, fg=c.text_faint, anchor="w",
            text="Tip: click the ON column to switch a row on or off. Double-click a row to edit it. "
                 "Changes are used right away; click Save changes to keep them in mapping.json.",
        )
        self.footer.grid(row=3, column=0, sticky="w", pady=(px(10), 0))

        self.refresh()
        self.refresh_dirty()

    # ================================================================= display
    def on_show(self) -> None:
        self.refresh()

    def refresh_dirty(self) -> None:
        if self.app.mapping_dirty:
            self.dirty_chip.pack(side="right", padx=(0, self.t.px(4)))
        else:
            self.dirty_chip.pack_forget()
        self.save_button.set_enabled(self.app.mapping is not None and self.app.mapping_dirty)
        path = resolve(self.app.settings.get("mapping_file"))
        self.file_label.configure(text=f"File: {display_path(path)}")

    def refresh(self) -> None:
        selected = self._selected_index()
        self.tree.delete(*self.tree.get_children())
        mapping = self.app.mapping
        if mapping is None:
            err = self.app.mapping_error
            self.banner.show("danger", err.message if err else "The mapping could not be loaded.",
                             [("Open mapping.json", self.app.open_mapping_file),
                              ("Reload", lambda: self.app.reload_mapping(ask=False))])
            self.refresh_dirty()
            return
        notes = mapping.check()
        if notes:
            self.banner.show("warning", "  •  ".join(notes[:3]))
        else:
            self.banner.hide()

        query = self.search_var.get().strip().casefold()
        show = self.filter_var.get()
        row = 0
        for index, fm in enumerate(mapping.fields):
            if show == "on" and not fm.enabled:
                continue
            if show == "off" and fm.enabled:
                continue
            if query and query not in " ".join([fm.tdx or "", fm.inventory or "", fm.note]).casefold():
                continue
            if fm.value_map is None:
                values = ""
            elif fm.value_map:
                values = f"{len(fm.value_map)} value{'s' if len(fm.value_map) != 1 else ''}"
            else:
                values = "empty list"
            note = fm.note if len(fm.note) <= 140 else fm.note[:137] + "…"
            if fm.default:
                note = f"[default: {fm.default}]  " + note
            tags = ["on" if fm.enabled else "off"]
            if row % 2:
                tags.append("stripe")
            self.tree.insert(
                "", "end", iid=str(index), tags=tags,
                values=("✓" if fm.enabled else "—", fm.tdx or "—", "⇄",
                        fm.inventory or "—", fm.type, values, note),
            )
            row += 1
        if selected is not None and self.tree.exists(str(selected)):
            self.tree.selection_set(str(selected))
            self.tree.see(str(selected))
        self.refresh_dirty()

    # ================================================================= helpers
    def _selected_index(self) -> Optional[int]:
        try:
            selection = self.tree.selection()
        except tk.TclError:
            return None
        return int(selection[0]) if selection else None

    def _fields(self) -> List[FieldMapping]:
        return self.app.mapping.fields if self.app.mapping is not None else []

    def _need_selection(self) -> Optional[int]:
        index = self._selected_index()
        if index is None:
            messagebox.showinfo("Pick a row", "Click a row in the list first.", parent=self.app.root)
        return index

    def _changed(self, select: Optional[int] = None) -> None:
        self.app.mapping_changed()
        self.refresh()
        if select is not None and self.tree.exists(str(select)):
            self.tree.selection_set(str(select))
            self.tree.see(str(select))

    # ================================================================= events
    def _on_click(self, event) -> Optional[str]:
        if self.tree.identify_region(event.x, event.y) != "cell":
            return None
        if self.tree.identify_column(event.x) != "#1":
            return None
        item = self.tree.identify_row(event.y)
        if not item:
            return None
        self.tree.selection_set(item)
        fields = self._fields()
        index = int(item)
        if 0 <= index < len(fields):
            fields[index].enabled = not fields[index].enabled
            self._changed(select=index)
        return "break"

    def _on_double_click(self, event) -> None:
        if self.tree.identify_region(event.x, event.y) == "heading":
            return
        if self.tree.identify_column(event.x) == "#1":
            return
        self.edit_selected()

    # ================================================================= actions
    def add_field(self) -> None:
        if self.app.mapping is None:
            return

        def save(fm: FieldMapping) -> None:
            fields = self._fields()
            after = self._selected_index()
            position = after + 1 if after is not None else len(fields)
            fields.insert(position, fm)
            self.filter_var.set("all")
            self.search_var.set("")
            self._changed(select=position)

        FieldDialog(self.app.root, self.app, FieldMapping(), "Add a field", save)

    def edit_selected(self) -> None:
        index = self._need_selection()
        if index is None:
            return
        fields = self._fields()

        def save(fm: FieldMapping) -> None:
            fields[index] = fm
            self._changed(select=index)

        FieldDialog(self.app.root, self.app, fields[index].copy(), "Edit field", save)

    def toggle_selected(self) -> None:
        index = self._need_selection()
        if index is None:
            return
        field = self._fields()[index]
        field.enabled = not field.enabled
        self._changed(select=index)

    def delete_selected(self) -> None:
        index = self._need_selection()
        if index is None:
            return
        field = self._fields()[index]
        name = " ⇄ ".join(n for n in (field.tdx, field.inventory) if n)
        if not messagebox.askyesno("Delete this row?",
                                   f"Remove “{name}” from the mapping?\n\n"
                                   "Tip: switching it off keeps it for later instead.",
                                   parent=self.app.root):
            return
        del self._fields()[index]
        self._changed(select=min(index, len(self._fields()) - 1))

    def move_up(self) -> None:
        self._move(-1)

    def move_down(self) -> None:
        self._move(1)

    def _move(self, step: int) -> None:
        index = self._need_selection()
        if index is None:
            return
        fields = self._fields()
        target = index + step
        if not 0 <= target < len(fields):
            return
        fields[index], fields[target] = fields[target], fields[index]
        self._changed(select=target)
