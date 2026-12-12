import os
import shutil
import stat
import sys
import tempfile
import unittest
from unittest import mock

_TMP = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = _TMP
os.environ["APPDATA"] = _TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import backup  # noqa: E402
import config  # noqa: E402
import dnd  # noqa: E402


class EraseTests(unittest.TestCase):
    def setUp(self):
        """Carpeta de datos propia en cada prueba: otros archivos de prueba comparten el entorno y dejan restos."""
        global _TMP
        self._old_tmp = _TMP
        self._dir = tempfile.mkdtemp()
        _TMP = self._dir
        self._env = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self._dir, "APPDATA": self._dir})
        self._env.start()

    def tearDown(self):
        global _TMP
        self._env.stop()
        _TMP = self._old_tmp
        shutil.rmtree(self._dir, ignore_errors=True)

    def test_erase_all_removes_data_but_keeps_lock(self):
        base = config.config_dir()
        for name in ("config.json", "data.json", "tasks.json", "local_sessions.json", "calendar.ics",
                     "hang.log", "config.json.bak", "app.lock"):
            with open(os.path.join(base, name), "w") as f:
                f.write("x")
        n = backup.erase_all()
        self.assertEqual(n, 7)
        self.assertEqual(os.listdir(base), ["app.lock"])

    def test_erase_gives_notifications_back_before_deleting_the_note(self):
        """Si «No molestar» está activo, borrar los datos no deja las notificaciones del escritorio apagadas para siempre."""
        base = config.config_dir()
        state = {"v": "true"}

        def run(args, timeout=3):
            if args[1] == "get":
                return 0, state["v"]
            if args[1] == "set":
                state["v"] = args[4]
                return 0, ""
            return 1, ""
        ctl = dnd.Controller(os.path.join(base, "dnd_state.json"), desktop="cinnamon", run=run)
        ctl.backend.available = lambda: True
        self.assertTrue(ctl.engage())
        self.assertEqual(state["v"], "false")
        backup.erase_all(dnd_run=run)
        self.assertEqual(state["v"], "true")
        self.assertFalse(os.path.exists(os.path.join(base, "dnd_state.json")))

    def test_erase_works_when_there_is_no_dnd_note(self):
        base = config.config_dir()
        with open(os.path.join(base, "config.json"), "w") as f:
            f.write("{}")
        calls = []
        backup.erase_all(dnd_run=lambda a, timeout=3: calls.append(a) or (0, ""))
        self.assertEqual(calls, [])                                           # sin nota no se toca el escritorio

    def test_backup_keeps_machine_settings_out_and_local_on_restore(self):
        import json
        import zipfile
        cfg = config.load_config()
        cfg.update(ics_feed_token="SECRETO", ics_feed_on=True, ics_file="/ruta/agenda.ics", ics_file_on=True,
                   calendar_url="https://secreto", dnd_enabled=True, break_tips=False)
        config.save_config(cfg)
        dest = os.path.join(_TMP, "b.zip")
        backup.export_zip(dest)
        with zipfile.ZipFile(dest) as z:
            saved = json.loads(z.read("config.json"))
            self.assertNotIn("SECRETO", z.read("config.json").decode())
        for k, v in backup.MACHINE_KEYS.items():
            self.assertEqual(saved[k], v, k)
        self.assertTrue(saved["dnd_enabled"])                                 # los ajustes comunes sí viajan
        self.assertFalse(saved["break_tips"])
        cfg.update(ics_feed_token="LOCAL", ics_file="/otra/agenda.ics", dnd_enabled=False)
        config.save_config(cfg)
        backup.restore_zip(dest)
        restored = config.load_config()
        self.assertEqual((restored["ics_feed_token"], restored["ics_file"]), ("LOCAL", "/otra/agenda.ics"))
        self.assertTrue(restored["dnd_enabled"])

    @unittest.skipIf(sys.platform.startswith("win"), "permisos POSIX")
    def test_config_dir_is_private(self):
        mode = stat.S_IMODE(os.stat(config.config_dir()).st_mode)
        self.assertEqual(mode, 0o700)


if __name__ == "__main__":
    unittest.main()
