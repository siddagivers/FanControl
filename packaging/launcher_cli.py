"""PyInstaller entry point: the console-tools executable."""

import sys

from corsair_fanctl.cli import main

if __name__ == "__main__":
    sys.exit(main())
