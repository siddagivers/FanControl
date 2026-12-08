"""Main application window (tkinter, dark iCUE-style dashboard).

SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import logging
import sys
import time

log = logging.getLogger("corsair-fanctl.gui")

BG = "#0e131f"
PANEL = "#161d2d"
PANEL2 = "#1c2438"
LINE = "#2a3550"
TEXT = "#e7edf7"
MUTED = "#8b98b3"
ACCENT = "#4fc3f7"
OK = "#4caf7d"
WARN = "#e6a23c"
ERR = "#e05c5c"

MODE_LABELS = {
    "hardware": "hardware curve (device)",
    "software": "software curve (app)",
    "manual": "manual",
    "off": "monitor only",
}
SOURCE_LABELS = {"water": "coolant", "probe": "probe sensor"}
REV_MODE = {v: k for k, v in MODE_LABELS.items()}
REV_SOURCE = {v: k for k, v in SOURCE_LABELS.items()}


def _fmt(v, d=0):
    return "–" if v is None else f"{float(v):.{d}f}"


class FanControlApp:
    def __init__(self, root, controller):
        import tkinter as tk
        from tkinter import ttk

        self.tk = tk
        self.ttk = ttk
        self.root = root
        self.ctl = controller

        root.title("Corsair Fan Control")
        root.configure(bg=BG)
        root.minsize(1000, 680)
        root.geometry("1180x780")
        self._setup_style()

        self._slider_drag = {}
        self._banner_until = 0.0
        self._build()
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        root.after(250, self._tick)

    # -- style / helpers ---------------------------------------------------------

    def _setup_style(self):
        s = self.ttk.Style()
        s.theme_use("clam")
        s.configure(".", background=PANEL, foreground=TEXT, bordercolor=LINE,
                    lightcolor=PANEL, darkcolor=PANEL, focuscolor=ACCENT)
        s.configure("TFrame", background=PANEL)
        s.configure("TLabel", background=PANEL, foreground=TEXT, font=("Segoe UI", 9))
        s.configure("Muted.TLabel", background=PANEL, foreground=MUTED,
                    font=("Segoe UI", 8, "bold"))
        s.configure("TCheckbutton", background=PANEL, foreground=TEXT)
        s.map("TCheckbutton", background=[("active", PANEL)])
        s.configure("TCombobox", fieldbackground=PANEL2, background=PANEL2,
                    foreground=TEXT, arrowcolor=TEXT, selectbackground=PANEL2,
                    selectforeground=TEXT, bordercolor=LINE, lightcolor=LINE,
                    darkcolor=LINE, font=("Segoe UI", 9))
        s.map("TCombobox", fieldbackground=[("readonly", PANEL2)],
              foreground=[("readonly", TEXT)])
        s.configure("TButton", background=PANEL2, foreground=TEXT, bordercolor=LINE,
                    lightcolor=PANEL2, darkcolor=PANEL2, padding=(10, 4),
                    font=("Segoe UI", 9))
        s.map("TButton", background=[("active", LINE), ("pressed", ACCENT)],
              foreground=[("pressed", "#06121c")])
        s.configure("Primary.TButton", background=ACCENT, foreground="#06121c",
                    bordercolor=ACCENT, lightcolor=ACCENT, darkcolor=ACCENT,
                    padding=(12, 4), font=("Segoe UI", 9, "bold"))
        s.map("Primary.TButton", background=[("active", "#7fd4fa"), ("pressed", "#3aaee2")])

    def _panel(self, parent, title=None):
        outer = self.tk.Frame(parent, bg=LINE)
        inner = self.tk.Frame(outer, bg=PANEL)
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        if title:
            self.ttk.Label(inner, text=title.upper(), style="Muted.TLabel").pack(
                anchor="w", padx=10, pady=(8, 2))
        outer.inner = inner
        return outer

    def _show_banner(self, text, color=OK, seconds=4):
        self.banner.config(text=text, fg=color)
        self._banner_until = time.monotonic() + seconds

    # -- layout ----------------------------------------------------------------------

    def _build(self):
        tk = self.tk
        root = self.root

        header = self.tk.Frame(root, bg=PANEL, highlightbackground=LINE,
                               highlightthickness=1)
        header.pack(fill="x", padx=10, pady=(10, 5))
        self.conn_dot = tk.Label(header, text="●", bg=PANEL, fg=ERR, font=("Segoe UI", 13))
        self.conn_dot.pack(side="left", padx=(12, 4), pady=8)
        self.dev_label = tk.Label(header, text="starting…", bg=PANEL, fg=TEXT,
                                  font=("Segoe UI", 11, "bold"))
        self.dev_label.pack(side="left", pady=8)

        self.ttk.Button(header, text="Settings…", command=self._on_settings
                        ).pack(side="right", padx=(6, 12), pady=6)
        self.ttk.Button(header, text="Apply now", style="Primary.TButton",
                        command=self._on_apply).pack(side="right", padx=6, pady=6)

        self.ttk.Label(header, text="Source").pack(side="right", padx=(10, 4))
        self.source_cb = self.ttk.Combobox(header, width=14, state="readonly",
                                           values=list(SOURCE_LABELS.values()))
        self.source_cb.set(SOURCE_LABELS[self.ctl.cfg["source"]])
        self.source_cb.pack(side="right", pady=8)
        self.source_cb.bind("<<ComboboxSelected>>", self._on_source)

        self.ttk.Label(header, text="Mode").pack(side="right", padx=(10, 4))
        self.mode_cb = self.ttk.Combobox(header, width=22, state="readonly",
                                         values=list(MODE_LABELS.values()))
        self.mode_cb.set(MODE_LABELS[self.ctl.cfg["mode"]])
        self.mode_cb.pack(side="right", pady=8)
        self.mode_cb.bind("<<ComboboxSelected>>", self._on_mode)

        tiles = tk.Frame(root, bg=BG)
        tiles.pack(fill="x", padx=10, pady=5)
        self.tiles = {}
        for i, (key, label, unit) in enumerate((
            ("coolant", "Coolant (control source)", "°C"),
            ("water", "Water temp", "°C"),
            ("probe", "Probe", "°C"),
            ("pump", "Pump", "rpm"),
        )):
            t = tk.Frame(tiles, bg=PANEL2, highlightthickness=1,
                         highlightbackground=ACCENT if key == "coolant" else LINE)
            t.pack(side="left", fill="x", expand=True,
                   padx=(0 if i == 0 else 8, 0), pady=2)
            tk.Label(t, text=label.upper(), bg=PANEL2, fg=MUTED,
                     font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=12, pady=(8, 0))
            row = tk.Frame(t, bg=PANEL2)
            row.pack(anchor="w", padx=12, pady=(0, 8))
            val = tk.Label(row, text="–", bg=PANEL2, fg=TEXT, font=("Segoe UI", 24, "bold"))
            val.pack(side="left")
            tk.Label(row, text=" " + unit, bg=PANEL2, fg=MUTED,
                     font=("Segoe UI", 11)).pack(side="left", pady=(8, 0))
            self.tiles[key] = val

        mid = tk.Frame(root, bg=BG)
        mid.pack(fill="both", expand=True, padx=10, pady=5)
        mid.columnconfigure(0, weight=10, uniform="mid")
        mid.columnconfigure(1, weight=11, uniform="mid")
        mid.rowconfigure(0, weight=1)

        fans_panel = self._panel(mid, "Fans & pump")
        fans_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        self._build_fan_table(fans_panel.inner)

        curve_panel = self._panel(mid, "Fan curve & templates")
        curve_panel.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        self._build_curve_panel(curve_panel.inner)

        chart_panel = self._panel(root, "History")
        chart_panel.pack(fill="x", padx=10, pady=5)
        from .widgets import HistoryChart

        self.chart = HistoryChart(chart_panel.inner)
        self.chart.pack(fill="x", padx=8, pady=(2, 8))

        footer = tk.Frame(root, bg=BG)
        footer.pack(fill="x", padx=12, pady=(2, 8))
        self.banner = tk.Label(footer, text="", bg=BG, fg=OK, anchor="w",
                               font=("Segoe UI", 9, "bold"))
        self.banner.pack(side="left", fill="x", expand=True)
        from . import __version__

        tk.Label(footer, text=f"corsair-fan-control {__version__} · GPL-3.0 · "
                              f"{self.ctl.cfg_path or ''}",
                 bg=BG, fg=MUTED, font=("Segoe UI", 8)).pack(side="right")

    def _build_fan_table(self, parent):
        tk = self.tk
        head = tk.Frame(parent, bg=PANEL)
        head.pack(fill="x", padx=10, pady=(2, 0))
        for text, w, anchor in (("Channel", 7, "w"), ("RPM", 7, "e"),
                                ("Target", 8, "e"), ("", 0, "w")):
            tk.Label(head, text=text.upper(), bg=PANEL, fg=MUTED, width=w or None,
                     anchor=anchor, font=("Segoe UI", 8, "bold")).pack(
                side="left", padx=(0 if anchor == "w" and not text else 6, 0))
        tk.Label(head, text="MANUAL DUTY — drag slider to override curve", bg=PANEL,
                 fg=MUTED, font=("Segoe UI", 8, "bold")).pack(side="left", padx=(16, 0))

        self.fan_rows = {}
        body = tk.Frame(parent, bg=PANEL)
        body.pack(fill="both", expand=True, padx=10, pady=(2, 10))
        for ch in ("pump",) + tuple(f"fan{i}" for i in range(1, 7)):
            row = tk.Frame(body, bg=PANEL)
            row.pack(fill="x", pady=1)
            tk.Label(row, text=ch, bg=PANEL, fg=TEXT, width=7, anchor="w",
                     font=("Segoe UI", 10, "bold")).pack(side="left")
            rpm = tk.Label(row, text="–", bg=PANEL, fg=TEXT, width=7, anchor="e",
                           font=("Consolas", 10))
            rpm.pack(side="left", padx=(2, 0))
            target = tk.Label(row, text="–", bg=PANEL, fg=MUTED, width=8, anchor="e",
                              font=("Consolas", 10))
            target.pack(side="left", padx=(2, 0))
            sf = tk.Frame(row, bg=PANEL)
            sf.pack(side="left", fill="x", expand=True, padx=(16, 4))
            scale = tk.Scale(sf, from_=0, to=100, orient="horizontal", showvalue=0,
                             sliderrelief="flat", bd=0, highlightthickness=0,
                             bg=PANEL, troughcolor=PANEL2, activebackground=ACCENT,
                             fg=TEXT)
            scale.pack(side="left", fill="x", expand=True)
            val = tk.Label(sf, text="–", bg=PANEL, fg=TEXT, width=5, anchor="e",
                           font=("Consolas", 10))
            val.pack(side="left")
            scale.bind("<ButtonPress-1>", lambda e, c=ch: self._slider_drag.update({c: True}))
            scale.bind("<ButtonRelease-1>", lambda e, c=ch, s=scale: self._slider_released(c, s))
            self.fan_rows[ch] = {"rpm": rpm, "target": target, "scale": scale, "val": val}

    def _build_curve_panel(self, parent):
        tk = self.tk
        bar = tk.Frame(parent, bg=PANEL)
        bar.pack(fill="x", padx=10, pady=(2, 0))
        tk.Label(bar, text="Channel", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 9)).pack(side="left")
        self.curve_cb = self.ttk.Combobox(bar, width=11, state="readonly",
                                          values=["default", "pump"] +
                                          [f"fan{i}" for i in range(1, 7)])
        self.curve_cb.set("default")
        self.curve_cb.pack(side="left", padx=6)
        self.curve_cb.bind("<<ComboboxSelected>>", lambda e: self._load_curve())

        tk.Label(bar, text="Template", bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 9)).pack(side="left", padx=(10, 0))
        from .templates import TEMPLATES

        self.template_cb = self.ttk.Combobox(bar, width=13, state="readonly",
                                             values=list(TEMPLATES.keys()))
        self.template_cb.pack(side="left", padx=6)
        self.template_cb.bind("<<ComboboxSelected>>", self._on_template)

        self.ttk.Button(bar, text="+ Point", command=self._curve_add).pack(side="left", padx=3)
        self.ttk.Button(bar, text="Save curve", style="Primary.TButton",
                        command=self._curve_save).pack(side="left", padx=3)

        from .widgets import CurveEditor

        self.curve_editor = CurveEditor(parent, height=300)
        self.curve_editor.pack(fill="both", expand=True, padx=8, pady=(4, 8))

    # -- event handlers -----------------------------------------------------------------

    def _on_mode(self, _e=None):
        mode = REV_MODE.get(self.mode_cb.get())
        if mode:
            self.ctl.cmd_set_mode(mode)
            self._show_banner(f"Mode: {MODE_LABELS[mode]}", OK)

    def _on_source(self, _e=None):
        source = REV_SOURCE.get(self.source_cb.get())
        if source:
            self.ctl.cmd_set_source(source)
            self._show_banner(f"Control source: {SOURCE_LABELS[source]}", OK)

    def _on_apply(self):
        self.ctl.cmd_apply()
        self._show_banner("Config applied to device", OK)

    def _on_settings(self):
        from .settings_dialog import SettingsDialog

        SettingsDialog(self.root, self.ctl, on_saved=self._sync_controls)

    def _on_template(self, _e=None):
        from .templates import TEMPLATES, template_points

        name = self.template_cb.get()
        if name not in TEMPLATES:
            return
        points = template_points(name)
        self.curve_editor.set_points(points)
        channel = self.curve_cb.get()
        self._save_curve_points(channel, points, quiet=False, desc=TEMPLATES[name][0])

    def _curve_add(self):
        if not self.curve_editor.add_point():
            self._show_banner("Maximum 7 curve points (device limit)", WARN)

    def _curve_save(self):
        self._save_curve_points(self.curve_cb.get(), self.curve_editor.points,
                                quiet=False, desc="custom curve")

    def _save_curve_points(self, channel_ui, points, quiet, desc):
        channel = None if channel_ui == "default" else channel_ui
        try:
            self.ctl.command("set_curve", channel, [list(p) for p in points])
            self._show_banner(f"{desc} saved for "
                              f"{'all curve-driven fans' if channel is None else channel}", OK)
        except Exception as exc:  # noqa: BLE001
            self._show_banner(f"Save failed: {exc}", ERR, seconds=8)

    def _load_curve(self):
        snap = self.ctl.snapshot()
        cfg = snap["config"]
        ch = self.curve_cb.get()
        pts = None
        if ch != "default":
            c = (cfg.get("channels") or {}).get(ch) or {}
            if c.get("curve"):
                pts = c["curve"]
        self.curve_editor.set_points(pts or cfg["default_curve"])

    def _slider_released(self, channel, scale):
        self._slider_drag[channel] = False
        duty = int(round(scale.get()))
        self.fan_rows[channel]["val"].config(text=f"{duty} %")
        self.ctl.cmd_set_fixed(channel, duty)

    def _on_close(self):
        if self.ctl.cfg.get("minimize_on_close"):
            self.root.withdraw()
            self._show_banner("Minimized — control keeps running", OK)
            return
        self.ctl.stop()
        self.root.destroy()

    def _sync_controls(self):
        cfg = self.ctl.cfg
        self.mode_cb.set(MODE_LABELS.get(cfg["mode"], cfg["mode"]))
        self.source_cb.set(SOURCE_LABELS.get(cfg["source"], cfg["source"]))
        self._load_curve()

    # -- periodic refresh ------------------------------------------------------------------

    def _tick(self):
        try:
            snap = self.ctl.snapshot()
        except Exception as exc:  # noqa: BLE001
            log.exception("snapshot failed")
            self.root.after(1000, self._tick)
            return

        st = snap.get("status") or {}
        probes = st.get("probe_temps") or {}
        probe_val = next(iter(probes.values()), None) if probes else None

        self.tiles["coolant"].config(text=_fmt(snap.get("source_temp"), 1))
        self.tiles["water"].config(text=_fmt(st.get("water_temp"), 1))
        self.tiles["probe"].config(text=_fmt(probe_val, 1))
        self.tiles["pump"].config(text=_fmt(st.get("pump_rpm")))

        fans = st.get("fan_rpm") or [None] * 6
        targets = snap.get("targets") or {}
        for i, ch in enumerate(("pump",) + tuple(f"fan{n}" for n in range(1, 7))):
            row = self.fan_rows[ch]
            rpm = st.get("pump_rpm") if ch == "pump" else fans[i - 1]
            row["rpm"].config(text=_fmt(rpm))
            tgt = targets.get(ch)
            row["target"].config(text="–" if tgt is None else f"{tgt:.0f} %")
            if not self._slider_drag.get(ch):
                shown = tgt if tgt is not None else row["scale"].get()
                row["scale"].set(shown)
                row["val"].config(text=f"{shown:.0f} %")

        # header
        if snap.get("connected"):
            self.conn_dot.config(fg=OK)
            fw = (snap.get("info") or {}).get("firmware")
            self.dev_label.config(text=(snap.get("description") or "connected")
                                  + (f"  ·  fw {fw}" if fw else ""))
        else:
            self.conn_dot.config(fg=ERR)
            self.dev_label.config(text="device offline — retrying…")

        # comboboxes follow config (unless user is mid-interaction is not tracked;
        # values only change when the controller changes them)
        if self.mode_cb.get() != MODE_LABELS.get(snap["mode"], snap["mode"]):
            self.mode_cb.set(MODE_LABELS.get(snap["mode"], snap["mode"]))
        if self.source_cb.get() != SOURCE_LABELS.get(snap["source"], snap["source"]):
            self.source_cb.set(SOURCE_LABELS.get(snap["source"], snap["source"]))

        # curve editor marker + chart
        self.curve_editor.marker_temp = snap.get("source_temp")
        self.curve_editor.draw()
        self.chart.set_history(snap.get("history"))

        # banner: errors/failsafe win over transient messages
        now = time.monotonic()
        if snap.get("failsafe"):
            self._show_banner("FAILSAFE: control sensor lost — fans at safe duty", ERR, 2)
        elif snap.get("command_error"):
            self._show_banner(f"Error: {snap['command_error']}", ERR, 2)
        elif snap.get("error"):
            self._show_banner(str(snap["error"]), ERR, 2)
        elif now > self._banner_until and self.banner.cget("text"):
            self.banner.config(text="")

        self.root.after(1000, self._tick)


def run_gui(cfg=None, cfg_path=None):
    """Create the window and run the tkinter main loop. Returns exit code."""
    import copy

    import tkinter as tk
    from tkinter import messagebox

    from . import config as cfgmod
    from .controller import Controller

    root = tk.Tk()
    if cfg is None:
        try:
            cfg, cfg_path = cfgmod.load(cfg_path)
        except cfgmod.ConfigError as exc:
            messagebox.showerror("Invalid config",
                                 f"{exc}\n\nStarting with default settings.")
            cfg = cfgmod.validate(copy.deepcopy(cfgmod.DEFAULT_CONFIG))
            cfg_path = cfg_path or cfgmod.CONFIG_PATH

    controller = Controller(cfg, cfg_path)
    controller.start()

    FanControlApp(root, controller)
    root.mainloop()
    controller.stop()
    return 0
