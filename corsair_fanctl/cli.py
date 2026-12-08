"""Command-line interface. Running without a subcommand opens the GUI.

SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import argparse
import json
import logging
import signal
import sys

from . import __version__
from . import config as cfgmod
from .curves import CurveError, FanCurve
from .device import CoolerDevice, DeviceError

log = logging.getLogger("corsair-fanctl")


def _setup_logging(verbose=False, quiet=False):
    level = logging.ERROR if quiet else (logging.DEBUG if verbose else logging.INFO)
    logging.basicConfig(level=level,
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
                        datefmt="%H:%M:%S")


def _parse_curve(text):
    points = []
    for chunk in text.replace(";", " ").split():
        try:
            t, d = chunk.split(",")
            points.append([float(t), float(d)])
        except ValueError:
            raise ValueError(f"invalid curve point '{chunk}' (expected temp,duty)")
    return points


def _open_device():
    dev = CoolerDevice.find()
    info = dev.open()
    return dev, info


# -- subcommands -----------------------------------------------------------------


def cmd_list(args):
    from liquidctl import find_liquidctl_devices

    found = False
    for dev in find_liquidctl_devices():
        found = True
        print(f"{dev.description}  [{dev.bus}:{dev.address}]")
    if not found:
        print("no liquidctl-supported devices found")
    return 0


def cmd_status(args):
    dev, info = _open_device()
    try:
        status = dev.read_status()
        if args.json:
            print(json.dumps({"info": info, "status": status}, indent=2, default=str))
            return 0
        print(dev.description)
        if info.get("firmware"):
            print(f"  firmware           {info['firmware']}")
        if info.get("aio_connected") is not None:
            print(f"  AIO port           {'connected' if info['aio_connected'] else 'NOT connected'}")
        for i, connected in enumerate(info.get("fan_ports_connected") or []):
            if connected is not None:
                print(f"  fan port {i + 1}         {'connected' if connected else '-'}")
        print(f"  pump speed         {status['pump_rpm']} rpm"
              if status["pump_rpm"] is not None else "  pump speed         n/a")
        for i, rpm in enumerate(status["fan_rpm"]):
            if rpm is not None:
                print(f"  fan {i + 1} speed       {rpm} rpm")
        if status["water_temp"] is not None:
            print(f"  water temperature  {status['water_temp']} °C")
        for i, t in sorted(status["probe_temps"].items()):
            print(f"  probe {i}           {t} °C")
        return 0
    finally:
        dev.close()


def cmd_apply(args):
    cfg, path = cfgmod.load(args.config)
    dev, _info = _open_device()
    try:
        from .controller import Controller

        ctl = Controller(cfg, path, device_factory=lambda: dev)
        ctl._dev = dev
        ctl._connected = True
        ctl._apply_config()
        print(f"applied config from {path} (mode={cfg['mode']})")
        return 0
    finally:
        dev.close()


def cmd_fan(args):
    dev, _info = _open_device()
    try:
        dev.set_fixed(args.channel, args.duty)
        print(f"{args.channel} -> {args.duty}%")
        return 0
    finally:
        dev.close()


def cmd_mode(args):
    cfg, path = cfgmod.load(args.config)
    if args.mode not in cfgmod.MODES:
        print(f"invalid mode '{args.mode}' (choose from {', '.join(cfgmod.MODES)})",
              file=sys.stderr)
        return 2
    cfg["mode"] = args.mode
    cfgmod.save(cfg, path)
    print(f"mode set to '{args.mode}' (saved to {path}); restart the app to take effect")
    return 0


def cmd_source(args):
    cfg, path = cfgmod.load(args.config)
    if args.source not in cfgmod.SOURCES:
        print(f"invalid source '{args.source}' (choose from {', '.join(cfgmod.SOURCES)})",
              file=sys.stderr)
        return 2
    cfg["source"] = args.source
    cfgmod.save(cfg, path)
    print(f"source set to '{args.source}' (saved to {path})")
    return 0


def cmd_curve(args):
    cfg, path = cfgmod.load(args.config)
    if args.what == "show":
        print(json.dumps({"default_curve": cfg["default_curve"],
                          "channels": cfg["channels"]}, indent=2))
        return 0
    if args.what == "set":
        points = _parse_curve(args.points)
        FanCurve(points)
        cfg["default_curve"] = points
        cfgmod.save(cfg, path)
        print(f"default curve saved to {path}")
        return 0
    if args.what == "channel":
        if not args.channel:
            print("channel required (pump, fan1..fan6)", file=sys.stderr)
            return 2
        points = _parse_curve(args.points)
        FanCurve(points)
        ch = cfg["channels"].setdefault(args.channel, {})
        ch["curve"] = points
        ch.pop("duty", None)
        cfgmod.save(cfg, path)
        print(f"{args.channel} curve saved to {path}")
        return 0
    print("usage: curve show | curve set 'T,D ...' | curve channel <ch> 'T,D ...'",
          file=sys.stderr)
    return 2


def cmd_template(args):
    from .templates import TEMPLATES, template_names, template_points

    cfg, path = cfgmod.load(args.config)
    if args.what == "list":
        for name in template_names():
            desc, points = TEMPLATES[name]
            curve = " ".join(f"{t}°C->{d}%" for t, d in points)
            print(f"{name:14s} {desc}\n{'':14s} {curve}")
        return 0

    name = args.name
    if not name:
        print("template name required for 'apply' (see 'template list')", file=sys.stderr)
        return 2
    points = template_points(name)  # raises KeyError with a helpful message
    if args.channel:
        ch = cfg["channels"].setdefault(args.channel, {})
        ch["curve"] = points
        ch.pop("duty", None)
        target = args.channel
    else:
        cfg["default_curve"] = points
        target = "default curve (all curve-driven fans)"
    cfgmod.save(cfg, path)
    print(f"template '{name}' applied to {target}; saved to {path}")
    if args.push:
        cmd_apply(args)
    return 0


def cmd_config(args):
    cfg, path = cfgmod.load(args.config)
    if args.action == "path":
        print(path)
    else:
        print(json.dumps(cfg, indent=2))
    return 0


def cmd_daemon(args):
    """Headless control loop (no GUI). Useful for servers/troubleshooting."""
    from .controller import Controller

    cfg, path = cfgmod.load(args.config)
    ctl = Controller(cfg, path)

    def _shutdown(signum, _frame):
        log.info("signal %s received, shutting down", signal.Signals(signum).name)
        ctl.stop()

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)
    ctl.run()  # blocks
    return 0


# -- parser ------------------------------------------------------------------------


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", metavar="PATH", default=argparse.SUPPRESS,
                        help="config file (default: %%LOCALAPPDATA%%\\corsair-fan-control\\config.json on Windows)")
    common.add_argument("--verbose", action="store_true", default=argparse.SUPPRESS,
                        help="debug logging")
    common.add_argument("--quiet", action="store_true", default=argparse.SUPPRESS,
                        help="errors only")

    p = argparse.ArgumentParser(
        prog="corsair-fanctl",
        description="Free, open-source fan control for Corsair AIO coolers "
                    "(Commander Core / ST / XT based, e.g. iCUE H170i ELITE). "
                    "Run without arguments to open the graphical app.",
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("--config", metavar="PATH", default=None, help=argparse.SUPPRESS)
    p.add_argument("--verbose", action="store_true", default=False, help=argparse.SUPPRESS)
    p.add_argument("--quiet", action="store_true", default=False, help=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="command")

    def add(name, **kw):
        return sub.add_parser(name, parents=[common], **kw)

    add("list", help="list supported devices").set_defaults(func=cmd_list)

    sp = add("status", help="show temperatures and fan speeds once")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_status)

    add("apply", help="apply the configured curves/duties to the device and exit"
        ).set_defaults(func=cmd_apply)

    sp = add("fan", help="set one channel to a fixed duty")
    sp.add_argument("channel", help="pump, fan1..fan6 or fans")
    sp.add_argument("duty", type=float, help="duty cycle 0..100")
    sp.set_defaults(func=cmd_fan)

    sp = add("mode", help="set control mode in the config")
    sp.add_argument("mode", help="hardware | software | manual | off")
    sp.set_defaults(func=cmd_mode)

    sp = add("source", help="set the sensor curves follow")
    sp.add_argument("source", help="water | probe")
    sp.set_defaults(func=cmd_source)

    sp = add("curve", help="show/set fan curves")
    sp.add_argument("what", choices=["show", "set", "channel"])
    sp.add_argument("points", nargs="?",
                    help="curve as 'temp,duty temp,duty ...' e.g. '30,25 45,50 60,80 70,100'")
    sp.add_argument("--channel", help="channel for 'curve channel'")
    sp.set_defaults(func=cmd_curve)

    sp = add("template", help="list/apply fan-curve templates")
    sp.add_argument("what", choices=["list", "apply"])
    sp.add_argument("name", nargs="?", help="template name (see 'template list')")
    sp.add_argument("--channel", help="apply to this channel instead of the default curve")
    sp.add_argument("--push", action="store_true",
                    help="also push to the device immediately (requires connection)")
    sp.set_defaults(func=cmd_template)

    sp = add("config", help="show the config or its path")
    sp.add_argument("action", nargs="?", default="show", choices=["show", "path"])
    sp.set_defaults(func=cmd_config)

    sp = add("daemon", help="run headless (no GUI): control loop only")
    sp.set_defaults(func=cmd_daemon)

    return p


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        # no arguments: launch the graphical app
        from .gui import run_gui

        return run_gui()

    args = build_parser().parse_args(argv)
    _setup_logging(getattr(args, "verbose", False), getattr(args, "quiet", False))
    try:
        return args.func(args)
    except (DeviceError, cfgmod.ConfigError, CurveError, ValueError, KeyError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
