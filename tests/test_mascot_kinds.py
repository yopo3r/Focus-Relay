"""Personajes nuevos (Luci y Volta), selección de personaje, inicio rápido de sesión y mascota como única interfaz."""
import importlib
import sys
import types
import unittest
from unittest import mock

try:
    from tests.test_mascot import FakeCanvas, _Root, _stub_ui, _W
except ImportError:                                                  # al correr con `discover -s tests`
    from test_mascot import FakeCanvas, _Root, _stub_ui, _W

MOODS = ("idle", "focus", "break", "party", "sleepy", "wary", "invite", "hello")


class _Menu(_W):
    """Menú falso que recuerda sus entradas: ('command'|'cascade'|'separator', etiqueta, acción o submenú)."""
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.items = []

    def add_command(self, label="", command=None, **kw):
        self.items.append(("command", label, command))

    def add_cascade(self, label="", menu=None, **kw):
        self.items.append(("cascade", label, menu))

    def add_separator(self, **kw):
        self.items.append(("separator", "", None))

    def tk_popup(self, *a, **kw):
        _Menu.last = self

    def labels(self):
        return [i[1] for i in self.items if i[0] != "separator"]


def _import_mascot(extra=None):
    mods = {"ui": _stub_ui()}
    mods.update(extra or {})
    patcher = mock.patch.dict(sys.modules, mods)
    patcher.start()
    for name in ("mascot", "mascot_spark", "mascot_volta"):
        sys.modules.pop(name, None)
    return importlib.import_module("mascot"), patcher


class SparkDrawingTests(unittest.TestCase):
    def setUp(self):
        self.m, patcher = _import_mascot()
        self.addCleanup(patcher.stop)
        self.addCleanup(lambda: [sys.modules.pop(n, None) for n in ("mascot", "mascot_spark", "mascot_volta")])

    def test_draws_in_every_mood_level_frame_palette_and_option(self):
        for pal in list(self.m.PALETTES) + ["no-existe", None]:
            for mood in MOODS:
                for level in range(4):
                    for frame in (0, 5, 22, 47):
                        for fx in (False, True):
                            for blink, poke in ((False, 0), (True, 4)):
                                c = FakeCanvas()
                                self.m.draw_spark(c, mood, frame, level, blink=blink, poke=poke, shadow="#ccc", palette=pal, fx=fx)
                                self.assertGreater(c.items, 15, (mood, level))

    def test_it_grows_with_the_streak(self):
        counts = []
        for level in range(4):
            c = FakeCanvas()
            self.m.draw_spark(c, "idle", 7, level)                 # frame en que las chispas del nivel 3 se ven a los lados
            counts.append(c.items)
        self.assertEqual(counts, sorted(counts))
        self.assertGreater(counts[3], counts[0])
        c0, c2 = FakeCanvas(), FakeCanvas()
        self.m.draw_spark(c0, "idle", 7, 0)
        self.m.draw_spark(c2, "idle", 7, 2)
        self.assertGreater(c2.kinds["create_line"], c0.kinds["create_line"])        # nervaduras en las alas

    def test_sleepy_has_no_light(self):
        awake, asleep = FakeCanvas(), FakeCanvas()
        self.m.draw_spark(awake, "idle", 3, 3, fx=True)
        self.m.draw_spark(asleep, "sleepy", 3, 3, fx=True)
        self.assertLess(asleep.items, awake.items)

    def test_renders_with_pillow_canvases(self):
        try:
            from PIL import Image  # noqa: F401
        except ImportError:
            self.skipTest("sin Pillow")
        for mood in MOODS:
            sc = self.m.SmoothCanvas(72, 2)
            self.m.draw_spark(sc, mood, 9, 3, shadow="#b9b9c4", fx=True)
            img = sc.finish("solid", "#f4f5fb")
            self.assertEqual(img.size, (72, 72))
            self.assertGreater(len(img.getcolors(100_000)), 40)
            px = self.m.PixelCanvas("#f4f5fb")
            self.m.draw_spark(px, mood, 9, 3, fx=True)
            colors = {c for _n, c in px.im.getcolors(10_000)}
            self.assertLess(len(colors), 45)                       # pixel art: pocos colores planos
            self.assertIn((0xf4, 0xf5, 0xfb), colors)

    def test_the_two_characters_are_different_drawings(self):
        a, b = FakeCanvas(), FakeCanvas()
        self.m.draw_spark(a, "idle", 3, 1)
        self.m.draw(b, "idle", 3, 1)
        self.assertNotEqual(a.calls, b.calls)
        self.assertGreater(a.kinds.get("create_polygon", 0), b.kinds.get("create_polygon", 0))      # alas

    def test_kind_registry(self):
        self.assertEqual(self.m.DEFAULT_KIND, "spark")
        self.assertEqual(self.m.KINDS, ("spark", "sprout", "volta"))
        for bad in (None, "", "otro", 3):
            self.assertEqual(self.m.kind_for(bad), "spark")
        for good in self.m.KINDS:
            self.assertEqual(self.m.kind_for(good), good)
        self.assertIs(self.m.drawer_for("sprout"), self.m.draw)
        self.assertIs(self.m.drawer_for("spark"), self.m.draw_spark)
        self.assertIs(self.m.drawer_for("volta"), self.m.draw_volta)
        self.assertIs(self.m.drawer_for("???"), self.m.draw_spark)
        import config
        for kind in self.m.KINDS:                                    # la configuración acepta todos los personajes
            self.assertEqual(config.migrate({"mascot_kind": kind})["mascot_kind"], kind)


