"""Windows helpers: autostart registry entry, shell integration.

All functions degrade to no-ops on non-Windows platforms.

SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import os
import sys

APP_NAME = "CorsairFanControl"
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def is_windows():
    return sys.platform == "win32"


def is_frozen():
    return bool(getattr(sys, "frozen", False))


def _startup_command():
    """Command line to store in the Run key (only meaningful for the .exe)."""
    if is_frozen():
        return f'"{sys.executable}"'
    return None  # dev mode (python -m ...): no reliable autostart command


def get_autostart():
    if not is_windows():
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, APP_NAME)
            return True
    except OSError:
        return False


def set_autostart(enable):
    """Register/unregister the app to start with Windows. Returns True on success."""
    if not is_windows():
        return False
    cmd = _startup_command()
    if cmd is None:
        return False
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enable:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass
    return True


def reveal_in_explorer(path):
    """Open the folder containing `path` with the file selected (Windows)."""
    if not is_windows() or not os.path.exists(path):
        return False
    os.startfile(f"/select,{path}")  # noqa: S606 - shell integration, path is ours
    return True


def open_folder(path):
    if not is_windows():
        return False
    folder = os.path.dirname(path)
    if os.path.isdir(folder):
        os.startfile(folder)  # noqa: S606
        return True
    return False
