import importlib
import random
import sys
import time
import types
import unittest
from unittest import mock


class FakeCanvas:
    """Canvas mínimo: acepta cualquier create_* y cuenta las formas (así se prueba el dibujo sin tkinter)."""

    def __init__(self):
        self.items = 0
        self.kinds = {}
        self.calls = []

    def delete(self, *_):
        self.items = 0
        self.kinds = {}
        self.calls = []

    def __getattr__(self, name):
        if name.startswith("create_"):
            def make(*args, **kw):
                self.items += 1
                self.kinds[name] = self.kinds.get(name, 0) + 1
                self.calls.append((name, args))
                return self.items
            return make
        raise AttributeError(name)


def _stub_ui():
    ui = types.ModuleType("ui")
    ui.CANVAS, ui.SURFACE, ui.INK, ui.MUTED, ui.PRIMARY = "#f4f5fb", "#ffffff", "#111111", "#666666", "#5b5bd6"
    ui.mix = lambda a, b, t: a
    ui.F = lambda name: ("TkDefaultFont", 10)
    return ui


class MascotLogicTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(sys.modules, {"ui": _stub_ui()})
        patcher.start()
        self.addCleanup(patcher.stop)
        sys.modules.pop("mascot", None)
        self.m = importlib.import_module("mascot")
        self.addCleanup(lambda: sys.modules.pop("mascot", None))

    def test_bubble_seconds_scales_with_text(self):
        self.assertGreaterEqual(self.m.bubble_seconds("hola"), self.m.BUBBLE_SECONDS)
        self.assertGreater(self.m.bubble_seconds("x" * 150), self.m.bubble_seconds("x" * 30))

    def test_every_palette_draws_and_unknown_falls_back(self):
        for name in list(self.m.PALETTES) + ["no-existe", None]:
            c = FakeCanvas()
            self.m.draw(c, "idle", 1, 1, palette=name)
            self.assertTrue(c.items)
        self.assertEqual(self.m.palette_for("no-existe"), self.m.PALETTES["peach"])

    MOODS_ALL = ("idle", "focus", "break", "party", "sleepy", "wary", "invite", "hello")

    def test_extra_animations_draw_in_every_mood_and_add_items(self):
        for mood in self.MOODS_ALL:
            for level in (0, 1, 3):
                for frame in (0, 7, 33, 61):
                    a, b = FakeCanvas(), FakeCanvas()
                    self.m.draw(a, mood, frame, level, fx=False)
                    self.m.draw(b, mood, frame, level, fx=True)
                    self.assertGreaterEqual(b.items, a.items)
        c = FakeCanvas()
        self.m.draw(c, "idle", 5, 0, poke=3, fx=True)                 # corazones al acariciarlo
        self.assertTrue(c.items)

    def test_pixel_canvas_renders_every_mood_without_smoothing(self):
        try:
            from PIL import Image  # noqa: F401
        except ImportError:
            self.skipTest("sin Pillow")
        bg = "#f4f5fb"
        for mood in self.MOODS_ALL:
            for fx in (False, True):
                px = self.m.PixelCanvas(bg)
                self.m.draw(px, mood, 9, 3, fx=fx, shadow="#b9b9c4")
                self.assertEqual(px.im.size, (self.m.PIXEL_GRID, self.m.PIXEL_GRID))
                colors = {c for _n, c in px.im.getcolors(10_000)}
                self.assertGreater(len(colors), 4)
                self.assertLess(len(colors), 40)                       # sin degradados: pocos colores planos
                self.assertIn((0xf4, 0xf5, 0xfb), colors)              # el fondo queda intacto (transparencia)

    def test_smooth_canvas_is_antialiased_and_handles_all_modes(self):
        try:
            from PIL import Image  # noqa: F401
        except ImportError:
            self.skipTest("sin Pillow")
        for mood in self.MOODS_ALL:
            sc = self.m.SmoothCanvas(64, 3)
            self.m.draw(sc, mood, 9, 3, fx=True, shadow="#b9b9c4")
            solid = sc.finish("solid", "#f4f5fb")
            self.assertEqual(solid.size, (64, 64))
            self.assertEqual(solid.mode, "RGB")
            self.assertGreater(len(solid.getcolors(100_000)), 60)     # muchos tonos intermedios = bordes suaves
            self.assertEqual(sc.finish("rgba").mode, "RGBA")
            key = sc.finish("key", "#010203", "#c9a77e")
            cols = {c for _n, c in key.getcolors(100_000)}
            self.assertIn((1, 2, 3), cols)                            # el fondo es exactamente el color transparente
            # sin halo: ningún píxel «casi transparente» (cerca del color clave pero distinto)
            near = [c for c in cols if c != (1, 2, 3) and max(abs(c[0] - 1), abs(c[1] - 2), abs(c[2] - 3)) < 12]
            self.assertEqual(near, [])

    def test_wary_mood_and_flag(self):
        self.assertEqual(self.m.mood_for({"ejecutando": True, "modo": "T"}, wary=True), "wary")
        self.assertEqual(self.m.mood_for(None, party_until=time.time() + 5, wary=True), "party")
        self.assertFalse(self.m.is_wary())
        self.m.set_wary(True)
        self.assertTrue(self.m.is_wary())
        self.m.set_wary(False)
        self.assertFalse(self.m.is_wary())
        c = FakeCanvas()
        self.m.draw(c, "wary", 30, 0)
        self.assertTrue(c.items)

    def test_anim_delay_adapts(self):
        m = self.m
        self.assertLess(m.anim_delay("party"), m.anim_delay("idle"))
        self.assertLess(m.anim_delay("idle", poke_left=5), m.anim_delay("idle"))
        self.assertGreaterEqual(m.anim_delay("idle", eco=True), 700)
        self.assertGreater(m.anim_delay("idle", draw_ms=60), m.anim_delay("idle"))      # equipo lento: espacia los cuadros
        self.assertLessEqual(m.anim_delay("idle", draw_ms=10_000), 1500)

    def test_invite_face_draws(self):
        c = FakeCanvas()
        self.m.draw(c, "invite", 7, 1)
        self.assertTrue(c.items)

    def test_greeting_by_time_of_day_and_name(self):
        import random as _r
        tx = {"hello_m": "buen día|hola m", "hello_t": "tarde", "hello_n": "noche", "hello_name": "Hola, {name}!|{name}, ¡aquí!"}
        g = self.m.greeting_pool
        self.assertEqual(g(tx, "", hour=8), ["buen día", "hola m"])
        self.assertEqual(g(tx, "", hour=15), ["tarde"])
        self.assertEqual(g(tx, "", hour=23), ["noche"])
        self.assertEqual(g(tx, "", hour=3), ["noche"])

        class Always(_r.Random):
            def random(self):
                return 0.0
        self.assertEqual(g(tx, "Yopo", hour=8, rng=Always()), ["Hola, Yopo!", "Yopo, ¡aquí!"])

    def test_growth_levels(self):
        g = self.m.growth_level
        self.assertEqual([g(0), g(1), g(2), g(3), g(4), g(6), g(7), g(100)], [0, 0, 1, 1, 2, 2, 3, 3])

    def test_mood(self):
        f = self.m.mood_for
        run = {"ejecutando": True, "modo": "T"}
        self.assertEqual(f(run, now=10, hour=12), "focus")
        self.assertEqual(f({"ejecutando": True, "modo": "P", "fase": "D"}, now=10, hour=12), "break")
        self.assertEqual(f({"ejecutando": True, "modo": "P", "fase": "W"}, now=10, hour=12), "focus")
        self.assertEqual(f(None, now=10, hour=12), "idle")
        self.assertEqual(f(None, now=10, hour=3), "sleepy")
        self.assertEqual(f(run, party_until=20, now=10, hour=12), "party")      # la fiesta gana
        self.assertEqual(f(run, party_until=5, now=10, hour=12), "focus")

    def test_pools_and_pick(self):
        texts = {"idle": "a|b |", "focus": "x", "streak": "{n} días"}
        self.assertEqual(self.m.message_pool("idle", texts, custom=["mía"], streak=3), ["a", "b", "mía", "3 días"])
        self.assertEqual(self.m.message_pool("focus", texts, custom=["mía"]), ["x", "mía"])
        self.assertEqual(self.m.message_pool("break", texts, custom=["mía"]), [])
        rng = random.Random(1)
        self.assertEqual(self.m.pick(["solo"], "solo", rng), "solo")
        for _ in range(20):
            self.assertNotEqual(self.m.pick(["a", "b"], "a", rng), "a")
        self.assertEqual(self.m.pick([], "x"), "")

    def test_draw_all_states_without_errors(self):
        for mood in self.m.MOODS:
            for level in range(4):
                for frame in (0, 1, 7, 50):
                    c = FakeCanvas()
                    self.m.draw(c, mood, frame, level, blink=bool(frame % 2), poke=frame % 5)
                    self.assertGreater(c.items, 10)

    def test_scaled_canvas_scales_coordinates_widths_and_fonts(self):
        seen = []

        class Rec:
            def delete(self, *a):
                pass

            def create_line(self, *a, **kw):
                seen.append(("line", a, kw))

            def create_text(self, *a, **kw):
                seen.append(("text", a, kw))
        sc = self.m.Scaled(Rec(), 192)                      # el doble de la cuadrícula de 96
        sc.create_line(1, 2, 3, 4, width=2, fill="#000")
        sc.create_text(10, 10, text="z", font=("TkDefaultFont", 12, "bold"))
        self.assertEqual(seen[0][1], (2.0, 4.0, 6.0, 8.0))
        self.assertEqual(seen[0][2]["width"], 4)
        self.assertEqual(seen[1][2]["text"], "z")
        self.assertEqual(seen[1][2]["font"], ("TkDefaultFont", 24, "bold"))

    def test_draw_scaled_at_every_size(self):
        for px in (self.m.MIN_PX, self.m.DEFAULT_PX, self.m.MAX_PX):
            c = FakeCanvas()
            self.m.draw(self.m.Scaled(c, px), "focus", 3, 2, shadow="#bbbbbb")
            self.assertGreater(c.items, 10)

    def test_clamps(self):
        self.assertEqual(self.m.clamp_size(5), self.m.MIN_PX)
        self.assertEqual(self.m.clamp_size(9999), self.m.MAX_PX)
        self.assertEqual(self.m.clamp_size("x"), self.m.DEFAULT_PX)
        self.assertEqual(self.m.clamp_pos(-50, 5000, 100, 100, 1920, 1080), (0, 980))
        self.assertEqual(self.m.clamp_pos(1900, 10, 100, 100, 1920, 1080), (1820, 10))
        self.assertEqual(self.m.clamp_pos(10, 10, 3000, 100, 1920, 1080), (0, 10))      # más grande que la pantalla

    def test_messages_exist_in_every_language(self):
        import i18n
        keys = ("mascotaIdle", "mascotaFoco", "mascotaDescanso", "mascotaFiesta", "mascotaSueno", "mascotaToque")
        for code in i18n.LANGS if hasattr(i18n, "LANGS") else ["es", "en"]:
            code = code[0] if isinstance(code, (tuple, list)) else code
            for k in keys:
                self.assertGreaterEqual(len(self.m.split_pool(i18n.get(k, code))), 3, (code, k))
            self.assertIn("{n}", i18n.get("mascotaRacha", code))


