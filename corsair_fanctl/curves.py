"""Fan curve model, interpolation and write-hysteresis.

SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import time

MIN_POINTS = 2
MAX_POINTS = 7  # Commander Core hardware limit


class CurveError(ValueError):
    pass


class FanCurve:
    """A temperature -> duty (%) curve, linearly interpolated between points."""

    def __init__(self, points):
        pts = []
        for p in points:
            try:
                temp, duty = float(p[0]), float(p[1])
            except (TypeError, ValueError, IndexError):
                raise CurveError(f"invalid curve point: {p!r}")
            if not 0 <= temp <= 120:
                raise CurveError(f"curve temperature out of range 0..120: {temp}")
            if not 0 <= duty <= 100:
                raise CurveError(f"curve duty out of range 0..100: {duty}")
            pts.append((temp, duty))

        if len(pts) < MIN_POINTS:
            raise CurveError(f"a curve needs at least {MIN_POINTS} points")
        if len(pts) > MAX_POINTS:
            raise CurveError(f"a curve may have at most {MAX_POINTS} points")

        pts.sort(key=lambda p: p[0])
        for a, b in zip(pts, pts[1:]):
            if a[0] == b[0]:
                raise CurveError("curve points must have distinct temperatures")
        self.points = pts

    def duty_at(self, temp):
        """Interpolated duty for `temp` (deg C), clamped at both ends."""
        pts = self.points
        if temp <= pts[0][0]:
            return pts[0][1]
        if temp >= pts[-1][0]:
            return pts[-1][1]
        for (t0, d0), (t1, d1) in zip(pts, pts[1:]):
            if t0 <= temp <= t1:
                frac = (temp - t0) / (t1 - t0)
                return d0 + frac * (d1 - d0)
        return pts[-1][1]  # unreachable, kept for safety

    def as_profile(self):
        """Integer (temp, duty) pairs for liquidctl set_speed_profile."""
        return [(int(round(t)), int(round(d))) for t, d in self.points]

    def __eq__(self, other):
        return isinstance(other, FanCurve) and self.points == other.points

    def __repr__(self):
        return f"FanCurve({self.points!r})"


class WriteGate:
    """Rate-limits device writes: minimum duty delta and minimum interval.

    The Commander Core flashes its LEDs on every write, so we only push a new
    duty when it actually changed meaningfully and not too recently.
    """

    def __init__(self, hysteresis_pct=2.0, min_interval_s=10.0, clock=time.monotonic):
        self.hysteresis_pct = float(hysteresis_pct)
        self.min_interval_s = float(min_interval_s)
        self._clock = clock
        self._last_duty = {}
        self._last_write = {}

    def reset(self):
        self._last_duty.clear()
        self._last_write.clear()

    def should_write(self, channel, duty, force=False):
        now = self._clock()
        last_duty = self._last_duty.get(channel)
        last_write = self._last_write.get(channel)

        changed = last_duty is None or abs(duty - last_duty) >= self.hysteresis_pct
        aged = last_write is None or (now - last_write) >= self.min_interval_s

        if force:
            changed, aged = True, True
        if changed and aged:
            self._last_duty[channel] = duty
            self._last_write[channel] = now
            return True
        return False
