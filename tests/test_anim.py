import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import anim  # noqa: E402


class FakeWidget:
    """after() acumula; run() las ejecuta en orden (sin reloj real: se simula el paso del tiempo con `ms`)."""
    def __init__(self):
        self.jobs = []

    def update_idletasks(self):
        pass

    def after(self, ms, fn):
        self.jobs.append(fn)
        return "after#%d" % len(self.jobs)

    def run(self, rounds=500):
        while self.jobs and rounds:
            self.jobs.pop(0)()
            rounds -= 1


class FakeClip(FakeWidget):
    def __init__(self, req=80):
        super().__init__()
        self.req, self.height, self.propagate = req, None, True

    def winfo_ismapped(self):
        return True

    def winfo_reqheight(self):
        return self.height if not self.propagate and self.height else self.req

    def winfo_height(self):
        return self.height or self.req

    def pack_propagate(self, v):
        self.propagate = v

    def configure(self, height=None):
        self.height = height


def pump(w, cond, limit=3.0):
    """Hace correr el reloj de animación (en el widget falso) hasta que `cond()` o se acaba el tiempo."""
    import time
    end = time.time() + limit
    while not cond() and time.time() < end:
        w.run(1)
        time.sleep(0.003)


class AnimTests(unittest.TestCase):
    def setUp(self):
        anim.set_enabled(True)
        anim._ACTIVE.clear()
        anim._CLOCK.update(job=None, host=None, at=0.0)
        self.addCleanup(lambda: anim.set_enabled(True))

    def test_durations_are_a_bit_slower_for_low_end_computers(self):
        self.assertGreaterEqual(anim.D_PAGE, 420)
        self.assertGreaterEqual(anim.D_BASE, 320)
        self.assertGreaterEqual(anim.D_HOVER, 170)
        self.assertLessEqual(anim.D_PAGE, 520)                    # pero siguen siendo «cortas»
        self.assertLess(anim.D_PRESS, anim.D_HOVER)
        self.assertLess(anim.D_HOVER, anim.D_BASE)
        self.assertLess(anim.D_BASE, anim.D_PAGE)

    def test_a_slow_first_frame_does_not_eat_the_animation(self):
        """En un equipo lento el primer cuadro paga el diseño de la página; el reloj de la animación arranca después."""
        import time

        class SlowFirst(FakeWidget):
            def __init__(self):
                super().__init__()
                self.calls = 0

            def update_idletasks(self):
                self.calls += 1
                if self.calls == 1:
                    time.sleep(0.15)
        w = SlowFirst()
        seen = []
        anim.tween(w, 300, seen.append, key="x", curve=lambda p: p)
        pump(w, lambda: len(seen) >= 3)
        self.assertGreaterEqual(len(seen), 3)
        self.assertLess(seen[2], 0.25)                           # sin la corrección ya iría por ~0.55

    # --- curvas
    def test_ease_is_monotonic_and_bounded(self):
        vals = [anim.ease_out(i / 20) for i in range(21)]
        self.assertEqual(vals[0], 0)
        self.assertEqual(vals[-1], 1)
        self.assertEqual(vals, sorted(vals))
        self.assertEqual(anim.ease_out(5), 1)
        self.assertEqual(anim.ease_out(-1), 0)

    def test_bezier_curves_are_monotonic_with_exact_endpoints(self):
        for curve in (anim.STANDARD, anim.OUT, anim.IN, anim.EASE):
            vals = [curve(i / 50) for i in range(51)]
            self.assertEqual((vals[0], vals[-1]), (0.0, 1.0))
            self.assertEqual(vals, sorted(vals))
            self.assertEqual((curve(-1), curve(3)), (0.0, 1.0))

    def test_standard_curve_starts_fast_and_settles_slowly(self):
        self.assertGreater(anim.STANDARD(0.2), 0.45)            # arranque vivo
        self.assertGreater(anim.STANDARD(0.7) , 0.9)            # asiento largo y suave
        self.assertLess(anim.IN(0.3), 0.15)                     # las salidas arrancan despacio y aceleran

    def test_bezier_matches_css_linear(self):
        lin = anim.bezier(0, 0, 1, 1)
        for i in range(11):
            self.assertAlmostEqual(lin(i / 10), i / 10, places=4)

    # --- tween
    def test_tween_reaches_one_and_calls_done(self):
        w, seen, done = FakeWidget(), [], []
        anim.tween(w, 20, seen.append, lambda: done.append(1))
        pump(w, lambda: done)
        self.assertEqual(seen[-1], 1.0)
        self.assertEqual(done, [1])

    def test_slow_caller_does_not_eat_the_animation(self):
        import time
        w, seen = FakeWidget(), []
        anim.tween(w, 60, seen.append, key="slow")
        self.assertEqual(seen, [0.0])                            # posición inicial al instante
        time.sleep(0.15)                                         # quien llama sigue dibujando una página pesada
        w.run(1)                                                 # el reloj recupera el control
        self.assertLess(seen[-1], 0.5)                           # la animación empieza ahora, no ya terminada

    def test_disabled_jumps_to_the_end_without_scheduling(self):
        anim.set_enabled(False)
        w, seen, done = FakeWidget(), [], []
        anim.tween(w, 500, seen.append, lambda: done.append(1))
        self.assertEqual(seen, [1.0])
        self.assertEqual(done, [1])
        self.assertEqual(w.jobs, [])

    def test_new_animation_with_same_key_cancels_the_old(self):
        w, a, b = FakeWidget(), [], []
        anim.tween(w, 1000, a.append, key="k")
        first = len(a)
        anim.tween(w, 1000, b.append, key="k")
        w.run(5)
        self.assertEqual(len(a), first)                          # la primera ya no avanza
        self.assertTrue(b)

    def test_tween_survives_destroyed_widget(self):
        w = FakeWidget()

        def boom(p):
            if p > 0:
                raise RuntimeError("bad window path name")
        anim.tween(w, 10, boom)
        w.run(3)                                                 # no propaga la excepción
        self.assertEqual(anim._ACTIVE, [])

    def test_one_clock_drives_every_animation(self):
        a, b = FakeWidget(), FakeWidget()
        anim.tween(a, 500, lambda p: None, key="x")
        anim.tween(b, 500, lambda p: None, key="y")
        self.assertEqual(len(a.jobs) + len(b.jobs), 1)           # un solo temporizador, no uno por animación
        (a if a.jobs else b).run(1)
        self.assertEqual(len(a.jobs) + len(b.jobs), 1)

    def test_clock_survives_losing_its_host_widget(self):
        a, b = FakeWidget(), FakeWidget()
        anim.tween(a, 500, lambda p: None, key="x")
        a.jobs.clear()                                           # el widget anfitrión murió con su temporizador
        anim._CLOCK["at"] -= 1.0
        anim.tween(b, 500, lambda p: None, key="y")              # otra animación reactiva el reloj
        self.assertEqual(len(b.jobs), 1)

    def test_clock_hangs_from_the_root_not_from_the_widget_that_started_it(self):
        """Regresión (tutorial en Linux Mint): un botón inicia su animación de pulsación y se destruye al pulsarlo;
        si el reloj colgara de él, tkinter borraría su callback y las demás animaciones quedarían a medio camino."""
        root, btn = FakeWidget(), FakeWidget()
        btn._root = lambda: root
        anim.tween(btn, 500, lambda p: None, key="press")
        self.assertEqual((len(btn.jobs), len(root.jobs)), (0, 1))
        btn.destroyed = True                                     # el botón desaparece; el reloj sigue vivo
        seen = []
        dots = FakeWidget()
        dots._root = lambda: root
        anim.tween(dots, 60, seen.append, key="dots")
        pump(root, lambda: seen and seen[-1] == 1.0)
        self.assertEqual(seen[-1], 1.0)                          # la animación del punto sí termina

    def test_stale_clock_jobs_do_not_double_tick(self):
        w, calls = FakeWidget(), []
        anim.tween(w, 1000, calls.append, key="k")
        first = w.jobs[0]
        anim._CLOCK["at"] -= 1.0                                 # el reloj se «perdió»: otra animación lo re-arma
        anim.tween(w, 1000, lambda p: None, key="other")
        self.assertEqual(len(w.jobs), 2)
        n = len(calls)
        first()                                                  # el temporizador viejo despierta tarde
        self.assertEqual(len(calls), n)                          # ya no hace nada: manda el nuevo

    def test_fade_text_always_restores_the_real_colors(self):
        class Lab(FakeWidget):
            def __init__(self, fg, bg):
                super().__init__()
                self.fg, self.bg = fg, bg

            manager = "pack"                                     # colocada: visible

            def winfo_manager(self):
                return self.manager

            def winfo_class(self):
                return "Label"

            def winfo_children(self):
                return []

            def cget(self, k):
                return self.fg if k == "fg" else self.bg

            def configure(self, fg=None):
                self.fg = fg

            def winfo_rgb(self, c):
                v = int(c[1:], 16)
                return ((v >> 16) & 255) * 257, ((v >> 8) & 255) * 257, (v & 255) * 257

        class Box(Lab):
            def __init__(self, kids):
                super().__init__("#000000", "#ffffff")
                self.kids = kids

            def winfo_class(self):
                return "Frame"

            def winfo_children(self):
                return self.kids

        hidden = Lab("#445566", "#ffffff")
        hidden.manager = ""                                      # p. ej. el cuerpo de un desplegable cerrado
        lab = Lab("#112233", "#ffffff")
        box = Box([lab, hidden])
        anim.fade_text(box, ms=50)
        self.assertEqual(hidden.fg, "#445566")                   # lo oculto no se toca
        self.assertEqual(lab.fg, "#ffffff")                      # empieza invisible (color del fondo)
        pump(box, lambda: False, limit=0.02)
        anim.fade_text(box, ms=50)                               # segundo fundido encima del primero
        pump(box, lambda: lab.fg == "#112233" and not anim._ACTIVE)
        self.assertEqual(lab.fg, "#112233")                      # termina en el color verdadero, no en uno intermedio
        self.assertNotIn("_fade_fg", lab.__dict__)

    def test_fade_text_passes_delay_and_guard_to_the_clock(self):
        from unittest import mock

        class Lab(FakeWidget):
            def winfo_manager(self):
                return "pack"

            def winfo_class(self):
                return "Label"

            def winfo_children(self):
                return []

            def cget(self, k):
                return "#112233" if k == "fg" else "#ffffff"

            def configure(self, fg=None):
                pass

            def winfo_rgb(self, c):
                v = int(c[1:], 16)
                return ((v >> 16) & 255) * 257, ((v >> 8) & 255) * 257, (v & 255) * 257
        with mock.patch.object(anim, "tween", return_value=None) as tw:
            anim.fade_text(Lab(), ms=40, delay=120, guard=True)
        self.assertEqual((tw.call_args.kwargs["delay"], tw.call_args.kwargs["guard"]), (120, True))

    def test_tween_with_delay_waits_before_the_first_move(self):
        w, seen = FakeWidget(), []
        anim.tween(w, 40, seen.append, delay=150)
        self.assertEqual(seen, [0.0])                            # posición inicial ya
        pump(w, lambda: False, limit=0.05)
        self.assertEqual(seen, [0.0])                            # todavía no le toca
        pump(w, lambda: seen[-1] == 1.0, limit=2.0)
        self.assertEqual(seen[-1], 1.0)

    # --- animate (valores interrumpibles) y resortes
    def test_animate_reverses_from_the_current_value_without_jumping(self):
        w, seen = FakeWidget(), []
        anim.animate(w, "v", 1.0, seen.append, ms=400, frm=0.0)
        pump(w, lambda: seen and seen[-1] > 0.3)
        mid = seen[-1]
        anim.animate(w, "v", 0.0, seen.append, ms=400)           # se echa atrás a mitad de camino
        pump(w, lambda: False, limit=0.05)
        self.assertLessEqual(seen[-1], mid + 1e-9)               # sigue desde donde estaba (no vuelve a 1 ni a 0)
        self.assertGreater(seen[-1], 0.0)
        pump(w, lambda: seen[-1] == 0.0)
        self.assertEqual(seen[-1], 0.0)

    def test_animate_disabled_or_same_value_is_immediate(self):
        w, seen = FakeWidget(), []
        anim.animate(w, "v", 0.5, seen.append, frm=0.5)
        self.assertEqual(seen, [0.5])
        anim.set_enabled(False)
        anim.animate(w, "v", 1.0, seen.append)
        self.assertEqual(seen[-1], 1.0)
        self.assertEqual(w.jobs, [])

    def test_spring_settles_on_target_with_almost_no_overshoot(self):
        w, seen, done = FakeWidget(), [], []
        anim.spring(w, "s", 100.0, seen.append, frm=0.0, damping=0.8, response=0.3, eps=0.2,
                    done=lambda: done.append(1))
        pump(w, lambda: done, limit=4)
        self.assertEqual(done, [1])
        self.assertEqual(seen[-1], 100.0)
        self.assertLess(max(seen), 108.0)                        # rebote sutil, nunca un bamboleo
        self.assertGreater(max(seen), 99.0)

    def test_spring_keeps_its_velocity_when_retargeted(self):
        w, seen = FakeWidget(), []
        anim.spring(w, "s", 100.0, seen.append, frm=0.0, response=0.3)
        pump(w, lambda: seen and seen[-1] > 40)
        anim.spring(w, "s", 0.0, seen.append, response=0.3)      # cambia de idea en pleno vuelo
        pump(w, lambda: False, limit=0.03)
        self.assertGreater(seen[-1], 40)                         # sigue un instante hacia adelante (inercia), no salta

    # --- reveal
    def test_reveal_grows_and_restores_natural_size(self):
        clip, done = FakeClip(80), []
        anim.reveal(clip, True, ms=20, done=lambda: done.append(1))
        self.assertFalse(clip.propagate)
        self.assertEqual(clip.height, 1)
        pump(clip, lambda: done)
        self.assertEqual(clip.height, 80)
        self.assertTrue(clip.propagate)

    def test_reveal_closing_shrinks_to_one_then_done(self):
        clip, done = FakeClip(60), []
        clip.height = 60
        anim.reveal(clip, False, ms=20, done=lambda: done.append(1))
        pump(clip, lambda: done)
        self.assertEqual(clip.height, 1)
        self.assertEqual(done, [1])

    def test_reveal_never_shows_the_full_content_before_growing(self):
        """Regresión: se medía el contenido con el marco ya colocado a tamaño completo, y se dibujaba un destello del
        bloque entero justo antes de empezar a crecer. Ahora se mide con el marco sin colocar y se coloca ya a 1 px."""
        events = []

        class Clip(FakeClip):
            mapped = False

            def update_idletasks(self):
                events.append(("measure", self.mapped, self.propagate))

            def winfo_ismapped(self):
                return self.mapped

            def configure(self, height=None):
                events.append(("height", height))
                super().configure(height=height)
        clip, done = Clip(80), []

        def show():
            events.append(("show", clip.height, clip.propagate))
            clip.mapped = True
        anim.reveal(clip, True, ms=20, done=lambda: done.append(1), show=show)
        kinds = [e[0] for e in events]
        self.assertLess(kinds.index("measure"), kinds.index("show"))
        self.assertEqual(events[kinds.index("measure")], ("measure", False, True))     # medido sin colocar
        self.assertEqual(events[kinds.index("show")], ("show", 1, False))              # colocado ya a 1 px
        self.assertTrue(all(e[1] == 1 for e in events if e[0] == "height" and kinds.index("show") > events.index(e)))
        pump(clip, lambda: done)
        self.assertEqual(clip.height, 80)

    def test_reveal_reopened_while_closing_continues_from_the_current_height(self):
        clip, done = FakeClip(80), []
        anim.reveal(clip, True, ms=20, done=lambda: done.append(1), show=lambda: None)
        pump(clip, lambda: done)
        self.assertEqual(clip.height, 80)
        anim.reveal(clip, False, ms=400, done=lambda: done.append(2))
        pump(clip, lambda: clip.height < 60, limit=2.0)
        mid = clip.height
        self.assertTrue(1 < mid < 80)
        seen = []
        orig = clip.configure
        clip.configure = lambda height=None: (seen.append(height), orig(height=height))[1]
        anim.reveal(clip, True, ms=60, done=lambda: done.append(3), show=lambda: None)
        self.assertLessEqual(abs(seen[0] - mid), 3)               # parte de donde iba, no de 1 px
        pump(clip, lambda: 3 in done)
        self.assertEqual(clip.height, 80)
        self.assertNotIn(2, done)                                 # el cierre interrumpido no llegó a terminar

    def test_reveal_without_animations_still_shows_and_finishes(self):
        anim.set_enabled(False)
        clip, calls = FakeClip(80), []
        anim.reveal(clip, True, show=lambda: calls.append("show"), done=lambda: calls.append("done"))
        self.assertEqual(calls, ["show", "done"])

    def test_reveal_fade_only_when_asked_and_only_when_opening(self):
        from unittest import mock
        with mock.patch.object(anim, "fade_text") as ft:
            anim.reveal(FakeClip(50), True, ms=20, show=lambda: None)
            ft.assert_not_called()
            clip = FakeClip(50)
            anim.reveal(clip, True, ms=20, show=lambda: None, fade=True)
            ft.assert_called_once()
            anim.reveal(FakeClip(50), False, ms=20, fade=True)
            ft.assert_called_once()

    # --- vigilancia de rendimiento
    def test_expensive_frames_cut_the_animation_short(self):
        import time
        w, seen, lag, done = FakeWidget(), [], [], []

        def heavy(p):                                            # página pesada: cada cuadro tarda
            seen.append(p)
            time.sleep(0.03)
        anim.tween(w, 2000, heavy, lambda: done.append(1), on_lag=lambda: lag.append(1), cost_ms=10, guard=True)
        pump(w, lambda: done)
        self.assertEqual(done, [1])                              # termina de golpe en vez de arrastrarse 2 s
        self.assertEqual(lag, [1])
        self.assertEqual(seen[-1], 1.0)
        self.assertLess(len(seen), 8)

    def test_unguarded_animation_is_never_cut(self):
        import time
        w, lag = FakeWidget(), []
        anim.tween(w, 150, lambda p: time.sleep(0.03), on_lag=lambda: lag.append(1), cost_ms=10)
        pump(w, lambda: not anim._ACTIVE)
        self.assertEqual(lag, [])

    def test_light_frames_are_not_cut(self):
        w, lag, done = FakeWidget(), [], []
        anim.tween(w, 40, lambda p: None, lambda: done.append(1), on_lag=lambda: lag.append(1), guard=True)
        pump(w, lambda: done)
        self.assertEqual(done, [1])
        self.assertEqual(lag, [])

    def test_from_config(self):
        self.assertTrue(anim.from_config({}))
        self.assertFalse(anim.from_config({"ui_anim": False}))
        self.assertFalse(anim.from_config({"eco_mode": True}))


