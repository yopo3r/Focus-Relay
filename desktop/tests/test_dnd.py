import json
import os
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import dnd  # noqa: E402


class FakeDesktop:
    """Un gsettings falso: guarda el valor de la clave y registra cada comando."""

    def __init__(self, value="true", has_key=True, fail_set=False, fail_get=False):
        self.value, self.has_key, self.fail_set, self.fail_get = value, has_key, fail_set, fail_get
        self.calls = []

    def __call__(self, args, timeout=3):
        self.calls.append(list(args))
        if args[:2] == ["gsettings", "list-keys"]:
            return (0, "display-notifications\nother-key") if self.has_key else (0, "other-key")
        if args[:2] == ["gsettings", "get"]:
            return (1, "") if self.fail_get else (0, self.value)
        if args[:2] == ["gsettings", "set"]:
            if self.fail_set:
                return 1, ""
            self.value = args[4]
            return 0, ""
        return 127, ""

    def sets(self):
        return [c for c in self.calls if c[:2] == ["gsettings", "set"]]


class Clock:
    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


def make(desktop="cinnamon", **kw):
    tmp = tempfile.mkdtemp()
    fake = FakeDesktop(**kw)
    clock = Clock()
    ctl = dnd.Controller(os.path.join(tmp, "dnd_state.json"), desktop=desktop, run=fake, clock=clock)
    if ctl.backend is not None:
        ctl.backend.available = lambda: True                  # sin gsettings real en este equipo
    return ctl, fake, clock, tmp


class DesktopNameTests(unittest.TestCase):
    def test_detection(self):
        cases = [({"XDG_CURRENT_DESKTOP": "X-Cinnamon"}, "cinnamon"), ({"XDG_CURRENT_DESKTOP": "ubuntu:GNOME"}, "gnome"),
                 ({"XDG_CURRENT_DESKTOP": "XFCE"}, "xfce"), ({"XDG_CURRENT_DESKTOP": "KDE"}, "kde"),
                 ({"XDG_CURRENT_DESKTOP": "MATE"}, "mate"), ({"DESKTOP_SESSION": "cinnamon"}, "cinnamon"),
                 ({"XDG_CURRENT_DESKTOP": "Budgie:GNOME"}, "gnome"), ({"XDG_CURRENT_DESKTOP": "LXQt"}, "otro"), ({}, "")]
        for env, want in cases:
            self.assertEqual(dnd.desktop_name(env=env, system="Linux"), want, env)

    def test_windows_wins(self):
        self.assertEqual(dnd.desktop_name(env={"XDG_CURRENT_DESKTOP": "GNOME"}, system="Windows"), "windows")

    def test_backends(self):
        self.assertEqual(dnd.make_backend("cinnamon").key, "display-notifications")
        self.assertEqual(dnd.make_backend("gnome").key, "show-banners")
        self.assertEqual(dnd.make_backend("xfce").name, "xfce")
        for d in ("kde", "mate", "otro", "", "windows"):
            self.assertIsNone(dnd.make_backend(d), d)


class StatusTests(unittest.TestCase):
    def test_status_values(self):
        ctl, *_ = make("cinnamon")
        self.assertEqual(ctl.status(), ("ok", "cinnamon"))
        self.assertEqual(make("windows")[0].status(), ("windows", "windows"))
        self.assertEqual(make("kde")[0].status(), ("no-compatible", "kde"))
        ctl, *_ = make("cinnamon")
        ctl.backend.available = lambda: False
        self.assertEqual(ctl.status(), ("sin-herramienta", "cinnamon"))

    def test_key_missing_on_this_desktop(self):
        """Cinnamon sin la clave de notificaciones (versión antigua): se informa en vez de intentar escribirla."""
        ctl = dnd.Controller(os.path.join(tempfile.mkdtemp(), "s.json"), desktop="cinnamon", run=FakeDesktop(has_key=False))
        self.assertEqual(ctl.status(), ("sin-herramienta", "cinnamon"))
        self.assertFalse(ctl.engage())
        self.assertEqual(ctl.last_error, "sin-herramienta")
        self.assertEqual(ctl.run.sets(), [])

    def test_key_present_is_available_through_the_real_check(self):
        ctl = dnd.Controller(os.path.join(tempfile.mkdtemp(), "s.json"), desktop="cinnamon", run=FakeDesktop())
        self.assertEqual(ctl.status(), ("ok", "cinnamon"))


