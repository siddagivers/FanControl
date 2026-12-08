"""Allow `python3 -m corsair_fanctl`.

SPDX-License-Identifier: GPL-3.0-or-later
"""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