class _Node(FakeWidget):
    """Widget falso con lo justo para recorrerlo: clase, hijos, color y posición en pantalla."""
    manager = "pack"

    def __init__(self, cls="Frame", kids=(), y=0, fg="#112233", bg="#ffffff", text="x"):
        super().__init__()
        self.cls, self.kids, self.y, self.fg, self.bg, self.text = cls, list(kids), y, fg, bg, text
        self.late = []

    def after(self, ms, fn):
        """Lo que tarda más de 100 ms (el seguro que termina la animación si el reloj falla) no corre de inmediato: el
        reloj falso no respeta los plazos."""
        (self.late if ms > 100 else self.jobs).append(fn)
        return "after#%d" % (len(self.jobs) + len(self.late))

    def winfo_manager(self):
        return self.manager

    def winfo_class(self):
        return self.cls

    def winfo_children(self):
        return self.kids

    def winfo_rooty(self):
        return self.y

    def cget(self, k):
        return {"fg": self.fg, "bg": self.bg, "text": self.text}[k]

    def configure(self, fg=None):
        self.fg = fg

    def winfo_rgb(self, c):
        v = int(c[1:], 16)
        return ((v >> 16) & 255) * 257, ((v >> 8) & 255) * 257, (v & 255) * 257


class _Canvas(_Node):
    """Canvas falso con textos: {id: [texto, color, y]}; `bg` es el fondo del canvas."""

    def __init__(self, texts, y=0, bg="#ffffff", face=None):
        super().__init__("Canvas", y=y, bg=bg)
        self.items = texts
        if face is not None:
            self.__dict__["_text_face"] = face

    def find_all(self):
        return tuple(self.items)

    def type(self, i):
        return "text"

    def itemcget(self, i, k):
        text, fill, _y, state = self.items[i]
        return {"text": text, "fill": fill, "state": state}[k]

    def itemconfigure(self, i, fill=None):
        self.items[i][1] = fill

    def bbox(self, i):
        return (0, self.items[i][2], 10, self.items[i][2] + 12)