class QuickStartTests(unittest.TestCase):
    def setUp(self):
        import esp_client
        import quickstart
        self.q, self.e = quickstart, esp_client
        self.calls = []
        self.engine = mock.Mock()
        self.engine.snapshot.return_value = {"ejecutando": False}
        for target, value in (("start_session", lambda url, m, act="": (self.calls.append(("timer", url, m, act)), self.result)[1]),
                              ("_local", lambda: types.SimpleNamespace(ENGINE=self.engine))):
            p = mock.patch.object(esp_client, target, value)
            p.start()
            self.addCleanup(p.stop)
        self.result = ("ok", "")

    def test_choices_depend_on_the_connection_mode(self):
        local = self.q.choices({"connection_mode": "local"})
        self.assertEqual([c for c in local if c], [("pomodoro", None), ("stopwatch", None)] + [("timer", m) for m in self.q.TIMER_MINUTES])
        self.assertIn(None, local)
        device = self.q.choices({"connection_mode": "device", "esp_url": "http://192.168.1.50"})
        self.assertEqual(device, [("timer", m) for m in self.q.TIMER_MINUTES])

    def test_timer_reports_what_the_device_answers(self):
        cfg = {"connection_mode": "device", "esp_url": "http://192.168.1.50", "next_activity": " Cálculo "}
        for status, expected in (("ok", None), ("busy", "iniciarOcupado"), ("old_firmware", "iniciarFirmware"),
                                 ("error", "iniciarError"), ("???", "iniciarError")):
            self.result = (status, "x")
            self.assertEqual(self.q.start(cfg, "timer", 45), expected, status)
        kind, url, minutes, act = self.calls[0]
        self.assertEqual((kind, minutes, act), ("timer", 45, "Cálculo"))
        self.assertEqual(url, "http://192.168.1.50")

    def test_pomodoro_and_stopwatch_only_in_app_mode(self):
        cfg = {"connection_mode": "local", "next_activity": "Leer"}
        self.assertIsNone(self.q.start(cfg, "pomodoro"))
        self.engine.set_mode.assert_called_with("P")
        self.engine.start.assert_called_with(activity="Leer")
        self.assertIsNone(self.q.start(cfg, "stopwatch"))
        self.engine.set_mode.assert_called_with("C")
        self.assertEqual(self.q.start({"connection_mode": "device", "esp_url": "http://192.168.1.50"}, "pomodoro"), "iniciarError")

    def test_nothing_starts_over_a_running_session(self):
        self.engine.snapshot.return_value = {"ejecutando": True}
        self.assertEqual(self.q.start({"connection_mode": "local"}, "pomodoro"), "iniciarOcupado")
        self.engine.set_mode.assert_not_called()                  # set_mode detendría la que corre
        self.engine.start.assert_not_called()

    def test_timer_in_app_mode_uses_the_local_engine(self):
        self.result = ("ok", "")
        self.assertIsNone(self.q.start({"connection_mode": "local"}, "timer", 25))
        self.assertEqual(self.calls[0][1], self.e.LOCAL)


