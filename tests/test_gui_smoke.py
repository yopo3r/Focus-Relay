"""Prueba de humo con la interfaz real (Tk + pantalla). Solo corre si se pide: FOCUS_RELAY_GUI_TESTS=1.
Usa carpetas de datos temporales: no toca la configuración real. Recorre el Panel, abre y cierra desplegables a mitad
de animación, cambia de pestaña rápido y pulsa/pasa el ratón por los botones; falla ante cualquier error de Tk."""
import os
import sys
import tempfile
import time
import traceback
import types
import unittest

RUN = os.environ.get("FOCUS_RELAY_GUI_TESTS") == "1"


def i18n_t(key, **kw):
    import i18n
    return i18n.t(key, **kw)


@unittest.skipUnless(RUN, "define FOCUS_RELAY_GUI_TESTS=1 para probar la interfaz real")
class GuiSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import gc
        import threading
        import tkinter as tk
        home = tempfile.mkdtemp()
        for var in ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "APPDATA", "LOCALAPPDATA"):
            os.environ[var] = home
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        import anim
        import config
        import dashboard_gui
        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            raise unittest.SkipTest(f"sin pantalla: {exc}")
        cls.root.withdraw()
        cls.errors = []
        cls.root.report_callback_exception = lambda *a: cls.errors.append("".join(traceback.format_exception(*a)))
        config.load_config()
        config.update_config(tutorial_done=True)                 # sin el tutorial (es un diálogo que bloquea)
        anim.set_enabled(True)
        dashboard_gui.open_dashboard(cls.root, {"estado": None, "celebrate": 0, "won": []}, threading.Lock(), "panel")
        cls.top = dashboard_gui._open["top"]
        cls.dash = next(o for o in gc.get_objects() if o.__class__.__name__ == "Dashboard")

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except Exception:
            pass

    def test_tabs_sections_reveals_and_hover(self):
        import tkinter as tk  # noqa: F401
        import anim
        import dashboard_gui
        import ui
        root, errors = self.root, self.errors

        def pump(ms):
            end = time.perf_counter() + ms / 1000
            while time.perf_counter() < end:
                root.update()
                time.sleep(0.001)

        def walk(w):
            yield w
            for c in w.winfo_children():
                yield from walk(c)
        pump(400)
        d = self.dash
        for key in dashboard_gui.TABS * 2:
            d.tabs._go(key, True)
            pump(60)
            for b in [w for w in walk(d.pages[key]) if isinstance(w, ui.Button) and w.winfo_ismapped()]:
                b._set_hover(True)
                b._on_press(None)
                b._set_hover(False)
            for b in [w for w in walk(d.pages[key]) if isinstance(w, ui.Button) and w.winfo_ismapped()
                      and (w.text == "i" or "opciones" in w.text)]:
                b.invoke()
                pump(30)
                b.invoke()                                       # se invierte a mitad de camino
                pump(30)
        pump(1500)                                               # la precarga y las animaciones terminan
        self.assertEqual(errors, [])
        self.assertFalse(anim.busy())
        self.assertEqual(set(d.pages), set(dashboard_gui.TABS))

    def test_tutorial_steps_keep_text_visible_and_dots_aligned(self):
        """Regresión: pulsar «Siguiente» con el ratón (pulsación animada que destruye el botón) dejaba el texto
        invisible y el punto de avance a medio camino."""
        import tkinter as tk
        import anim
        import tutorial
        import ui
        root, top, d = self.root, self.top, self.dash
        result = {}

        def pump(ms):
            end = time.perf_counter() + ms / 1000
            while time.perf_counter() < end:
                root.update()
                time.sleep(0.001)

        def walk(w):
            yield w
            for c in w.winfo_children():
                yield from walk(c)

        def script():
            modal = [w for w in walk(root) if isinstance(w, tk.Toplevel) and w is not top and w.winfo_ismapped()][-1]
            invisible, dots_x = [], []
            for _ in range(3):
                nxt = [w for w in walk(modal) if isinstance(w, ui.Button) and w.winfo_ismapped()
                       and w.text == "Siguiente"][0]
                nxt.event_generate("<Enter>")
                nxt.event_generate("<ButtonPress-1>", x=10, y=10)
                pump(30)
                nxt.event_generate("<ButtonRelease-1>", x=10, y=10)
                pump(700)
                invisible += [w.cget("text") for w in walk(modal)
                              if w.winfo_class() == "Label" and w.cget("fg") == w.cget("bg")]
                dots = [w for w in walk(modal) if w.winfo_class() == "Canvas" and int(w["height"]) == 10][0]
                dots_x.append(dots.bbox(dots.find_all()[-1])[0])
            result.update(invisible=invisible, dots=dots_x, busy=anim.busy())
            modal.destroy()
        root.after(800, script)
        root.after(30000, lambda: result.setdefault("timeout", True) or root.quit())
        tutorial.show(d)
        self.assertNotIn("timeout", result)
        self.assertEqual(result["invisible"], [])                # ningún texto se quedó del color del fondo
        self.assertEqual(result["dots"], [17, 33, 49])           # el punto activo calza con los demás
        self.assertFalse(result["busy"])

    # ------------------------------------------------------------------ calendario y estadísticas animados
    def _pump(self, ms):
        end = time.perf_counter() + ms / 1000
        while time.perf_counter() < end:
            self.root.update()
            time.sleep(0.002)

    def _with_data(self):
        """Registro de sesiones repartido en varios meses y metas activas (para ver barras y puntos)."""
        import random
        from datetime import datetime, timedelta
        rnd, now = random.Random(5), datetime.now()
        d = self.dash
        saved = (d.log, d.cfg.get("goal_daily_min"), d.cfg.get("goal_weekly_min"))
        d.log = [{"modo": rnd.choice("TCWD"), "duracion_seg": rnd.randint(600, 5400), "completada": True,
                  "epoch": int((now - timedelta(days=rnd.randint(0, 100), hours=rnd.randint(0, 5))).timestamp())}
                 for _ in range(60)]
        d.log += [{"modo": "T", "duracion_seg": 1800, "completada": True, "epoch": int(now.timestamp())}
                  for _ in range(3)]                             # 90 min hoy: las metas tienen algo que mostrar
        d.cfg["goal_daily_min"], d.cfg["goal_weekly_min"] = 180, 600
        self.addCleanup(lambda: (setattr(d, "log", saved[0]), d.cfg.update(goal_daily_min=saved[1] or 0,
                                                                          goal_weekly_min=saved[2] or 0)))

    def test_calendar_slide_ends_identical_to_a_static_draw(self):
        import anim
        d, c = self.dash, self.dash.cal_canvas
        self._with_data()
        d._show_tab("panel")
        self._pump(800)
        from datetime import date
        d.month = date(2026, 4, 1)                               # abril (5 semanas) -> mayo (6) -> junio (5) -> febrero (4)
        d._render_calendar()
        self._pump(300)
        d._shift_month(1)                                        # a mayo: una semana más
        self._pump(120)
        self.assertIsNotNone(d._cal_slide)                       # el cambio de semanas no re-dibuja el mes a mitad de camino
        self.assertTrue(c.find_withtag("old"))
        self._pump(700)
        self.assertEqual(int(float(c.cget("height"))), d.CAL_H)  # el alto del calendario no cambia (ver test de alto fijo)
        for step in (1, -1, -1):
            d._shift_month(step)
            self._pump(150)
        d.month = date(2026, 3, 1)
        d._shift_month(-1)                                       # a febrero
        self._pump(900)
        self.assertFalse(c.find_withtag("old"))                  # los días del mes anterior ya salieron
        self.assertIsNone(d._cal_slide)
        animated = (c.bbox("cell"), len(c.find_all()), str(c.cget("height")))
        d._render_calendar()
        self._pump(100)
        self.assertEqual(animated, (c.bbox("cell"), len(c.find_all()), str(c.cget("height"))))
        self.assertFalse(anim.busy())
        self.assertEqual(self.errors, [])

    def test_calendar_row_height_fills_the_fixed_height_for_4_5_and_6_week_months(self):
        d = self.dash
        self.assertEqual(d.cal_row_height(5), d.CAL_ROW)                          # 5 semanas: como siempre (44 px)
        self.assertLess(d.cal_row_height(6), d.CAL_ROW)                           # 6: filas más bajas...
        self.assertGreater(d.cal_row_height(6), 34)                               # ...pero legibles
        self.assertAlmostEqual(d.cal_row_height(6) * 6, d.CAL_ROW * 5, delta=0.01)    # caben justo en el mismo alto
        self.assertGreater(d.cal_row_height(4), d.CAL_ROW)                        # 4: más altas, con tope
        self.assertLessEqual(d.cal_row_height(4), d.CAL_ROW_MAX)

    def test_calendar_height_never_changes_when_paging_months_and_cells_stay_inside(self):
        import stats
        from datetime import date
        d, c = self.dash, self.dash.cal_canvas
        self._with_data()
        d._show_tab("panel")
        self._pump(800)
        sizes = {}
        for y, m in [(2026 + (i + 0) // 12, (i % 12) + 1) for i in range(0, 26)]:
            sizes.setdefault(len(stats.month_grid(y, m)), date(y, m, 1))
        self.assertEqual(sorted(sizes), [4, 5, 6])                                # hay meses de 4, 5 y 6 semanas
        heights = []
        real = c.configure

        def spy(*a, **k):
            if "height" in k or (a and isinstance(a[0], dict) and "height" in a[0]):
                heights.append(k.get("height"))
            return real(*a, **k)
        c.configure = spy
        try:
            for weeks in (5, 6, 4, 5, 4, 6):                                      # pasando de uno a otro, con deslizamiento
                d.month = sizes[weeks]
                d._render_calendar()
                d._shift_month(1)
                d._shift_month(-1)
                self._pump(250)
                self.assertEqual(int(float(real("height")[4])), d.CAL_H)
        finally:
            c.configure = real
        self._pump(800)
        self.assertEqual(heights, [])                                             # nunca se redimensionó el lienzo: sin reacomodo
        for weeks in (4, 5, 6):
            d.month = sizes[weeks]
            d._render_calendar()
            bottom = c.bbox("cell")[3]
            self.assertLessEqual(bottom, d.CAL_H)                                 # todo cabe dentro del alto fijo
            if weeks > 4:
                self.assertAlmostEqual(bottom, d.CAL_H - 6, delta=2)              # y lo llena: 5 y 6 semanas terminan en el mismo sitio
        self.assertEqual(d.CAL_H, 246)                                            # el alto de siempre de un mes de 5 semanas
        self.assertEqual(self.errors, [])

    def test_calendar_day_number_and_dots_never_overlap_in_any_row_height(self):
        import stats
        from datetime import date, timedelta
        from unittest import mock
        d, c = self.dash, self.dash.cal_canvas
        self._with_data()
        d._show_tab("panel")
        self._pump(800)
        months = {}
        for i in range(26):
            y, m = 2026 + i // 12, i % 12 + 1
            months.setdefault(len(stats.month_grid(y, m)), date(y, m, 1))

        def everyday(_log):                                      # los tres tipos de sesión en todos los días: el peor caso
            return {months[w] + timedelta(days=k): {"T": 1, "C": 1, "P": 1} for w in months for k in range(31)}
        with mock.patch.object(stats, "calendar_counts", everyday):
            for weeks in (4, 5, 6):
                d.month = months[weeks]
                d._render_calendar()
                self.assertTrue(d._cal_hot)
                for cell in d._cal_hot:
                    x1, y1, x2, y2 = cell["box"]
                    inside = c.find_enclosed(x1 - 1, y1 - 1, x2 + 1, y2 + 1)
                    number = [c.bbox(i) for i in inside if c.type(i) == "text"]
                    dots = [b for b in (c.bbox(i) for i in inside if c.type(i) != "text") if b[2] - b[0] <= 8]   # (imágenes chicas)
                    self.assertEqual((len(number), len(dots)), (1, 3), (weeks, cell["box"]))
                    self.assertGreaterEqual(min(b[1] for b in dots) - number[0][3], 3, (weeks, "número y puntos casi se tocan"))
                    self.assertLessEqual(max(b[3] for b in dots), y2 + 1)              # y los puntos caben en el día
                    self.assertGreaterEqual(number[0][1], y1 - 1)
        self.assertEqual(self.errors, [])

    def test_paging_months_does_not_rebuild_the_legend_or_the_goals_but_a_refresh_does(self):
        d = self.dash
        self._with_data()
        d._show_tab("panel")
        self._pump(1000)
        legend, goals = list(d.legend.winfo_children()), list(d.goal_box.winfo_children())
        self.assertTrue(legend and goals)
        d._shift_month(1)
        self._pump(100)
        d._shift_month(-1)
        self._pump(700)
        self.assertEqual(list(d.legend.winfo_children()), legend)                  # los mismos widgets: no se rehicieron
        self.assertEqual(list(d.goal_box.winfo_children()), goals)
        d._render_calendar()                                                       # un refresco de datos sí los rehace
        self.assertNotEqual(list(d.legend.winfo_children()), legend)
        self.assertNotEqual(list(d.goal_box.winfo_children()), goals)
        self.assertEqual(self.errors, [])

    def test_calendar_slide_completed_early_is_not_applied_twice(self):
        """Si el equipo va lento el motor termina el deslizamiento de golpe: el paso final no debe volver a mover nada."""
        d, c = self.dash, self.dash.cal_canvas
        self._with_data()
        d._show_tab("panel")
        self._pump(600)
        d._shift_month(1)
        self._pump(100)
        d._cal_snap()                                            # lo que hace `on_lag`
        self._pump(900)                                          # el motor aún llama al paso con 1.0
        self.assertFalse(c.find_withtag("old"))
        animated = (c.bbox("cell"), len(c.find_all()))
        d._render_calendar()
        self.assertEqual(animated, (c.bbox("cell"), len(c.find_all())))

    def test_calendar_rapid_clicks_never_leave_ghost_cells(self):
        d, c = self.dash, self.dash.cal_canvas
        self._with_data()
        d._show_tab("panel")
        self._pump(600)
        for i in range(12):
            d._shift_month(1 if i % 3 else -1)
            self._pump(40)
        self._pump(1000)
        self.assertFalse(c.find_withtag("old"))
        d._render_calendar()
        static = (c.bbox("cell"), len(c.find_all()))
        self.assertEqual(static[1], len(c.find_all()))
        self.assertEqual(self.errors, [])

    def test_calendar_hover_tints_the_day_and_restores_it(self):
        import types
        d, c = self.dash, self.dash.cal_canvas
        self._with_data()
        d._show_tab("panel")
        self._pump(600)
        d._render_calendar()
        cell = d._cal_hot[10]
        x1, y1, x2, y2 = cell["box"]
        ev = types.SimpleNamespace(x=(x1 + x2) / 2, y=(y1 + y2) / 2)
        before = c.itemcget(cell["item"], "image")
        d._cal_hover(ev)
        self._pump(600)
        lit = c.itemcget(cell["item"], "image")
        d._cal_leave()
        self._pump(600)
        self.assertNotEqual(before, lit)
        self.assertEqual(before, c.itemcget(cell["item"], "image"))
        self.assertEqual(self.errors, [])

    def test_goal_bars_grow_from_zero_when_the_panel_reappears(self):
        import anim
        d = self.dash
        self._with_data()
        d._show_tab("panel")
        self._pump(1200)
        d._show_tab("ayuda")
        self._pump(500)
        d._show_tab("panel")
        self._pump(40)
        bars = [w for w in d.goal_box.winfo_children() if w.winfo_class() == "Canvas"]
        self.assertTrue(bars)
        fracs = list(d._goal_frac.values())
        self.assertTrue(fracs and all(f > 0.1 for f in fracs))
        self.assertTrue(all(anim.value(b, "fill", 1.0) < f * 0.5 for b, f in zip(bars, fracs)))    # empiezan casi vacías
        self._pump(1200)
        self.assertEqual([round(anim.value(b, "fill", -1), 3) for b in bars], [round(v, 3) for v in d._goal_frac.values()])

    def test_stats_bars_grow_and_land_exactly_where_a_static_draw_puts_them(self):
        import anim
        d = self.dash
        self._with_data()
        d._show_tab("panel")
        self._pump(300)
        d._show_tab("stats")
        sp = d.stats_page
        sp._set_kind("month")
        self._pump(100)
        mid = sorted((i, round(b.height or 0, 1)) for i, b in sp._bars.items())
        self._pump(1500)
        final = sorted((i, round(b.height, 1)) for i, b in sp._bars.items())
        self.assertTrue(final)
        self.assertNotEqual(mid, final)                          # a los 100 ms todavía iban creciendo
        self.assertFalse(sp._chart_running())
        sp._paint_chart()
        self._pump(100)
        self.assertEqual(final, sorted((i, round(b.height, 1)) for i, b in sp._bars.items()))
        for kind in ("week", "year", "all", "day", "month"):     # cada período, también cambiando a mitad de camino
            sp._set_kind(kind)
            self._pump(90)
        self._pump(1500)
        self.assertFalse(anim.busy())
        self.assertEqual(self.errors, [])

    def test_stats_resize_in_the_middle_of_the_growth_does_not_cut_it(self):
        d = self.dash
        self._with_data()
        d._show_tab("panel")
        self._pump(300)
        d._show_tab("stats")
        sp = d.stats_page
        sp._set_kind("month")
        self._pump(120)
        sp._paint_chart()                                        # lo que hace un cambio de ancho de la ventana
        self.assertTrue(sp._chart_running())
        self._pump(1500)
        self.assertFalse(sp._chart_running())
        targets = sp._shown[1]
        self.assertEqual([round(sp._bars[i].height, 1) for i in sp._bars], [round(targets[i], 1) for i in sp._bars])

    def test_stats_details_reveal_and_split_bars_reach_full_width(self):
        d = self.dash
        self._with_data()
        d._show_tab("stats")
        sp = d.stats_page
        self._pump(1200)
        if sp.more_open:
            sp._toggle_more()
            self._pump(900)
        sp._toggle_more()
        self._pump(200)
        self.assertTrue(sp.more.winfo_ismapped())
        self._pump(1500)
        self.assertTrue(sp._split_bars)
        self.assertTrue(all(b.sb_grow == 1.0 for b in sp._split_bars))
        self.assertEqual(sp.more.winfo_height(), sp.more._reveal_full)       # las tarjetas de dentro ya se midieron bien
        sp._toggle_more()
        self._pump(1000)
        self.assertFalse(sp.more.winfo_ismapped())
        self.assertEqual(self.errors, [])

    def test_calendar_and_stats_work_without_animations(self):
        import anim
        d = self.dash
        self._with_data()
        anim.set_enabled(False)
        self.addCleanup(anim.set_enabled, True)
        d._show_tab("panel")
        d._shift_month(1)
        self._pump(100)
        self.assertIsNone(d._cal_slide)
        self.assertFalse(d.cal_canvas.find_withtag("old"))
        d._show_tab("stats")
        sp = d.stats_page
        sp._set_kind("week")
        self._pump(100)
        self.assertFalse(sp._chart_running())
        self.assertEqual(self.errors, [])

    # ------------------------------------------------------------------ «más información», Ayuda y frase en Tareas
    def _walk(self, w):
        yield w
        for c in w.winfo_children():
            yield from self._walk(c)

    def test_info_button_opens_from_one_pixel_and_lands_on_the_measured_height(self):
        """Regresión: al pulsar «i» el bloque se dibujaba completo un instante y luego se colapsaba para crecer."""
        from unittest import mock
        import anim
        import ui
        d = self.dash
        d._show_tab("panel")
        self._pump(900)
        btn = next(w for w in self._walk(d.pages["panel"]) if isinstance(w, ui.Button) and w.text == "i"
                   and w.winfo_ismapped())
        measured = []                                            # estado del bloque en el momento de medirlo

        def spy(clip, opening, *a, **kw):
            if opening:
                real = clip.update_idletasks
                clip.update_idletasks = lambda: (measured.append((clip.winfo_manager(), clip.winfo_ismapped())), real())[1]
            return orig(clip, opening, *a, **kw)
        orig = anim.reveal
        with mock.patch.object(anim, "reveal", side_effect=spy) as rv:
            btn.invoke()
        clip = rv.call_args.args[0]
        self.assertTrue(measured)
        self.assertTrue(all(m == ("", False) for m in measured), measured)   # sin colocar: no se puede dibujar completo
        self.root.update_idletasks()                             # lo que dibujaría el primer cuadro
        self.assertLessEqual(clip.winfo_height(), 1)
        self._pump(900)
        self.assertEqual(clip.winfo_height(), clip._reveal_full)
        btn.invoke()                                             # cerrar
        self._pump(700)
        self.assertFalse(clip.winfo_ismapped())
        self.assertEqual(self.errors, [])

    def test_reopening_while_closing_continues_from_the_current_height(self):
        import ui
        d = self.dash
        d._show_tab("panel")
        self._pump(900)
        btn = next(w for w in self._walk(d.pages["panel"]) if isinstance(w, ui.Button) and w.text == "i"
                   and w.winfo_ismapped())
        btn.invoke()
        self._pump(800)
        btn.invoke()                                             # cerrar
        self._pump(120)
        card = btn.master
        clip = next(w for w in self._walk(card.master) if w.winfo_class() == "Frame" and w.__dict__.get("_reveal_full"))
        mid = clip.winfo_height()
        btn.invoke()                                             # volver a abrir a mitad del cierre
        self.root.update()
        self.assertGreater(clip.winfo_height(), 1)
        self.assertLessEqual(abs(clip.winfo_height() - mid), max(6, mid // 2))
        self._pump(900)
        self.assertEqual(clip.winfo_height(), clip._reveal_full)

    def test_help_entry_fade_never_leaves_hidden_text(self):
        d = self.dash
        d._show_tab("panel")
        self._pump(300)
        d._show_tab("ayuda")
        self._pump(150)
        d._show_tab("panel")                                     # se sale a mitad del fundido
        self._pump(100)
        d._show_tab("ayuda")
        self._pump(1600)
        stuck = [w for w in self._walk(d.pages["ayuda"]) if w.winfo_class() == "Label" and "_fade_fg" in w.__dict__]
        self.assertEqual(stuck, [])
        self.assertEqual(self.errors, [])

    def test_help_item_opens_without_a_jump_at_the_end(self):
        from unittest import mock
        import anim
        d = self.dash
        import i18n
        d._show_tab("ayuda")
        self._pump(1500)
        # el desplegable de texto más largo: ocupa varias líneas, así que si el salto de línea no estuviera ya ajustado
        # al medirlo, la altura final no coincidiría con la medida
        title = max((it for _s, items in i18n.get("ayudaSecciones") for it in items), key=lambda it: len(it[1]))[0]
        head = next(w for w in self._walk(d.pages["ayuda"]) if w.winfo_class() == "Label"
                    and w.cget("text") == "▸  " + title)
        with mock.patch.object(anim, "reveal", wraps=anim.reveal) as rv:
            head.event_generate("<Button-1>")
        clip = rv.call_args.args[0]
        self.root.update_idletasks()
        self.assertLessEqual(clip.winfo_height(), 1)
        self._pump(1000)
        self.assertGreater(clip._reveal_full, 20)                # varias líneas
        self.assertLessEqual(abs(clip.winfo_height() - clip._reveal_full), 1)      # el texto ya estaba ajustado al ancho
        head.event_generate("<Button-1>")
        self._pump(800)
        self.assertFalse(clip.winfo_ismapped())
        self.assertEqual(self.errors, [])

    def test_help_apply_goal_confirms_in_the_rebuilt_card(self):
        import random
        from datetime import datetime, timedelta
        d = self.dash
        rnd, now = random.Random(4), datetime.now()
        saved = (d.log, d.cfg.get("adaptive"), d.cfg.get("goal_daily_min"))
        d.log = [{"modo": "T", "duracion_seg": rnd.choice([1500, 1800, 2400]), "completada": True,
                  "epoch": int((now - timedelta(days=rnd.randint(0, 20), hours=rnd.randint(0, 8))).timestamp())}
                 for _ in range(40)]
        d.log_loaded, d.cfg["adaptive"], d.cfg["goal_daily_min"] = True, True, 0
        self.addCleanup(lambda: (setattr(d, "log", saved[0]), d.cfg.update(adaptive=saved[1], goal_daily_min=saved[2] or 0)))
        d._show_tab("ayuda")
        self._pump(500)
        hp = d.help_page
        hp.render_for_you()
        self._pump(300)
        apply_btn = next(w for w in self._walk(hp.for_you_host) if w.__class__.__name__ == "Button" and w.text != "i")
        apply_btn.invoke()                                       # antes: TclError (el aviso estaba en la tarjeta destruida)
        self._pump(600)
        notices = [w for w in self._walk(hp.for_you_host) if w.__class__.__name__ == "Notice"]
        self.assertEqual(len(notices), 1)
        self.assertIn(str(d.cfg["goal_daily_min"]), notices[0]._text)
        self.assertEqual(self.errors, [])

    def test_phrase_of_the_day_also_shows_in_tasks_and_follows_the_setting(self):
        d = self.dash
        saved = d.cfg.get("phrase_in_tasks", True)
        self.addCleanup(lambda: d.cfg.update(phrase_in_tasks=saved))
        d._show_tab("tareas")
        self._pump(600)
        tp = d.tasks_page
        self.assertEqual(tp.phrase_lbl.cget("text"), d.phrase_lbl.cget("text"))
        self.assertTrue(tp.phrase_card.winfo_ismapped())
        d._show_tab("ajustes")
        self._pump(300)
        d.phrase_tasks_var.set(False)
        d._save_phrase_tasks()
        self.assertFalse(d.cfg["phrase_in_tasks"])
        d._show_tab("tareas")
        self._pump(400)
        self.assertFalse(tp.phrase_card.winfo_ismapped())
        d.phrase_tasks_var.set(True)
        d._save_phrase_tasks()
        self._pump(700)
        self.assertTrue(tp.phrase_card.winfo_ismapped())
        import ui
        self.assertEqual(tp.phrase_lbl.cget("fg"), ui.ACCENT)           # el fundido terminó en el color verdadero
        d.cfg["phrases"] = ["Mi frase propia"] * 300             # con muchas frases propias, la del día sigue siendo la misma
        d._render_phrase()                                       # en las dos tarjetas
        self.assertEqual(tp.phrase_lbl.cget("text"), d.phrase_lbl.cget("text"))
        d.cfg["phrases"] = []
        d._render_phrase()
        self.assertEqual(self.errors, [])

    # ---- carga de pestañas: la precarga en trozos y el cambio de pestaña
    def _settle_warmup(self):
        """Deja construidas todas las pestañas (al abrir, la precarga aún estaba en marcha)."""
        d = self.dash
        d._finish_partial()
        for key in d._warm_failed.copy():
            d._warm_failed.discard(key)
        import dashboard_gui
        for key in dashboard_gui.TABS:
            if key not in d.pages:
                d._build_page(key)
        self._pump(50)

    def _drop_page(self, key):
        """Deja la pestaña como si nunca se hubiera construido (para probar su primera construcción)."""
        d = self.dash
        page = d.pages.pop(key, None)
        d.built.discard(key)
        if page is not None:
            page.destroy()

    def _rebuild_cleanup(self, key):
        """Al terminar la prueba, la pestaña vuelve a estar construida y entera (las demás pruebas la usan)."""
        def restore():
            d = self.dash
            d._partial = None
            d._warm_failed.discard(key)
            if key not in d.pages:
                d._build_page(key)
        self.addCleanup(restore)

    def test_settings_builds_in_small_steps_and_finishing_early_gives_the_same_page(self):
        import dashboard_gui
        d = self.dash
        self._settle_warmup()
        before = sum(1 for _ in self._walk(d.pages["ajustes"].inner))
        self._rebuild_cleanup("ajustes")
        self._drop_page("ajustes")
        self.assertFalse(d._page_begin("ajustes"))               # no queda lista de golpe: es un generador de pasos
        self.assertEqual(d._partial["key"], "ajustes")
        self.assertNotIn("ajustes", d.pages)                     # a medias no cuenta como construida (ni se muestra)
        self.assertNotIn("ajustes", d.built)
        steps = 0
        while d._partial is not None and steps < 40:
            d._page_step()
            steps += 1
            if steps == 3:
                self.assertNotIn("ajustes", d.pages)
        self.assertGreater(steps, 8)                             # varios trozos pequeños, no uno gigante
        self.assertIn("ajustes", d.pages)
        self.assertEqual(sum(1 for _ in self._walk(d.pages["ajustes"].inner)), before)
        # lo mismo, pero el usuario entra a media construcción: se termina en el acto y queda idéntica
        self._drop_page("ajustes")
        d._page_begin("ajustes")
        d._page_step()
        d._page_step()
        d._show_tab("ajustes")
        self._pump(100)
        self.assertIsNone(d._partial)
        self.assertEqual(sum(1 for _ in self._walk(d.pages["ajustes"].inner)), before)
        self.assertTrue(d.pages["ajustes"].winfo_ismapped())
        self.assertTrue(hasattr(d, "mode_seg") and hasattr(d, "url_var"))
        self.assertIn("ajustes", dashboard_gui.TABS)
        self.assertEqual(self.errors, [])

    def test_background_warmup_builds_missing_tabs_even_if_the_pointer_keeps_moving(self):
        """Regresión: la precarga se pausaba mientras el puntero se movía y casi nunca llegaba a correr: la primera visita
        a Ajustes o Estadísticas se quedaba pensando justo antes de la animación."""
        import itertools
        import anim
        import dashboard_gui
        d = self.dash
        self._settle_warmup()
        d._show_tab("panel")
        self._pump(700)
        for key in ("ajustes", "stats"):
            self._rebuild_cleanup(key)
            self._drop_page(key)
        moving = itertools.count()
        d.top.winfo_pointerxy = lambda: (next(moving), 5)        # el puntero nunca está quieto
        self.addCleanup(d.top.__dict__.pop, "winfo_pointerxy", None)
        d._warm_job = None
        d._warm_later(10)
        limit = time.perf_counter() + 6
        while time.perf_counter() < limit and d._warm_pending():
            self.root.update()
            time.sleep(0.002)
        self.assertFalse(d._warm_pending())
        self.assertTrue({"ajustes", "stats"} <= set(d.pages))
        self.assertIsNone(d._partial)
        self.assertEqual(set(d.pages), set(dashboard_gui.TABS))
        self.assertFalse(anim.busy())
        self.assertEqual(self.errors, [])

    def test_warmup_yields_to_a_running_animation(self):
        import anim
        d = self.dash
        self._settle_warmup()
        self._rebuild_cleanup("acerca")
        self._drop_page("acerca")
        d._warm_job = None
        anim.tween(d.top, 600, lambda p: None, key="warm_test")
        d._warm_later(5)
        self._pump(250)
        self.assertNotIn("acerca", d.pages)                      # mientras algo se mueve no se arma nada
        self.assertIsNone(d._partial)
        self._pump(900)
        limit = time.perf_counter() + 3
        while time.perf_counter() < limit and d._warm_pending():
            self._pump(20)
        self.assertIn("acerca", d.pages)

    def test_a_failing_background_build_is_discarded_and_not_retried_in_a_loop(self):
        d = self.dash
        self._settle_warmup()
        self._rebuild_cleanup("acerca")
        self._drop_page("acerca")
        calls = []

        def broken(parent):
            calls.append(1)
            import tkinter as tk
            tk.Label(parent, text="a medias").pack()
            yield
            raise RuntimeError("fallo de prueba")
        d._build_acerca = broken
        self.addCleanup(d.__dict__.pop, "_build_acerca", None)
        n_children = len(d.pages_host.winfo_children())
        d._page_begin("acerca")
        self.assertEqual(len(d.pages_host.winfo_children()), n_children + 1)
        d._page_step()                                           # primer paso bien
        with self.assertRaises(RuntimeError):
            d._page_step()
        self.assertIsNone(d._partial)
        self.assertIn("acerca", d._warm_failed)
        self.assertNotIn("acerca", d.pages)                      # nunca se muestra una página incompleta
        self.assertEqual(len(d.pages_host.winfo_children()), n_children)       # y no deja widgets sueltos
        d._warm_job = None
        d._warm_later(5)
        self._pump(400)
        self.assertEqual(len(calls), 1)                          # la precarga no lo reintenta en bucle
        self.assertFalse(d._warm_pending())

    # ------------------------------------------------------------------ entrada de pestaña: fundido de arriba abajo
    def _texts(self, widget):
        """Etiquetas con texto que se pueden ver (colocadas y mapeadas). Se dejan fuera las que cambian de color al pasar el
        puntero (cursor de mano): bajo Xvfb el puntero queda sobre la página y esas se tiñen con su propia animación."""
        return [w for w in self._walk(widget) if w.winfo_class() == "Label" and w.winfo_ismapped() and w.cget("text")
                and str(w.cget("cursor")) != "hand2"]

    @staticmethod
    def _true_fg(label):
        return label.__dict__.get("_fade_fg") or label.cget("fg")

    def test_tab_entrance_reveals_the_text_from_top_to_bottom_and_restores_every_color(self):
        import anim
        d = self.dash
        self._settle_warmup()
        d._show_tab("panel")
        self._pump(1200)
        d._show_tab("ayuda")
        page = d.pages["ayuda"]
        self._pump(30)
        labs = [w for w in self._texts(page.inner) if w.winfo_rooty() < page._canvas.winfo_rooty() + page._canvas.winfo_height()]
        self.assertGreater(len(labs), 3)
        real = {w: self._true_fg(w) for w in labs}
        lowest = max(labs, key=lambda w: w.winfo_rooty())
        self.assertEqual(lowest.cget("fg"), lowest.cget("bg"))   # lo más bajo aún no aparece
        hidden = shown = []
        for _ in range(60):                                      # a media entrada: lo de arriba ya está, lo de abajo aún no
            self._pump(10)
            hidden = [w for w in labs if w.cget("fg") == w.cget("bg")]
            shown = [w for w in labs if w.cget("fg") != w.cget("bg")]
            if hidden and shown:
                break
        self.assertTrue(hidden and shown)
        self.assertGreater(min(w.winfo_rooty() for w in hidden), max(w.winfo_rooty() for w in shown) - 1)
        self._pump(1400)
        self.assertEqual({w: w.cget("fg") for w in labs}, real)  # cada texto termina en su color verdadero
        self.assertTrue(all("_fade_fg" not in w.__dict__ for w in labs))
        self.assertFalse(anim.busy())
        self.assertEqual(self.errors, [])

    def test_leaving_a_tab_mid_entrance_leaves_its_text_visible(self):
        d = self.dash
        self._settle_warmup()
        d._show_tab("panel")
        self._pump(900)
        d._show_tab("ayuda")
        self._pump(60)                                           # la entrada va a medias
        page = d.pages["ayuda"]
        labs = self._texts(page.inner)
        real = {w: self._true_fg(w) for w in labs}
        self.assertTrue(any(w.cget("fg") == w.cget("bg") for w in labs))
        d._show_tab("panel")                                     # se va de la pestaña antes de que termine
        self.assertEqual({w: w.cget("fg") for w in labs}, real)
        self.assertTrue(all("_fade_fg" not in w.__dict__ for w in labs))
        self._pump(700)
        self.assertEqual({w: w.cget("fg") for w in labs}, real)  # y nada lo vuelve a tocar

    def test_entrance_without_animations_hides_nothing(self):
        import anim
        d = self.dash
        self._settle_warmup()
        d._show_tab("premios")
        self._pump(900)
        page = d.pages["premios"]
        before = {w: w.cget("fg") for w in self._texts(page.inner)}
        anim.set_enabled(False)
        self.addCleanup(anim.set_enabled, True)
        page.enter()
        self.assertEqual({w: w.cget("fg") for w in before}, before)
        self.assertFalse(anim.busy())

    def test_entrance_leaves_alone_a_text_whose_color_changes_meanwhile(self):
        d = self.dash
        self._settle_warmup()
        d._show_tab("panel")
        self._pump(900)
        d._show_tab("ayuda")
        self._pump(40)
        page = d.pages["ayuda"]
        lab = max((w for w in self._texts(page.inner) if w.cget("fg") == w.cget("bg")), key=lambda w: w.winfo_rooty())
        lab.configure(fg="#ff0000")                              # p. ej. un repintado de la pestaña
        self._pump(1400)
        self.assertEqual(lab.cget("fg"), "#ff0000")

    def test_entrance_fades_a_button_text_starting_from_the_color_of_its_face(self):
        import ui
        d = self.dash
        self._settle_warmup()
        d._show_tab("panel")
        self._pump(1200)
        page = d.pages["panel"]

        def text_item(b):
            return next(i for i in b.find_all() if b.type(i) == "text")
        start = next(w for w in self._walk(page.inner) if isinstance(w, ui.Button) and w.winfo_ismapped() and w.text
                     and w._style == "primary")
        real = start.itemcget(text_item(start), "fill")
        d._show_tab("ayuda")
        self._pump(1200)
        d._show_tab("panel")
        self.assertEqual(start.itemcget(text_item(start), "fill"), start._text_face)     # parte del color del botón, no del fondo
        self.assertNotEqual(start._text_face, real)
        self._pump(1400)
        self.assertEqual(start.itemcget(text_item(start), "fill"), real)

    def test_ajustes_section_change_fades_in_the_new_section_too(self):
        d = self.dash
        self._settle_warmup()
        d._show_tab("ajustes")
        self._pump(1200)
        d.aj_nav._go("bloqueo", notify=True)
        self._pump(30)
        frame = d._aj_frames["bloqueo"]
        labs = [w for w in self._walk(frame) if w.winfo_class() == "Label" and w.cget("text")]
        real = {w: self._true_fg(w) for w in labs}
        self.assertTrue(any(w.cget("fg") == w.cget("bg") for w in labs))
        self._pump(1500)
        self.assertEqual({w: w.cget("fg") for w in labs}, real)
        self.assertTrue(all("_fade_fg" not in w.__dict__ for w in labs))
        d.aj_nav._go("general", notify=True)
        self._pump(1500)
        self.assertEqual(self.errors, [])

    def test_a_page_that_lags_twice_stops_being_animated(self):
        import anim
        from unittest import mock
        d = self.dash
        self._settle_warmup()
        page = d.pages["premios"]
        page.__dict__.pop("_enter_lags", None)
        self.addCleanup(page.__dict__.pop, "_enter_lags", None)
        calls = []

        def lagging(widget, root, top, bottom, on_lag=None, **kw):
            calls.append(1)
            on_lag()
        with mock.patch.object(anim, "cascade", lagging):
            page.enter()
            page.enter()
            page.enter()                                         # la tercera ya no se intenta
        self.assertEqual(len(calls), 2)
        self.assertEqual(page._enter_lags, 2)

    def test_entrance_runs_its_full_length_even_after_a_slow_first_frame(self):
        """El tiempo que tarda una pestaña en dibujarse no se le descuenta al fundido: arranca al terminar."""
        d = self.dash
        self._settle_warmup()
        d._show_tab("panel")
        self._pump(900)
        orig = d._render_all
        self.addCleanup(d.__dict__.pop, "_render_all", None)

        def slow():
            orig()
            time.sleep(0.15)                                     # un equipo lento: dibujar tarda 150 ms
        d._render_all = slow
        d._show_tab("premios")
        t0 = time.perf_counter()
        page = d.pages["premios"]
        labs = [w for w in self._texts(page.inner)
                if w.winfo_rooty() < page._canvas.winfo_rooty() + page._canvas.winfo_height()]
        self.assertTrue(any(w.cget("fg") == w.cget("bg") for w in labs))
        while time.perf_counter() - t0 < 2.5 and any(w.cget("fg") == w.cget("bg") for w in labs):
            self._pump(10)
        self.assertGreater((time.perf_counter() - t0) * 1000, 250)       # lo de más abajo tarda en aparecer
        self.assertEqual(self.errors, [])

    # ------------------------------------------------------------------ 4.0: descanso guiado, No molestar, calendario, informe
    def _buttons(self, root_widget, text):
        import ui
        return [w for w in self._walk(root_widget) if isinstance(w, ui.Button) and w.text == text]

    def _fake_worker(self, desktop="cinnamon", value="true"):
        import dnd
        state = {"v": value}

        def run(args, timeout=3):
            if args[1] == "list-keys":
                return 0, "display-notifications show-banners"
            if args[1] == "get":
                return 0, state["v"]
            if args[1] == "set":
                state["v"] = args[4]
                return 0, ""
            return 1, ""
        ctl = dnd.Controller(os.path.join(tempfile.mkdtemp(), "dnd_state.json"), desktop=desktop, run=run)
        return dnd.Worker(ctl, start=False), state

    def _restore_cfg(self, *keys):
        d = self.dash
        import config
        saved = {k: config.load_config().get(k) for k in keys}
        self.addCleanup(lambda: (config.update_config(**saved), d.cfg.update(saved)))

    def test_break_tip_card_shows_only_in_a_pomodoro_break(self):
        import breaktips
        d = self.dash
        self._settle_warmup()
        self._restore_cfg("break_tips")
        d.cfg["break_tips"] = True
        d._show_tab("panel")
        self._pump(500)
        base = {"ejecutando": True, "modo": "P", "fase": "D", "segundos": 280, "idArranque": 4242,
                "sesionesTrabajoCompletadas": 1, "local": True}
        self.addCleanup(lambda: (d.state.update(estado=None), setattr(d, "estado_shown", None), d._paint_live(None)))
        self.assertFalse(d.tip_clip.winfo_ismapped())
        d._apply_estado(dict(base))
        self._pump(900)
        self.assertTrue(d.tip_clip.winfo_ismapped())
        first = d.tip_lbl.cget("text")
        self.assertEqual(first, breaktips.tip_for(base))
        self.assertIn(first, breaktips.all_tips())
        for secs in (270, 200, 90):                               # el reloj corre y el texto no se mueve
            d._apply_estado({**base, "segundos": secs})
            self._pump(60)
            self.assertEqual(d.tip_lbl.cget("text"), first)
        d._next_break_tip()                                        # «Otra idea»
        self.assertEqual(d.tip_lbl.cget("text"), breaktips.next_tip(first))
        d._apply_estado({**base, "segundos": 60})
        self.assertNotEqual(d.tip_lbl.cget("text"), first)         # lo que el usuario eligió se conserva en la misma pausa
        d._apply_estado({**base, "fase": "W", "segundos": 1500})   # vuelve el trabajo: la tarjeta se va
        self._pump(900)
        self.assertFalse(d.tip_clip.winfo_ismapped())
        d._apply_estado({**base, "sesionesTrabajoCompletadas": 2})  # otra pausa: otra idea
        self._pump(900)
        self.assertTrue(d.tip_clip.winfo_ismapped())
        self.assertNotEqual(d.tip_lbl.cget("text"), first)
        d.cfg["break_tips"] = False                                # con la opción apagada no aparece
        d._apply_estado({**base, "fase": "W", "segundos": 1500})
        self._pump(700)
        d._apply_estado({**base, "idArranque": 7})
        self._pump(700)
        self.assertFalse(d.tip_clip.winfo_ismapped())
        self.assertEqual(self.errors, [])

    def test_timer_and_chrono_never_show_the_break_tip(self):
        d = self.dash
        self._settle_warmup()
        d._show_tab("panel")
        self._pump(300)
        self.addCleanup(lambda: (d.state.update(estado=None), setattr(d, "estado_shown", None), d._paint_live(None)))
        for modo in ("T", "C"):
            d._apply_estado({"ejecutando": True, "modo": modo, "fase": "D", "segundos": 100, "idArranque": 1,
                             "sesionesTrabajoCompletadas": 0, "local": True})
            self._pump(200)
            self.assertFalse(d.tip_clip.winfo_ismapped(), modo)

    def test_delete_all_lives_only_in_the_settings_data_card_and_about_has_no_pointer_to_it(self):
        import backup
        import ui
        d = self.dash
        data_frame = self._go_ajustes("avanzado")
        inside = list(self._walk(data_frame))
        self.assertIn(d.erase_btn, inside)                                       # el botón vive en Ajustes → Avanzado
        titles = [w.cget("text") for w in inside if w.winfo_class() == "Label"]
        self.assertIn(i18n_t("datosTitulo"), titles)
        self.assertIn(i18n_t("borrarTodoAyuda"), titles)
        self.assertEqual(self._buttons(d.pages["acerca"], i18n_t("borrarTodoBoton")), [])        # no en Acerca de...
        self.assertFalse(hasattr(d, "go_to_data"))                                               # ...ni un atajo hacia él
        d._show_tab("acerca")
        self._pump(400)
        labels = [w.text for w in self._walk(d.pages["acerca"]) if isinstance(w, ui.Button)]
        self.assertFalse([x for x in labels if "orrar" in x or "privIrADatos" in x], labels)     # la declaración no lo señala
        d._show_tab("ajustes")
        self._pump(400)
        # pulsar «Borrar» pide confirmar; si se cancela no se borra nada; si se acepta se borra y se cierra la app
        calls, worker = [], self._fake_worker()[0]
        worker.shutdown = lambda timeout=2.0: calls.append("dnd")
        d.state["dnd"] = worker
        self.addCleanup(d.state.pop, "dnd", None)
        real_confirm, real_erase = ui.confirm, backup.erase_all
        self.addCleanup(lambda: (setattr(ui, "confirm", real_confirm), setattr(backup, "erase_all", real_erase)))
        backup.erase_all = lambda *a, **k: calls.append("erase") or 3
        ui.confirm = lambda *a, **k: False
        d.erase_btn.invoke()
        self.assertEqual(calls, [])
        quits = []
        self.root.bind("<<QuitApp>>", lambda e: quits.append(1))
        ui.confirm = lambda *a, **k: True
        d.erase_btn.invoke()
        self._pump(100)
        self.assertEqual(calls, ["dnd", "erase"])                                  # «No molestar» se devuelve ANTES de borrar
        self.assertEqual(quits, [1])
        self.assertEqual(self.errors, [])

    def test_general_settings_put_the_operating_mode_top_right_and_the_streak_days_right_below_it(self):
        import ui
        d = self.dash
        frame = self._go_ajustes("general")
        self._pump(600)

        def title(key):
            found = [w for w in self._walk(frame) if w.winfo_class() == "Label" and w.cget("text") == i18n_t(key)]
            self.assertEqual(len(found), 1, key)
            return found[0]
        inicio, modo, racha = title("subInicio"), title("subModo"), title("subRachaDias")
        comportamiento = title("subComportamiento")
        self.assertLessEqual(abs(modo.winfo_rooty() - inicio.winfo_rooty()), 3)          # misma fila superior que la izquierda
        self.assertGreater(modo.winfo_rootx(), inicio.winfo_rootx() + 150)               # y en la columna derecha
        self.assertLessEqual(abs(racha.winfo_rootx() - modo.winfo_rootx()), 3)           # los días de racha, en esa columna...
        self.assertGreater(racha.winfo_rooty(), d.mode_seg.winfo_rooty())                # ...justo debajo del modo de funcionamiento
        self.assertGreater(racha.winfo_rooty(), modo.winfo_rooty())

        def card_of(w):
            while not isinstance(w, ui.Card):
                w = w.master
            return w
        gap = card_of(racha).winfo_rooty() - (card_of(modo).winfo_rooty() + card_of(modo).winfo_height())
        self.assertTrue(0 <= gap <= 24, gap)                                             # pegada a la tarjeta del modo: sin otra en medio
        self.assertLess(racha.winfo_rooty(), min(w.winfo_rooty() for w in d._streak_chips) + 1)
        self.assertLessEqual(abs(comportamiento.winfo_rootx() - inicio.winfo_rootx()), 3)   # lo de la izquierda sigue a la izquierda
        self.assertGreater(comportamiento.winfo_rooty(), inicio.winfo_rooty())
        self.assertEqual(self.errors, [])

    def test_suggested_sessions_start_button_says_just_start_session(self):
        import calendar_gui
        import ui
        before = set(self.root.winfo_children())
        calendar_gui.open_calendar_window(self.root)
        self._pump(900)
        win = [w for w in self.root.winfo_children() if w not in before and w.winfo_class() == "Toplevel"][-1]
        self.addCleanup(win.destroy)
        labels = [w.text for w in self._walk(win) if isinstance(w, ui.Button)]
        self.assertIn("Iniciar sesión", labels)
        self.assertFalse([x for x in labels if "ESP" in x], labels)                      # ya no dice «Iniciar en el ESP»
        start = next(w for w in self._walk(win) if isinstance(w, ui.Button) and w.text == "Iniciar sesión")
        start.invoke()                                                                    # sin elegir nada, lo explica con el mismo nombre
        notices = [w._text for w in self._walk(win) if isinstance(w, ui.Notice)]
        self.assertIn("Elige una sesión de la lista para iniciarla.", notices)
        self.assertEqual(self.errors, [])

    def test_dnd_card_reports_the_desktop_and_the_test_button_restores_everything(self):
        d = self.dash
        self._settle_warmup()
        self._restore_cfg("dnd_enabled")
        worker, state = self._fake_worker("cinnamon", "true")
        d.state["dnd"] = worker
        self.addCleanup(d.state.pop, "dnd", None)
        self._rebuild_cleanup("ajustes")
        self._drop_page("ajustes")
        d._build_page("ajustes")
        d._show_tab("ajustes")
        d._aj_show("bloqueo")
        self._pump(700)
        self.assertEqual(d.dnd_status.cget("text"), i18n_t("dndOk", d="cinnamon"))
        self.assertTrue(d.dnd_chk.winfo_ismapped())
        self.assertTrue(d.dnd_test_btn.winfo_ismapped())
        d.dnd_var.set(False)
        d.dnd_chk.invoke()                                                        # alterna y guarda
        import config
        self.assertTrue(config.load_config()["dnd_enabled"])
        d._dnd_test()
        self._pump(700)
        self.assertEqual(state["v"], "false")                                      # notificaciones silenciadas
        self.assertEqual(d.dnd_notice._text, i18n_t("dndProbando"))
        self._pump(5800)
        worker.step()
        self.assertEqual(state["v"], "true")                                       # y devueltas
        self.assertEqual(d.dnd_notice._text, i18n_t("dndProbaFin"))
        self.assertEqual(self.errors, [])

    def test_dnd_card_on_windows_and_unsupported_desktops_offers_no_switch(self):
        d = self.dash
        self._settle_warmup()
        self._rebuild_cleanup("ajustes")
        for desktop, text_key, win_button in (("windows", "dndWindows", True), ("kde", "dndNoCompatible", False)):
            worker, state = self._fake_worker(desktop)
            d.state["dnd"] = worker
            self._drop_page("ajustes")
            d._build_page("ajustes")
            d._show_tab("ajustes")
            d._aj_show("bloqueo")
            self._pump(600)
            self.assertEqual(d.dnd_status.cget("text"), i18n_t(text_key, d=desktop))
            self.assertFalse(d.dnd_chk.winfo_ismapped(), desktop)
            self.assertFalse(d.dnd_test_btn.winfo_ismapped(), desktop)
            self.assertEqual(d.dnd_win_btn.winfo_ismapped(), win_button, desktop)
            self.assertEqual(state["v"], "true")                                   # no se tocó nada
        d.state.pop("dnd", None)
        self.assertEqual(self.errors, [])

    def test_calendar_export_card_feed_file_and_alarm(self):
        import config
        import dashboard_gui
        d = self.dash
        self._settle_warmup()
        self._restore_cfg("ics_feed_on", "ics_feed_token", "ics_file", "ics_file_on", "ics_alarm_min", "planned_sessions")
        config.update_config(ics_feed_on=False, ics_feed_token="", ics_file="", ics_file_on=False, ics_alarm_min=5,
                             planned_sessions=[{"id": "s1", "start": "2026-12-01T09:00", "minutes": 50, "title": "Tesis",
                                                "kind": "estudio", "subject": ""}])
        d.cfg = config.load_config()
        self._rebuild_cleanup("ajustes")
        self._drop_page("ajustes")
        d._build_page("ajustes")
        d._show_tab("ajustes")
        d._aj_show("avanzado")
        self._pump(500)
        self.assertFalse(d.ics_feed_box.winfo_ismapped())                          # apagado de fábrica
        d.ics_feed_var.set(True)
        d._toggle_ics_feed()
        self._pump(100)
        token = config.load_config()["ics_feed_token"]
        self.assertGreaterEqual(len(token), 20)
        self.assertTrue(d.ics_feed_box.winfo_ismapped())
        self.assertEqual(d.ics_url_var.get(), f"http://127.0.0.1:{config.load_config()['bridge_port']}/calendario/{token}.ics")
        d._copy_ics_url()
        self.assertEqual(d.top.clipboard_get(), d.ics_url_var.get())
        d._renew_ics_token()
        self.assertNotEqual(config.load_config()["ics_feed_token"], token)         # el enlace anterior deja de valer
        d.ics_alarm_var.set("15")
        d._save_ics_alarm()
        self.assertEqual(config.load_config()["ics_alarm_min"], 15)
        d.ics_alarm_var.set("99999")
        d._save_ics_alarm()
        self.assertEqual(config.load_config()["ics_alarm_min"], 1440)
        self.assertEqual(d.ics_alarm_var.get(), "1440")                           # el cuadro también muestra el tope
        d.ics_alarm_var.set("basura")
        d._save_ics_alarm()
        self.assertEqual(config.load_config()["ics_alarm_min"], 5)
        # elegir el archivo lo escribe de inmediato y deja activo el mantenerlo al día
        out = os.path.join(tempfile.mkdtemp(), "agenda.ics")
        real = dashboard_gui.filedialog.asksaveasfilename
        dashboard_gui.filedialog.asksaveasfilename = lambda **kw: out
        self.addCleanup(lambda: setattr(dashboard_gui.filedialog, "asksaveasfilename", real))
        d.ics_file_var.set(True)
        d._toggle_ics_file()                                                       # sin ruta aún: pide el archivo
        cfg = config.load_config()
        self.assertEqual((cfg["ics_file"], cfg["ics_file_on"]), (out, True))
        with open(out, encoding="utf-8", newline="") as f:
            text = f.read()
        self.assertIn("SUMMARY:Tesis\r\n", text)
        self.assertIn(out, d.ics_notice._text)
        d.ics_file_var.set(False)
        d._toggle_ics_file()
        self.assertFalse(config.load_config()["ics_file_on"])
        # si el usuario cancela el diálogo, la casilla vuelve a quedar apagada
        config.update_config(ics_file="")
        d.cfg = config.load_config()
        dashboard_gui.filedialog.asksaveasfilename = lambda **kw: ""
        d.ics_file_var.set(True)
        d._toggle_ics_file()
        self.assertFalse(d.ics_file_var.get())
        # exportar sin sesiones no escribe nada
        config.update_config(planned_sessions=[])
        empty = os.path.join(tempfile.mkdtemp(), "vacio.ics")
        self.assertFalse(d._write_ics(empty))
        self.assertFalse(os.path.exists(empty))
        self.assertEqual(d.ics_notice._text, i18n_t("icsSinSesiones"))
        self.assertEqual(self.errors, [])

    def test_agenda_window_exports_the_planned_sessions(self):
        import agenda_gui
        import config
        d = self.dash
        self._settle_warmup()
        self._restore_cfg("planned_sessions")
        config.update_config(planned_sessions=[{"id": "s1", "start": "2026-12-01T09:00", "minutes": 25, "title": "Álgebra",
                                                "kind": "estudio", "subject": ""}])
        out = os.path.join(tempfile.mkdtemp(), "desde-agenda.ics")
        real = agenda_gui.filedialog.asksaveasfilename
        agenda_gui.filedialog.asksaveasfilename = lambda **kw: out
        self.addCleanup(lambda: setattr(agenda_gui.filedialog, "asksaveasfilename", real))
        agenda_gui.open_agenda(d)
        self._pump(400)
        win = agenda_gui._win["top"]
        self.addCleanup(lambda: (win.destroy(), agenda_gui._win.update(top=None)))
        btns = self._buttons(win, i18n_t("icsExportar"))
        self.assertEqual(len(btns), 1)
        btns[0].invoke()
        with open(out, encoding="utf-8", newline="") as f:
            self.assertIn("SUMMARY:Álgebra", f.read())
        self.assertEqual(self.errors, [])

    def test_stats_project_report_card_groups_exports_csv_and_html(self):
        import csv
        import webbrowser
        from datetime import datetime
        d = self.dash
        self._settle_warmup()
        now = int(datetime.now().timestamp())
        saved = d.log
        self.addCleanup(lambda: setattr(d, "log", saved))
        d.log = [{"modo": "T", "duracion_seg": 3000, "completada": True, "epoch": now, "actividad": "Tesis / Capítulo 2"},
                 {"modo": "T", "duracion_seg": 1500, "completada": True, "epoch": now, "actividad": "tesis / capítulo 2"},
                 {"modo": "T", "duracion_seg": 1800, "completada": True, "epoch": now, "actividad": "Tesis / Bibliografía"},
                 {"modo": "T", "duracion_seg": 3600, "completada": True, "epoch": now, "actividad": "<u>EL5030 & Co"},
                 {"modo": "D", "duracion_seg": 300, "completada": True, "epoch": now, "actividad": "Tesis"}]
        d._show_tab("stats")
        sp = d.stats_page
        self._pump(1200)
        sp._set_kind("all")
        self._pump(600)
        if not sp.more_open:
            sp._toggle_more()
        self._pump(1200)
        rep = sp.report
        self.assertEqual([p["name"] for p in rep["projects"]], ["Tesis", "<u>EL5030 & Co"])      # 105 min y 60 min
        texts = [w.cget("text") for w in self._walk(sp.report_body) if w.winfo_class() == "Label"]
        self.assertIn("Tesis", texts)
        self.assertIn("Capítulo 2", texts)                                        # las dos grafías suman en una sola tarea
        self.assertIn("<u>EL5030 & Co", texts)                                     # en pantalla es texto, no HTML
        self.assertTrue(all(b.sb_grow == 1.0 for b in sp._split_bars))
        from tkinter import filedialog
        real_dialog, real_open = filedialog.asksaveasfilename, webbrowser.open
        self.addCleanup(lambda: (setattr(filedialog, "asksaveasfilename", real_dialog), setattr(webbrowser, "open", real_open)))
        folder = tempfile.mkdtemp()
        filedialog.asksaveasfilename = lambda **kw: os.path.join(folder, kw["initialfile"])
        sp._report_csv()
        csv_path = os.path.join(folder, sp._report_name("csv"))
        with open(csv_path, "rb") as f:
            self.assertTrue(f.read(3) == b"\xef\xbb\xbf")                          # con BOM: Excel respeta las tildes
        with open(csv_path, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows[0], i18n_t("informeCSVEncabezado").split(","))
        self.assertEqual(sum(int(r[2]) for r in rows[1:]), 4)                      # 4 sesiones de enfoque; el descanso no cuenta
        self.assertEqual(sp.report_notice._text, i18n_t("informeGuardado", p=csv_path))
        opened = []
        webbrowser.open = lambda url, *a, **k: opened.append(url) or True
        sp._report_html()
        html_path = os.path.join(folder, sp._report_name("html"))
        with open(html_path, encoding="utf-8") as f:
            page = f.read()
        self.assertTrue(page.startswith("<!doctype html>"))
        self.assertIn("&lt;u&gt;EL5030 &amp; Co", page)                            # escapado
        self.assertNotIn("<u>EL5030", page)
        self.assertEqual(len(opened), 1)
        self.assertTrue(opened[0].startswith("file://"))
        self.assertEqual(sp.report_notice._text, i18n_t("informeAbierto"))
        # con «Más detalles» cerrado el informe no se calcula; si cambian los datos, al exportar no sale uno viejo
        sp._toggle_more()
        self._pump(1000)
        d.log = [{"modo": "T", "duracion_seg": 600, "completada": True, "epoch": now, "actividad": "Solo este"}]
        sp.refresh()
        sp._report_csv()
        with open(csv_path, encoding="utf-8-sig", newline="") as f:
            names = [r[0] for r in list(csv.reader(f))[1:]]
        self.assertEqual(names, ["Solo este"])
        sp._toggle_more()
        self._pump(1200)
        d.log = []
        sp.refresh()
        self._pump(300)
        texts = [w.cget("text") for w in self._walk(sp.report_body) if w.winfo_class() == "Label"]
        self.assertEqual(texts, [i18n_t("informeVacio")])
        sp._toggle_more()
        self._pump(900)
        self.assertEqual(self.errors, [])


    # ------------------------------------------------------------------ 4.1.0: personaje, inicio y listas de permitidos
    def _go_ajustes(self, section):
        d = self.dash
        self._settle_warmup()
        d._show_tab("ajustes")
        self._pump(900)
        d.aj_nav._go(section, notify=True)
        self._pump(700)
        return d._aj_frames[section]

    def _find(self, root, cls_name, pred=lambda w: True):
        return [w for w in self._walk(root) if w.winfo_class() == cls_name and pred(w)]

    def test_mascot_kind_selector_saves_the_choice_and_swaps_the_growth_text(self):
        import config
        import ui
        frame = self._go_ajustes("mascota")
        kinds = ["spark", "sprout", "volta"]
        seg = next(w for w in self._walk(frame) if isinstance(w, ui.Segmented) and [k for k, _l in w._choices] == kinds)
        self.assertEqual(config.load_config()["mascot_kind"], "spark")             # Luci es la predeterminada
        grow = lambda: self.dash._mascot_grow_lbl.cget("text")                      # noqa: E731
        words = {"spark": "Luci", "sprout": "Brote", "volta": "Volta"}
        self.assertIn(words["spark"], grow())
        for key in ("sprout", "volta", "spark", "volta"):
            seg._go(key, notify=True)
            self._pump(100)
            self.assertEqual(config.load_config()["mascot_kind"], key)
            self.assertIn(words[key], grow())
            for other in set(words) - {key}:
                self.assertNotIn(words[other], grow())
        self.assertEqual(self.errors, [])

    def test_the_three_buttons_of_the_character_selector_fit_in_the_window(self):
        import ui
        frame = self._go_ajustes("mascota")
        seg = next(w for w in self._walk(frame) if isinstance(w, ui.Segmented) and len(w._choices) == 3)
        self._pump(200)
        win = self.top
        right = seg.winfo_rootx() + seg.winfo_width()
        self.assertLessEqual(right, win.winfo_rootx() + win.winfo_width(), "el selector se sale de la ventana")
        self.assertGreater(seg.winfo_width(), 150)

    def test_the_real_mascot_window_draws_each_character_in_every_rendering_mode(self):
        """La ventana de la mascota de verdad (sin Panel): cada personaje, con y sin pixel art, con fondo transparente
        o sólido, con y sin animaciones extra. Se comprueba que se dibuja (sin errores de Tk) y que cada uno es el suyo."""
        import io
        import contextlib
        import config
        import mascot
        from PIL import ImageGrab

        def near(px, rgb, tol=26):
            return all(abs(a - b) <= tol for a, b in zip(px[:3], rgb))

        marks = {"spark": (0xff, 0xe4, 0x5e), "sprout": (0x7f, 0xd6, 0x6c), "volta": (0x4f, 0x7c, 0xff)}   # un color propio de cada uno
        counts = {}
        for kind in mascot.KINDS:
            for pixel, transparent, fx in ((False, False, True), (True, False, False), (False, True, False)):
                cfg = dict(config.load_config(), mascot=True, mascot_kind=kind, mascot_pixel=pixel, mascot_fx=fx,
                           mascot_transparent=transparent, mascot_size=160, mascot_x=40, mascot_y=40, mascot_text=False,
                           mascot_on_top=True)
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    win = mascot.MascotWindow(self.root, lambda: (None, 0), lambda c=cfg: dict(c), lambda **k: None,
                                              lambda: {"idle": "hola", "hello_m": "a", "hello_t": "b", "hello_n": "c"},
                                              lambda: 7, lambda: None)
                    try:
                        self._pump(1800)
                        self.assertIsNotNone(win.top, (kind, pixel, transparent))
                        win.top.update()
                        x, y = win.top.winfo_rootx(), win.top.winfo_rooty()
                        img = ImageGrab.grab(bbox=(x, y, x + 160, y + 160), xdisplay=os.environ.get("DISPLAY")).convert("RGB")
                    finally:                                           # su ciclo se reprograma solo: hay que apagarlo para que no
                        cfg["mascot"] = False                          # vuelva a crear la ventana encima de la siguiente
                        win._destroy()
                        win.root = types.SimpleNamespace(after=lambda *a, **k: None)
                self.assertNotIn("Traceback", out.getvalue())
                self.assertNotIn("mascota:", out.getvalue().replace("mascota: se recrean", ""), out.getvalue())
                if os.environ.get("FR_SHOTS"):
                    img.save(os.path.join(os.environ["FR_SHOTS"], f"mascota_{kind}_{int(pixel)}{int(transparent)}.png"))
                pixels = list(img.getdata())
                self.assertGreater(len(set(pixels)), 12, (kind, pixel, transparent))            # no es una ventana vacía
                if not (pixel or transparent):
                    for other, rgb in marks.items():
                        counts[(kind, other)] = sum(1 for p in pixels if near(p, rgb))
        self.assertGreater(counts[("volta", "volta")], 40)                                       # su base azul se ve
        self.assertEqual(counts[("spark", "volta")] + counts[("sprout", "volta")], 0)           # y solo en Volta
        self.assertEqual(self.errors, [])

    def test_only_mascot_at_startup_excludes_opening_the_panel_on_tasks(self):
        import config
        frame = self._go_ajustes("general")
        box = lambda text: next(w for w in self._walk(frame) if w.winfo_class() == "TCheckbutton" and w.cget("text") == text)   # noqa: E731
        tasks, mascot_only = box(i18n_t("subInicioTareas")), box(i18n_t("inicioSoloMascota"))
        for _ in range(2):                                      # ida y vuelta: cada una apaga a la otra
            tasks.invoke()
            cfg = config.load_config()
            self.assertEqual((cfg["startup_tasks"], cfg["startup_mascot_only"]), (True, False))
            mascot_only.invoke()
            cfg = config.load_config()
            self.assertEqual((cfg["startup_tasks"], cfg["startup_mascot_only"]), (False, True))
            self.assertFalse(self.dash.startup_tasks_var.get())
        mascot_only.invoke()
        cfg = config.load_config()
        self.assertEqual((cfg["startup_tasks"], cfg["startup_mascot_only"]), (False, False))
        self.assertEqual(self.errors, [])

    def test_app_list_window_chooses_between_blocking_and_allowing(self):
        import config
        import gui
        import ui
        config.update_config(blocked_apps=["steam.exe"], allowed_apps=[], apps_list_mode="block")
        gui.open_config_window(self.root, {"estado": None, "celebrate": 0, "won": []}, __import__("threading").Lock())
        self._pump(600)
        win = gui._window_open["toplevel"]
        try:
            seg = next(w for w in self._walk(win) if isinstance(w, ui.Segmented) and [k for k, _l in w._choices] == ["block", "allow"])
            listbox = self._find(win, "Listbox")[0]
            self.assertEqual(list(listbox.get(0, "end")), ["steam.exe"])
            seg._go("allow", notify=True)
            self._pump(100)
            self.assertEqual(list(listbox.get(0, "end")), [])                      # la lista de permitidas es otra
            self.assertTrue(any(i18n_t("appsPermitidasVacia") == w.cget("text") and w.winfo_manager() for w in self._find(win, "Label")))
            listbox.insert("end", "firefox")
            seg._go("block", notify=True)                                           # volver conserva lo escrito en la otra
            self.assertEqual(list(listbox.get(0, "end")), ["steam.exe"])
            seg._go("allow", notify=True)
            self.assertEqual(list(listbox.get(0, "end")), ["firefox"])
            next(w for w in self._walk(win) if isinstance(w, ui.Button) and w._text == "Guardar")._command()
            self._pump(100)
            cfg = config.load_config()
            self.assertEqual((cfg["apps_list_mode"], cfg["allowed_apps"], cfg["blocked_apps"]), ("allow", ["firefox"], ["steam.exe"]))
        finally:
            win.destroy()
            gui._window_open["toplevel"] = None
        self.assertEqual(self.errors, [])

    def test_sites_window_chooses_between_blocking_and_allowing(self):
        import config
        import sites_gui
        import ui
        config.update_config(blocked_sites=["youtube.com"], allowed_sites=[], sites_list_mode="block")
        sites_gui.open_sites_window(self.root, {"estado": None, "celebrate": 0, "won": []}, __import__("threading").Lock())
        self._pump(600)
        win = sites_gui._window["top"]
        try:
            seg = next(w for w in self._walk(win) if isinstance(w, ui.Segmented))
            boxes = self._find(win, "Text")
            blocked_box, allowed_box = boxes[0], boxes[1]
            self.assertTrue(blocked_box.winfo_ismapped())
            seg._go("allow", notify=True)
            self._pump(150)
            self.assertFalse(blocked_box.winfo_ismapped())                         # en este modo solo cuenta la lista de permitidos
            self.assertTrue(allowed_box.winfo_ismapped())
            empty = [w for w in self._find(win, "Label") if w.cget("text") == i18n_t("sitiosPermitidosVacia")]
            self.assertTrue(empty and empty[0].winfo_manager())
            allowed_box.insert("1.0", "uchile.cl\nhttps://www.wikipedia.org/wiki/X")
            allowed_box.focus_force()                                               # los eventos de teclado van al widget con foco
            self._pump(50)
            allowed_box.event_generate("<KeyRelease>")
            self._pump(100)
            self.assertFalse(empty[0].winfo_manager())                              # ya no está vacía: el aviso desaparece
            next(w for w in self._walk(win) if isinstance(w, ui.Button) and w._text == i18n_t("guardar"))._command()
            self._pump(100)
            cfg = config.load_config()
            self.assertEqual(cfg["sites_list_mode"], "allow")
            self.assertEqual(cfg["allowed_sites"], ["uchile.cl", "wikipedia.org"])
            self.assertEqual(cfg["blocked_sites"], ["youtube.com"])                 # la lista de bloqueados no se pierde
        finally:
            win.destroy()
            sites_gui._window["top"] = None
        self.assertEqual(self.errors, [])

    def test_popup_messages_explain_allow_mode(self):
        import block_popup
        self.assertIn(i18n_t("bloqPopupCierraPerm", name="Juego", s=10), block_popup.message("Juego", "warn_allow", 10))
        self.assertEqual(block_popup.message("Juego", "closed_allow", 0), i18n_t("bloqPopupCerradaPerm", name="Juego"))
        self.assertEqual(block_popup.message("Juego", "warn", 10), i18n_t("bloqPopupCierra", name="Juego", s=10))


if __name__ == "__main__":
    unittest.main()