class EngageReleaseTests(unittest.TestCase):
    def test_engage_saves_prior_value_first_and_release_restores_it(self):
        ctl, fake, _clock, tmp = make(value="true")
        self.assertTrue(ctl.engage())
        self.assertEqual(fake.value, "false")                                       # notificaciones silenciadas
        with open(os.path.join(tmp, "dnd_state.json")) as f:
            saved = json.load(f)
        self.assertEqual(saved["prior"], "true")
        self.assertTrue(ctl.release())
        self.assertEqual(fake.value, "true")
        self.assertFalse(os.path.exists(os.path.join(tmp, "dnd_state.json")))
        self.assertFalse(ctl.engaged)

    def test_user_already_in_dnd_is_respected(self):
        ctl, fake, _c, tmp = make(value="false")                                    # false = notificaciones ya apagadas
        self.assertFalse(ctl.engage())
        self.assertTrue(ctl.respecting_user)
        self.assertEqual(fake.sets(), [])                                           # no se tocó nada
        self.assertFalse(os.path.exists(os.path.join(tmp, "dnd_state.json")))
        ctl.update(False)
        self.assertEqual(fake.sets(), [])                                           # y al terminar tampoco se «restaura»
        self.assertEqual(fake.value, "false")
        self.assertFalse(ctl.respecting_user)

    def test_respecting_user_does_not_poll_the_desktop_again(self):
        ctl, fake, _c, _t = make(value="false")
        ctl.update(True)
        before = len(fake.calls)
        for _ in range(20):
            ctl.update(True)
        self.assertEqual(len(fake.calls), before)

    def test_update_is_idempotent(self):
        ctl, fake, _c, _t = make(value="true")
        for _ in range(5):
            ctl.update(True)
        self.assertEqual(len(fake.sets()), 1)
        for _ in range(5):
            ctl.update(False)
        self.assertEqual(len(fake.sets()), 2)
        self.assertEqual(fake.value, "true")

    def test_failed_write_leaves_no_state_and_backs_off(self):
        ctl, fake, clock, tmp = make(value="true", fail_set=True)
        self.assertFalse(ctl.engage())
        self.assertEqual(ctl.last_error, "escritura")
        self.assertFalse(os.path.exists(os.path.join(tmp, "dnd_state.json")))
        n = len(fake.calls)
        for _ in range(10):
            ctl.update(True)
        self.assertEqual(len(fake.calls), n)                                        # sin reintentos en bucle
        clock.now += dnd.RETRY_AFTER + 1
        fake.fail_set = False
        ctl.update(True)
        self.assertTrue(ctl.engaged)
        self.assertEqual(ctl.last_error, "")

    def test_unreadable_value_is_not_touched(self):
        ctl, fake, _c, _t = make(fail_get=True)
        self.assertFalse(ctl.engage())
        self.assertEqual(ctl.last_error, "lectura")
        self.assertEqual(fake.sets(), [])

    def test_no_backend_never_acts(self):
        for desk in ("windows", "kde", ""):
            ctl, *_ = make(desk)
            self.assertFalse(ctl.engage())
            self.assertFalse(ctl.pending(True))
            self.assertFalse(ctl.update(True))

    def test_release_without_engaging_does_nothing(self):
        ctl, fake, _c, _t = make(value="true")
        self.assertFalse(ctl.release())
        self.assertEqual(fake.calls, [])

    def test_release_keeps_state_if_restoring_fails(self):
        ctl, fake, _c, tmp = make(value="true")
        ctl.engage()
        fake.fail_set = True
        self.assertFalse(ctl.release())
        self.assertTrue(os.path.exists(os.path.join(tmp, "dnd_state.json")))        # para que `recover()` lo reintente
        self.assertEqual(ctl.last_error, "restaurar")


