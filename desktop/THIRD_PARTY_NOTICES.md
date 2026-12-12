# Third-party notices

Focus Relay Desktop includes color palettes **inspired by or adapted from** the open-source themes
below. Only color values are used; no upstream application code is included. The palettes are
mapped to this app's own semantic UI roles (see `themes_data.json`).

## Nord
- Upstream: https://github.com/nordtheme/nord — MIT License
- Copyright: Nord contributors / Arctic Ice Studio / Sven Greb, as stated upstream.

## Tokyo Night
- Upstream: https://github.com/folke/tokyonight.nvim — Apache License 2.0
- Changes: palette values mapped to Focus Relay's semantic UI roles.

## Dracula
- Upstream: https://github.com/dracula/dracula-theme — MIT License
- Copyright (c) 2023 Dracula Theme, as stated upstream.

## Gruvbox
- Upstream: https://github.com/morhetz/gruvbox — MIT/X11 License
- Copyright: Pavel Pertsev and contributors, as stated upstream.

## Solarized
- Upstream: https://github.com/altercation/solarized — MIT License
- Copyright (c) 2011 Ethan Schoonover.

The "Dark Red" and "Turquoise" themes are original to this project.

## Runtime dependencies (installed separately with `pip`)
psutil (BSD-3-Clause), pystray (LGPL-3.0), Pillow (HPND), tzdata (Apache-2.0), miniaudio (MIT).
Python and Tcl/Tk (PSF License / Tcl license) are bundled in the packaged builds together with PyInstaller's bootloader (GPL-2.0 with the
PyInstaller exception, which allows distributing the bundled program under its own license). pystray is LGPL-3.0: it is imported as an
ordinary Python package, so you can replace it by installing another version next to the source (`pip install -r requirements.txt`).

## Firmware (not redistributed here; installed by whoever builds it)
Adafruit GFX Library and Adafruit SSD1306 (BSD), Adafruit BusIO (MIT), WiFiManager by tzapu (MIT), and the ESP8266 Arduino core and
arduino-esp32 (LGPL-2.1). See each project for the authoritative license text.

Radio streams offered in the music feature belong to their providers (SomaFM) and are only
played, never redistributed.

The upstream license notices must be preserved when their licensed material is redistributed.
See each linked repository for the authoritative license text.
