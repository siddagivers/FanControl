# Corsair Fan Control

**Free, open-source replacement for Corsair iCUE** — temperature monitoring and
fan control for Corsair AIO liquid coolers that connect through a
**Commander Core / Commander Core XT / Commander ST** controller:

- iCUE **H170i ELITE / ELITE CAPELLIX / ELITE XT** (this app's target)
- H150i / H115i / H100i ELITE (CAPELLIX)
- Commander Core / Core XT / ST fan controllers

Single Windows 10/11 executable. No accounts, no telemetry, no bloat.
**GPL-3.0.** Device communication via [liquidctl](https://github.com/liquidctl/liquidctl)
(also GPL-3.0) using the standard Windows HID driver — no Zadig, no driver swaps.

## Features

- **All sensors, all fans**: coolant (water) temperature, probe sensor(s),
  pump RPM and all 6 fan-port RPMs, live.
- **Fan control based on coolant temperature**, iCUE-style:
  - **Hardware mode** *(default)* — your curve is pushed into the controller
    itself; the fans follow the coolant temperature **autonomously**, even with
    the app closed.
  - **Software mode** — the app reads the coolant temperature and adjusts fan
    duties itself (with hysteresis + write rate-limiting).
  - **Manual** — fixed duty per channel (sliders).
  - **Monitor only** — never writes anything.
- **Fan templates** (presets): `silent`, `balanced`, `performance`,
  `icue-default`, `zero-rpm`, `max` — one click in the GUI or one CLI command.
- **Drag-and-drop curve editor** (2–7 points per channel, per-fan or shared
  default curve), with your current operating temperature marked on it.
- **Settings dialog**: poll interval, hysteresis, write rate-limit, failsafe
  duty, pump duty, minimize-on-close, **start with Windows**.
- **Failsafe**: if the control sensor is lost in software mode, fans are forced
  to a safe duty (default 100%).
- **History chart**: coolant temperature + pump/fan RPM over time.
- **Console tools** for scripting: `status`, `apply`, `template`, `fan`, ...

## Get the executable

**Ready-made binaries:** [GitHub Releases](https://github.com/siddagivers/FanControl/releases)
— `CorsairFanControl.exe` + `corsair-fanctl-cli.exe` (Windows),
`corsair-fan-control_*_all.deb` (Debian/Ubuntu package), and standalone
`CorsairFanControl-linux-x64` / `corsair-fanctl-cli-linux-x64` binaries
(nothing to install), plus `SHA256SUMS.txt`.

### Option A — download from GitHub Actions (no Python needed)

1. Fork/push this repo to GitHub (the bundled workflow builds automatically).
2. Open the **Actions** tab → latest "Build Windows exe" run → download the
   **CorsairFanControl-windows-x64** artifact.
3. Unzip and run `CorsairFanControl.exe`.

### Option B — build on your Windows PC

Install [Python 3.10+](https://www.python.org/downloads/) (tick *Add python.exe
to PATH*), then in this folder:

```bat
build_windows.bat
```

Result: `dist\CorsairFanControl.exe` (GUI) and `dist\corsair-fanctl-cli.exe`
(console tools).

### Option C — run from source

```bat
pip install "liquidctl>=1.14"
python -m corsair_fanctl            :: opens the GUI
```

### Option D — Debian / Ubuntu package (.deb)

```bash
sudo apt install ./corsair-fan-control_1.1.0_all.deb
corsair-fanctl                      # launches the GUI
```

The package installs to `/opt/corsair-fan-control`, adds the `corsair-fanctl`
command, a desktop entry + icon, and the **udev rules** for the Commander Core
USB device (so no root is needed at runtime). Dependencies (`python3`,
`python3-tk`, `liquidctl >= 1.14`) are resolved by apt.

Build it yourself from a checkout (no root needed):

```bash
./build_deb.sh            # -> dist/corsair-fan-control_1.1.0_all.deb
```

**Standalone Linux binary (no install):** download `CorsairFanControl-linux-x64`
(from Releases), `chmod +x` and run. For non-root USB access install the udev
rules once: `sudo cp packaging/linux/99-corsair-fan-control.rules
/etc/udev/rules.d/ && sudo udevadm control --reload`.

## First run

1. Plug the cooler's USB cable into the motherboard (the Commander Core/ST
   inside the PC enumerates as a standard HID device).
2. **Close Corsair iCUE** (and stop its services) — two programs cannot drive
   the same controller at once.
3. Double-click `CorsairFanControl.exe`. The green dot means "connected".
4. Pick a **template** (e.g. `balanced`) or edit the **curve**, choose a
   channel (`default` = all curve-driven fans, or `fan1`...`fan6`, `pump`),
   press **Save curve**. In hardware mode it is written to the controller
   immediately and keeps running without the app.

Optional: tick **Start with Windows** in Settings so curves are re-applied at
login (the controller loses its curve when the PC is power-cycled).

## The GUI

| Area | What it does |
|---|---|
| Header | connection dot, device + firmware, **Mode**, **Source**, **Apply now**, **Settings** |
| Tiles | coolant (control source), water temp, probe, pump RPM |
| Fans & pump | RPM + current target per channel; **drag a slider to override** that channel with a fixed duty |
| Fan curve & templates | channel selector, **template presets**, drag-and-drop curve editor, **+ Point**, **Save curve** |
| History | coolant °C and RPM over the last ~30 min |

Slider override note: dragging a slider switches that channel to a fixed duty
(permanent until you save a curve for it again — select the channel and press
**Save curve**).

## Console tools

`corsair-fanctl-cli.exe` (or `python -m corsair_fanctl ...` from source):

```bat
corsair-fanctl-cli.exe list                        :: detected devices
corsair-fanctl-cli.exe status                      :: all temps + RPMs once
corsair-fanctl-cli.exe status --json               :: machine-readable
corsair-fanctl-cli.exe template list               :: show all templates
corsair-fanctl-cli.exe template apply performance  :: set default curve from template
corsair-fanctl-cli.exe template apply silent --channel fan2 --push
corsair-fanctl-cli.exe curve set "30,25 45,50 60,80 70,100"
corsair-fanctl-cli.exe fan pump 100                :: fixed duty, one shot
corsair-fanctl-cli.exe mode software               :: change control mode
corsair-fanctl-cli.exe apply                       ;; push config to device
corsair-fanctl-cli.exe daemon                      ;; headless control loop
```

## Control modes

| mode | who runs the curve | notes |
|---|---|---|
| `hardware` | the cooler's controller | most robust; re-applied on app start; coolant-based |
| `software` | this app | needs the app running; allows probe as source |
| `manual` | you (sliders/CLI) | fixed duties only |
| `off` | nobody | pure monitoring |

## Templates

| name | curve (coolant °C → duty %) |
|---|---|
| `silent` | 30→20, 45→28, 60→40, 75→55, 90→70 |
| `balanced` | 30→25, 40→40, 55→58, 70→78, 85→100 |
| `performance` | 30→35, 40→55, 50→72, 60→88, 70→100 |
| `icue-default` | 30→30, 40→45, 50→60, 60→75, 70→90, 80→100 |
| `zero-rpm` | fans stop below 50 °C, then ramp |
| `max` | 100 % all the time |

## Configuration

`%LOCALAPPDATA%\corsair-fan-control\config.json` (editable in the Settings
dialog or by hand; `--config PATH` / `CORSAIR_FANCTL_CONFIG` to override):

```jsonc
{
  "mode": "hardware",          // hardware | software | manual | off
  "source": "water",           // water (coolant) | probe
  "poll_interval_s": 3,
  "hysteresis_pct": 2,         // software mode: min duty change per write
  "min_write_interval_s": 10,  // software mode: min seconds between writes
  "failsafe_duty": 100,        // software mode: duty when sensor is lost
  "stale_reads": 5,            // failed reads before failsafe kicks in
  "minimize_on_close": false,
  "default_curve": [[30, 25], [40, 45], [50, 65], [60, 80], [70, 100]],
  "channels": {
    "pump": { "duty": 100 },   // fixed pump duty (or omit for 100 %)
    "fan1": {},                // {} = follow default_curve; or {"curve": [[t,d],...]}
    "fan2": {}, "fan3": {}, "fan4": {}, "fan5": {}, "fan6": {}
  }
}
```

## Troubleshooting

- **Red dot / "device offline"** — is the USB cable connected? Is iCUE (or its
  services `Corsair Service`, `corssvc.exe`) still running? Close it and press
  **Apply now**. The app retries every 5 s automatically.
- **Fans don't react in hardware mode** — curves are applied on connect and on
  **Save curve**/**Apply now**. After a full power-off of the PC the controller
  forgets them, so use **Start with Windows**.
- **LEDs flash briefly on writes** — known Commander Core firmware behavior
  (affects liquidctl too). Hardware mode writes only on changes; software mode
  is rate-limited via `hysteresis_pct` / `min_write_interval_s`.
- **A fan shows 0 rpm** — nothing is plugged into that port (normal for fans
  4–6 on most bundles).

## Development

The core (`curves`, `config`, `controller`, `device`, `templates`) is plain
Python on top of liquidctl and also runs on Linux (where the same USB device
is accessed through hidraw + udev rules from liquidctl). Tests:

```bash
python -m unittest discover -s tests -v     # 33 tests, no hardware needed
```

Layout:

```
corsair_fanctl/
  cli.py               entry point (GUI by default, subcommands for tools)
  gui.py               main window
  widgets.py           curve editor + history chart canvases
  settings_dialog.py   options dialog
  controller.py        control engine (thread, command queue, failsafe)
  device.py            liquidctl wrapper (Commander Core/ST/XT)
  curves.py            interpolation + write hysteresis
  templates.py         fan-curve presets
  config.py            JSON config with validation
  winutil.py           Windows autostart / shell helpers
packaging/             PyInstaller specs + launchers
tests/                 unit tests (fake device, no hardware required)
```

## Known limitations

- RGB lighting is not controlled (use [OpenRGB](https://openrgb.org) — also
  free/open-source).
- The pump's LCD cap, if present, is not driven.
- Windows only for the GUI exe (the liquidctl driver targets the standard HID
  path; Linux works from source).

## License

GPL-3.0-or-later — see [LICENSE](LICENSE).
