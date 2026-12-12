"""Coherencia entre los números de versión y los textos que los citan: evita publicar con una versión olvidada."""
import json
import os
import re
import unittest

import config

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def ext_version(name="manifest.json"):
    return json.loads(read("extension", name))["version"]


@unittest.skipUnless(os.path.isfile(os.path.join(ROOT, "CHANGELOG.md")), "solo con el repositorio completo")
class ReleaseConsistencyTests(unittest.TestCase):
    def test_versions_look_like_versions(self):
        for v in (config.APP_VERSION, ext_version(), ext_version("manifest.firefox.json")):
            self.assertRegex(v, SEMVER)

    def test_chrome_and_firefox_manifests_share_the_version(self):
        self.assertEqual(ext_version(), ext_version("manifest.firefox.json"))

    def test_the_changelog_starts_with_the_current_versions(self):
        top = re.search(r"^## (\d+\.\d+\.\d+) — extensión (\d+\.\d+\.\d+)", read("CHANGELOG.md"), re.M)
        self.assertIsNotNone(top, "la primera entrada debe ser «## <app> — extensión <ext>»")
        self.assertEqual(top.group(1), config.APP_VERSION)
        self.assertEqual(top.group(2), ext_version())

    def test_the_privacy_policy_names_the_current_versions(self):
        self.assertIn(f"Focus Relay {config.APP_VERSION} y la extensión {ext_version()}", read("PRIVACY.md"))

    def test_the_extension_readme_has_notes_for_its_version(self):
        self.assertIn(f"## Novedades {ext_version()}", read("extension", "README.md"))

    def test_the_firmware_declares_a_version(self):
        ino = read("firmware", "focus_timer_esp01s", "focus_timer_esp01s.ino")
        m = re.search(r'#define FR_FW_VERSION "([^"]+)"', ino)
        self.assertIsNotNone(m)
        self.assertRegex(m.group(1), SEMVER)


if __name__ == "__main__":
    unittest.main()
