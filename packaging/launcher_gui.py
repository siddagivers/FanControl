"""PyInstaller entry point: the GUI executable."""

import sys
import traceback


def main():
    try:
        from corsair_fanctl.cli import main as cli_main

        return cli_main([])  # no arguments -> graphical app
    except Exception:  # noqa: BLE001 - last-resort startup error reporting
        detail = traceback.format_exc()
        try:
            import tkinter.messagebox as mb

            mb.showerror("Corsair Fan Control", "Fatal error at startup:\n\n" + detail)
        except Exception:  # noqa: BLE001
            pass
        sys.stderr.write(detail)
        return 1


if __name__ == "__main__":
    sys.exit(main())
