# Contributing

By taking part you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Set up and check your change

```bash
cd desktop
python -m venv --system-site-packages .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt ruff
python -m unittest discover -s tests          # logic tests (they don't touch your real settings)
ruff check ..                                 # configuration lives in pyproject.toml
```

- **Windows and GUI tests:** the tests that open real windows are skipped unless you set `FOCUS_RELAY_GUI_TESTS=1`. On a headless Linux box run `FOCUS_RELAY_GUI_TESTS=1 xvfb-run -a python -m unittest discover -s tests`.
- **Extension:** `node --test extension/tests/*.test.js` (blocking rules, no browser needed) and `for f in extension/*.js; do node --check "$f"; done`. CI also checks that every language in `i18n.js` has all keys. To try the rules in a real Chromium: `pip install playwright && playwright install chromium && python tools/e2e/extension_rules.py` (use `xvfb-run -a` without a display).
- **Firmware:** the sketch must keep compiling for ESP8266 and ESP32; the commands and board list are in [`firmware/README.md`](firmware/README.md). Please say whether you ran it on real hardware.

## Conventions
- **File names are in English** (`help_gui.py`, `achievements_gui.py`, `install_linux.sh`, …). Comments and the default UI language are Spanish; everything user-visible goes through i18n.
- UI strings: es/en/fr/pt/zh in `desktop/i18n.py` (`NEW` dict, 5-tuples) and `strings_web.json`; de/it/nl/ru/ja/ko in `desktop/locales/<code>.json`. All versions must have the same keys and `{placeholders}` (checked by `tests/test_i18n.py`). To add a language: add the code to `LANGS`, `MONTHS`, `locale_date_format` and create its JSON.
- Data is always written atomically (`.tmp` + `os.replace`); config writes go through `config.save_config` (thread-safe).
- Anything that can weaken a study session (strict mode, blocking, extension port, quitting, restoring backups) must be locked while a session is running: see `guard.py` and its tests.
- UI changes: test with light/dark themes and the "Very large" text size. Pure logic goes in modules without tkinter so it can be unit-tested.
- Add a test for every bug you fix, and an entry in `CHANGELOG.md` (in Spanish, newest on top).
- Tests that start or close real processes serialize themselves with a lock file, so running two test sessions at once is safe.

## Where to go

- Repository: https://github.com/yopo3r/Focus-Relay
- Bugs: [open an issue](https://github.com/yopo3r/Focus-Relay/issues/new?template=bug_report.yml)
- Ideas and improvements: [suggest one](https://github.com/yopo3r/Focus-Relay/issues/new?template=feature_request.yml)
- Changes: fork, branch, and open a pull request (see the template).
- New versions: [Releases](https://github.com/yopo3r/Focus-Relay/releases). The desktop app has a *Check for updates* button in Settings → About.

## Releasing (maintainers)

1. Bump `APP_VERSION` in `desktop/config.py`, `version` in both extension manifests, `FR_FW_VERSION` in the sketch if the firmware changed, and the version line in `PRIVACY.md`.
2. Add the `## <app version> — extensión <extension version>` entry at the top of `CHANGELOG.md` and the "Novedades" section of `extension/README.md`. `tests/test_release_consistency.py` fails if any of these disagree.
3. Tag and push: `git tag vX.Y.Z && git push origin vX.Y.Z`. The *Release* workflow checks that the tag matches the version, builds the Windows installer, the Linux package and both extension zips, and opens a **draft** GitHub release with a `SHA256SUMS.txt` file. Review it, then publish.
