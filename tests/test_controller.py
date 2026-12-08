"""Controller engine tests using a fake cooler device.

SPDX-License-Identifier: GPL-3.0-or-later
"""

import copy
import sys
import os
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from corsair_fanctl import config as cfgmod  # noqa: E402
from corsair_fanctl.controller import Controller  # noqa: E402
from corsair_fanctl.curves import CurveError  # noqa: E402


class FakeDevice:
    """Mimics the CoolerDevice interface used by the Controller."""

    def __init__(self, water=45.0, pump=2000, fans=None):
        self.description = "Fake Commander Core"
        self.info = {"firmware": "1.2.3", "aio_connected": True,
                     "fan_ports_connected": [True, True, True, False, False, False]}
        self.water = water
        self.pump = pump
        self.fans = list(fans) if fans else [1000] * 6
        self.writes = []    # (channel, duty)
        self.profiles = []  # (channel, [(temp, duty), ...])
        self.connected = False
        self.broken = False

    def open(self):
        if self.broken:
            raise OSError("device gone")
        self.connected = True
        return self.info

    def close(self):
        self.connected = False

    def read_status(self):
        if self.broken:
            raise OSError("device gone")
        return {
            "ts": 0.0,
            "pump_rpm": self.pump,
            "fan_rpm": list(self.fans),
            "water_temp": self.water,
            "probe_temps": {},
            "raw": [],
        }

    def set_profile(self, channel, curve):
        self.profiles.append((channel, curve.as_profile()))

    def set_fixed(self, channel, duty):
        self.writes.append((channel, int(round(duty))))

    # helpers
    def fixed_writes_for(self, channel):
        return [d for ch, d in self.writes if ch == channel]

    def clear_writes(self):
        self.writes.clear()


def make_cfg(**overrides):
    cfg = copy.deepcopy(cfgmod.DEFAULT_CONFIG)
    cfg.update(overrides)
    return cfgmod.validate(cfg)


def make_controller(dev, **cfg_overrides):
    cfg = make_cfg(**cfg_overrides)
    return Controller(cfg, cfg_path=None, device_factory=lambda: dev)


class TestHardwareMode(unittest.TestCase):
    def test_applies_profiles_and_pump(self):
        dev = FakeDevice()
        ctl = make_controller(dev, mode="hardware")
        ctl.step_once()
        self.assertTrue(dev.connected)
        self.assertEqual(dev.fixed_writes_for("pump"), [100])
        fan_channels = [ch for ch, _ in dev.profiles]
        self.assertEqual(fan_channels, [f"fan{i}" for i in range(1, 7)])
        # default curve pushed as-is
        self.assertEqual(dev.profiles[0][1], [(30, 25), (40, 45), (50, 65), (60, 80), (70, 100)])
        snap = ctl.snapshot()
        self.assertTrue(snap["connected"])
        self.assertEqual(snap["status"]["water_temp"], 45.0)
        self.assertEqual(len(snap["history"]), 1)


class TestSoftwareMode(unittest.TestCase):
    def test_curve_control_with_hysteresis(self):
        dev = FakeDevice(water=50.0)
        ctl = make_controller(dev, mode="software", min_write_interval_s=0)
        ctl.step_once()
        # default curve at 50 °C -> 65 %
        self.assertEqual(dev.fixed_writes_for("fan1"), [65])
        self.assertEqual(dev.fixed_writes_for("fan6"), [65])
        self.assertEqual(dev.fixed_writes_for("pump"), [100])

        # tiny temperature change must NOT trigger a write (hysteresis 2 %)
        dev.clear_writes()
        dev.water = 50.5
        ctl.step_once()
        self.assertEqual(dev.writes, [])

        # big change does
        dev.clear_writes()
        dev.water = 70.0
        ctl.step_once()
        self.assertEqual(dev.fixed_writes_for("fan1"), [100])

    def test_fixed_channel_overrides_curve(self):
        dev = FakeDevice(water=50.0)
        ctl = make_controller(dev, mode="software", min_write_interval_s=0)
        ctl.step_once()
        ctl.command("set_fixed", "fan2", 77)
        dev.clear_writes()
        dev.water = 70.0
        ctl.step_once()
        # fan2 stays at its fixed duty; other fans follow the curve
        self.assertEqual(dev.fixed_writes_for("fan2"), [])
        self.assertEqual(dev.fixed_writes_for("fan1"), [100])
        self.assertEqual(ctl.cfg["channels"]["fan2"]["duty"], 77)

    def test_failsafe_on_lost_sensor(self):
        dev = FakeDevice(water=None)
        ctl = make_controller(dev, mode="software", stale_reads=2)
        ctl.step_once()
        self.assertEqual([w for w in dev.writes if w[0] != "pump"], [])  # no fan writes yet
        ctl.step_once()
        self.assertTrue(ctl.snapshot()["failsafe"])
        self.assertEqual(dev.fixed_writes_for("fan1"), [100])
        # recovery
        dev.water = 40.0
        dev.clear_writes()
        ctl.step_once()
        self.assertFalse(ctl.snapshot()["failsafe"])
        self.assertEqual(dev.fixed_writes_for("fan1"), [45])