class MascotMenuTests(unittest.TestCase):
    def setUp(self):
        fake = types.ModuleType("tkinter")
        fake.Toplevel = fake.Frame = fake.Label = fake.Canvas = _W
        fake.Menu = _Menu
        fake.PhotoImage = _W
        fake.TclError = type("TclError", (Exception,), {})
        self.m, patcher = _import_mascot({"tkinter": fake})
        self.addCleanup(patcher.stop)
        self.addCleanup(lambda: [sys.modules.pop(n, None) for n in ("mascot", "mascot_spark", "mascot_volta")])
        quiet = mock.patch("builtins.print")                       # el dibujo real necesita un Tk de verdad: aquí solo se prueba el menú
        quiet.start()
        self.addCleanup(quiet.stop)
        import i18n
        i18n.set_language("es")
        self.cfg = {"mascot": True, "mascot_size": 110, "mascot_x": None, "mascot_y": None, "connection_mode": "local"}
        self.estado, self.started, self.quit, self.root = None, [], [], _Root()

    def make(self, **kw):
        win = self.m.MascotWindow(self.root, lambda: (self.estado, 0), lambda: dict(self.cfg), lambda **k: self.cfg.update(k),
                                  lambda: {"idle": "hola", "hello_m": "a", "hello_t": "b", "hello_n": "c"}, lambda: 3,
                                  lambda: None, **kw)
        win._tick()
        return win

    def menu_of(self, win):
        win._menu(types.SimpleNamespace(x_root=5, y_root=5))
        return _Menu.last

    def quick(self):
        return lambda kind, minutes: self.started.append((kind, minutes))

    def test_quick_start_is_the_first_entry_when_idle(self):
        win = self.make(start_session=self.quick())
        menu = self.menu_of(win)
        self.assertEqual(menu.items[0][:2], ("cascade", "Iniciar sesión"))
        sub = menu.items[0][2]
        self.assertEqual(sub.labels(), ["Pomodoro", "Cronómetro"] + [f"Temporizador · {m} min" for m in (15, 25, 45, 60)])
        pom = next(i for i in sub.items if i[1] == "Pomodoro")
        pom[2]()
        t45 = next(i for i in sub.items if i[1] == "Temporizador · 45 min")
        t45[2]()
        self.assertEqual(self.started, [("pomodoro", None), ("timer", 45)])

    def test_no_quick_start_while_a_session_runs_or_without_the_callback(self):
        win = self.make(start_session=self.quick())
        self.estado = {"ejecutando": True, "modo": "T"}
        self.assertNotIn("Iniciar sesión", self.menu_of(win).labels())
        self.estado = None
        self.assertNotIn("Iniciar sesión", self.menu_of(self.make()).labels())

    def test_device_mode_offers_only_timers(self):
        self.cfg.update(connection_mode="device", esp_ip="192.168.1.50")
        win = self.make(start_session=self.quick())
        sub = self.menu_of(win).items[0][2]
        self.assertEqual(sub.labels(), [f"Temporizador · {m} min" for m in (15, 25, 45, 60)])

    def test_normal_mascot_can_be_hidden_but_not_quit(self):
        labels = self.menu_of(self.make(quit_app=lambda: self.quit.append(1))).labels()
        self.assertIn("Ocultar mascota", labels)
        self.assertNotIn("Salir de Focus Relay", labels)

    def test_only_ui_mascot_can_quit_and_cannot_hide(self):
        win = self.make(only_ui=True, quit_app=lambda: self.quit.append(1))
        menu = self.menu_of(win)
        self.assertNotIn("Ocultar mascota", menu.labels())
        next(i for i in menu.items if i[1] == "Salir de Focus Relay")[2]()
        self.assertEqual(self.quit, [1])

    def test_only_ui_mascot_without_a_quit_callback_offers_neither(self):
        labels = self.menu_of(self.make(only_ui=True)).labels()
        self.assertNotIn("Ocultar mascota", labels)             # ocultarla no serviría: sigue siendo lo único a la vista
        self.assertNotIn("Salir de Focus Relay", labels)

    def test_if_the_state_cannot_be_read_no_session_is_offered(self):
        win = self.make(start_session=self.quick())
        def broken():
            raise RuntimeError("sin estado")
        win.get_state = broken
        self.assertNotIn("Iniciar sesión", self.menu_of(win).labels())

    def test_tell_keeps_the_latest_message(self):
        win = self.make()
        for text in ("uno", "dos", "tres", "cuatro"):
            win.tell(text)
        win._tick()
        self.assertEqual(win.message, "cuatro")

    def test_only_ui_mascot_shows_even_if_turned_off_in_settings(self):
        self.cfg["mascot"] = False
        self.assertIsNone(self.make().top)
        self.assertIsNotNone(self.make(only_ui=True).top)

    def test_tell_shows_a_bubble_even_with_texts_off(self):
        self.cfg["mascot_text"] = False
        win = self.make()
        win._hide_bubble("prueba")
        win.tell("Hola desde la app")
        win._tick()
        self.assertTrue(win._bubble_on)
        self.assertEqual(win.message, "Hola desde la app")
        win._hide_bubble("prueba")
        win._show_bubble("normal")                                 # el globo normal sí respeta el ajuste
        self.assertFalse(win._bubble_on)


