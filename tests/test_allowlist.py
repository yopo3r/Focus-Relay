"""Modo «lista de permitidos»: aplicaciones (motor de bloqueo), sitios web (reglas para la extensión) y configuración."""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import psutil

import appwin
import blocker
import config
import sites


class WindowRulesTests(unittest.TestCase):
    def test_windows_counts_only_real_application_windows(self):
        ok = dict(visible=True, has_owner=False, ex_style=0, title_len=5, cloaked=False)
        self.assertTrue(appwin.win_counts(**ok))
        self.assertFalse(appwin.win_counts(**{**ok, "visible": False}))
        self.assertFalse(appwin.win_counts(**{**ok, "has_owner": True}))           # diálogos y ventanas hijas
        self.assertFalse(appwin.win_counts(**{**ok, "title_len": 0}))
        self.assertFalse(appwin.win_counts(**{**ok, "cloaked": True}))             # aplicaciones UWP suspendidas
        self.assertFalse(appwin.win_counts(**{**ok, "ex_style": appwin.WS_EX_TOOLWINDOW}))
        self.assertTrue(appwin.win_counts(**{**ok, "ex_style": appwin.WS_EX_TOOLWINDOW | appwin.WS_EX_APPWINDOW}))

    def test_x11_counts_only_real_application_windows(self):
        self.assertTrue(appwin.x_counts(["_NET_WM_WINDOW_TYPE_NORMAL"], [], 123))
        self.assertTrue(appwin.x_counts([], ["_NET_WM_STATE_MAXIMIZED_VERT"], 123))        # sin tipo declarado = normal
        self.assertTrue(appwin.x_counts(["_NET_WM_WINDOW_TYPE_DIALOG"], [], 123))
        for kind in ("DOCK", "DESKTOP", "MENU", "TOOLTIP", "NOTIFICATION", "SPLASH", "UTILITY", "POPUP_MENU"):
            self.assertFalse(appwin.x_counts(["_NET_WM_WINDOW_TYPE_" + kind], [], 123), kind)
        self.assertFalse(appwin.x_counts([], ["_NET_WM_STATE_SKIP_TASKBAR"], 123))
        self.assertFalse(appwin.x_counts([], [], 0))                                       # sin PID no se puede atribuir

    def test_without_a_window_list_nothing_is_known(self):
        old = appwin._x11_pids
        try:
            appwin._x11_pids = lambda: None
            self.assertIsNone(appwin.windowed_pids() if sys.platform.startswith("linux") else None)
        finally:
            appwin._x11_pids = old


class SiteRulesTests(unittest.TestCase):
    def test_block_mode_is_the_default_and_keeps_both_lists(self):
        r = sites.web_rules({"blocked_sites": ["youtube.com"], "allowed_sites": ["music.youtube.com"]})
        self.assertEqual(r, {"modo": "block", "activo": True, "dominios": ["youtube.com"], "permitidos": ["music.youtube.com"]})

    def test_allow_mode_sends_no_blocked_domains_to_old_extensions(self):
        r = sites.web_rules({"sites_list_mode": "allow", "blocked_sites": ["youtube.com"], "allowed_sites": ["uchile.cl"]})
        self.assertEqual(r["modo"], "allow")
        self.assertEqual(r["dominios"], [])                       # una extensión antigua no bloquearía la lista equivocada
        self.assertEqual(r["permitidos"], ["uchile.cl"])
        self.assertTrue(r["activo"])

    def test_allow_mode_with_an_empty_list_blocks_nothing(self):
        r = sites.web_rules({"sites_list_mode": "allow", "blocked_sites": ["youtube.com"], "allowed_sites": []})
        self.assertFalse(r["activo"])


class ConfigTests(unittest.TestCase):
    def test_new_keys_have_safe_defaults(self):
        c = config.migrate({"sites_list_mode": "nonsense", "apps_list_mode": 3, "allowed_apps": "chrome"})
        self.assertEqual((c["sites_list_mode"], c["apps_list_mode"], c["allowed_apps"]), ("block", "block", []))
        c = config.migrate({"sites_list_mode": "allow", "apps_list_mode": "allow", "allowed_apps": [" firefox ", "", 7]})
        self.assertEqual((c["sites_list_mode"], c["apps_list_mode"], c["allowed_apps"]), ("allow", "allow", ["firefox", "7"]))

    def test_defaults_keep_the_old_behaviour(self):
        d = config.DEFAULT_CONFIG
        self.assertEqual((d["sites_list_mode"], d["apps_list_mode"], d["allowed_apps"]), ("block", "block", []))


