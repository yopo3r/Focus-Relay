# Focus Relay

🇬🇧 English · 🇪🇸 [Español](README.es.md)

[![CI](https://github.com/yopo3r/Focus-Relay/actions/workflows/ci.yml/badge.svg)](https://github.com/yopo3r/Focus-Relay/actions/workflows/ci.yml) [![Firmware](https://github.com/yopo3r/Focus-Relay/actions/workflows/firmware.yml/badge.svg)](https://github.com/yopo3r/Focus-Relay/actions/workflows/firmware.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Repository:** [https://github.com/yopo3r/Focus-Relay](https://github.com/yopo3r/Focus-Relay) — [releases (updates)](https://github.com/yopo3r/Focus-Relay/releases) · [report a bug](https://github.com/yopo3r/Focus-Relay/issues/new?template=bug_report.yml) · [suggest an improvement](https://github.com/yopo3r/Focus-Relay/issues/new?template=feature_request.yml)

A study-timer ecosystem (Pomodoro, timer and stopwatch) made of three parts you can use together or separately. No accounts, no telemetry: everything stays on your machine (see [PRIVACY.md](PRIVACY.md) and [SECURITY.md](SECURITY.md)).

| Folder | What it is |
|---|---|
| [`desktop/`](desktop) | Desktop app (Python + tkinter, Windows and Linux): dashboard, tasks, statistics, agenda, calendar, app blocking, music and rewards. Works **without any hardware** in "App only" mode. |
| [`extension/`](extension) | Minimal Chrome/Firefox extension: blocks websites during a session, as directed by the desktop app (the app is the control center). |
| [`firmware/`](firmware) | Arduino sketch for an **ESP-01S** (or an ESP32-C3 / S3 / ESP32) with an OLED: a physical timer exposing a small JSON API on your LAN. Boards, wiring and build commands in [firmware/README.md](firmware/README.md). |

![Dashboard](docs/dashboard.png)
![Settings](docs/settings.png)

## Quick start

```bash
cd desktop
pip install -r requirements.txt     # Python 3.9+
python main.py
```

Linux: `./install_linux.sh` (Debian/Ubuntu/Mint, Fedora, Arch, openSUSE, Alpine, Void; it detects your package manager) or install your distribution's packages by hand (table in [desktop/README.md](desktop/README.md)).
Prebuilt, no-Python-needed packages and installers: `desktop/install_linux.sh`, `desktop/install_windows.bat` and the GitHub Releases workflow.
On first launch a tutorial appears; pick "App only" if you don't have the device. To block websites, load `extension/` as an unpacked extension (chrome://extensions → Developer mode) or build both packages with `python tools/build_extension.py` (Firefox: see [extension/README.md](extension/README.md)).

## Features
- Pomodoro (short/long breaks, cycles), timer and stopwatch; set the time by clicking the big number.
- Daily tasks (with weekday auto-tasks), a session dedicated to a task, time per task; pick the label/task of upcoming sessions right under the clock.
- Statistics by day/week/month/year, daily and weekly goals, streaks, shareable images, trophies and rewards (a Timer or Pomodoro work phase earns a piece from 5 min, a stopwatch from 15 min).
- Optional floating mascot, your choice of **Luci** (a firefly, the default), **Volta** (a plug with an electric arc and a charge meter) or "Brote" (a sprout): drag it anywhere, double-click it to open the app, resize it, keep it above other apps; it cheers you on, celebrates finished sessions, grows with your streak and, on right-click, **starts a session right away** (Pomodoro, Stopwatch or a 15-60 min Timer).
- Adaptive "For you" suggestions learned locally from your own history.
- Synced calendar (iCal link), suggested sessions and a 14-day agenda; your planned sessions can be exported to `.ics` (one-off, an auto-updated file, or a local subscription link for desktop calendars — no direct Google/Outlook sync).
- **Guided breaks** (a short idea during each Pomodoro break), **per-project report** (label sessions as `Project / Task`; export CSV or a printable HTML page) and optional **Do Not Disturb** while you focus (Linux Cinnamon, GNOME and XFCE; not available on Windows).
- Desktop app blocking (protected system processes, small popup instead of a notification) and website blocking (own window + extension), optionally during the stopwatch too. Each list can be a **block list** (what is listed gets closed) or an **allow list** (only what is listed can be used; for apps, only those with a visible window count).
- **Strict mode**: N confirmations (1-100) plus an optional random code to end a session early; blocking settings, the extension port and quitting the app are locked during a session.
- Tray menu that adapts to the current state; optional start with the system, optionally **showing only the mascot** (no Panel, no tray icon; quit from its menu).
- 11 languages (es, en, fr, pt, de, it, nl, ru, ja, ko, zh), 8 themes, adjustable text size, backup/restore.

## Compatibility
- **Desktop app:** Windows 10/11 and Linux (developed on Windows and Linux Mint Cinnamon; X11 — on Wayland-only sessions the app allow-list cannot see windows, does nothing and says so). Python 3.9 – 3.14 with Tk 8.6 or 9.0; CI runs 3.9, 3.12 and 3.14.
- **Extension:** Chrome and Edge (Manifest V3) and Firefox 140+.
- **Firmware:** ESP8266 (ESP-01S, ESP-01, NodeMCU, D1 mini) and ESP32 / ESP32-S3 / ESP32-C3. The sketch is compiled for all four targets on every change; the ESP-01S is the board the project was designed on, the ESP32 variants have not been tried on real hardware yet.

## Development
See [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md). Licensed under [MIT](LICENSE); third-party notices in [desktop/THIRD_PARTY_NOTICES.md](desktop/THIRD_PARTY_NOTICES.md).
Most in-code comments and the default UI language are Spanish; all UI strings are translated (see CONTRIBUTING).
