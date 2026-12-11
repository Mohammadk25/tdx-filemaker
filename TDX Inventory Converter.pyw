"""
TDX <-> Inventory Converter
===========================
Double-click this file to open the app.

(.pyw files open without a black console window. If nothing happens when you
double-click, see "If the app does not open" in README.txt.)
"""

import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))


def show_startup_problem(message: str, details: str = "") -> None:
    """Without a console window, errors would be invisible - so save them and show a message box."""
    log = HERE / "error_log.txt"
    try:
        with open(log, "a", encoding="utf-8") as handle:
            handle.write("\n===== Startup problem =====\n" + message + "\n" + details + "\n")
    except OSError:
        pass
    try:
        import tkinter
        from tkinter import messagebox

        root = tkinter.Tk()
        root.withdraw()
        messagebox.showerror("TDX Inventory Converter could not start",
                             f"{message}\n\nDetails were saved to:\n{log}")
        root.destroy()
    except Exception:
        print(message, details, sep="\n", file=sys.stderr)


def main() -> None:
    if sys.version_info < (3, 8):
        show_startup_problem(
            "This app needs Python 3.8 or newer. Please install the latest Python from python.org."
        )
        return
    try:
        import tkinter  # noqa: F401  (checked here so the message is clear)
    except ImportError:
        print("This Python has no tkinter. Reinstall Python from python.org and keep "
              "'tcl/tk and IDLE' ticked.", file=sys.stderr)
        return

    from converter_app.gui.app_window import run

    run()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 - last line of defence for a windowless app
        show_startup_problem(f"Unexpected problem: {error}", traceback.format_exc())
