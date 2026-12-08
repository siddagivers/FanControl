"""liquidctl integration for Corsair Commander Core / ST / XT based AIO coolers.

SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import re
import time


class DeviceError(RuntimeError):
    pass


class DeviceNotFound(DeviceError):
    pass


def _import_commander():
    try:
        from liquidctl.driver.commander_core import CommanderCore
    except ImportError as exc:  # pragma: no cover
        raise DeviceError(
            "the liquidctl python package is required (pip install liquidctl >= 1.14)"
        ) from exc
    return CommanderCore


class CoolerDevice:
    """Wraps one liquidctl CommanderCore driver instance."""

    def __init__(self, match="Commander"):
        self._match = match
        self._CommanderCore = _import_commander()
        self.dev = None
        self.info = {}

    # -- connection ---------------------------------------------------------

    @classmethod
    def find(cls, match="Commander"):
        from liquidctl import find_liquidctl_devices

        commander = _import_commander()
        for dev in find_liquidctl_devices():
            if not isinstance(dev, commander):
                continue
            if match and match.lower() not in dev.description.lower():
                continue
            inst = cls(match="")
            inst.dev = dev
            return inst
        raise DeviceNotFound(
            f"no Corsair cooler controller matching '{match}' found "
            "(is the device plugged in and is liquidctl up to date?)"
        )

    def open(self):
        if self.dev is None:
            raise DeviceError("device not resolved; use CoolerDevice.find()")
        try:
            self.dev.connect()
        except OSError as exc:
            raise DeviceError(
                f"could not open the device ({exc}). On Linux this usually means "
                "missing permissions: run with sudo or install the udev rules "
                "(packaging/linux/99-corsair-fan-control.rules, or the .deb package)"
            ) from exc
        try:
            status = self.dev.initialize()
            self.info = self._parse_info(status)
        except Exception:
            self.close()
            raise
        return self.info

    def close(self):
        if self.dev is not None:
            try:
                self.dev.disconnect()
            except Exception:
                pass
        self.dev = None
        self.info = {}

    @property
    def description(self):
        return self.dev.description if self.dev else "not connected"

    # -- status ---------------------------------------------------------------

    def read_status(self):
        """Return parsed status: pump/fan rpm, water and probe temperatures."""
        if self.dev is None:
            raise DeviceError("device is not connected")
        raw = self.dev.get_status()
        out = {
            "ts": time.time(),
            "pump_rpm": None,
            "fan_rpm": [None] * 6,
            "water_temp": None,
            "probe_temps": {},
            "raw": [[k, v, u] for k, v, u in raw],
        }
        for key, value, _unit in raw:
            m = re.fullmatch(r"Pump speed", key)
            if m:
                out["pump_rpm"] = value
                continue
            m = re.fullmatch(r"Fan speed (\d+)", key)
            if m:
                idx = int(m.group(1)) - 1
                if 0 <= idx < 6:
                    out["fan_rpm"][idx] = value
                continue
            if key == "Water temperature":
                out["water_temp"] = value
                continue
            m = re.fullmatch(r"Temperature (\d+)", key)
            if m:
                out["probe_temps"][int(m.group(1))] = value
        return out

    # -- control ---------------------------------------------------------------

    def set_profile(self, channel, curve):
        """Push a hardware fan curve: channel in pump/fan1..6/fans."""
        if self.dev is None:
            raise DeviceError("device is not connected")
        self.dev.set_speed_profile(channel, curve.as_profile())

    def set_fixed(self, channel, duty):
        if self.dev is None:
            raise DeviceError("device is not connected")
        self.dev.set_fixed_speed(channel, int(round(duty)))

    # -- helpers ---------------------------------------------------------------

    @staticmethod
    def _parse_info(status):
        info = {
            "firmware": None,
            "has_pump": True,
            "aio_connected": None,
            "fan_ports_connected": [None] * 6,
            "water_sensor": None,
            "probe_sensors": {},
        }
        for key, value, _unit in status:
            if key == "Firmware version":
                info["firmware"] = value
            elif key == "AIO port connected":
                info["aio_connected"] = value
            elif key == "Water temperature sensor":
                info["water_sensor"] = value
            else:
                m = re.fullmatch(r"Fan port (\d+) connected", key)
                if m:
                    idx = int(m.group(1)) - 1
                    if 0 <= idx < 6:
                        info["fan_ports_connected"][idx] = value
                    continue
                m = re.fullmatch(r"Temperature sensor (\d+)", key)
                if m:
                    info["probe_sensors"][int(m.group(1))] = value
        return info
