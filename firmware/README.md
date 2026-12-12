# Firmware

`focus_timer_esp01s/focus_timer_esp01s.ino` is the sketch for the physical timer: an ESP board + an SSD1306 OLED + a PCF8574 (buttons and buzzer) on one shared I2C bus, and Wi-Fi provisioning through a captive portal. The device is a small JSON server for your **local network only**; the desktop app is the control center.

## Supported boards

One sketch builds for the ESP8266 and the ESP32 families. Everything that differs between the two cores lives in the "Placas soportadas" block at the top of the sketch.

| Board | `arduino-cli` FQBN | I2C pins (SDA / SCL) | Flash used |
|---|---|---|---|
| **ESP-01S**, ESP-01, NodeMCU, Wemos D1 mini (ESP8266) | `esp8266:esp8266:generic:eesz=1M64` | GPIO0 / GPIO2 | 38 % of 1 MB, RAM 41 % |
| **ESP32-C3** (SuperMini and similar) | `esp32:esp32:nologo_esp32c3_super_mini:CDCOnBoot=cdc` or `esp32:esp32:esp32c3` | core defaults (SuperMini: GPIO8 / GPIO9) | 89 % of the default partition |
| **ESP32-S3** | `esp32:esp32:esp32s3` | core defaults | 86 % |
| **ESP32** (classic) | `esp32:esp32:esp32` | core defaults (GPIO21 / GPIO22) | 87 % |

If your PCB wires I2C to other pins, build with `-DFR_PIN_SDA=<n> -DFR_PIN_SCL=<n>`:

```bash
arduino-cli compile --fqbn esp32:esp32:esp32c3 \
  --build-property "build.extra_flags=-DFR_PIN_SDA=4 -DFR_PIN_SCL=5" focus_timer_esp01s
```

> **Verification status.** All four targets compile with `--warnings all` and no warnings from the sketch (ESP8266 core 3.1.2, ESP32 core 3.0.7; Adafruit GFX 2.0.0, Adafruit SSD1306 2.5.17, WiFiManager 2.0.17). The ESP-01S is the board the project was designed on; the ESP32 variants are **compile-tested only** — if you run one on real hardware, please open an issue with what you saw.

## Install

1. Arduino IDE 2.x (or `arduino-cli`) with the **esp8266** or **esp32** core (Boards Manager).
2. Libraries (Library Manager): *Adafruit GFX Library*, *Adafruit SSD1306*, *WiFiManager* by tzapu. `Wire`, `EEPROM`, `LittleFS`, the Wi-Fi stack and the web server come with the core.
3. Flash size / partitions:
   - ESP8266: pick an option **with a filesystem**, e.g. *1M (FS:64KB OTA:~470KB)*.
   - ESP32: the default partition scheme works (LittleFS uses the data partition).
4. Flash, then join the Wi-Fi portal `configTemporizador` to give the device your network. Enter the device address (`temporizador.local` or its IP) in the desktop app: Settings → Connection.
5. On power-up the device tries the saved network for a few seconds; if it is not there it keeps working as a stand-alone timer. To open the setup portal hold REDUCIR + AUMENTAR together for 2–6 s; more than 6 s forgets the saved network.

## Wiring

| Part | Where |
|---|---|
| SSD1306 OLED 128×64 | I2C, address `0x3C` |
| PCF8574 | I2C, address `0x20` (A0–A2 to GND): P0 = REDUCIR, P4 = STOP/START, P5 = AUMENTAR, P3 = buzzer |

There is no RTC in this sketch: the desktop app sends the time (`POST /hora`) and the device counts from there, so it is re-synchronized after a power loss the next time the app connects.

On the ESP-01S only GPIO0 and GPIO2 are free, so everything shares the I2C bus. **GPIO0 must not be held low at power-up** (it would enter flash mode). More notes are at the top of the sketch.

## HTTP API (LAN only)

| Route | Method | Use |
|---|---|---|
| `/estado` | GET | live state (mode, seconds left, running…); POST changes the mode |
| `/control`, `/ajustar`, `/inicio-rapido` | POST | start/stop, adjust time, start a session |
| `/datos` | GET | session log, streamed from the filesystem in chunks (never built in RAM) |
| `/config` | GET / POST | settings; GET also returns `fw` (firmware version) and `placa` (`esp8266` / `esp32`) |
| `/hora`, `/etiquetar`, `/idioma`, `/borrar` | POST | sync clock, label a session, language, erase the log |
| `/actividades`, `/frases` | GET | legacy, read-only, for importing into the app |

State-changing routes reject any request that carries an `Origin` header (**HTTP 403**): browsers always add it to cross-site requests, so a web page you happen to visit cannot start, stop or erase anything on your timer from inside your network. The desktop app and `curl` send no `Origin` and work as before.

Do not expose the device to the internet; there is no authentication.

## Build and check from the command line

```bash
arduino-cli core install esp8266:esp8266        # or esp32:esp32
arduino-cli lib install "Adafruit GFX Library" "Adafruit SSD1306" "WiFiManager"
arduino-cli compile --fqbn esp8266:esp8266:generic:eesz=1M64 --warnings all focus_timer_esp01s
```

The GitHub workflow `firmware.yml` compiles the four targets above on every change to this folder.

## What changed in 4.3.0

See the `CHANGELOG.md` entry for the full list: drift-free one-second ticks, power-safe log rewrites (temp file + verified rename), streamed `/datos`, the `Origin` check, a board layer for ESP32, and the `fw`/`placa` fields in `/config`.

---
Part of [Focus Relay](https://github.com/yopo3r/Focus-Relay) — issues and ideas are welcome there.
