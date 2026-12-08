"""Configuration load/save with validation.

SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import copy
import json
import os
import sys
import tempfile

from .curves import FanCurve, CurveError

FAN_CHANNELS = tuple(f"fan{i}" for i in range(1, 7))
ALL_CHANNELS = ("pump",) + FAN_CHANNELS
MODES = ("hardware", "software", "manual", "off")
SOURCES = ("water", "probe")


def config_dir():
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.join(
            os.path.expanduser("~"), "AppData", "Local"
        )
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(
            os.path.expanduser("~"), ".config"
        )
    return os.path.join(base, "corsair-fan-control")


CONFIG_PATH = os.environ.get(
    "CORSAIR_FANCTL_CONFIG", os.path.join(config_dir(), "config.json")
)

DEFAULT_CONFIG = {
    "version": 1,
    "poll_interval_s": 3.0,
    # hardware: push curves into the device (autonomous, survives app exit)
    # software: the app reads coolant temp and adjusts fan duties itself
    # manual:   only fixed duties, no automatic control
    # off:      monitor only, never write
    "mode": "hardware",
    "source": "water",  # what the curves follow: water (coolant) | probe
    "hysteresis_pct": 2.0,
    "min_write_interval_s": 10.0,
    "failsafe_duty": 100,
    "stale_reads": 5,
    "minimize_on_close": False,
    "start_with_windows": False,
    # default curve used by every fan channel without its own (coolant degC -> duty %)
    "default_curve": [[30, 25], [40, 45], [50, 65], [60, 80], [70, 100]],
    # per channel: {"duty": <fixed %>} or {"curve": [[t, d], ...]} or {} (default curve)
    "channels": {
        "pump": {"duty": 100},
        "fan1": {},
        "fan2": {},
        "fan3": {},
        "fan4": {},
        "fan5": {},
        "fan6": {},
    },
}


class ConfigError(ValueError):
    pass


def _deep_merge(base, override):
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def validate(cfg):
    if cfg["mode"] not in MODES:
        raise ConfigError(f"mode must be one of {MODES}")
    if cfg["source"] not in SOURCES:
        raise ConfigError(f"source must be one of {SOURCES}")
    if not 0.5 <= float(cfg["poll_interval_s"]) <= 60:
        raise ConfigError("poll_interval_s must be between 0.5 and 60")
    if not 0 <= float(cfg["hysteresis_pct"]) <= 50:
        raise ConfigError("hysteresis_pct must be between 0 and 50")
    if not 0 <= float(cfg["min_write_interval_s"]) <= 3600:
        raise ConfigError("min_write_interval_s out of range")
    if not 0 <= int(cfg["failsafe_duty"]) <= 100:
        raise ConfigError("failsafe_duty must be 0..100")

    FanCurve(cfg["default_curve"])  # raises CurveError when invalid

    channels = cfg.get("channels") or {}
    for ch in ALL_CHANNELS:
        c = channels.get(ch) or {}
        if "duty" in c and c["duty"] is not None:
            d = float(c["duty"])
            if not 0 <= d <= 100:
                raise ConfigError(f"{ch}: duty must be 0..100")
            c["duty"] = int(round(d))
        if "curve" in c and c["curve"] is not None:
            FanCurve(c["curve"])
        channels[ch] = c
    cfg["channels"] = channels
    return cfg


def load(path=None):
    path = path or CONFIG_PATH
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            user_cfg = json.load(fh)
    except FileNotFoundError:
        return validate(cfg), path
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path}: invalid JSON: {exc}") from exc

    if not isinstance(user_cfg, dict):
        raise ConfigError(f"{path}: top level must be a JSON object")
    cfg = _deep_merge(cfg, user_cfg)
    try:
        return validate(cfg), path
    except CurveError as exc:
        raise ConfigError(str(exc)) from exc


def save(cfg, path=None):
    path = path or CONFIG_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".config.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, indent=2)
            fh.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass
    return path


def channel_curve(cfg, channel):
    """FanCurve for a channel: its own curve, else the default curve."""
    c = (cfg.get("channels") or {}).get(channel) or {}
    pts = c.get("curve") or cfg["default_curve"]
    return FanCurve(pts)


def channel_fixed(cfg, channel):
    """Fixed duty for a channel, or None when it follows a curve."""
    c = (cfg.get("channels") or {}).get(channel) or {}
    duty = c.get("duty")
    return None if duty is None else float(duty)
