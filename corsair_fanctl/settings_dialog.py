"""Settings dialog: advanced options for the control engine.

SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import sys
import tkinter as tk
from tkinter import ttk

PANEL = "#161d2d"
PANEL2 = "#1c2438"
LINE = "#2a3550"
TEXT = "#e7edf7"
MUTED = "#8b98b3"
ACCENT = "#4fc3f7"
ERR = "#e05c5c"

FIELDS = (
    # (key, label, min, max, hint)
    ("poll_interval_s", "Poll interval (s)", 0.5, 60, "how often sensors are read"),
    ("hysteresis_pct", "Hysteresis (%)", 0, 50, "software mode: min duty change before a fan write"),
    ("min_write_interval_s", "Min write interval (s)", 0, 3600, "software mode: min seconds between writes"),
    ("failsafe_duty", "Failsafe duty (%)", 0, 100, "duty forced when the control sensor is lost"),
    ("stale_reads", "Stale reads before failsafe", 1, 100, "consecutive failed sensor reads"),
)


class SettingsDialog(tk.Toplevel):
    def __init__(self, parent, controller, on_saved=None):
        super().__init__(parent)
        self.ctl = controller
        self.on_saved = on_saved
        self.title("Settings")
        self.configure(bg=PANEL)
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        cfg = controller.cfg
        self.vars = {}
        grid = tk.Frame(self, bg=PANEL)
        grid.pack(padx=16, pady=(14, 6))

        for row, (key, label, _lo, _hi, hint) in enumerate(FIELDS):
            tk.Label(grid, text=label, bg=PANEL, fg=TEXT,
                     font=("Segoe UI", 10, "bold"), anchor="w").grid(
                row=row * 2, column=0, sticky="w", pady=(6, 0))
            var = tk.StringVar(value=str(cfg.get(key)))
            entry = tk.Entry(grid, textvariable=var, width=12, bg=PANEL2, fg=TEXT,
                             insertbackground=TEXT, relief="flat",
                             highlightthickness=1, highlightbackground=LINE,
                             highlightcolor=ACCENT, font=("Consolas", 10))
            entry.grid(row=row * 2, column=1, sticky="ew", padx=(12, 0), pady=(6, 0))
            tk.Label(grid, text=hint, bg=PANEL, fg=MUTED,
                     font=("Segoe UI", 8)).grid(row=row * 2 + 1, column=0,
                                                columnspan=2, sticky="w")
            self.vars[key] = var

        row = len(FIELDS) * 2
        tk.Label(grid, text="Pump fixed duty (%) — empty = follow curve/100%",
                 bg=PANEL, fg=TEXT, font=("Segoe UI", 10, "bold"),
                 anchor="w").grid(row=row, column=0, sticky="w", pady=(10, 0))
        pump_duty = cfg["channels"].get("pump", {}).get("duty")
        self.pump_var = tk.StringVar(value="" if pump_duty is None else str(pump_duty))
        tk.Entry(grid, textvariable=self.pump_var, width=12, bg=PANEL2, fg=TEXT,
                 insertbackground=TEXT, relief="flat", highlightthickness=1,
                 highlightbackground=LINE, highlightcolor=ACCENT,
                 font=("Consolas", 10)).grid(row=row, column=1, sticky="ew",
                                             padx=(12, 0), pady=(10, 0))
        row += 1

        self.minimize_var = tk.BooleanVar(value=bool(cfg.get("minimize_on_close")))
        tk.Checkbutton(grid, text="Minimize to background on close (control keeps running)",
                       variable=self.minimize_var, bg=PANEL, fg=TEXT,
                       selectcolor=PANEL2, activebackground=PANEL,
                       font=("Segoe UI", 9)).grid(row=row, column=0, columnspan=2,
                                                  sticky="w", pady=(10, 0))
        row += 1

        if sys.platform == "win32":
            from . import winutil

            self.autostart_var = tk.BooleanVar(value=winutil.get_autostart())
            cb = tk.Checkbutton(grid, text="Start with Windows",
                                variable=self.autostart_var, bg=PANEL, fg=TEXT,
                                selectcolor=PANEL2, activebackground=PANEL,
                                font=("Segoe UI", 9))
            if not winutil.is_frozen():
                self.autostart_var.set(False)
                cb.state(["disabled"])
            cb.grid(row=row, column=0, columnspan=2, sticky="w", pady=(4, 0))
            row += 1

        self.error_lbl = tk.Label(self, text="", bg=PANEL, fg=ERR,
                                  font=("Segoe UI", 9), wraplength=420, anchor="w")
        self.error_lbl.pack(fill="x", padx=16)

        btns = tk.Frame(self, bg=PANEL)
        btns.pack(fill="x", padx=16, pady=12)
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right", padx=(8, 0))
        ttk.Button(btns, text="Save", style="Primary.TButton",
                   command=self._save).pack(side="right")

        self.bind("<Escape>", lambda e: self.destroy())

    def _save(self):
        payload = {"channels": {}}
        try:
            for key, _label, lo, hi, _hint in FIELDS:
                raw = self.vars[key].get().strip()
                val = float(raw)
                if not lo <= val <= hi:
                    raise ValueError(f"{key}: must be between {lo} and {hi}")
                payload[key] = val
            pump_raw = self.pump_var.get().strip()
            if pump_raw:
                pd = float(pump_raw)
                if not 0 <= pd <= 100:
                    raise ValueError("pump duty: must be between 0 and 100")
                payload["channels"]["pump"] = {"duty": int(round(pd))}
            payload["minimize_on_close"] = bool(self.minimize_var.get())
        except ValueError as exc:
            self.error_lbl.config(text=str(exc))
            return

        if sys.platform == "win32":
            from . import winutil

            try:
                winutil.set_autostart(bool(self.autostart_var.get()))
            except OSError as exc:
                self.error_lbl.config(text=f"autostart: {exc}")
                return

        try:
            self.ctl.command("update_config", payload)
        except Exception as exc:  # noqa: BLE001
            self.error_lbl.config(text=str(exc))
            return
        if self.on_saved:
            self.on_saved()
        self.destroy()