def _spawn_detached(*cmd):
    """Lanza un proceso que NO cuelga de este (lo adopta init): así no cuenta como «abierto por una app permitida»."""
    out = subprocess.check_output(["sh", "-c", " ".join(cmd) + " >/dev/null 2>&1 </dev/null & echo $!"], text=True)
    return int(out.strip())


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("sleep") and shutil.which("cat"), "usa procesos reales de Linux")
class AllowEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Estas pruebas buscan y cierran procesos por nombre en TODO el sistema: dos ejecuciones a la vez (otra versión de
        # Python, pytest-xdist…) verían los procesos de la otra y fallarían al azar. Un candado de archivo las pone en fila.
        import fcntl                                                        # solo Linux: la clase se omite en otros sistemas
        cls._lock = open(os.path.join(tempfile.gettempdir(), "focus-relay-allowlist-tests.lock"), "w")
        fcntl.flock(cls._lock, fcntl.LOCK_EX)

    @classmethod
    def tearDownClass(cls):
        cls._lock.close()                                                   # cerrar el archivo suelta el candado

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.pids = []
        for name in ("fr_allowed", "fr_intruder", "fr_shellpart", "fr_victim"):                      # copias de «sleep» con nombres propios
            shutil.copy(shutil.which("sleep"), os.path.join(self.tmp, name))
        self.windows = set()
        self._old = blocker.appwin.windowed_pids
        blocker.appwin.windowed_pids = lambda: set(self.windows)
        self.events = []
        self.engine = blocker.BlockEngine(on_block=lambda n, k, g: self.events.append((n, k)))

    def tearDown(self):
        blocker.appwin.windowed_pids = self._old
        for pid in self.pids:
            try:
                psutil.Process(pid).kill()
            except psutil.Error:
                pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def spawn(self, name, window=True):
        pid = _spawn_detached(os.path.join(self.tmp, name), "60")
        self.pids.append(pid)
        time.sleep(0.15)
        if window:
            self.windows.add(pid)
        return pid

    def alive(self, pid):
        try:
            return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
        except psutil.Error:
            return False

    def cfg(self, **kw):
        return {"apps_list_mode": "allow", "allowed_apps": ["fr_allowed"], "mode": "strict", "grace_seconds": 0, **kw}

    def test_only_windowed_apps_outside_the_list_are_closed(self):
        ok, bad = self.spawn("fr_allowed"), self.spawn("fr_intruder")
        service = self.spawn("fr_shellpart", window=False)                  # sin ventana a la vista: es un servicio, no se toca
        self.engine.enforce(self.cfg(), True)
        time.sleep(0.3)
        self.assertTrue(self.alive(ok))
        self.assertTrue(self.alive(service))
        self.assertFalse(self.alive(bad))
        self.assertEqual(self.events, [("fr_intruder", "closed_allow")])

    def test_names_match_without_case_or_exe_suffix(self):
        ok = self.spawn("fr_allowed")
        self.engine.enforce(self.cfg(allowed_apps=["FR_Allowed.EXE"]), True)
        time.sleep(0.3)
        self.assertTrue(self.alive(ok))

    def test_an_empty_list_closes_nothing(self):
        bad = self.spawn("fr_intruder")
        self.engine.enforce(self.cfg(allowed_apps=[]), True)
        time.sleep(0.3)
        self.assertTrue(self.alive(bad))

    def test_without_a_window_list_nothing_is_closed(self):
        bad = self.spawn("fr_intruder")
        blocker.appwin.windowed_pids = lambda: None
        self.engine.enforce(self.cfg(), True)
        time.sleep(0.3)
        self.assertTrue(self.alive(bad))

    def test_protected_and_shell_components_are_never_closed(self):
        bad = self.spawn("fr_intruder")
        old = blocker.PROTECTED
        blocker.PROTECTED = frozenset(old | {"fr_intruder"})
        try:
            self.engine.enforce(self.cfg(), True)
            time.sleep(0.3)
            self.assertTrue(self.alive(bad))
        finally:
            blocker.PROTECTED = old
        self.assertIn("explorer.exe", blocker.PROTECTED)
        for name in ("cinnamon", "nemo-desktop", "applicationframehost.exe", "xfce4-panel", "gnome-keyring-daemon"):
            self.assertIn(name, blocker.SHELL_COMPONENTS)

    def test_desktop_shell_components_with_a_window_are_never_closed(self):
        shell = self.spawn("fr_shellpart")
        with mock.patch.object(blocker, "SHELL_COMPONENTS", frozenset(blocker.SHELL_COMPONENTS | {"fr_shellpart"})):
            self.engine.enforce(self.cfg(), True)
            time.sleep(0.3)
        self.assertTrue(self.alive(shell))
        self.engine.enforce(self.cfg(), True)                                   # sin la excepción sí es un intruso
        time.sleep(0.3)
        self.assertFalse(self.alive(shell))

    def test_the_app_itself_and_its_launchers_are_never_closed(self):
        self.windows = set(blocker._own_pids())                                  # esta prueba, su terminal… todos con «ventana»
        self.assertTrue(self.windows)
        self.assertEqual(self.engine._intruders(["fr_allowed"]), [])

    def test_allowed_pids_are_the_apps_in_the_list_plus_this_one(self):
        ok, bad = self.spawn("fr_allowed"), self.spawn("fr_intruder")
        pids = self.engine._allowed_pids({"fr_allowed"})
        self.assertEqual(pids, {os.getpid(), ok})
        self.assertNotIn(bad, pids)

    def test_an_app_matches_by_process_name_or_by_executable(self):
        class Fake:
            def __init__(self, pid):
                self.pid = pid

            def name(self):
                return "Launcher"

            def exe(self):
                return "/opt/Foo/Foo.exe"

            def parents(self):
                return []
        self.windows = {4242}
        with mock.patch.object(blocker.psutil, "Process", Fake), mock.patch.object(blocker, "_own_pids", lambda: set()):
            self.assertEqual(self.engine._intruders(["foo"]), [])                # por el ejecutable
            self.assertEqual(self.engine._intruders(["launcher"]), [])           # por el nombre del proceso
            self.assertEqual([p.pid for p in self.engine._intruders(["otra"])], [4242])

    def test_what_an_allowed_app_opens_is_allowed_too(self):
        # «sh» hace de app permitida y abre dos procesos con ventana: ninguno es un intruso mientras cuelguen de ella
        holder = subprocess.Popen(["sh", "-c", f"{self.tmp}/fr_intruder 60 & {self.tmp}/fr_shellpart 60 & wait"])
        self.addCleanup(lambda: [k.kill() for k in psutil.Process(holder.pid).children()] + [holder.kill()])
        time.sleep(0.4)
        kids = psutil.Process(holder.pid).children()
        self.assertEqual({k.name() for k in kids}, {"fr_intruder", "fr_shellpart"})
        self.windows = {k.pid for k in kids}
        engine = blocker.BlockEngine()
        own = blocker._own_pids
        blocker._own_pids = lambda: set()                                      # esta prueba no es «la app»
        self.addCleanup(setattr, blocker, "_own_pids", own)
        engine._allowed_pids = lambda allowed: {holder.pid}                    # el padre cuenta como app permitida
        self.assertEqual(engine._intruders(["sh"]), [])
        engine._allowed_pids = lambda allowed: {999999}                        # sin ningún padre permitido: son intrusos
        self.assertEqual(sorted(p.pid for p in engine._intruders(["sh"])), sorted(self.windows))

    def test_warn_mode_gives_notice_then_closes_after_the_grace(self):
        bad = self.spawn("fr_intruder")
        cfg = self.cfg(mode="warn", grace_seconds=1)
        self.engine.enforce(cfg, True)
        self.assertEqual(self.events, [("fr_intruder", "warn_allow")])
        self.assertTrue(self.alive(bad))
        time.sleep(1.2)
        self.engine.enforce(cfg, True)
        time.sleep(0.3)
        self.assertFalse(self.alive(bad))

    def test_prevent_launch_leaves_what_was_already_open(self):
        before = self.spawn("fr_intruder")
        cfg = self.cfg(mode="prevent_launch")
        self.engine.enforce(cfg, True)                                      # empieza la sesión: lo que ya estaba abierto se respeta
        after = self.spawn("fr_shellpart")                                  # lo que se abre después, no
        self.engine.enforce(cfg, True)
        time.sleep(0.3)
        self.assertTrue(self.alive(before))
        self.assertFalse(self.alive(after))

    def test_block_mode_is_unchanged(self):
        victim, other = self.spawn("fr_victim"), self.spawn("fr_shellpart")            # nombre propio: sin zombis de otras pruebas
        cfg = {"mode": "strict", "blocked_apps": ["fr_victim"], "allowed_apps": ["fr_allowed"]}
        self.engine.enforce(cfg, True)
        time.sleep(0.3)
        self.assertFalse(self.alive(victim))
        self.assertTrue(self.alive(other))
        self.assertEqual(self.events, [("fr_victim", "closed")])


@unittest.skipUnless(importlib.util.find_spec("tkinter"), "necesita tkinter")
class PopupTextTests(unittest.TestCase):
    def test_allow_mode_messages_say_why(self):
        import block_popup
        import i18n
        i18n.set_language("es")
        self.assertIn("lista de aplicaciones permitidas", block_popup.message("Juego", "warn_allow", 10))
        self.assertIn("se cerró", block_popup.message("Juego", "closed_allow", 0))
        self.assertIn("bloqueada durante tu sesión", block_popup.message("Juego", "warn", 10))


if __name__ == "__main__":
    unittest.main()