class RecoverTests(unittest.TestCase):
    def test_recover_after_a_crash(self):
        ctl, fake, _c, tmp = make(value="true")
        ctl.engage()
        self.assertEqual(fake.value, "false")
        # la app «se cierra de golpe»: un controlador nuevo, con el mismo archivo, lo deja como estaba
        again = dnd.Controller(os.path.join(tmp, "dnd_state.json"), desktop="cinnamon", run=fake)
        self.assertTrue(again.recover())
        self.assertEqual(fake.value, "true")
        self.assertFalse(os.path.exists(os.path.join(tmp, "dnd_state.json")))

    def test_recover_without_state_does_nothing(self):
        ctl, fake, _c, _t = make()
        self.assertFalse(ctl.recover())
        self.assertEqual(fake.calls, [])

    def test_recover_ignores_a_corrupt_state_file(self):
        ctl, fake, _c, tmp = make()
        with open(os.path.join(tmp, "dnd_state.json"), "w") as f:
            f.write("no es json")
        self.assertFalse(ctl.recover())
        with open(os.path.join(tmp, "dnd_state.json"), "w") as f:
            json.dump({"prior": "peligro"}, f)
        self.assertFalse(ctl.recover())
        self.assertEqual(fake.sets(), [])

    def test_recover_uses_the_desktop_that_wrote_the_note(self):
        ctl, fake, _c, tmp = make("cinnamon", value="true")
        ctl.engage()
        other = dnd.Controller(os.path.join(tmp, "dnd_state.json"), desktop="gnome", run=fake)   # otra sesión
        other.recover()
        self.assertEqual(fake.sets()[-1][2:4], ["org.cinnamon.desktop.notifications", "display-notifications"])


class WorkerTests(unittest.TestCase):
    def make(self, value="true"):
        ctl, fake, clock, tmp = make(value=value)
        return dnd.Worker(ctl, start=False, clock=clock), ctl, fake, clock

    def test_set_want_then_step_applies_and_releases(self):
        w, ctl, fake, _c = self.make()
        w.set_want(True)
        w.step()
        self.assertTrue(ctl.engaged)
        w.set_want(False)
        w.step()
        self.assertFalse(ctl.engaged)
        self.assertEqual(fake.value, "true")

    def test_pause_gives_notifications_back_and_holds_off(self):
        w, ctl, fake, clock = self.make()
        w.set_want(True)
        w.step()
        self.assertTrue(w.pause(8.0))
        self.assertEqual(fake.value, "true")                                         # el aviso propio se verá
        w.step()
        self.assertFalse(ctl.engaged)                                                # sigue en pausa
        clock.now += 9
        w.step()
        self.assertTrue(ctl.engaged)                                                 # y se vuelve a silenciar
        self.assertEqual(fake.value, "false")

    def test_a_running_test_is_not_cut_short_by_the_poller(self):
        w, ctl, fake, clock = self.make()
        got, done = [], threading.Event()
        w.test(0.3, done=lambda r: (got.append(r), done.set()))
        self.assertTrue(done.wait(3))
        self.assertEqual(fake.value, "false")
        w.set_want(False)                                      # el sondeo dice «no hay sesión»: la prueba sigue
        w.step()
        self.assertEqual(fake.value, "false")
        clock.now += 1                                         # pasaron los segundos de la prueba
        w.step()
        self.assertEqual(fake.value, "true")

    def test_pause_when_not_engaged_does_nothing(self):
        w, ctl, fake, _c = self.make()
        self.assertFalse(w.pause())
        self.assertEqual(fake.calls, [])

    def test_shutdown_restores_the_setting(self):
        w, ctl, fake, _c = self.make()
        w.set_want(True)
        w.step()
        self.assertTrue(w.shutdown(2.0))
        self.assertEqual(fake.value, "true")
        w.set_want(True)
        w.step()
        self.assertEqual(fake.value, "true")                                         # ya no actúa tras cerrar

    def test_test_button_returns_results(self):
        for value, want in (("true", "ok"), ("false", "ya-activo")):
            w, ctl, fake, _c = self.make(value)
            got = []
            done = threading.Event()
            w.test(0.0, done=lambda r, got=got, ev=done: (got.append(r), ev.set()))
            self.assertTrue(done.wait(3))
            self.assertEqual(got, [want])
        w, ctl, fake, _c = self.make("true")
        fake.fail_set = True
        got, done = [], threading.Event()
        w.test(0.0, done=lambda r: (got.append(r), done.set()))
        self.assertTrue(done.wait(3))
        self.assertEqual(got, ["fallo"])