class _Rec(FakeCanvas):
    """Como FakeCanvas, pero recuerda también los argumentos con nombre (colores, grosores)."""
    def __init__(self):
        super().__init__()
        self.log = []

    def __getattr__(self, name):
        if name.startswith("create_"):
            def make(*args, **kw):
                self.items += 1
                self.kinds[name] = self.kinds.get(name, 0) + 1
                self.calls.append((name, args))
                self.log.append((name, args, kw))
                return self.items
            return make
        raise AttributeError(name)

    def fills(self, name=None):
        return [kw.get("fill") for n, _a, kw in self.log if name in (None, n)]


class VoltaDrawingTests(unittest.TestCase):
    def setUp(self):
        self.m, patcher = _import_mascot()
        self.addCleanup(patcher.stop)
        self.addCleanup(lambda: [sys.modules.pop(n, None) for n in ("mascot", "mascot_spark", "mascot_volta")])
        self.v = importlib.import_module("mascot_volta")

    def _lit(self, mood="idle", level=0, frame=5):
        c = _Rec()
        self.m.draw_volta(c, mood, frame, level)
        return sum(1 for f in c.fills("create_rectangle") if f in self.v.METER)

    def test_draws_in_every_mood_level_frame_palette_and_option(self):
        for pal in list(self.m.PALETTES) + ["no-existe", None]:
            for mood in MOODS:
                for level in range(4):
                    for frame in (0, 5, 22, 47):
                        for fx in (False, True):
                            for blink, poke in ((False, 0), (True, 4)):
                                c = FakeCanvas()
                                self.m.draw_volta(c, mood, frame, level, blink=blink, poke=poke, shadow="#ccc", palette=pal, fx=fx)
                                self.assertGreater(c.items, 25, (mood, level))

    def test_everything_stays_inside_the_drawing_grid(self):
        for mood in MOODS:
            for level in range(4):
                for frame in range(0, 60, 3):
                    for fx, poke in ((False, 0), (True, 0), (True, 5)):
                        c = FakeCanvas()
                        self.m.draw_volta(c, mood, frame, level, poke=poke, fx=fx)
                        limit = (-6, 100) if fx else (-1, 97)           # el confeti de la fiesta entra y sale a propósito
                        for name, args in c.calls:
                            if name == "create_text":
                                continue
                            for v in args:
                                if isinstance(v, (int, float)):
                                    self.assertTrue(limit[0] <= v <= limit[1], (mood, level, frame, fx, name, v))

    def test_the_charge_meter_fills_with_the_streak(self):
        self.assertEqual([self._lit(level=lv) for lv in range(4)], [1, 2, 3, 4])
        self.assertEqual({self._lit(level=3, frame=f) for f in range(12)}, {3, 4})        # el último tramo parpadea al estrenarse
        self.assertEqual(self._lit("sleepy", 3), 0)                       # dormido: «sin batería»
        self.assertEqual(self._lit("focus", 3), 0)                        # concentrado: el cuaderno tapa el medidor
        self.assertEqual(self._lit("party", 2), 3)

    def test_the_arc_between_the_prongs_gets_more_frequent_with_the_streak(self):
        frames = range(240)
        share = [sum(1 for f in frames if self.v.arc_strength("idle", f, lv, 0) > 0) / 240.0 for lv in range(4)]
        self.assertEqual(share[0], 0.0)
        self.assertTrue(all(a < b for a, b in zip(share, share[1:])), share)
        self.assertEqual(self.v.arc_strength("party", 3, 0, 0), 1.0)
        self.assertEqual(self.v.arc_strength("idle", 3, 0, 5), 1.0)       # al acariciarlo también salta
        for f in frames:
            self.assertEqual(self.v.arc_strength("sleepy", f, 3, 0), 0.0)
            self.assertEqual(self.v.arc_strength("focus", f, 0, 0), 0.0)       # concentrado: sin chispazos…
            self.assertEqual(self.v.arc_strength("focus", f, 1, 0), 0.0)
            self.assertLessEqual(self.v.arc_strength("focus", f, 3, 0), 0.5)   # …y con racha larga, solo uno suave de vez en cuando
        self.assertTrue(any(self.v.arc_strength("focus", f, 3, 0) > 0 for f in frames))
        self.assertTrue(any(self.v.arc_strength("focus", f, 3, 0) == 0 for f in frames))

    def test_the_arc_is_only_drawn_when_it_jumps(self):
        quiet, lively, asleep = _Rec(), _Rec(), _Rec()
        self.m.draw_volta(quiet, "idle", 3, 0)
        self.m.draw_volta(lively, "party", 3, 0)
        self.m.draw_volta(asleep, "sleepy", 3, 3)
        arcs = lambda c: sum(1 for f in c.fills("create_line") if f == self.v.ARC)               # noqa: E731
        self.assertEqual(arcs(quiet), 0)
        self.assertGreaterEqual(arcs(lively), 1)
        self.assertEqual(arcs(asleep), 0)

    def test_cheeks_are_colored_except_when_asleep(self):
        cheek = self.m.PALETTES["peach"][3]
        awake, asleep = _Rec(), _Rec()
        self.m.draw_volta(awake, "idle", 3, 0)
        self.m.draw_volta(asleep, "sleepy", 3, 0)
        self.assertEqual(awake.fills("create_oval").count(cheek), 2)
        self.assertEqual(asleep.fills("create_oval").count(cheek), 0)

    def test_it_grows_with_the_streak(self):
        def shape(level, frame=7):
            c = FakeCanvas()
            self.m.draw_volta(c, "idle", frame, level)
            return c
        seen = [shape(lv) for lv in range(4)]
        counts = [c.items for c in seen]
        self.assertEqual(counts, sorted(counts))
        self.assertGreater(seen[2].kinds["create_oval"], seen[1].kinds["create_oval"])        # aureola desde los 4 días
        self.assertEqual(seen[1].kinds["create_oval"], seen[0].kinds["create_oval"])
        asleep = []
        for level in range(4):
            c = FakeCanvas()
            self.m.draw_volta(c, "sleepy", 7, level)
            asleep.append(c.items)
        self.assertEqual(len(set(asleep)), 1, asleep)                  # dormido no muestra nada de la racha (ni aureola ni descargas)
        week = [FakeCanvas() for _ in range(2)]
        for c, level in zip(week, (2, 3)):
            self.m.draw_volta(c, "idle", 2, level)                      # frame en que el arco salta en ambos niveles
        self.assertGreaterEqual(week[1].kinds["create_line"] - week[0].kinds["create_line"], 4)   # 2 descargas de 2 trazos desde los 7 días

    def test_the_tips_are_dim_when_asleep_and_warm_otherwise(self):
        self.assertEqual(self.v.tip_colors("sleepy", 5, 3), (self.v.GLOW_DIM, self.v.GLOW_DIM_EDGE))
        for mood in ("idle", "focus", "party", "break", "invite"):
            self.assertEqual(self.v.tip_colors(mood, 5, 1)[1], self.v.GLOW_EDGE)
        with mock.patch.object(self.v.ui, "mix", lambda a, b, t: "%s|%s|%.2f" % (a, b, t)):      # el «mix» de la prueba no mezcla
            self.assertNotEqual(self.v.tip_colors("idle", 0, 0), self.v.tip_colors("idle", 8, 0))     # late en reposo
            self.assertEqual(self.v.tip_colors("focus", 0, 0), self.v.tip_colors("focus", 8, 0))      # concentrado: fijo
            self.assertNotEqual(self.v.tip_colors("sleepy", 0, 0), self.v.tip_colors("idle", 0, 0))

    def test_only_the_body_follows_the_palette(self):
        a, b = _Rec(), _Rec()
        self.m.draw_volta(a, "idle", 3, 3, palette="peach")
        self.m.draw_volta(b, "idle", 3, 3, palette="mint")
        fa, fb = set(a.fills()), set(b.fills())
        body_a, body_b = self.m.PALETTES["peach"][0], self.m.PALETTES["mint"][0]
        self.assertIn(body_a, fa)
        self.assertNotIn(body_a, fb)
        self.assertIn(body_b, fb)
        for fixed in (self.v.CABLE, self.v.BAND, self.v.CAP, self.v.METER[0], self.v.COPPER):    # lo demás no cambia
            self.assertIn(fixed, fa)
            self.assertIn(fixed, fb)

    def test_shape_helpers(self):
        pts = self.v.rounded_points(10, 20, 50, 60, 8)
        xs, ys = pts[0::2], pts[1::2]
        self.assertAlmostEqual(min(xs), 10, places=6)
        self.assertAlmostEqual(max(xs), 50, places=6)
        self.assertAlmostEqual(min(ys), 20, places=6)
        self.assertAlmostEqual(max(ys), 60, places=6)
        self.assertEqual(len(self.v.rounded_points(0, 0, 4, 4, 99)), 4 * 7 * 2)
        big = self.v.rounded_points(0, 0, 4, 4, 99)                                      # el radio se limita a la mitad
        self.assertTrue(all(-1e-9 <= v <= 4 + 1e-9 for v in big), big)
        below = self.v.clip_below(self.v.rounded_points(0, 0, 40, 40, 10), 33)           # corta justo dentro de una esquina
        self.assertTrue(len(below) >= 6 and min(below[1::2]) == 33 and max(below[1::2]) == 40)
        edge = [x for x, y in zip(below[0::2], below[1::2]) if y == 33]
        self.assertEqual(len(edge), 2)                                                   # el corte une los dos lados
        self.assertEqual(self.v.clip_below(self.v.rounded_points(0, 0, 40, 40, 10), 50), [])
        line = self.v.curve([(0, 0), (10, 8), (20, 0)])
        self.assertEqual(line[:2], [0, 0])
        self.assertEqual(line[-2:], [20, 0])
        self.assertGreater(len(line), 6)
        zz = self.v.zigzag(30, 66, 22, 1.0, 5)
        self.assertEqual((zz[0], zz[-2]), (30, 66))
        self.assertAlmostEqual(zz[1], 22, places=6)                       # los extremos quedan pegados a las puntas
        self.assertAlmostEqual(zz[-1], 22, places=6)
        self.assertTrue(any(abs(y - 22) > 1 for y in zz[3:-3:2]))        # y en medio tiembla
        for frame in range(40):                                           # junto al borde de arriba no se sale del dibujo
            self.assertTrue(all(y >= 1.5 for y in self.v.zigzag(30, 66, 4, 1.0, frame)[1::2]))
        self.assertNotEqual(self.v.zigzag(30, 66, 22, 1.0, 5), self.v.zigzag(30, 66, 22, 1.0, 6))      # tiembla con el cuadro

    def test_renders_with_pillow_canvases(self):
        try:
            from PIL import Image  # noqa: F401
        except ImportError:
            self.skipTest("sin Pillow")
        for mood in MOODS:
            sc = self.m.SmoothCanvas(72, 2)
            self.m.draw_volta(sc, mood, 9, 3, shadow="#b9b9c4", fx=True)
            img = sc.finish("solid", "#f4f5fb")
            self.assertEqual(img.size, (72, 72))
            self.assertGreater(len(img.getcolors(100_000)), 60)               # es el más colorido
            px = self.m.PixelCanvas("#f4f5fb")
            self.m.draw_volta(px, mood, 9, 3, fx=True)
            colors = {c for _n, c in px.im.getcolors(10_000)}
            self.assertLess(len(colors), 70)                                  # pixel art: pocos colores planos
            self.assertIn((0xf4, 0xf5, 0xfb), colors)

    def test_it_is_a_different_drawing_from_the_other_two(self):
        a, b, c = FakeCanvas(), FakeCanvas(), FakeCanvas()
        self.m.draw_volta(a, "idle", 3, 1)
        self.m.draw_spark(b, "idle", 3, 1)
        self.m.draw(c, "idle", 3, 1)
        self.assertNotEqual(a.calls, b.calls)
        self.assertNotEqual(a.calls, c.calls)
        self.assertGreater(a.kinds["create_polygon"], b.kinds["create_polygon"])         # cuerpo, puntas y tapa son polígonos

    def test_party_and_poke_add_confetti_and_hearts(self):
        calm, party, poked = FakeCanvas(), FakeCanvas(), FakeCanvas()
        self.m.draw_volta(calm, "idle", 3, 0, fx=True)
        self.m.draw_volta(party, "party", 3, 0, fx=True)
        self.m.draw_volta(poked, "idle", 3, 0, poke=5, fx=True)
        self.assertGreater(party.items, calm.items + 8)
        self.assertGreater(poked.kinds["create_polygon"], calm.kinds["create_polygon"])


class ConfigKindTests(unittest.TestCase):
    def test_default_and_migration(self):
        import config
        self.assertEqual(config.DEFAULT_CONFIG["mascot_kind"], "spark")
        self.assertEqual(config.migrate({"mascot_kind": "x"})["mascot_kind"], "spark")
        self.assertEqual(config.migrate({"mascot_kind": "sprout"})["mascot_kind"], "sprout")
        self.assertEqual(config.migrate({"mascot_kind": "volta"})["mascot_kind"], "volta")
        self.assertEqual(config.DEFAULT_CONFIG["startup_mascot_only"], False)


if __name__ == "__main__":
    unittest.main()
