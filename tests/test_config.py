"""Unit tests for config loading/merging/validation.

SPDX-License-Identifier: GPL-3.0-or-later
"""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from corsair_fanctl import config as cfgmod  # noqa: E402
from corsair_fanctl.curves import CurveError  # noqa: E402


class TestConfig(unittest.TestCase):
    def test_defaults_valid(self):
        cfg, _ = cfgmod.load("/nonexistent/config.json")
        self.assertEqual(cfg["mode"], "hardware")
        self.assertIn("fan1", cfg["channels"])
        self.assertEqual(cfgmod.channel_fixed(cfg, "pump"), 100.0)
        self.assertIsNone(cfgmod.channel_fixed(cfg, "fan1"))

    def test_user_config_merged(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "config.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"mode": "software", "channels": {"fan2": {"duty": 77}}}, fh)
            cfg, _ = cfgmod.load(path)
            self.assertEqual(cfg["mode"], "software")
            self.assertEqual(cfg["poll_interval_s"], 3.0)  # default kept
            self.assertEqual(cfgmod.channel_fixed(cfg, "fan2"), 77.0)
            self.assertEqual(cfg["channels"]["fan1"], {})  # other defaults kept

    def test_save_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "sub", "config.json")
            cfg, _ = cfgmod.load("/nonexistent.json")
            cfg["mode"] = "manual"
            cfgmod.save(cfg, path)
            cfg2, _ = cfgmod.load(path)
            self.assertEqual(cfg2["mode"], "manual")

    def test_invalid_mode_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "config.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"mode": "turbo"}, fh)
            with self.assertRaises(cfgmod.ConfigError):
                cfgmod.load(path)

    def test_invalid_curve_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "config.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"default_curve": [[30, 25]]}, fh)  # 1 point < 2
            with self.assertRaises((cfgmod.ConfigError, CurveError)):
                cfgmod.load(path)

    def test_channel_curve_override(self):
        cfg, _ = cfgmod.load("/nonexistent.json")
        cfg["channels"]["fan1"]["curve"] = [[35, 30], [60, 90]]
        curve = cfgmod.channel_curve(cfg, "fan1")
        self.assertEqual(curve.duty_at(60), 90)
        # fan2 still uses the default curve
        self.assertNotEqual(cfgmod.channel_curve(cfg, "fan2").points, curve.points)

    def test_invalid_json_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "config.json")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("{not json")
            with self.assertRaises(cfgmod.ConfigError):
                cfgmod.load(path)


if __name__ == "__main__":
    unittest.main()