class _W:
    """Widget falso: acepta cualquier método y recuerda configuración básica."""
    def __init__(self, *a, **kw):
        self.opts, self._mapped, self._after = dict(kw), False, []
        self.geom = None
        self.geom_at_map = "nunca"
        self.calls_made = []

    def __getattr__(self, name):
        def any_method(*a, **kw):
            if name == "destroy":
                self._dead = True
            if name in ("pack", "pack_configure"):
                self._mapped = True           # como Tk real: pack_configure también empaca un widget oculto
            elif name in ("pack_forget", "withdraw"):
                self._mapped = False
            elif name == "deiconify":
                self._mapped = True
            elif name == "after":
                self._after.append(a)
            elif name == "geometry":
                self.geom = a[0]
            self.calls_made.append(name)
            if name == "deiconify":
                self.geom_at_map = self.geom
            elif name == "configure":
                self.opts.update(kw)
            return None
        return any_method

    def winfo_ismapped(self):
        return self._mapped

    _dead = False

    def winfo_exists(self):
        return not self._dead

    def winfo_viewable(self):
        return self._mapped

    def winfo_manager(self):
        return "pack" if self._mapped else ""

    def _xy(self):
        g = getattr(self, "geom", None) or ""
        return [int(v) for v in g.split("+")[-2:]] if g.count("+") >= 2 else [0, 0]

    def winfo_rootx(self):
        return self._xy()[0]

    def winfo_rooty(self):
        return self._xy()[1]

    def winfo_screenwidth(self):
        return 1920

    def winfo_screenheight(self):
        return 1080

    def winfo_reqwidth(self):
        return max(self.opts.get("width", 0), 230 if self._mapped else 0, 110)

    def winfo_reqheight(self):
        return 110 + (40 if self._mapped else 0)


