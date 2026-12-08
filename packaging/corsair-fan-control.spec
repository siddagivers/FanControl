# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec: CorsairFanControl.exe (GUI, windowed, one-file).
# Build from the project root:  python -m PyInstaller packaging\corsair-fan-control.spec

import os

from PyInstaller.utils.hooks import collect_dynamic_libs, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

hiddenimports = collect_submodules("liquidctl") + ["hid", "usb.core", "usb.util"]

binaries = []
for pkg in ("hid", "libusb_package"):
    try:
        binaries += collect_dynamic_libs(pkg)
    except Exception:
        pass

a = Analysis(
    [os.path.join(SPECPATH, "launcher_gui.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=[],
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        "numpy", "scipy", "pandas", "matplotlib",
        "PyQt5", "PyQt6", "PySide2", "PySide6",
        "tkinter.test", "unittest", "pydoc_data",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="CorsairFanControl",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