class CascadeTests(unittest.TestCase):
    """La entrada de página: el texto aparece de arriba hacia abajo sin mover nada."""

    def setUp(self):
        anim.set_enabled(True)
        anim._ACTIVE.clear()
        anim._CLOCK.update(job=None, host=None, at=0.0)
        self.addCleanup(lambda: anim.set_enabled(True))

    def page(self, kids):
        root = _Node("Frame", kids)
        host = _Node("Frame")                                    # lo que anima (la página)
        return host, root

    def test_every_text_starts_hidden_and_ends_with_its_real_color(self):
        a, b, c = _Node("Label", y=110), _Node("Label", y=300, fg="#445566"), _Node("Label", y=700)
        host, root = self.page([a, b, c])
        anim.cascade(host, root, 100, 800)
        self.assertEqual((a.fg, b.fg, c.fg), ("#ffffff",) * 3)               # de entrada, color del fondo
        pump(host, lambda: not anim._ACTIVE)
        self.assertEqual((a.fg, b.fg, c.fg), ("#112233", "#445566", "#112233"))
        for lab in (a, b, c):
            self.assertNotIn("_fade_fg", lab.__dict__)
        self.assertFalse(anim.busy())

    def test_lower_texts_start_later_than_the_ones_above(self):
        top, mid, low = _Node("Label", y=100), _Node("Label", y=400), _Node("Label", y=790)
        host, root = self.page([low, top, mid])                                  # el orden de los hijos no importa
        anim.cascade(host, root, 100, 800)
        started = {}
        import time
        end = time.time() + 3
        while anim._ACTIVE and time.time() < end:
            host.run(1)
            for name, lab in (("top", top), ("mid", mid), ("low", low)):
                if name not in started and lab.fg != "#ffffff":
                    started[name] = time.time()
            time.sleep(0.003)
        self.assertLess(started["top"], started["mid"])
        self.assertLess(started["mid"], started["low"])
        self.assertGreater((started["low"] - started["top"]) * 1000, 250)        # el desfase es visible

    def test_only_what_is_in_view_is_touched(self):
        below = _Node("Label", y=900)                            # más abajo de lo que se ve
        shown = _Node("Label", y=120)
        below_cv = _Canvas({1: ["abajo", "#162033", 950, "normal"]}, y=900)       # igual con texto de canvas
        shown_cv = _Canvas({2: ["arriba", "#162033", 130, "normal"]}, y=100)
        host, root = self.page([shown, below, below_cv, shown_cv])
        anim.cascade(host, root, 100, 800)
        self.assertEqual(below.fg, "#112233")                    # nunca se oculta: se verá al desplazarse
        self.assertEqual(below_cv.items[1][1], "#162033")
        self.assertEqual(shown.fg, "#ffffff")
        self.assertEqual(shown_cv.items[2][1], "#ffffff")
        pump(host, lambda: not anim._ACTIVE)

    def test_hidden_empty_and_already_fading_labels_are_skipped(self):
        closed = _Node("Label", y=120)
        closed.manager = ""                                      # p. ej. el cuerpo de un desplegable cerrado
        empty = _Node("Label", y=130, text="")
        owned = _Node("Label", y=140)
        owned.__dict__["_fade_fg"] = "#112233"                   # ya lo anima otro fundido
        invisible = _Node("Label", y=150, fg="#ffffff")          # texto del color del fondo: ya invisible
        shown = _Node("Label", y=160)
        host, root = self.page([closed, empty, owned, invisible, shown])
        anim.cascade(host, root, 100, 800)
        self.assertEqual((closed.fg, empty.fg, owned.fg), ("#112233",) * 3)
        self.assertEqual(shown.fg, "#ffffff")
        pump(host, lambda: not anim._ACTIVE)
        self.assertEqual(shown.fg, "#112233")
        self.assertEqual(owned.__dict__["_fade_fg"], "#112233")                  # el otro fundido sigue siendo dueño

    def test_a_color_changed_by_someone_else_is_left_alone(self):
        mine, theirs = _Node("Label", y=110), _Node("Label", y=120)
        host, root = self.page([mine, theirs])
        anim.cascade(host, root, 100, 800)
        pump(host, lambda: False, limit=0.12)
        theirs.fg = "#ff0000"                                    # p. ej. un repintado que pone otro color
        pump(host, lambda: not anim._ACTIVE)
        self.assertEqual(theirs.fg, "#ff0000")                   # no se le pisa
        self.assertEqual(mine.fg, "#112233")

    def test_finish_leaves_everything_in_its_final_color(self):
        a, b = _Node("Label", y=110), _Node("Label", y=700)
        host, root = self.page([a, b])
        anim.cascade(host, root, 100, 800)
        pump(host, lambda: False, limit=0.05)
        anim.finish(host, "enter")                               # p. ej. se cambió de pestaña a media entrada
        self.assertEqual((a.fg, b.fg), ("#112233", "#112233"))
        self.assertFalse(anim.busy())
        self.assertNotIn("_fade_fg", a.__dict__)

    def test_cancel_would_have_left_it_hidden_but_finish_does_not(self):
        a = _Node("Label", y=110)
        host, root = self.page([a])
        anim.cascade(host, root, 100, 800)
        anim.finish(host, "enter")
        anim.finish(host, "enter")                               # repetido no hace nada ni falla
        self.assertEqual(a.fg, "#112233")

    def test_text_drawn_on_a_canvas_fades_from_the_color_it_sits_on(self):
        btn = _Canvas({1: ["INICIAR", "#ffffff", 120, "normal"]}, y=100, bg="#f1f4f9", face="#5b5bd6")
        seg = _Canvas({2: ["Uno", "#687386", 130, "normal"], 3: ["Dos", "#ffffff", 130, "normal"]}, y=100,
                      face={2: "#eceff5", 3: "#5b5bd6"})
        plain = _Canvas({4: ["12", "#162033", 200, "normal"]}, y=100, bg="#f1f4f9")
        hidden = _Canvas({5: ["oculto", "#162033", 210, "hidden"]}, y=100)
        host, root = self.page([btn, seg, plain, hidden])
        anim.cascade(host, root, 100, 800)
        self.assertEqual(btn.items[1][1], "#5b5bd6")             # empieza del color de su botón, no del fondo de la página
        self.assertEqual(seg.items[2][1], "#eceff5")
        self.assertEqual(plain.items[4][1], "#f1f4f9")           # sin cara propia: el fondo del canvas
        self.assertEqual(hidden.items[5][1], "#162033")          # lo oculto no se toca
        self.assertEqual(seg.items[3][1], "#5b5bd6")             # ya invisible (mismo color que su cara): se salta
        pump(host, lambda: not anim._ACTIVE)
        self.assertEqual(btn.items[1][1], "#ffffff")
        self.assertEqual(seg.items[2][1], "#687386")
        self.assertEqual(plain.items[4][1], "#162033")

    def test_heavy_or_gradient_canvases_are_not_scanned(self):
        many = _Canvas({i: ["t", "#162033", 120, "normal"] for i in range(200)}, y=100)
        hero = _Canvas({1: ["Titulo", "#ffffff", 120, "normal"]}, y=100, bg="#252d57")
        hero.__class__ = type("Hero", (_Canvas,), {})
        host, root = self.page([many, hero])
        self.assertIsNone(anim.cascade(host, root, 100, 800))
        self.assertEqual(many.items[0][1], "#162033")
        self.assertEqual(hero.items[1][1], "#ffffff")

    def test_without_animations_nothing_is_hidden(self):
        a = _Node("Label", y=110)
        host, root = self.page([a])
        anim.set_enabled(False)
        self.assertIsNone(anim.cascade(host, root, 100, 800))
        self.assertEqual(a.fg, "#112233")

    def test_a_page_without_text_in_view_does_nothing(self):
        host, root = self.page([_Node("Label", y=900)])
        self.assertIsNone(anim.cascade(host, root, 100, 800))
        self.assertFalse(anim.busy())

    def test_a_second_entrance_starts_from_the_real_colors(self):
        a = _Node("Label", y=110)
        host, root = self.page([a])
        anim.cascade(host, root, 100, 800)
        pump(host, lambda: False, limit=0.1)
        anim.cascade(host, root, 100, 800)                       # se vuelve a entrar antes de terminar la primera
        pump(host, lambda: not anim._ACTIVE)
        self.assertEqual(a.fg, "#112233")                        # no se queda en un color intermedio
        self.assertNotIn("_fade_fg", a.__dict__)

    def test_the_failsafe_of_an_old_entrance_does_not_cut_a_newer_one(self):
        from unittest import mock
        a = _Node("Label", y=110)
        host, root = self.page([a])
        later = []

        class Host(FakeWidget):
            def after(self, ms, fn):
                later.append(fn)
                return "x"
        with mock.patch.object(anim, "_host_of", lambda w: Host()):
            anim.cascade(host, root, 100, 800)
            old_failsafe = later[-1]
            anim.cascade(host, root, 100, 800)                   # la segunda entrada
            old_failsafe()                                       # el seguro de la primera despierta
        self.assertTrue(anim.busy())                             # la segunda sigue en marcha
        anim.finish(host, "enter")

    def test_a_lagging_page_reports_it_and_shows_everything(self):
        a, b = _Node("Label", y=110), _Node("Label", y=700)
        host, root = self.page([a, b])
        lags = []
        anim.cascade(host, root, 100, 800, on_lag=lambda: lags.append(1))
        for x in anim._ACTIVE:
            x.cost_ms = 0.0                                      # cualquier cuadro cuenta como lento
        pump(host, lambda: not anim._ACTIVE)
        self.assertEqual(lags, [1])
        self.assertEqual((a.fg, b.fg), ("#112233", "#112233"))   # se muestra todo de golpe, nunca queda oculto


class OnResizeTests(unittest.TestCase):
    """Tk también envía <Configure> cuando un widget solo se mueve: el filtro evita redibujar al desplegar bloques."""

    class W:
        def __init__(self):
            self.handler = None

        def bind(self, seq, fn, add=None):
            self.handler = fn

    class E:
        def __init__(self, w, h):
            self.width, self.height = w, h

    def test_only_size_changes_call_back(self):
        calls, w = [], self.W()
        anim.on_resize(w, lambda e: calls.append((e.width, e.height)))
        for size in ((100, 50), (100, 50), (100, 60), (100, 60), (100, 50)):
            w.handler(self.E(*size))
        self.assertEqual(calls, [(100, 50), (100, 60), (100, 50)])

    def test_width_only_ignores_height(self):
        calls, w = [], self.W()
        anim.on_resize(w, lambda e: calls.append(e.width), width_only=True)
        for size in ((300, 10), (300, 90), (320, 90)):
            w.handler(self.E(*size))
        self.assertEqual(calls, [300, 320])


if __name__ == "__main__":
    unittest.main()
