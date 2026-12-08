"""Tkinter canvas widgets: interactive fan-curve editor and history chart.

SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import tkinter as tk

BG = "#0e131f"
PANEL = "#161d2d"
LINE = "#2a3550"
TEXT = "#e7edf7"
MUTED = "#8b98b3"
ACCENT = "#4fc3f7"
OK = "#4caf7d"
WARN = "#e6a23c"

T_MIN, T_MAX = 20.0, 90.0
MAX_POINTS = 7
MARGIN = {"l": 40, "r": 12, "t": 12, "b": 26}


class CurveEditor(tk.Canvas):
    """Drag-and-drop temperature->duty curve editor.

    Events: drag points, double-click empty space to add, double-click a
    point to remove (min 2, max 7 points).
    """

    def __init__(self, parent, on_change=None, **kw):
        super().__init__(parent, bg=PANEL, highlightthickness=0, **kw)
        self.points = [[30, 25], [70, 100]]
        self.marker_temp = None
        self._drag = -1
        self.on_change = on_change  # called after user edits (points may be dirty)
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._drag_move)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Double-Button-1>", self._dblclick)

    # -- geometry ----------------------------------------------------------------

    def _geom(self):
        w = max(self.winfo_width(), 220)
        h = max(self.winfo_height(), 160)
        iw = w - MARGIN["l"] - MARGIN["r"]
        ih = h - MARGIN["t"] - MARGIN["b"]
        return w, h, iw, ih

    def to_px(self, temp, duty):
        w, h, iw, ih = self._geom()
        x = MARGIN["l"] + ((temp - T_MIN) / (T_MAX - T_MIN)) * iw
        y = MARGIN["t"] + (1 - duty / 100.0) * ih
        return x, y

    def to_data(self, px, py):
        _w, _h, iw, ih = self._geom()
        temp = T_MIN + ((px - MARGIN["l"]) / iw) * (T_MAX - T_MIN)
        duty = (1 - (py - MARGIN["t"]) / ih) * 100.0
        temp = round(min(max(temp, T_MIN), T_MAX) * 2) / 2
        duty = int(round(min(max(duty, 0), 100)))
        return temp, duty

    def _hit(self, px, py):
        for i, (t, d) in enumerate(self.points):
            x, y = self.to_px(t, d)
            if (x - px) ** 2 + (y - py) ** 2 <= 144:
                return i
        return -1

    # -- events ---------------------------------------------------------------------

    def _press(self, ev):
        self._drag = self._hit(ev.x, ev.y)

    def _drag_move(self, ev):
        if self._drag < 0:
            return
        temp, duty = self.to_data(ev.x, ev.y)
        self.points[self._drag] = [temp, duty]
        self.points.sort(key=lambda p: p[0])
        self._drag = next(
            (i for i, p in enumerate(self.points) if p[0] == temp and p[1] == duty), -1
        )
        if self.on_change:
            self.on_change()
        self.draw()

    def _release(self, _ev):
        self._drag = -1

    def _dblclick(self, ev):
        idx = self._hit(ev.x, ev.y)
        if idx >= 0:
            if len(self.points) > 2:
                self.points.pop(idx)
        elif len(self.points) < MAX_POINTS:
            temp, duty = self.to_data(ev.x, ev.y)
            self.points.append([temp, duty])
            self.points.sort(key=lambda p: p[0])
        else:
            return
        if self.on_change:
            self.on_change()
        self.draw()

    def add_point(self):
        if len(self.points) >= MAX_POINTS:
            return False
        last = self.points[-1]
        self.points.append([min(last[0] + 5, T_MAX), min(last[1] + 10, 100)])
        self.points.sort(key=lambda p: p[0])
        if self.on_change:
            self.on_change()
        self.draw()
        return True

    def set_points(self, points):
        self.points = [[float(p[0]), int(p[1])] for p in points]
        self.points.sort(key=lambda p: p[0])
        self.draw()

    # -- drawing -----------------------------------------------------------------------

    def draw(self):
        self.delete("all")
        w, h, _iw, _ih = self._geom()

        for t in range(int(T_MIN), int(T_MAX) + 1, 10):
            x, _ = self.to_px(t, 0)
            _, y1 = self.to_px(t, 100)
            self.create_line(x, MARGIN["t"], x, h - MARGIN["b"], fill=LINE)
            self.create_text(x, h - MARGIN["b"] + 12, text=f"{t}°C",
                             fill=MUTED, font=("Segoe UI", 8))
        for d in range(0, 101, 25):
            _, y = self.to_px(0, d)
            self.create_line(MARGIN["l"], y, w - MARGIN["r"], y, fill=LINE)
            self.create_text(MARGIN["l"] - 6, y, text=f"{d}%", fill=MUTED,
                             anchor="e", font=("Segoe UI", 8))

        if len(self.points) >= 2:
            flat = []
            for p in self.points:
                x, y = self.to_px(p[0], p[1])
                flat.extend((x, y))
            self.create_line(*flat, fill=ACCENT, width=2)

        if self.marker_temp is not None and T_MIN <= self.marker_temp <= T_MAX:
            x, _ = self.to_px(self.marker_temp, 0)
            _, y1 = self.to_px(self.marker_temp, 100)
            self.create_line(x, MARGIN["t"], x, y1, fill=WARN, dash=(4, 4))
            self.create_text(x + 4, MARGIN["t"] + 8, text=f"{self.marker_temp:.0f}°C",
                             fill=WARN, anchor="w", font=("Segoe UI", 8, "bold"))

        for i, p in enumerate(self.points):
            x, y = self.to_px(p[0], p[1])
            r = 7 if i == self._drag else 5
            self.create_oval(x - r, y - r, x + r, y + r,
                             fill="#ffffff" if i == self._drag else ACCENT,
                             outline=BG, width=2)


class HistoryChart(tk.Canvas):
    """Coolant temperature + pump/fan RPM over time."""

    HEIGHT = 180
    SERIES = (
        ("water", "coolant", ACCENT, "T"),
        ("probe", "probe", "#e6d44c", "T"),
        ("pump", "pump", OK, "R"),
        ("fan0", "fan1", "#7f9cf5", "R"),
        ("fan1", "fan2", "#b794f4", "R"),
        ("fan2", "fan3", "#f687b3", "R"),
    )

    def __init__(self, parent, **kw):
        super().__init__(parent, bg=PANEL, highlightthickness=0,
                         height=self.HEIGHT, **kw)
        self.history = []
        self.bind("<Configure>", lambda e: self.draw())

    def set_history(self, history):
        self.history = history or []
        self.draw()

    def draw(self):
        self.delete("all")
        w = max(self.winfo_width(), 240)
        h = self.HEIGHT
        pad = {"l": 42, "r": 48, "t": 8, "b": 20}
        iw = w - pad["l"] - pad["r"]
        ih = h - pad["t"] - pad["b"]

        hist = self.history[-360:]
        if len(hist) < 2:
            self.create_text(w // 2, h // 2, text="collecting history…",
                             fill=MUTED, font=("Segoe UI", 10))
            return

        temps, rpms = [], []
        for s in hist:
            for key in ("water", "probe"):
                if s.get(key) is not None:
                    temps.append(s[key])
            if s.get("pump") is not None:
                rpms.append(s["pump"])
            for f in (s.get("fans") or [])[:3]:
                if f is not None:
                    rpms.append(f)

        t_min = min(temps) if temps else 20
        t_max = max(temps) if temps else 60
        pad_t = max(3.0, (t_max - t_min) * 0.15)
        t_min -= pad_t
        t_max += pad_t
        r_max = max(1000, *rpms) * 1.1 if rpms else 3000

        def x(i):
            return pad["l"] + (i / (len(hist) - 1)) * iw

        def y_t(t):
            return pad["t"] + ih - ((t - t_min) / (t_max - t_min)) * ih

        def y_r(r):
            return pad["t"] + ih - (r / r_max) * ih

        for g in range(5):
            y = pad["t"] + (g / 4) * ih
            self.create_line(pad["l"], y, w - pad["r"], y, fill=LINE)
            self.create_text(8, y, text=f"{t_max - (g / 4) * (t_max - t_min):.0f}°",
                             fill=MUTED, anchor="w", font=("Segoe UI", 8))
            self.create_text(w - pad["r"] + 6, y,
                             text=f"{r_max - (g / 4) * r_max:.0f}",
                             fill=MUTED, anchor="w", font=("Segoe UI", 8))

        lx = pad["l"]
        for key, label, color, axis in self.SERIES:
            pts = []
            for i, s in enumerate(hist):
                if key.startswith("fan"):
                    v = (s.get("fans") or [None] * 6)[int(key[3])]
                else:
                    v = s.get(key)
                if v is None:
                    continue
                pts.append((x(i), y_t(v) if axis == "T" else y_r(v), v))
            if len(pts) >= 2:
                flat = []
                for px, py, _v in pts:
                    flat.extend((px, py))
                self.create_line(*flat, fill=color, width=1.6 if axis == "T" else 1.2)
            last_v = pts[-1][2] if pts else None
            text = f"{label} {last_v:.0f}" if last_v is not None else label
            self.create_text(lx, h - 8, text=text, fill=color, anchor="w",
                             font=("Segoe UI", 8, "bold"))
            lx += 8 + 7 * len(text)
