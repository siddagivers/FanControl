"""Preset fan-curve templates (iCUE-style), based on coolant temperature.

Each template is a list of [temp_c, duty_pct] points for the Commander
controller hardware (2..7 points).

SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from .curves import FanCurve

# name -> (description, points)
TEMPLATES = {
    "silent": (
        "Quietest: low fan speeds even under load",
        [[30, 20], [45, 28], [60, 40], [75, 55], [90, 70]],
    ),
    "balanced": (
        "Balanced noise/cooling (recommended daily use)",
        [[30, 25], [40, 40], [55, 58], [70, 78], [85, 100]],
    ),
    "performance": (
        "Cooling first: fans ramp early and hard",
        [[30, 35], [40, 55], [50, 72], [60, 88], [70, 100]],
    ),
    "icue-default": (
        "Approximates the stock Corsair/iCUE curve",
        [[30, 30], [40, 45], [50, 60], [60, 75], [70, 90], [80, 100]],
    ),
    "zero-rpm": (
        "Fans stop below 50 °C coolant, then ramp (hardware may keep a minimum RPM)",
        [[30, 0], [50, 0], [55, 35], [70, 70], [85, 100]],
    ),
    "max": (
        "Full speed all the time (100 %)",
        [[30, 100], [90, 100]],
    ),
}


def template_points(name):
    """Return validated points for a template name (raises KeyError/ CurveError)."""
    if name not in TEMPLATES:
        raise KeyError(f"unknown template '{name}' (choose from {', '.join(TEMPLATES)})")
    _desc, points = TEMPLATES[name]
    FanCurve(points)  # validate
    return [list(p) for p in points]


def template_names():
    return list(TEMPLATES.keys())