class TestCommands(unittest.TestCase):
    def test_invalid_curve_rejected(self):
        dev = FakeDevice()
        ctl = make_controller(dev)
        with self.assertRaises(CurveError):
            ctl.command("set_curve", None, [[30, 20]])  # single point
        with self.assertRaises(CurveError):
            ctl.command("set_curve", None, [[30, 20], [30, 50]])  # duplicate temps

    def test_invalid_channel_rejected(self):
        dev = FakeDevice()
        ctl = make_controller(dev)
        with self.assertRaises(cfgmod.ConfigError):
            ctl.command("set_fixed", "fan9", 50)
        with self.assertRaises(cfgmod.ConfigError):
            ctl.command("set_mode", "turbo")

    def test_update_config_merge_and_validate(self):
        dev = FakeDevice()
        ctl = make_controller(dev)
        ctl.command("update_config", {"poll_interval_s": 5, "source": "probe"})
        self.assertEqual(ctl.cfg["poll_interval_s"], 5)
        self.assertEqual(ctl.cfg["source"], "probe")
        self.assertEqual(ctl.cfg["mode"], "hardware")  # untouched key kept
        with self.assertRaises(cfgmod.ConfigError):
            ctl.command("update_config", {"mode": "turbo"})

    def test_curve_command_updates_cfg_and_device(self):
        dev = FakeDevice()
        ctl = make_controller(dev, mode="hardware")
        ctl.step_once()  # connect + initial hardware apply
        dev.profiles.clear()
        ctl.command("set_curve", "fan3", [[35, 30], [65, 95]])
        self.assertEqual(dev.profiles, [("fan3", [(35, 30), (65, 95)])])
        self.assertEqual(ctl.cfg["channels"]["fan3"]["curve"], [[35.0, 30], [65, 95]])

    def test_command_error_recorded(self):
        dev = FakeDevice()
        ctl = make_controller(dev)
        try:
            ctl.command("set_mode", "turbo")
        except cfgmod.ConfigError:
            pass
        self.assertIn("turbo", ctl.snapshot()["command_error"] or "")


class TestReconnect(unittest.TestCase):
    def test_device_failure_surfaces_in_state(self):
        dev = FakeDevice()
        ctl = make_controller(dev)
        ctl.step_once()
        self.assertTrue(ctl.snapshot()["connected"])
        dev.broken = True
        with self.assertRaises(OSError):
            ctl.step_once()
        # run() would catch this and retry; simulate the engine's handling:
        ctl._drop_device()
        snap = ctl.snapshot()
        self.assertFalse(snap["connected"])

    def test_reconnect_reapplies(self):
        dev = FakeDevice()
        ctl = make_controller(dev, mode="hardware")
        ctl.step_once()
        dev.broken = True
        try:
            ctl.step_once()
        except OSError:
            pass
        ctl._drop_device()
        dev.broken = False
        ctl.step_once()  # reconnects and re-applies hardware config
        self.assertTrue(ctl.snapshot()["connected"])
        self.assertEqual(dev.fixed_writes_for("pump"), [100, 100])


if __name__ == "__main__":
    unittest.main()