class _Root(_W):
    def __init__(self):
        super().__init__()
        self.jobs = []

    def after(self, ms, fn=None, *a):
        self.jobs.append(fn)


class MascotWindowTests(unittest.TestCase):
    def setUp(self):
        fake = types.ModuleType("tkinter")
        fake.Toplevel = fake.Frame = fake.Label = fake.Canvas = fake.Menu = _W
        fake.TclError = type("TclError", (Exception,), {})
        patcher = mock.patch.dict(sys.modules, {"ui": _stub_ui(), "tkinter": fake})
        patcher.start()
        self.addCleanup(patcher.stop)
        sys.modules.pop("mascot", None)
        self.m = importlib.import_module("mascot")
        self.addCleanup(lambda: sys.modules.pop("mascot", None))
        self.saved = {}
        self.cfg = {"mascot": True, "mascot_size": 110, "mascot_x": None, "mascot_y": None}
        self.estado = None
        self.celebrate = 0
        self.opened = []
        self.root = _Root()
        self.win = self.m.MascotWindow(
            self.root, lambda: (self.estado, self.celebrate), lambda: dict(self.cfg),
            lambda **kw: (self.saved.update(kw), self.cfg.update(kw)), lambda: {"idle": "hola|chao", "hello_m": "hm", "hello_t": "ht", "hello_n": "hn", "poke": "jiji|jaja",
                                                                                "party": "yay|bien"},
            lambda: 5, lambda: self.opened.append(1))

    def _ev(self, **kw):
        return types.SimpleNamespace(**kw)

    def test_create_default_position_and_destroy(self):
        self.root.jobs.pop()()                                   # primer ciclo (1 s)
        self.assertIsNotNone(self.win.top)
        self.assertEqual((self.win.mx, self.win.my), (1920 - 110 - 40, 1080 - 110 - 110))
        self.cfg["mascot"] = False
        self.win._tick()
        self.assertIsNone(self.win.top)

    def test_hidden_bubble_stays_hidden(self):
        self.win._tick()
        self.assertTrue(self.win._bubble_on)
        self.win.bubble_until = 0                                # el globo caduca
        for _ in range(5):
            self.win._anim()
            self.win._tick()
        self.assertFalse(self.win._bubble_on)       # no debe reaparecer vacío ni parpadear

    def test_mascot_window_never_resizes_with_bubble(self):
        self.win._tick()
        before = self.win.top.geom.split("+")[0]
        self.win.bubble_until = 0
        self.win._anim()
        self.assertFalse(self.win._bubble_on)
        self.win._say("idle")
        self.assertTrue(self.win._bubble_on)
        self.assertEqual(self.win.top.geom.split("+")[0], before)     # tamaño fijo: sin saltos al aparecer/desaparecer

    def test_double_click_opens_panel(self):
        self.win._tick()
        self.win._press(self._ev(x_root=10, y_root=10))
        self.win._double(self._ev(x_root=10, y_root=10))
        self.assertEqual(self.opened, [1])
        self.assertIsNone(self.win._drag)

    def test_click_shows_text_even_if_bubble_window_was_hidden(self):
        self.win._tick()
        self.win.bwin._mapped = False                  # el sistema ocultó la ventana del globo
        self.win._say("poke")
        self.assertTrue(self.win.bwin.winfo_viewable())

    def test_window_hidden_by_system_is_restored(self):
        self.win._tick()
        self.win.top._mapped = False
        self.win._tick()
        self.assertTrue(self.win.top.winfo_viewable())

    def test_font_size_applies_and_clamps(self):
        self.assertEqual(self.m.clamp_font(3), self.m.MIN_FONT)
        self.assertEqual(self.m.clamp_font(99), self.m.MAX_FONT)
        self.assertEqual(self.m.clamp_font("x"), self.m.DEFAULT_FONT)
        self.cfg["mascot_font"] = 16
        self.win._tick()
        self.assertEqual(self.win._font_pt, 16)

    def test_greets_once_on_first_window(self):
        self.win._tick()
        self.assertGreater(self.win.hello_until, 0)
        first = self.win.hello_until
        self.win._destroy()
        self.win._retry_at = 0
        self.win._tick()
        self.assertEqual(self.win.hello_until, first)          # al recrear la ventana no vuelve a saludar

    def test_recreated_after_being_destroyed_from_outside(self):
        self.win._tick()
        old = self.win.top
        old.destroy()                                   # p. ej. rebuild() al cambiar de tema cierra todas las ventanas
        self.win._retry_at = 0
        self.win._tick()
        self.assertIsNotNone(self.win.top)
        self.assertIsNot(self.win.top, old)
        self.assertTrue(self.win.top.winfo_exists())

    def test_windows_recreated_after_resume_from_sleep(self):
        self.win._tick()
        old = self.win.top
        self.win._last_tick = time.time() - 600            # el reloj saltó: el equipo estuvo suspendido
        self.win._retry_at = 0
        self.win._tick()
        self.assertIsNot(self.win.top, old)

    def test_windows_recreated_when_animation_stalls(self):
        self.win._tick()
        old = self.win.top
        self.win._anim_at = time.time() - 60               # el bucle de dibujo murió (p. ej. tras la «espera moderna»)
        self.win._tick()
        self.assertIsNot(self.win.top, old)

    def test_windows_recreated_when_clock_skews_from_monotonic(self):
        self.win._tick()
        old = self.win.top
        self.win._last_mono -= 0                           # el monotónico no avanzó, el reloj de pared sí (suspensión)
        self.win._last_tick = time.time() - 15
        self.win._tick()
        self.assertIsNot(self.win.top, old)

    def test_windows_recreated_on_unlock_and_screen_change(self):
        self.win._tick()
        old = self.win.top
        self.win._session_locked = lambda: True
        self.win._tick()
        self.assertIs(self.win.top, old)                   # bloqueada: aún no se toca
        self.win._session_locked = lambda: False
        self.win._tick()
        self.assertIsNone(self.win.top)                    # al desbloquear se destruye y espera unos segundos
        self.win._retry_at = 0
        self.win._tick()
        cur = self.win.top
        self.assertIsNot(cur, old)                         # ...y se vuelve a crear
        self.win._screen = (1, 1)
        self.win._tick()
        self.assertIsNone(self.win.top)                    # cambió la pantalla

    def test_position_recomputed_after_transient_small_screen(self):
        self.cfg["mascot_x"], self.cfg["mascot_y"] = 1500, 800
        self.win._tick()
        self.assertEqual((self.win.mx, self.win.my), (1500, 800))
        self.win._screen = (1, 1)
        self.win._screen_sig = lambda: (1, 1)               # aquí se prueba solo el recálculo de posición
        self.win.top.winfo_screenwidth = lambda: 300       # pantalla en transición: no se toca nada
        self.win._tick()
        self.assertEqual((self.win.mx, self.win.my), (1500, 800))
        self.win.top.winfo_screenwidth = lambda: 800       # pantalla más chica pero válida: se recorta...
        self.win.top.winfo_screenheight = lambda: 600
        self.win._tick()
        self.assertLess(self.win.mx, 800)
        self.win.top.winfo_screenwidth = lambda: 1920      # ...y al volver, regresa a la posición guardada
        self.win.top.winfo_screenheight = lambda: 1080
        self.win._tick()
        self.assertEqual((self.win.mx, self.win.my), (1500, 800))

    def test_first_bubble_is_placed_before_it_is_shown(self):
        self.win._tick()                                   # el saludo inicial se pide antes de conocer la posición
        self.assertTrue(self.win.bwin._mapped)
        self.assertNotIn(self.win.bwin.geom_at_map, (None, "nunca"))     # ya tenía su sitio cuando se mostró
        calls = self.win.bwin.calls_made
        self.assertLess(calls.index("geometry"), calls.index("deiconify"))
        self.assertIn("update_idletasks", calls[calls.index("geometry"):calls.index("deiconify")])

    def test_pixel_style_uses_image_and_falls_back_without_pillow(self):
        shown = []
        self.win._tick()
        self.cfg["mascot_pixel"] = True
        self.win.cfg = dict(self.cfg)

        class Photo:
            pass
        real = self.m.MascotWindow._photo_of
        self.m.MascotWindow._photo_of = staticmethod(lambda img: Photo())
        try:
            self.m.pixel_available = lambda: True
            self.win.canvas.create_image = lambda *a, **k: shown.append(k)
            self.win._anim()
            self.assertTrue(shown)                                      # se dibujó como imagen
            self.assertIsInstance(self.win._photo, Photo)               # y se conserva la referencia
            self.m.pixel_available = lambda: False
            n = len(shown)
            self.win._anim()
            self.assertEqual(len(shown), n)                             # sin Pillow: vuelve al dibujo vectorial
        finally:
            self.m.MascotWindow._photo_of = real

    def test_goodbye_waves_shows_text_and_returns_wait(self):
        self.win._tick()
        wait = self.win.say_goodbye()
        self.assertEqual(wait, self.m.BYE_SECONDS)
        self.assertTrue(self.win._bubble_on)
        self.assertTrue(self.win.message)
        said = self.win.message
        self.win._tick()                                   # el tick no pisa la despedida
        self.assertEqual(self.win.message, said)
        self.assertGreater(self.win._bye_until, time.time())

    def test_goodbye_respects_option_and_hidden_mascot(self):
        self.win._tick()
        self.cfg["mascot_bye"] = False
        self.assertEqual(self.win.say_goodbye(), 0.0)
        self.cfg["mascot_bye"] = True
        self.cfg["mascot"] = False
        self.win._tick()                                   # mascota oculta: destruida
        self.assertEqual(self.win.say_goodbye(), 0.0)

    def test_farewell_pool_uses_name_sometimes(self):
        texts = {"bye": "Chao|Hasta pronto", "bye_name": "Chao, {name}"}
        self.assertEqual(self.m.farewell_pool(texts, "", random.Random(1)), ["Chao", "Hasta pronto"])
        got = {tuple(self.m.farewell_pool(texts, "Yopo", random.Random(i))) for i in range(30)}
        self.assertIn(("Chao, Yopo",), got)
        self.assertIn(("Chao", "Hasta pronto"), got)

    def test_poke_while_focus_draws_only_two_hands(self):
        c = FakeCanvas()
        self.m.draw(c, "focus", 3, 0, poke=5)
        # los brazos levantados (fiesta/toque) son óvalos a la altura de la cabeza (y < 58) en los costados
        raised = [a for n, a in c.calls if n == "create_oval" and abs(a[0] - 48) > 24 and a[1] < 58 and a[2] - a[0] < 14 and a[3] - a[1] > 12]
        self.assertEqual(raised, [])

    def test_text_disabled_never_shows_bubble(self):
        self.cfg["mascot_text"] = False
        self.win._tick()
        self.win._anim()
        self.assertFalse(self.win._bubble_on)

    def test_drag_saves_position_and_click_pokes(self):
        self.win._tick()
        self.win._press(self._ev(x_root=500, y_root=500))
        self.win._motion(self._ev(x_root=520, y_root=550))
        self.win._release(self._ev())
        self.assertEqual((self.saved["mascot_x"], self.saved["mascot_y"]), (1770 + 20, 860 + 50))
        self.win._press(self._ev(x_root=10, y_root=10))
        self.win._release(self._ev())                           # sin mover: es un clic
        self.assertGreater(self.win.poke_left, 0)
        self.assertIn(self.win.message, ("jiji", "jaja"))

    def test_drag_clamped_inside_screen(self):
        self.win._tick()
        self.win._press(self._ev(x_root=0, y_root=0))
        self.win._motion(self._ev(x_root=-5000, y_root=-5000))
        self.assertEqual((self.win.mx, self.win.my), (0, 0))

    def test_wheel_resizes_within_limits(self):
        self.win._tick()
        self.win._wheel(self._ev(delta=120))
        self.assertEqual(self.saved["mascot_size"], 118)
        self.cfg["mascot_size"] = 240
        self.win._tick()
        self.win._resize(+8)
        self.assertEqual(self.win.size, 240)                    # no pasa del máximo

    def test_celebration_and_mood_from_state(self):
        self.win._tick()
        self.celebrate = 1
        self.estado = {"ejecutando": True, "modo": "T"}
        self.win._tick()
        self.assertEqual(self.win.mood, "party")
        self.assertIn(self.win.message, ("yay", "bien"))
        self.win.party_until = 0
        self.win._tick()
        self.assertEqual(self.win.mood, "focus")

    def test_failed_creation_does_not_leak_or_retry_every_second(self):
        self.win._destroy()
        calls = []

        class Boom(_W):
            def overrideredirect(self, *a):
                calls.append(1)
                raise RuntimeError("sin ventana")
        self.m.tk_boom = Boom
        sys.modules["tkinter"].Toplevel = Boom
        self.win._create()
        self.assertIsNone(self.win.top)
        self.win._tick()                                        # dentro de la espera: no reintenta
        self.assertEqual(len(calls), 1)

    def test_animation_survives_drawing_errors(self):
        self.win._tick()
        with mock.patch.object(self.m, "draw", side_effect=RuntimeError("x")):
            self.win._anim()
        self.assertIsNotNone(self.win.top)                       # sigue viva y reprogramada
        self.assertTrue(self.win.top._after)

    def test_animation_runs(self):
        self.win._tick()
        for _ in range(5):
            self.win._anim()
        self.assertGreater(self.win.frame_no, 4)


    def test_each_bubble_appearance_uses_a_fresh_window(self):
        self.win._tick()
        first = self.win.bwin
        self.win.bubble_until = 0
        self.win._anim()                                         # el globo caduca
        self.assertFalse(self.win._bubble_on)
        self.win._say("idle")
        self.assertIsNot(self.win.bwin, first)                   # ventana nueva: no depende de la anterior
        self.assertTrue(self.win.bwin.winfo_viewable())
        self.assertTrue(self.win._bubble_on)

    def test_bubble_keeps_text_while_visible_without_new_window(self):
        self.win._tick()
        shown = self.win.bwin
        self.win._say("idle")                                    # ya estaba visible: solo cambia el texto
        self.assertIs(self.win.bwin, shown)

    def test_font_size_survives_recreating_the_windows(self):
        self.cfg["mascot_font"] = 16
        self.win._tick()
        self.win._destroy()
        self.win._retry_at = 0
        self.win._tick()
        self.assertEqual(self.win._font_pt, 16)

    def test_parse_lock_output(self):
        p = self.m.parse_lock_output
        self.assertTrue(p("The screensaver is active"))
        self.assertFalse(p("The screensaver is inactive"))
        self.assertTrue(p("LockedHint=yes"))
        self.assertFalse(p("LockedHint=no\n"))
        self.assertIsNone(p("???"))
        self.assertIsNone(p(""))

    # --- Linux: fondo transparente recortando la ventana (X11 Shape)
    def _linux_window(self, platform="linux", shape_cfg=True, set_mask_ok=True):
        patches = [mock.patch.object(sys, "platform", platform),
                   mock.patch.object(self.m.xshape, "available", return_value=True),
                   mock.patch.object(self.m.xshape, "set_mask", return_value=set_mask_ok),
                   mock.patch.object(self.m.xshape, "clear", return_value=True)]
        self.photos = []
        patches.append(mock.patch("PIL.ImageTk.PhotoImage",                                      # sin un Tk real
                                  side_effect=lambda img: (self.photos.append(img), object())[1]))
        patches.append(mock.patch.object(self.m.xshape, "no_background", return_value=True))
        mocks = [p.start() for p in patches]
        self.no_bg = mocks[5]
        for p in patches:
            self.addCleanup(p.stop)
        cfg = {"mascot": True, "mascot_size": 110, "mascot_x": 100, "mascot_y": 100, "mascot_shape": shape_cfg}
        win = self.m.MascotWindow(_Root(), lambda: (None, 0), lambda: dict(cfg), lambda **kw: cfg.update(kw),
                                  lambda: {"idle": "hola"}, lambda: 5, lambda: None)
        return win, mocks[2], mocks[3]

    def test_linux_shape_mode_is_transparent_and_masks_the_silhouette(self):
        win, set_mask, _clear = self._linux_window()
        self.assertTrue(win._shape)
        self.assertTrue(win.transparent)
        self.assertEqual(win.bg, self.m.KEY_COLOR)
        win.size = 110
        win._anim()
        self.assertTrue(set_mask.called)
        mask = set_mask.call_args[0][1]
        self.assertEqual(mask.size, (110, 110))
        self.assertEqual(mask.getpixel((1, 1)), 0)               # la esquina es transparente
        self.assertEqual(mask.getpixel((55, 60)), 255)           # el cuerpo de la mascota se ve

    def test_linux_shape_mask_is_not_resent_when_the_silhouette_is_unchanged(self):
        win, set_mask, _clear = self._linux_window()
        win.size = 110
        win._anim()
        win._shape_boost = 0                                     # al mostrarse se reaplica unas veces; luego, no
        win._anim()
        n = set_mask.call_count
        self.assertGreaterEqual(n, 1)
        win._apply_shape(win._last_mask)                          # misma silueta, ventana ya recortada: no se repite
        win._apply_shape(win._last_mask)
        self.assertEqual(set_mask.call_count, n)
        win._shown = not win._shown                              # al mostrarse Tk crea su marco: sí se reaplica
        win._apply_shape(win._last_mask)
        self.assertEqual(set_mask.call_count, n + 1)

    def test_linux_shape_can_be_turned_off(self):
        win, set_mask, _clear = self._linux_window(shape_cfg=False)
        self.assertFalse(win._shape)
        self.assertFalse(win.transparent)
        self.assertEqual(win.bg, self.m.ui.CANVAS)
        win.size = 110
        win._anim()
        self.assertFalse(set_mask.called)

    def test_linux_shape_failure_falls_back_to_the_solid_background(self):
        win, _set_mask, clear = self._linux_window(set_mask_ok=False)
        win.size = 110
        win._anim()
        self.assertFalse(win._shape)
        self.assertFalse(win.transparent)
        self.assertEqual(win.bg, self.m.ui.CANVAS)
        self.assertTrue(clear.called)

    def test_windows_keeps_its_own_transparency_and_never_touches_xshape(self):
        win, set_mask, _clear = self._linux_window(platform="win32")
        self.assertTrue(win.transparent)
        self.assertFalse(win._shape)
        self.assertEqual(win.bg, self.m.KEY_COLOR)
        win.size = 110
        win._anim()
        self.assertFalse(set_mask.called)

    def test_changing_the_shape_setting_rebuilds_the_window(self):
        win, _set_mask, _clear = self._linux_window()
        win._tick()
        self.assertIsNone(win._needs_recreate(time.time(), time.monotonic()))
        win.cfg["mascot_shape"] = False
        self.assertEqual(win._needs_recreate(time.time(), time.monotonic()), "cambió el ajuste de fondo transparente")

    # --- un tropiezo suelto no cambia el modo de dibujo (antes, un solo cuadro lento dejaba medio segundo a la mascota
    # como recuadro opaco, sin suavizado y con otros tonos: pasaba al hacerle clic, con las tres)
    def _slow_clock(self):
        """Reloj falso: cada imagen que se pinta «cuesta» `self.frame_ms` (así se simulan cuadros lentos sin dormir)."""
        clock = {"t": 1000.0}
        self.frame_ms = 6.0
        real_photo = self.m.MascotWindow._photo_of

        def photo(img):
            clock["t"] += self.frame_ms / 1000.0
            return real_photo(img)
        for patcher in (mock.patch.object(self.m.time, "perf_counter", lambda: clock["t"]),
                        mock.patch.object(self.m.MascotWindow, "_photo_of", staticmethod(photo))):
            patcher.start()
            self.addCleanup(patcher.stop)
        return clock

    def test_draw_cost_ignores_a_single_spike_but_not_sustained_slowness(self):
        cost = self.m.draw_cost
        self.assertEqual(cost([]), 0.0)
        self.assertEqual(cost([500.0, 500.0]), 0.0)                      # con tan pocos cuadros no se juzga
        self.assertLess(cost([6, 6, 400, 6, 6]), 10)                     # un tropiezo suelto no cuenta
        self.assertLess(cost([6, 250, 6, 250, 6]), self.m.SLOW_DRAW_MS)  # ni dos de cinco
        self.assertGreaterEqual(cost([6, 90, 95, 6, 100]), self.m.SLOW_DRAW_MS)    # tres de cinco sí: es lento de verdad

    def test_a_single_slow_frame_keeps_the_image_drawing_and_the_transparent_window(self):
        win, _set_mask, clear = self._linux_window()
        self._slow_clock()
        win.size = 110
        for _ in range(5):
            win._anim()
        self.assertIsNotNone(win._shape_key)
        self.frame_ms = 250.0                                            # un cuadro muy lento (globo nuevo, cambio de foco…)
        win._anim()
        self.frame_ms = 6.0
        shown = len(self.photos)
        for _ in range(4):
            win._anim()
            self.assertTrue(win._use_image())
        self.assertEqual(len(self.photos), shown + 4)                    # siguen siendo imágenes suavizadas con silueta...
        self.assertEqual(clear.call_count, 0)                            # ...y la ventana nunca dejó de estar recortada
        self.assertIsNotNone(win._shape_key)
        self.assertLess(win._draw_ms, self.m.SLOW_DRAW_MS)

    def test_sustained_slowness_switches_to_the_vector_drawing_and_stays_there_for_a_while(self):
        win, _set_mask, clear = self._linux_window()
        self._slow_clock()
        win.size = 110
        self.frame_ms = 90.0
        for _ in range(self.m.DRAW_WINDOW):
            win._anim()
        self.assertFalse(win._use_image())
        self.assertGreater(win._plain_until, time.time() + self.m.SLOW_HOLD_S - 5)
        win._anim()
        self.assertTrue(clear.called)                                    # ahí sí: sin imagen no hay silueta que recortar
        shown = len(self.photos)
        self.frame_ms = 6.0                                              # aunque el dibujo vectorial es rápido, no oscila:
        for _ in range(12):                                              # no vuelve a la imagen cuadro por medio
            win._anim()
            self.assertFalse(win._use_image())
        self.assertEqual(len(self.photos), shown)
        win._plain_until = 0.0                                           # pasado el tiempo, vuelve a probar con imagen...
        win._anim()
        self.assertEqual(len(self.photos), shown + 1)
        self.assertEqual(len(win._costs), 1)                             # ...y empieza a medir de cero (no arrastra lo anterior)
        self.assertEqual(win._draw_ms, 0.0)

    def test_pixel_art_never_switches_to_the_vector_drawing(self):
        win, _set_mask, _clear = self._linux_window()
        self._slow_clock()
        win.size = 110
        win.cfg["mascot_pixel"] = True
        self.frame_ms = 200.0
        for _ in range(self.m.DRAW_WINDOW + 2):
            win._anim()
            self.assertTrue(win._use_image())
        self.assertEqual(win._plain_until, 0.0)
        win._plain_until = time.time() + 100                             # aunque venga del dibujo vectorial, al elegir
        self.assertTrue(win._use_image())                                # pixel art se dibuja con imagen enseguida
        win.cfg["mascot_pixel"] = False
        self.assertFalse(win._use_image())

    def test_smoothing_quality_follows_the_drawing_cost(self):
        win, _set_mask, _clear = self._linux_window()
        win.size = 110
        seen = []
        real = self.m.SmoothCanvas
        with mock.patch.object(self.m, "SmoothCanvas", lambda px, ss=3: (seen.append(ss), real(px, ss))[1]):
            win._draw_ms = 10.0
            win._anim()
            win._draw_ms = 40.0
            win._anim()
        self.assertEqual(seen, [3, 2])                                   # equipo ágil: 3x; algo lento: 2x

    def test_time_spent_applying_the_shape_is_not_counted_as_drawing_time(self):
        """Al recortar, Tk atiende lo pendiente de todas las ventanas (p. ej. el Panel): eso no es lo que cuesta dibujar."""
        win, _set_mask, _clear = self._linux_window()
        clock = self._slow_clock()
        win.size = 110
        real_apply = win._apply_shape

        def slow_apply(mask):
            clock["t"] += 0.4
            real_apply(mask)
        win._apply_shape = slow_apply
        for _ in range(self.m.DRAW_WINDOW + 2):
            win._anim()
        self.assertLess(win._draw_ms, self.m.SLOW_DRAW_MS)
        self.assertTrue(win._use_image())

    # --- Linux: sin destellos oscuros al animar (relleno discreto, pintar antes de recortar, sin fondo propio)
    def _frames(self, win, n=12):
        """Pinta `n` cuadros y devuelve [(máscara, imagen mostrada)]."""
        out = []
        win.size = 110
        for _ in range(n):
            win._anim()
            out.append((win._last_mask.copy(), self.photos[-1].copy()))
        return out

    def test_linux_shape_window_background_is_the_outline_color_never_the_dark_key(self):
        win, _set_mask, _clear = self._linux_window()
        fill = self.m.shape_fill("peach")
        self.assertEqual(fill, self.m.PALETTES["peach"][1])
        self.assertNotEqual(fill.lower(), self.m.KEY_COLOR)
        for w in (win.top, win.frame, win.canvas):
            self.assertEqual(w.opts.get("bg"), fill)
        win.cfg["mascot_color"] = "sky"                           # otro color de mascota: el fondo lo sigue
        win._anim()
        self.assertEqual(win.canvas.opts.get("bg"), self.m.shape_fill("sky"))
        self.assertEqual(win.top.opts.get("bg"), self.m.shape_fill("sky"))

    def test_linux_shape_images_never_contain_the_dark_key_color(self):
        win, _set_mask, _clear = self._linux_window()
        key = (1, 2, 3)
        for mask, img in self._frames(win):
            self.assertNotIn(key, set(img.get_flattened_data() if hasattr(img, "get_flattened_data") else img.getdata()))             # lo recortado va con el color del contorno

    def test_linux_shape_new_frame_is_painted_over_the_old_one(self):
        """Lo que se pinta antes de recortar no deja ver el relleno: donde el recorte viejo aún se ve y el cuadro nuevo
        ya no tiene mascota, siguen los píxeles del cuadro anterior."""
        fill_patch = mock.patch.object(self.m, "shape_fill", return_value="#ff00ff")    # un color que la mascota no usa
        fill_patch.start()
        self.addCleanup(fill_patch.stop)
        win, _set_mask, _clear = self._linux_window()
        win.size = 110
        shown = []
        fill = "#ff00ff"
        for _ in range(40):
            win._anim()
            shown.append((win._last_mask.copy(), self.photos[-1].copy()))
        checked = 0
        for (m0, _i0), (m1, i1) in zip(shown, shown[1:]):
            gone = [(x, y) for y in range(m0.height) for x in range(m0.width)
                    if m0.getpixel((x, y)) and not m1.getpixel((x, y))]
            if not gone:
                continue
            checked += 1
            self.assertTrue(all(i1.getpixel(p) != tuple(int(fill[i:i + 2], 16) for i in (1, 3, 5)) for p in gone),
                            "se vería el relleno donde el recorte aún no se actualizó")
        self.assertGreater(checked, 0, "la animación debería cambiar la silueta en algún cuadro")

    def test_linux_shape_pixel_art_also_uses_the_discreet_fill(self):
        win, _set_mask, _clear = self._linux_window()
        win.cfg["mascot_pixel"] = True
        win.size = 110
        win._anim()
        self.assertNotIn((1, 2, 3), set(self.photos[-1].get_flattened_data() if hasattr(self.photos[-1], "get_flattened_data") else self.photos[-1].getdata()))

    def test_linux_shape_canvas_background_is_not_reconfigured_every_frame(self):
        win, _set_mask, _clear = self._linux_window()
        win._anim()
        before = win.canvas.calls_made.count("configure")
        for _ in range(6):
            win._anim()
        self.assertEqual(win.canvas.calls_made.count("configure"), before)   # configure() devolvería el fondo a la ventana

    def test_linux_shape_drops_the_window_background_once_it_is_shown(self):
        win, _set_mask, _clear = self._linux_window()
        win.top._mapped = False
        win._shape_key = None
        self.no_bg.reset_mock()
        win._anim()
        self.assertFalse(self.no_bg.called)                       # aún no existe en el servidor: no se intenta
        win.top._mapped = True
        win._shape_key = None
        win._anim()
        self.assertTrue(self.no_bg.called)
        self.assertEqual(len(self.no_bg.call_args[0][0]), 3)      # ventana, marco y lienzo
        n = self.no_bg.call_count
        win._shape_boost = 0
        win._shape_key = None
        win._anim()
        self.assertEqual(self.no_bg.call_count, n)                # ya hecho: no se repite

    def test_linux_shape_is_applied_before_the_window_is_mapped(self):
        win, set_mask, _clear = self._linux_window()
        win.size = 110
        win._anim()
        win._shown = False
        win.top._mapped = False
        set_mask.reset_mock()
        win._shape_key = None
        win._reshape(before_show=True)
        self.assertTrue(set_mask.called)                          # recortada antes de aparecer: no hay un cuadro entero
        set_mask.reset_mock()
        win._last_mask = win._last_mask.resize((60, 60))
        win._reshape(before_show=True)
        self.assertFalse(set_mask.called)                         # silueta de otro tamaño: espera al cuadro siguiente


if __name__ == "__main__":
    unittest.main()
