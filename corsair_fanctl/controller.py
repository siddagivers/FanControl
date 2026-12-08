"""Control engine: polls the cooler, runs fan control, keeps history.

Everything runs on one background thread; the GUI/CLI interact through a
thread-safe command queue, so USB I/O is fully serialized.

SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import copy
import logging
import queue
import threading
import time
from collections import deque

from . import config as cfgmod
from .curves import FanCurve, WriteGate
from .device import CoolerDevice, DeviceError

log = logging.getLogger("corsair-fanctl")

HISTORY_MAX = 1200
RECONNECT_INTERVAL_S = 5.0


class Controller:
    def __init__(self, cfg, cfg_path=None, device_factory=None):
        self.cfg = cfg
        self.cfg_path = cfg_path
        self._factory = device_factory or (lambda: CoolerDevice.find())

        self._dev = None
        self._connected = False
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.RLock()
        self._cmds = queue.Queue()

        self.gate = WriteGate(cfg["hysteresis_pct"], cfg["min_write_interval_s"])
        self.history = deque(maxlen=HISTORY_MAX)

        self._error = None
        self._command_error = None
        self._description = None
        self._info = {}
        self._status = None
        self._source_temp = None
        self._targets = {}
        self._failsafe = False
        self._stale = 0
        self._needs_apply = False
        self._applied_fixed = set()

    # -- lifecycle -------------------------------------------------------------

    def start(self):
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self.run, name="corsair-control", daemon=True)
        self._thread.start()

    def stop(self, join_timeout=3.0):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=join_timeout)
            self._thread = None
        self._drop_device()

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def run(self):
        """Blocking control loop (GUI background thread or headless mode)."""
        log.info("control loop started (mode=%s, source=%s)", self.cfg["mode"], self.cfg["source"])
        while not self._stop.is_set():
            delay = float(self.cfg["poll_interval_s"])
            try:
                self.step_once()
            except DeviceError as exc:
                self._set_error(str(exc))
                log.warning("device error: %s", exc)
                self._drop_device()
                delay = RECONNECT_INTERVAL_S
            except Exception as exc:  # noqa: BLE001 - keep the engine alive
                self._set_error(f"{type(exc).__name__}: {exc}")
                log.exception("unexpected error in control loop")
                self._drop_device()
                delay = RECONNECT_INTERVAL_S
            self._stop.wait(delay)
        self._drop_device()
        log.info("control loop stopped")

    def _connect(self):
        dev = self._factory()
        try:
            info = dev.open()
        except Exception:
            try:
                dev.close()
            except Exception:  # noqa: BLE001
                pass
            raise
        self._dev = dev
        self._connected = True
        self._needs_apply = True
        self._applied_fixed.clear()
        self.gate.reset()
        with self._lock:
            self._error = None
            self._description = dev.description
            self._info = dict(dev.info or {})
        log.info("connected to %s (fw %s)", dev.description, (dev.info or {}).get("firmware"))

    def _drop_device(self):
        if self._dev is not None:
            try:
                self._dev.close()
            except Exception:  # noqa: BLE001
                pass
        self._dev = None
        self._connected = False
        self._needs_apply = True
        self._applied_fixed.clear()

    # -- one polling cycle ---------------------------------------------------------

    def step_once(self):
        self._drain_commands()
        if not self._connected:
            self._connect()
        status = self._dev.read_status()

        with self._lock:
            self._status = status
            self.history.append(
                {
                    "t": status.get("ts", time.time()),
                    "water": status.get("water_temp"),
                    "probe": next(iter((status.get("probe_temps") or {}).values()), None),
                    "pump": status.get("pump_rpm"),
                    "fans": list(status.get("fan_rpm") or [None] * 6),
                }
            )

        mode = self.cfg["mode"]
        if self._needs_apply and mode != "off":
            self._apply_config()
            self._needs_apply = False

        source = self._read_source_temp(status)
        with self._lock:
            self._source_temp = source

        if source is None:
            self._stale += 1
            if mode == "software" and self._stale >= int(self.cfg["stale_reads"]):
                self._failsafe_step()
        else:
            if self._failsafe:
                log.info("control source recovered; resuming curve control")
                self._failsafe = False
                self.gate.reset()
            self._stale = 0
            if mode == "software":
                self._software_control(source)

    def _read_source_temp(self, status):
        if self.cfg["source"] == "probe":
            probes = status.get("probe_temps") or {}
            return probes.get(1, probes.get(2))
        temp = status.get("water_temp")
        if temp is None:
            temp = next(iter((status.get("probe_temps") or {}).values()), None)
        return temp

    # -- control ---------------------------------------------------------------------

    def _apply_config(self):
        mode = self.cfg["mode"]
        if mode == "off" or self._dev is None:
            return
        dev = self._dev
        if mode == "hardware":
            for ch in cfgmod.ALL_CHANNELS:
                fixed = cfgmod.channel_fixed(self.cfg, ch)
                if fixed is not None:
                    dev.set_fixed(ch, fixed)
                    self._set_target(ch, fixed)
                elif ch != "pump":
                    dev.set_profile(ch, cfgmod.channel_curve(self.cfg, ch))
                else:
                    dev.set_fixed(ch, 100)  # pump without fixed duty: safe default
                    self._set_target(ch, 100)
            log.info("hardware curves applied")
        elif mode in ("software", "manual"):
            self.gate.reset()
            self._applied_fixed.clear()
            for ch in cfgmod.ALL_CHANNELS:
                fixed = cfgmod.channel_fixed(self.cfg, ch)
                if fixed is not None:
                    dev.set_fixed(ch, fixed)
                    self._set_target(ch, fixed)
                    self._applied_fixed.add(ch)
            if mode == "manual":
                log.info("manual duties applied")

    def _software_control(self, source_temp):
        dev = self._dev
        if dev is None:
            return
        for ch in cfgmod.FAN_CHANNELS:
            fixed = cfgmod.channel_fixed(self.cfg, ch)
            if fixed is not None:
                if ch not in self._applied_fixed:
                    dev.set_fixed(ch, fixed)
                    self._set_target(ch, fixed)
                    self._applied_fixed.add(ch)
                continue
            duty = cfgmod.channel_curve(self.cfg, ch).duty_at(source_temp)
            self._set_target(ch, duty)
            if self.gate.should_write(ch, duty):
                dev.set_fixed(ch, duty)
                log.debug("software control: %s -> %d %% (source %.1f C)", ch, round(duty), source_temp)

    def _failsafe_step(self):
        if self._failsafe or self._dev is None:
            return
        self._failsafe = True
        duty = int(self.cfg["failsafe_duty"])
        log.error("FAILSAFE: control source lost, forcing fans to %d %%", duty)
        try:
            for ch in cfgmod.FAN_CHANNELS:
                self._dev.set_fixed(ch, duty)
                self._set_target(ch, duty)
        except Exception as exc:  # noqa: BLE001
            log.error("failsafe write failed: %s", exc)

    def _set_target(self, channel, duty):
        with self._lock:
            self._targets[channel] = duty

    def _set_error(self, msg):
        with self._lock:
            self._error = msg

    # -- commands (queue for GUI, direct for tests/CLI) --------------------------------

    def command(self, name, *args):
        """Execute a command synchronously (controller thread or test code)."""
        executor = {
            "set_mode": self._do_set_mode,
            "set_source": self._do_set_source,
            "set_fixed": self._do_set_fixed,
            "set_curve": self._do_set_curve,
            "update_config": self._do_update_config,
            "apply": self._do_apply,
            "save_config": self._do_save_config,
        }[name]
        try:
            executor(*args)
            with self._lock:
                self._command_error = None
        except Exception as exc:  # noqa: BLE001
            with self._lock:
                self._command_error = f"{type(exc).__name__}: {exc}"
            log.warning("command %s failed: %s", name, exc)
            raise

    def _drain_commands(self):
        while True:
            try:
                name, args = self._cmds.get_nowait()
            except queue.Empty:
                return
            try:
                self.command(name, *args)
            except Exception:  # noqa: BLE001 - already recorded in _command_error
                pass

    def cmd_set_mode(self, mode):
        self._cmds.put(("set_mode", (mode,)))

    def cmd_set_source(self, source):
        self._cmds.put(("set_source", (source,)))

    def cmd_set_fixed(self, channel, duty):
        self._cmds.put(("set_fixed", (channel, duty)))

    def cmd_set_curve(self, channel, points):
        self._cmds.put(("set_curve", (channel, points)))

    def cmd_apply(self):
        self._cmds.put(("apply", ()))

    def cmd_update_config(self, payload):
        self._cmds.put(("update_config", (payload,)))

    def cmd_save_config(self):
        self._cmds.put(("save_config", ()))

    def _do_set_mode(self, mode):
        if mode not in cfgmod.MODES:
            raise cfgmod.ConfigError(f"unknown mode '{mode}'")
        self.cfg["mode"] = mode
        self.gate.reset()
        self._applied_fixed.clear()
        self._needs_apply = True
        self._persist()
        if self._connected:
            self._apply_config()
            self._needs_apply = False

    def _do_set_source(self, source):
        if source not in cfgmod.SOURCES:
            raise cfgmod.ConfigError(f"unknown source '{source}'")
        self.cfg["source"] = source
        self._stale = 0
        self._failsafe = False
        self.gate.reset()
        self._persist()

    def _do_set_fixed(self, channel, duty):
        if channel not in cfgmod.ALL_CHANNELS:
            raise cfgmod.ConfigError(f"unknown channel '{channel}'")
        duty = float(duty)
        if not 0 <= duty <= 100:
            raise cfgmod.ConfigError("duty must be 0..100")
        ch_cfg = self.cfg["channels"].setdefault(channel, {})
        ch_cfg["duty"] = int(round(duty))
        ch_cfg.pop("curve", None)
        if self._connected:
            self._dev.set_fixed(channel, duty)
            self._applied_fixed.add(channel)
        self._set_target(channel, duty)
        self._persist()

    def _do_set_curve(self, channel, points):
        curve = FanCurve(points)  # validates; raises CurveError
        if channel in (None, "", "__default__"):
            self.cfg["default_curve"] = [list(p) for p in curve.points]
            affected = [ch for ch in cfgmod.FAN_CHANNELS if cfgmod.channel_fixed(self.cfg, ch) is None]
        else:
            if channel not in cfgmod.ALL_CHANNELS:
                raise cfgmod.ConfigError(f"unknown channel '{channel}'")
            ch_cfg = self.cfg["channels"].setdefault(channel, {})
            ch_cfg["curve"] = [list(p) for p in curve.points]
            ch_cfg.pop("duty", None)
            self._applied_fixed.discard(channel)
            affected = [channel]
        self.gate.reset()
        if self._connected and self.cfg["mode"] == "hardware":
            for ch in affected:
                if cfgmod.channel_fixed(self.cfg, ch) is None:
                    self._dev.set_profile(ch, cfgmod.channel_curve(self.cfg, ch))
        self._persist()

    def _do_update_config(self, payload):
        merged = cfgmod._deep_merge(self.cfg, payload)
        cfgmod.validate(merged)
        self.cfg.clear()
        self.cfg.update(merged)
        self.gate = WriteGate(self.cfg["hysteresis_pct"], self.cfg["min_write_interval_s"])
        self._needs_apply = True
        self._persist()
        if self._connected:
            self._apply_config()
            self._needs_apply = False

    def _do_apply(self):
        self._needs_apply = False
        self._apply_config()

    def _do_save_config(self):
        self._persist()

    def _persist(self):
        if not self.cfg_path:
            return
        try:
            cfgmod.save(self.cfg, self.cfg_path)
        except OSError as exc:
            log.warning("could not save config: %s", exc)

    # -- state snapshot for the UI --------------------------------------------------------

    def snapshot(self):
        with self._lock:
            return {
                "connected": self._connected,
                "error": self._error,
                "command_error": self._command_error,
                "description": self._description,
                "info": copy.deepcopy(self._info),
                "status": copy.deepcopy(self._status),
                "source_temp": self._source_temp,
                "mode": self.cfg["mode"],
                "source": self.cfg["source"],
                "targets": dict(self._targets),
                "failsafe": self._failsafe,
                "history": list(self.history)[-600:],
                "config": copy.deepcopy(self.cfg),
            }