class WantedTests(unittest.TestCase):
    def test_only_during_focus_and_with_the_option_on(self):
        import services
        on, off = {"dnd_enabled": True}, {"dnd_enabled": False}
        timer = {"ejecutando": True, "modo": "T", "fase": "W"}
        work = {"ejecutando": True, "modo": "P", "fase": "W"}
        rest = {"ejecutando": True, "modo": "P", "fase": "D"}
        chrono = {"ejecutando": True, "modo": "C", "fase": "W"}
        paused = {"ejecutando": False, "modo": "T", "fase": "W"}
        for estado, expected in ((timer, True), (work, True), (rest, False), (chrono, False), (paused, False), (None, False)):
            self.assertEqual(services.dnd_wanted(on, estado), expected, estado)
            self.assertFalse(services.dnd_wanted(off, estado), estado)                 # opción apagada: nunca
        self.assertFalse(services.dnd_wanted({}, timer))                                # y apagada de fábrica


class NotifyOrderTests(unittest.TestCase):
    """Una notificación que la propia app envía no puede salir silenciada por la propia app."""

    def test_background_notify_releases_dnd_before_sending(self):
        import services
        events = []

        class FakeWorker:
            def pause(self, seconds=8.0):
                events.append("pausa")

        stub = type("Stub", (), {})()
        stub.dnd = FakeWorker()
        stub._raw_notify = lambda title, msg: events.append(("aviso", msg))
        services.Background.notify(stub, "Focus Relay", "Terminó el bloque")
        self.assertEqual(events, ["pausa", ("aviso", "Terminó el bloque")])

    def test_notify_still_sends_if_dnd_breaks(self):
        import services
        sent = []

        class Broken:
            def pause(self, seconds=8.0):
                raise RuntimeError("falla")

        stub = type("Stub", (), {})()
        stub.dnd = Broken()
        stub._raw_notify = lambda title, msg: sent.append(msg)
        services.Background.notify(stub, "Focus Relay", "hola")
        self.assertEqual(sent, ["hola"])


class ThreadedWorkerTests(unittest.TestCase):
    """Con el hilo real (sin llamar a `step` a mano): el aviso se devuelve solo y «Probar» restaura solo."""

    def wait_for(self, cond, timeout=4.0):
        end = time.time() + timeout
        while time.time() < end:
            if cond():
                return True
            time.sleep(0.02)
        return cond()

    def test_thread_engages_and_releases_on_its_own(self):
        ctl, fake, _clock, _tmp = make(value="true")
        w = dnd.Worker(ctl)
        try:
            w.set_want(True)
            self.assertTrue(self.wait_for(lambda: fake.value == "false"))
            w.set_want(False)
            self.assertTrue(self.wait_for(lambda: fake.value == "true"))
        finally:
            w.shutdown()

    def test_test_button_restores_by_itself_after_the_time(self):
        ctl, fake, _clock, _tmp = make(value="true")
        w = dnd.Worker(ctl, clock=time.time)
        ctl.clock = time.time
        try:
            got = []
            w.test(0.4, done=got.append)
            self.assertTrue(self.wait_for(lambda: got == ["ok"]))
            self.assertEqual(fake.value, "false")
            self.assertTrue(self.wait_for(lambda: fake.value == "true"))               # sin que nadie llame a step()
            self.assertFalse(ctl.engaged)
        finally:
            w.shutdown()

    def test_pause_ends_by_itself_and_notifications_are_silenced_again(self):
        ctl, fake, _clock, _tmp = make(value="true")
        ctl.clock = time.time
        w = dnd.Worker(ctl, clock=time.time)
        try:
            w.set_want(True)
            self.assertTrue(self.wait_for(lambda: fake.value == "false"))
            w.pause(0.6)
            self.assertEqual(fake.value, "true")
            self.assertTrue(self.wait_for(lambda: fake.value == "false", timeout=5.0))   # vuelve solo al terminar la pausa
        finally:
            w.shutdown()


class RealRunnerTests(unittest.TestCase):
    def test_missing_command_does_not_raise(self):
        self.assertEqual(dnd.run_command(["no-existe-este-comando-focus-relay"]), (127, ""))

    def test_timeout_does_not_raise(self):
        self.assertEqual(dnd.run_command([sys.executable, "-c", "import time; time.sleep(5)"], timeout=0.3), (127, ""))


if __name__ == "__main__":
    unittest.main()
