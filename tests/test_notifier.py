"""Notificaciones en Linux: se usa el servicio del escritorio (notify-send / gdbus), no pystray."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import notifier  # noqa: E402


def fake_run(returns):
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        code = returns.get(os.path.basename(cmd[0]), 1)
        return mock.Mock(returncode=code, stdout="(true,)", stderr="")
    return run, calls


class NotifierTests(unittest.TestCase):
    def test_notify_send_is_preferred_and_safe_with_dashes(self):
        run, calls = fake_run({"notify-send": 0})
        with mock.patch("notifier.shutil.which", side_effect=lambda n: "/usr/bin/" + n), \
                mock.patch("notifier.subprocess.run", run):
            self.assertTrue(notifier.send_linux("-título", "cuerpo"))
        self.assertEqual(calls[0][0], "notify-send")
        self.assertIn("--", calls[0])
        self.assertEqual(calls[0][-2:], ["-título", "cuerpo"])

    def test_falls_back_to_gdbus_then_reports_failure(self):
        run, calls = fake_run({"notify-send": 1, "gdbus": 0})
        with mock.patch("notifier.shutil.which", side_effect=lambda n: "/usr/bin/" + n), \
                mock.patch("notifier.subprocess.run", run):
            self.assertTrue(notifier.send_linux("t", "m"))
        self.assertEqual([c[0] for c in calls], ["notify-send", "gdbus"])
        run, _ = fake_run({"notify-send": 1, "gdbus": 1})
        with mock.patch("notifier.shutil.which", side_effect=lambda n: "/usr/bin/" + n), \
                mock.patch("notifier.subprocess.run", run):
            self.assertFalse(notifier.send_linux("t", "m"))

    def test_tray_is_only_a_last_resort_on_linux(self):
        tray = mock.Mock()
        with mock.patch("notifier.IS_LINUX", True), mock.patch("notifier.send_linux", return_value=True):
            self.assertTrue(notifier.send("t", "m", tray))
        tray.notify.assert_not_called()
        with mock.patch("notifier.IS_LINUX", True), mock.patch("notifier.send_linux", return_value=False):
            self.assertTrue(notifier.send("t", "m", tray))
        tray.notify.assert_called_once()

    def test_send_never_raises(self):
        tray = mock.Mock()
        tray.notify.side_effect = NotImplementedError
        with mock.patch("notifier.IS_LINUX", True), mock.patch("notifier.send_linux", return_value=False):
            self.assertFalse(notifier.send("t", "m", tray))

class InstallHintTests(unittest.TestCase):
    def test_command_matches_the_distribution_family(self):
        cases = [({"ID": "linuxmint", "ID_LIKE": "ubuntu debian"}, "apt install"),
                 ({"ID": "ubuntu", "ID_LIKE": "debian"}, "apt install"),
                 ({"ID": "fedora"}, "dnf install"),
                 ({"ID": "rocky", "ID_LIKE": "rhel centos fedora"}, "dnf install"),
                 ({"ID": "manjaro", "ID_LIKE": "arch"}, "pacman -S"),
                 ({"ID": "arch"}, "pacman -S"),
                 ({"ID": "opensuse-tumbleweed", "ID_LIKE": "opensuse suse"}, "zypper install"),
                 ({"ID": "alpine"}, "apk add"),
                 ({"ID": "void"}, "xbps-install")]
        for info, expected in cases:
            self.assertIn(expected, notifier.install_hint(info), info)

    def test_every_command_names_the_three_pieces(self):
        for _family, cmd in notifier._INSTALL_HINTS:
            self.assertRegex(cmd, r"gobject|python3-gi")             # PyGObject
            self.assertRegex(cmd, r"appindicator|AppIndicator")      # bandeja
            self.assertRegex(cmd, r"libnotify")                      # notify-send

    def test_unknown_distribution_gets_generic_names_not_a_wrong_command(self):
        for info in ({"ID": "nixos"}, {}, {"ID": "gentoo", "ID_LIKE": ""}):
            hint = notifier.install_hint(info)
            self.assertNotIn("apt install", hint)
            self.assertIn("libayatana-appindicator", hint)

    def test_reads_os_release(self):
        text = 'NAME="Linux Mint"\nID=linuxmint\nID_LIKE="ubuntu debian"\nVERSION_ID="22"\n'
        with mock.patch("builtins.open", mock.mock_open(read_data=text)):
            info = notifier._os_release()
        self.assertEqual(info["ID"], "linuxmint")
        self.assertEqual(info["ID_LIKE"], "ubuntu debian")
        with mock.patch("builtins.open", side_effect=OSError):
            self.assertEqual(notifier._os_release(), {})


if __name__ == "__main__":
    unittest.main()
