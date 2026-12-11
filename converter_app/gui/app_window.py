"""The main window: builds the pages and connects them to the converter engine."""

from __future__ import annotations

import copy
import queue
import sys
import threading
import tkinter as tk
import traceback
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any, Callable, Dict, List, Optional, Tuple

from .. import APP_NAME, __version__
from ..engine import Analysis, ConversionResult, Engine
from ..errors import FriendlyError
from ..mapping import MappingConfig, direction_label, other_direction, sides, SYSTEM_NAMES
from ..paths import ERROR_LOG, SAMPLES_DIR, display_path, open_path, resolve, reveal_in_folder
from ..settings import INVENTORY_TO_TDX, TDX_TO_INVENTORY, Settings
from ..spreadsheet_io import SUPPORTED_EXTS, SheetData, engine_name, read_sheets
from .chrome import HeaderBar, NavBar, StatusBar, make_app_icon, style_windows_title_bar, windows_prepare
from .convert_page import ConvertPage
from .help_page import HelpPage
from .mapping_page import MappingPage
from .preview_window import PreviewWindow
from .settings_page import SettingsPage
from .theme import Theme
from .widgets import show_toast

LogEntry = Tuple[datetime, str, str]


def write_error_log(details: str) -> None:
    try:
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(ERROR_LOG, "a", encoding="utf-8") as handle:
            handle.write(f"\n===== {stamp}  {APP_NAME} {__version__} =====\n{details}\n")
    except OSError:
        pass


