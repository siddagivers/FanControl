"""Unit tests for curve math and write gating.

Run: python3 -m unittest discover -s tests   (from the project root)

SPDX-License-Identifier: GPL-3.0-or-later
"""

import sys
import os
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from corsair_fanctl.curves import CurveError, FanCurve, WriteGate  # noqa: E402


class TestFanCurve(unittest.TestCase):
    def test_interpolation_midpoints(self):
        c = FanCurve([[30, 20], [40, 60]])
        self.assertEqual(c.duty_at(30), 20)
        self.assertEqual(c.duty_at(40), 60)
        self.assertEqual(c.duty_at(35), 40)
        self.assertEqual(c.duty_at(37.5), 50)

    def test_clamping(self):
        c = FanCurve([[30, 20], [40, 60]])
        self.assertEqual(c.duty_at(10), 20)
        self.assertEqual(c.duty_at(90), 60)

    def test_unsorted_input_sorted(self):
        c = FanCurve([[50, 80], [30, 20], [40, 60]])
        self.assertEqual(c.points[0], (30.0, 20.0))
        self.assertEqual(c.duty_at(45), 70)

    def test_as_profile_integers(self):
        c = FanCurve([[30.4, 25.6], [70, 100]])
        self.assertEqual(c.as_profile(), [(30, 26), (70, 100)])

    def test_too_few_points(self):
        with self.assertRaises(CurveError):
            FanCurve([[30, 50]])
        with self.assertRaises(CurveError):
            FanCurve([])

    def test_too_many_points(self):
        with self.assertRaises(CurveError):
            FanCurve([[i, i] for i in range(20, 30)])  # 10 points > 7

    def test_duplicate_temperatures_rejected(self):
        with self.assertRaises(CurveError):
            FanCurve([[30, 20], [30, 50]])

    def test_out_of_range_rejected(self):
        with self.assertRaises(CurveError):
            FanCurve([[30, 120]])
        with self.assertRaises(CurveError):
            FanCurve([[30, -5]])
        with self.assertRaises(CurveError):
            FanCurve([[200, 50]])

    def test_garbage_rejected(self):
        with self.assertRaises(CurveError):
            FanCurve([[30, "abc"]])
        with self.assertRaises(CurveError):
            FanCurve([[30]])


class Clock:
    def __init__(self):
        self.t = 0.0

    def monotonic(self):
        return self.t

    def advance(self, dt):
        self.t += dt


class TestWriteGate(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.gate = WriteGate(hysteresis_pct=2.0, min_interval_s=10.0, clock=self.clock.monotonic)

    def test_first_write_always_allowed(self):
        self.assertTrue(self.gate.should_write("fan1", 50))

    def test_small_delta_blocked(self):
        self.gate.should_write("fan1", 50)
        self.clock.advance(60)
        self.assertFalse(self.gate.should_write("fan1", 51))  # delta < hysteresis

    def test_large_delta_allowed_after_interval(self):
        self.gate.should_write("fan1", 50)
        self.clock.advance(5)
        self.assertFalse(self.gate.should_write("fan1", 60))  # too soon
        self.clock.advance(6)
        self.assertTrue(self.gate.should_write("fan1", 60))  # interval passed

    def test_channels_independent(self):
        self.gate.should_write("fan1", 50)
        self.assertTrue(self.gate.should_write("fan2", 50))

    def test_force_bypasses_gates(self):
        self.gate.should_write("fan1", 50)
        self.assertTrue(self.gate.should_write("fan1", 50, force=True))

    def test_reset(self):
        self.gate.should_write("fan1", 50)
        self.gate.reset()
        self.assertTrue(self.gate.should_write("fan1", 50))


if __name__ == "__main__":
    unittest.main()