class ConverterApp:
    TABS = (("convert", "Convert"), ("mapping", "Field Mapping"), ("settings", "Settings"), ("help", "Help"))

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.settings = Settings.load()
        self.theme = Theme(root, self.settings.get("theme"))
        self.mapping: Optional[MappingConfig] = None
        self.mapping_error: Optional[FriendlyError] = None
        self.mapping_dirty = False

        self.input_path: Optional[Path] = None
        self.sheet_override: Optional[str] = None
        self.analysis: Optional[Analysis] = None
        self.analysis_error: Optional[str] = None
        self.analysis_pending = False
        self.last_result: Optional[ConversionResult] = None
        self.busy = False

        self.log_entries: List[LogEntry] = []
        self.pages: Dict[str, Any] = {}
        self.current_page = "convert"
        self._sheet_cache: Dict[Tuple[str, float, int], List[SheetData]] = {}
        self._queue: "queue.Queue[Tuple[Callable[..., None], tuple]]" = queue.Queue()
        self._analysis_token = 0

        root.title(APP_NAME)
        self.icons = [make_app_icon(root, 64), make_app_icon(root, 32)]
        root.iconphoto(True, *self.icons)
        self._place_window()
        root.report_callback_exception = self.report_exception  # type: ignore[method-assign]
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.load_mapping()
        self.build_ui()
        self._bind_shortcuts()
        root.after(50, self._poll_queue)

        self.log(f"Ready. Mapping: {self.mapping_summary()}.")
        if self.mapping_error is not None:
            self.log("mapping.json could not be loaded - see the message on the Convert page.", "error")
        if self.settings.problems:
            root.after(500, self._show_settings_problems)

    # =================================================================== window & pages
    def _place_window(self) -> None:
        px = self.theme.px
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        width = min(px(1240), int(sw * 0.94))
        height = min(px(900), int(sh * 0.90))
        self.theme.compact = height < px(860)
        x = max(0, (sw - width) // 2)
        y = max(0, (sh - height) // 2 - px(16))
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.minsize(min(px(960), width), min(px(640), height))

    def build_ui(self) -> None:
        for child in self.root.winfo_children():
            child.destroy()
        self.theme.apply(self.root)

        self.header = HeaderBar(
            self.root, self.theme, APP_NAME,
            "Learning Spaces assets  ·  TDX (TeamDynamix)  ⇄  Inventory (FileMaker Pro)", __version__,
        )
        self.header.pack(side="top", fill="x")
        self.nav = NavBar(self.root, self.theme, self.TABS, self.show_page)
        self.nav.pack(side="top", fill="x")
        self.status = StatusBar(self.root, self.theme)
        self.status.pack(side="bottom", fill="x")

        container = tk.Frame(self.root, bg=self.theme.c.bg)
        container.pack(side="top", fill="both", expand=True)
        container.rowconfigure(0, weight=1)
        container.columnconfigure(0, weight=1)
        self.pages = {
            "convert": ConvertPage(container, self),
            "mapping": MappingPage(container, self),
            "settings": SettingsPage(container, self),
            "help": HelpPage(container, self),
        }
        for page in self.pages.values():
            page.grid(row=0, column=0, sticky="nsew")
        self.show_page(self.current_page)
        self.refresh_chrome()
        style_windows_title_bar(self.root, self.theme)

    def show_page(self, key: str) -> None:
        page = self.pages.get(key)
        if page is None:
            return
        self.current_page = key
        page.tkraise()
        self.nav.set_active(key)
        on_show = getattr(page, "on_show", None)
        if on_show is not None:
            on_show()

    @property
    def convert_page(self) -> ConvertPage:
        return self.pages["convert"]

    @property
    def mapping_page(self) -> MappingPage:
        return self.pages["mapping"]

    def refresh_chrome(self) -> None:
        self.header.set_direction(direction_label(self.settings.direction))
        unsaved = "  ·  unsaved changes" if self.mapping_dirty else ""
        self.nav.set_info(f"{self.mapping_summary()}{unsaved}")
        mapping_name = display_path(resolve(self.settings.get("mapping_file")))
        self.status.set(
            f"Mapping file: {mapping_name}   ·   Settings: settings.txt   ·   Output: "
            f"{self.output_folder_text()}",
            f"Excel engine: {engine_name()}   ·   v{__version__}",
        )

    def mapping_summary(self) -> str:
        if self.mapping is None:
            return "mapping not loaded"
        return f"{len(self.mapping.fields)} fields in mapping, {self.mapping.enabled_count} switched on"

    def output_folder_text(self) -> str:
        value = self.settings.get("output_folder")
        if value.lower().replace(" ", "_") in ("same_as_input", "input"):
            return "same folder as the input file"
        return display_path(resolve(value))

    def apply_theme(self) -> None:
        self.theme = Theme(self.root, self.settings.get("theme"))
        self.theme.compact = self.root.winfo_height() < self.theme.px(860)
        self.build_ui()

    # =================================================================== logging & errors
    def log(self, message: str, level: str = "info") -> None:
        entry = (datetime.now(), message, level)
        self.log_entries.append(entry)
        del self.log_entries[:-300]
        page = self.pages.get("convert")
        if page is not None:
            page.add_log(entry)

    def toast(self, text: str, kind: str = "success") -> None:
        show_toast(self.root, self.theme, text, kind)

    def show_error(self, error: BaseException, details: str = "") -> None:
        if isinstance(error, FriendlyError):
            messagebox.showerror(error.title, error.message, parent=self.root)
            return
        write_error_log(details or "".join(traceback.format_exception(type(error), error, error.__traceback__)))
        messagebox.showerror(
            "Unexpected problem",
            f"Something unexpected went wrong:\n\n{error}\n\n"
            f"The details were saved to {ERROR_LOG.name} in the app folder. "
            "Please send that file to the person who gave you this app.",
            parent=self.root,
        )

    def report_exception(self, exc_type, exc_value, exc_tb) -> None:
        details = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        if isinstance(exc_value, FriendlyError):
            self.show_error(exc_value)
            return
        write_error_log(details)
        try:
            self.log(f"Unexpected problem: {exc_value}", "error")
            messagebox.showerror(
                "Unexpected problem",
                f"{exc_value}\n\nThe details were saved to {ERROR_LOG.name} in the app folder.",
                parent=self.root,
            )
        except tk.TclError:
            pass

    def _show_settings_problems(self) -> None:
        text = "\n\n".join(self.settings.problems[:8])
        messagebox.showwarning(
            "settings.txt has a few problems",
            "Some lines in settings.txt were not understood, so safe defaults are used for them:\n\n"
            f"{text}\n\nYou can fix them on the Settings tab or in settings.txt.",
            parent=self.root,
        )

    # =================================================================== background jobs
    def run_job(
        self,
        work: Callable[[Callable[[int, int], None]], Any],
        on_done: Callable[[Any], None],
        on_error: Callable[[BaseException, str], None],
        on_progress: Optional[Callable[[int, int], None]] = None,
    ) -> None:
        """Run slow work (reading/writing files) off the main thread so the window stays responsive."""

        def progress(done: int, total: int) -> None:
            if on_progress is not None:
                self._queue.put((on_progress, (done, total)))

        def runner() -> None:
            try:
                result = work(progress)
            except BaseException as err:  # noqa: BLE001 - reported to the user
                self._queue.put((on_error, (err, traceback.format_exc())))
            else:
                self._queue.put((on_done, (result,)))

        threading.Thread(target=runner, daemon=True).start()

    def _poll_queue(self) -> None:
        try:
            while True:
                func, args = self._queue.get_nowait()
                try:
                    func(*args)
                except Exception:
                    self.report_exception(*sys.exc_info())
        except queue.Empty:
            pass
        try:
            self.root.after(40, self._poll_queue)
        except tk.TclError:
            pass

    # =================================================================== mapping
    def load_mapping(self) -> bool:
        path = resolve(self.settings.get("mapping_file"))
        try:
            self.mapping = MappingConfig.load(path)
        except FriendlyError as err:
            self.mapping, self.mapping_error = None, err
            return False
        except Exception as err:  # unreadable file, etc.
            self.mapping = None
            self.mapping_error = FriendlyError(f"{path.name} could not be read:\n{err}", "Mapping problem")
            return False
        self.mapping_error = None
        self.mapping_dirty = False
        return True

    def reload_mapping(self, ask: bool = True) -> None:
        if ask and self.mapping_dirty and not messagebox.askyesno(
            "Discard changes?", "Reload mapping.json and lose the changes you have not saved?", parent=self.root
        ):
            return
        ok = self.load_mapping()
        self.mapping_page.refresh()
        self.convert_page.refresh_mapping_state()
        self.refresh_chrome()
        if ok:
            self.log(f"Mapping reloaded: {self.mapping_summary()}.", "success")
            self.toast("Mapping reloaded")
            self.analyze()
        else:
            self.log("mapping.json could not be loaded.", "error")
            if self.mapping_error is not None:
                self.show_error(self.mapping_error)

    def save_mapping(self) -> bool:
        if self.mapping is None:
            return False
        try:
            path = self.mapping.save(resolve(self.settings.get("mapping_file")))
        except FriendlyError as err:
            self.show_error(err)
            return False
        self.mapping_dirty = False
        self.mapping_page.refresh_dirty()
        self.refresh_chrome()
        self.log(f"Mapping saved to {path.name}.", "success")
        self.toast(f"Saved {path.name}")
        return True

    def mapping_changed(self) -> None:
        """Called by the Field Mapping page after any edit."""
        self.mapping_dirty = True
        self.mapping_page.refresh_dirty()
        self.refresh_chrome()
        self.analyze(quiet=True)

    def open_mapping_file(self) -> None:
        path = resolve(self.settings.get("mapping_file"))
        if path.exists():
            open_path(path)
        else:
            messagebox.showinfo("Not found", f"{path} does not exist yet.", parent=self.root)

    # =================================================================== settings
    def update_setting(self, key: str, value: Any) -> Optional[str]:
        """Change and save one setting. Returns an error message, or None when it worked."""
        old = self.settings.get(key)
        try:
            new = self.settings.set(key, value)
        except ValueError as err:
            return str(err)
        if new == old:
            return None
        try:
            self.settings.save()
        except OSError as err:
            self.toast(f"Could not save settings.txt ({err.__class__.__name__})", "warning")

        if key == "direction":
            self.log(f"Direction: {direction_label(new)}.")
            self.convert_page.refresh_direction()
            self.mapping_page.refresh()
            self.refresh_chrome()
            self.last_result = None
            self.convert_page.clear_result()
            self.analyze()
        elif key == "mapping_file":
            self.reload_mapping(ask=False)
        elif key == "theme":
            self.root.after(30, self.apply_theme)
        elif key in ("header_row", "sheet_name", "skip_empty_rows", "keep_unmapped_columns"):
            self.analyze(quiet=True)
        if key.startswith("output") or key in ("add_timestamp_to_name",):
            self.convert_page.refresh_output_info()
            self.refresh_chrome()
        return None

    def set_direction(self, direction: str) -> None:
        if self.busy:
            return
        self.update_setting("direction", direction)

    def swap_direction(self) -> None:
        self.set_direction(other_direction(self.settings.direction))

    def reset_settings(self) -> None:
        if not messagebox.askyesno("Restore defaults?",
                                   "Put every setting back to its default value?", parent=self.root):
            return
        theme_before = self.settings.get("theme")
        self.settings.reset_to_defaults()
        self.load_mapping()
        self.log("Settings restored to defaults.", "success")
        if self.settings.get("theme") != theme_before:
            self.apply_theme()
        else:
            self.build_ui()
        self.analyze(quiet=True)

    # =================================================================== files
    def browse_for_file(self) -> None:
        if self.busy:
            return
        src, _ = sides(self.settings.direction)
        start = self.settings.get("last_folder")
        initial = start if start and Path(start).is_dir() else str(Path.home())
        patterns = " ".join(f"*{ext}" for ext in SUPPORTED_EXTS)
        chosen = filedialog.askopenfilename(
            parent=self.root,
            title=f"Choose the {SYSTEM_NAMES[src]} file to convert",
            initialdir=initial,
            filetypes=[("Excel or CSV files", patterns), ("Excel workbook", "*.xlsx *.xlsm"),
                       ("CSV / text", "*.csv *.tsv *.tab *.txt"), ("All files", "*.*")],
        )
        if chosen:
            self.choose_file(Path(chosen))

    def open_sample(self) -> None:
        name = ("Sample TDX Asset Report.xlsx" if self.settings.direction == TDX_TO_INVENTORY
                else "Sample Inventory Export.xlsx")
        path = SAMPLES_DIR / name
        if not path.exists():
            messagebox.showinfo("Sample not found", f"The sample file is missing:\n{path}", parent=self.root)
            return
        self.choose_file(path)

    def choose_file(self, path: Path) -> None:
        self.input_path = path
        self.sheet_override = None
        self.analysis = None
        self.analysis_error = None
        self.last_result = None
        self.convert_page.clear_result()
        if path.parent != SAMPLES_DIR:
            self.settings.values["last_folder"] = str(path.parent)
            try:
                self.settings.save()
            except OSError:
                pass
        self.analyze()

    def choose_sheet(self, sheet_name: str) -> None:
        self.sheet_override = sheet_name
        self.analyze()

    def _sheets_for(self, path: Path) -> List[SheetData]:
        stat = path.stat()
        key = (str(path), stat.st_mtime, stat.st_size)
        cached = self._sheet_cache.get(key)
        if cached is not None:
            return cached
        sheets = read_sheets(path)
        self._sheet_cache = {key: sheets}
        return sheets

    def analyze(self, quiet: bool = False) -> None:
        """Read the chosen file (in the background) and match its columns to the mapping."""
        page = self.convert_page
        if self.input_path is None:
            page.show_empty()
            return
        if self.mapping is None:
            page.refresh_mapping_state()
            return
        self._analysis_token += 1
        token = self._analysis_token
        path = self.input_path
        mapping = self.mapping.clone()
        settings = copy.deepcopy(self.settings)
        direction = settings.direction
        override = self.sheet_override
        self.analysis_pending = True
        if not quiet or self.analysis is None:
            page.show_loading(path)

        def work(_progress: Callable[[int, int], None]) -> Analysis:
            sheets = self._sheets_for(path)
            return Engine(mapping, settings).analyze(path, sheets, direction, override)

        def done(analysis: Analysis) -> None:
            if token != self._analysis_token:
                return
            self.analysis_pending = False
            self.analysis = analysis
            self.analysis_error = None
            self.convert_page.show_analysis(analysis)
            if not quiet:
                self.log(
                    f"Read “{path.name}”: {analysis.row_count} rows; "
                    f"{len(analysis.matched)} of {len(analysis.plans)} fields matched.",
                    "success" if analysis.matched else "warning",
                )
                if analysis.looks_like_other_direction:
                    _, dst = sides(direction)
                    self.log(f"This looks like a {SYSTEM_NAMES[dst]} file - check the direction.", "warning")

        def failed(error: BaseException, details: str) -> None:
            if token != self._analysis_token:
                return
            self.analysis_pending = False
            self.analysis = None
            message = error.message if isinstance(error, FriendlyError) else str(error)
            self.analysis_error = message
            self.convert_page.show_file_error(path, message)
            self.log(f"Could not read “{path.name}”: {message.splitlines()[0]}", "error")
            if not isinstance(error, FriendlyError):
                write_error_log(details)

        self.run_job(work, done, failed)

    # =================================================================== convert
    def preview(self) -> None:
        if self.analysis is None or self.mapping is None:
            return
        try:
            table = Engine(self.mapping, self.settings).build_output(self.analysis, limit=200)
        except Exception as err:
            self.show_error(err)
            return
        PreviewWindow(self.root, self, self.analysis, table)

    def convert(self) -> None:
        if self.busy:
            return
        if self.analysis is None or self.mapping is None:
            messagebox.showinfo("Choose a file first", "Choose the file you want to convert in step 2.",
                                parent=self.root)
            return
        if self.analysis_pending:
            self.toast("Still reading the file…", "info")
            return
        analysis = self.analysis
        mapping = self.mapping.clone()
        settings = copy.deepcopy(self.settings)
        self.busy = True
        self.convert_page.set_busy(True)
        self.log(f"Converting “{analysis.input_path.name}” ({direction_label(analysis.direction)})…")

        def work(progress: Callable[[int, int], None]) -> ConversionResult:
            return Engine(mapping, settings).convert(analysis, progress)

        def done(result: ConversionResult) -> None:
            self.busy = False
            self.last_result = result
            self.convert_page.set_busy(False)
            self.convert_page.show_result(result)
            issues = result.issues.count
            self.log(
                f"Saved {result.rows_written} rows to “{result.output_path.name}”"
                + (f" - {issues} value(s) to double-check." if issues else "."),
                "warning" if issues else "success",
            )
            self.toast(f"Converted {result.rows_written} rows")
            if self.settings.flag("open_folder_when_done"):
                try:
                    reveal_in_folder(result.output_path)
                except Exception:
                    pass

        def failed(error: BaseException, details: str) -> None:
            self.busy = False
            self.convert_page.set_busy(False)
            message = error.message if isinstance(error, FriendlyError) else str(error)
            self.log(f"Conversion stopped: {message.splitlines()[0]}", "error")
            self.show_error(error, details)

        self.run_job(work, done, failed, on_progress=lambda d, t: self.convert_page.set_progress(d, t))

    # =================================================================== misc
    def _bind_shortcuts(self) -> None:
        r = self.root
        r.bind_all("<Control-o>", lambda _e: self.browse_for_file())
        r.bind_all("<Control-Return>", lambda _e: self.convert())
        r.bind_all("<Control-s>", lambda _e: self.save_mapping() if self.mapping_dirty else None)
        r.bind_all("<F5>", lambda _e: self.analyze())
        for i, (key, _label) in enumerate(self.TABS, start=1):
            r.bind_all(f"<Control-Key-{i}>", lambda _e, k=key: self.show_page(k))

    def on_close(self) -> None:
        if self.busy and not messagebox.askyesno(
            "Still converting", "A conversion is still running. Close anyway?", parent=self.root
        ):
            return
        if self.mapping_dirty:
            answer = messagebox.askyesnocancel(
                "Save mapping changes?",
                "You changed the field mapping but did not save it.\n\nSave the changes before closing?",
                parent=self.root,
            )
            if answer is None:
                return
            if answer and not self.save_mapping():
                return
        self.root.destroy()


def run() -> None:
    windows_prepare()
    root = tk.Tk()
    root.withdraw()
    try:
        ConverterApp(root)
    except Exception:
        root.destroy()
        raise
    root.deiconify()
    root.mainloop()
