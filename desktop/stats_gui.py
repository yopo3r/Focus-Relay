"""Pestaña "Estadísticas": período (día/semana/mes/año/todo), gráfico, desglose y logros."""
import tkinter as tk
from datetime import date

import i18n
import insights
import anim
import report
import share_gui
import stats
import tasks
import ui
from i18n import t

KIND_KEYS = ("statDia", "statSemana", "statMes", "statAnio", "statTodo")
FAMILY_ORDER = [f[0] for f in insights.FAMILIES]
STAGGER = 0.45                    # cuánto se escalonan las barras del gráfico (fracción de la duración total)
ENTER_DELAY = 150                 # al entrar en la pestaña, el movimiento espera a que termine de asentarse la página


def _bucket_label(kind, label):
    if kind == "week":
        return i18n.get("diasSemanaCorto")[label]
    if kind == "year":
        name = i18n.MONTHS[i18n.language()][label]
        return name if i18n.language() in ("zh", "ja", "ko") else name[:3]
    return str(label)


class StatsPage:
    def __init__(self, dash, parent):
        self.d = dash
        self.kind = "week"
        self.anchor = date.today()
        self.tip = None
        self.cells = []
        self._play = False                       # el próximo `refresh` anima desde cero (ver `reset_motion`)
        self._bars, self._hot = {}, None         # barras del gráfico (RoundBar por cubeta) y la que resalta el puntero
        self._grow = None                        # {"from": [...], "to": [...], "p": 0..1} mientras el gráfico se anima
        self._shown = None                       # (tipo, alturas mostradas): de ahí parte el siguiente cambio de período
        self._split_bars = []
        # --- barra superior
        bar = tk.Frame(parent, bg=ui.CANVAS)
        bar.pack(fill="x", pady=(0, 12))
        self.seg = ui.Segmented(bar, list(zip(insights.KINDS, [t(k) for k in KIND_KEYS])), self.kind, self._set_kind,
                                padx=14, pady=6)
        self.seg.pack(side="left")
        ui.Button(bar, t("compartir"), self._share, style="primary", pady=7).pack(side="right")
        self.nav = tk.Frame(parent, bg=ui.CANVAS)
        self.nav.pack(fill="x", pady=(0, 12))
        self.prev_btn = ui.Button(self.nav, "‹", lambda: self._move(-1), style="ghost", padx=14, pady=5)
        self.prev_btn.pack(side="left")
        self.next_btn = ui.Button(self.nav, "›", lambda: self._move(1), style="ghost", padx=14, pady=5)
        self.next_btn.pack(side="right")
        self.period_lbl = ui.label(self.nav, "", kind="title", bg=ui.CANVAS)
        self.period_lbl.configure(anchor="center")
        self.period_lbl.pack(side="left", expand=True, fill="x")
        # --- cifras principales (las demás quedan en «Más detalles»)
        self.kpis = tk.Frame(parent, bg=ui.CANVAS)
        self.kpis.pack(fill="x")
        # --- gráfico
        self.chart_card = d_card = dash._card(parent, t("statGrafico"))
        d_card.pack(fill="x", pady=(4, 0))
        self.delta_lbl = dash._lbl(d_card.body, "", "muted")
        self.delta_lbl.pack(fill="x")
        self.canvas = tk.Canvas(d_card.body, bg=ui.SURFACE, highlightthickness=0, bd=0, height=200)
        self.canvas.pack(fill="x", pady=(6, 0))
        ui.on_resize(self.canvas, lambda e: self._paint_chart())
        self.canvas.bind("<Motion>", self._hover)
        self.canvas.bind("<Leave>", self._leave)
        self.tip_lbl = dash._lbl(d_card.body, "", "muted")
        self.tip_lbl.pack(fill="x", pady=(4, 0))
        # --- racha en una sola línea
        self.ach_card = dash._card(parent)
        self.ach_card.pack(fill="x", pady=(14, 0))
        # --- detalles plegados: cifras extra y desglose por modo / etiqueta
        self.more_open = False
        self.more_btn = ui.Button(parent, "▸  " + t("statMasDetalles"), self._toggle_more, style="ghost", pady=6)
        self.more_btn.pack(anchor="w", pady=(14, 0))
        self.more = tk.Frame(parent, bg=ui.CANVAS)
        self.more_kpis = tk.Frame(self.more, bg=ui.CANVAS)
        self.more_kpis.pack(fill="x", pady=(10, 0))
        self.split = tk.Frame(self.more, bg=ui.CANVAS)
        self.split.pack(fill="x", pady=(4, 0))
        self.split.columnconfigure(0, weight=1, uniform="s")
        self.split.columnconfigure(1, weight=1, uniform="s")
        self.mode_card = dash._card(self.split, t("statPorModo"))
        self.mode_card.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        self.tag_card = dash._card(self.split, t("statPorEtiqueta"))
        self.tag_card.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        # informe por proyecto: ocupa todo el ancho debajo del desglose (se arma al desplegar «Más detalles»)
        self.report_card = dash._card(self.more, t("informeTitulo"), info=t("informeAyuda"))
        self.report_card.pack(fill="x", pady=(14, 0))
        self.report_body = tk.Frame(self.report_card.body, bg=ui.SURFACE)
        self.report_body.pack(fill="x")
        row = tk.Frame(self.report_card.body, bg=ui.SURFACE)
        row.pack(fill="x", pady=(12, 0))
        ui.Button(row, t("informeCSV"), self._report_csv, style="ghost", pady=6).pack(side="left")
        ui.Button(row, t("informeImprimir"), self._report_html, style="ghost", pady=6).pack(side="left", padx=8)
        self.report_notice = ui.Notice(self.report_card.body, "success")
        self.report_notice.pack(fill="x", pady=(10, 0))
        self.report = None
        self.refresh()

    def _toggle_more(self):
        self.more_open = not self.more_open
        if self.more_open:
            self._paint_report()                                 # solo se arma cuando se ve
        self.more_btn.configure(text=("▾  " + t("statMenosDetalles")) if self.more_open else ("▸  " + t("statMasDetalles")))
        if self.more_open:
            anim.reveal(self.more, True, show=lambda: self.more.pack(fill="x", after=self.more_btn))
            self._grow_split(delay=200)                          # las barras del desglose crecen mientras se despliega
        else:
            anim.reveal(self.more, False, done=self.more.pack_forget)

    def reset_motion(self):
        """Al entrar en la pestaña: el siguiente `refresh` muestra todo con movimiento (barras que crecen, cifras que
        suben, textos que aparecen). Los `refresh` posteriores (datos nuevos mientras se mira) no mueven nada."""
        self._play = True
        self._shown = None

    # ------------------------------------------------------------ acciones
    def _set_kind(self, k):
        self.kind = k
        self.anchor = date.today()
        self.refresh(play=True)

    def _move(self, n):
        self.anchor = insights.shift(self.kind, self.anchor, n)
        self.refresh(play=True)

    def _share(self):
        share_gui.open_share(self.d, "summary", period=self.kind, anchor=self.anchor)

    # ------------------------------------------------------------ pintar
    def refresh(self, play=False):
        entering = self._play                                    # viene de `reset_motion`: la página acaba de aparecer
        play = bool(play or entering) and anim.enabled()
        self._play = False
        delay = ENTER_DELAY if entering else 0
        log, today = self.d.log, date.today()
        self.by_date = tasks.done_by_date(tasks.load())
        self.ps = ps = insights.period_stats(log, self.kind, self.anchor, self.by_date, today)
        self.tot = insights.totals(log, self.by_date, today)
        label = share_gui.period_label(self.kind, ps["start"], ps["end"])
        if self.kind == "week":
            label = t("statSemana") + " · " + label
        elif self.kind == "all":
            label = t("statTodo")
        self.period_lbl.configure(text=label)
        if play:
            anim.fade_text(self.period_lbl, ms=anim.D_BASE, key="fadeperiod")
        nav_on = self.kind != "all"
        for b in (self.prev_btn, self.next_btn):
            b.pack_forget()
        if nav_on:
            self.prev_btn.pack(side="left")
            self.next_btn.pack(side="right")
            self.period_lbl.pack_forget()
            self.period_lbl.pack(side="left", expand=True, fill="x")
        self._paint_kpis(play, delay)
        self._paint_delta(play)
        self._paint_chart(play, delay)
        self._paint_split()
        if self.more_open:
            self._paint_report()
        else:
            self.report = None                                   # el período cambió: se vuelve a calcular al desplegar
        if play and self.more_open:
            self._grow_split(delay)
        self._paint_streak()

    def _paint_kpis(self, play=False, delay=0):
        ps = self.ps
        best = ps["best_day"]
        main = [                                 # (título, texto, número y formato para la cuenta ascendente)
            (t("statTiempo"), stats.fmt_long(ps["focus_s"]), ps["focus_s"], stats.fmt_long),
            (t("statSesiones"), str(ps["sessions"]), ps["sessions"], str),
            (t("statDiasActivos"), str(ps["active_days"]), ps["active_days"], str),
        ]
        extra = [
            (t("statTasa"), f"{ps['rate']}%" if ps["rate"] is not None else "–"),
            (t("statPromedio"), stats.fmt_long(ps["avg_s"])),
            (t("statMasLarga"), stats.fmt_long(ps["longest_s"])),
            (t("statMejorDia"), f"{share_gui._date(best[0])}\n{stats.fmt_long(best[1])}" if best else "–"),
            (t("statTareas"), str(ps["tasks_done"])),
        ]
        self._kpi_grid(self.kpis, main, 3, play, delay)
        self._kpi_grid(self.more_kpis, extra, 5)

    def _kpi_grid(self, host, items, cols, play=False, delay=0):
        for w in host.winfo_children():
            w.destroy()
        for c in range(cols):
            host.columnconfigure(c, weight=1, uniform="k")
        counters = []
        for i, (lab, val, *count) in enumerate(items):
            card = ui.Card(host, pad=12)
            card.grid(row=i // cols, column=i % cols, sticky="nsew",
                      padx=(0 if i % cols == 0 else 5, 0 if i % cols == cols - 1 else 5), pady=(0, 10))
            self.d._lbl(card.body, lab, "muted").pack(fill="x")
            small = "\n" in val
            vl = tk.Label(card.body, text=val, bg=ui.SURFACE, fg=ui.ACCENT, anchor="w", justify="left",
                          font=ui.F("bold" if small else "h1"))
            vl.pack(fill="x", pady=(4, 0))
            if count:
                counters.append((vl, count[0], count[1], val))
        if play and counters:
            def step(p):
                for vl, n, fmt, _val in counters:
                    vl.configure(text=fmt(round(n * p)))

            def done():                                          # el texto definitivo es siempre el calculado, no el redondeado
                for vl, _n, _fmt, val in counters:
                    vl.configure(text=val)
            anim.tween(host, anim.D_PAGE + 80, step, done, key="count", curve=anim.OUT, delay=delay)

    def _paint_delta(self, play=False):
        ps = self.ps
        txt = ""
        if ps["prev"] is not None:
            p = insights.delta_pct(ps["focus_s"], ps["prev"]["focus_s"])
            if p is not None:
                txt = t("statVsAnterior", p=f"{'+' if p > 0 else ''}{p}%")
        self.delta_lbl.configure(text=txt)
        if play and txt:
            anim.fade_text(self.delta_lbl, ms=anim.D_PAGE, key="fadedelta")

    def _paint_chart(self, play=False, delay=0):
        """Dibuja el gráfico. Con `play`, las barras crecen desde cero (o pasan de las del período anterior a las nuevas si
        son las mismas cubetas) con un pequeño escalonado. Si ya hay una animación en curso (cambió el ancho, llegaron
        datos) las barras se vuelven a colocar donde van en ese instante, sin cortar el movimiento."""
        c = self.canvas
        c.delete("all")
        self.cells, self._bars, self._hot = [], {}, None
        w = max(c.winfo_width(), 300)
        h = int(c["height"])
        buckets = self.ps["buckets"]
        if not any(b[1] for b in buckets):
            anim.cancel(c, "chart")
            self._grow = self._shown = None
            c.create_text(w / 2, h / 2, text=t("statSinDatos"), fill=ui.MUTED, font=ui.F("body"))
            return
        n = len(buckets)
        top = max(b[1] for b in buckets)
        left, bottom = 8, h - 22
        bw = (w - left * 2) / n
        every = 1 if n <= 14 else (2 if n <= 31 else 4)
        targets = []
        for i, (lab, v, d) in enumerate(buckets):
            x0 = left + i * bw
            bar = max(bw * 0.64, 3)
            bx = x0 + (bw - bar) / 2
            hh = (bottom - 16) * v / top
            targets.append(max(hh, 4) if v else 0.0)
            if v:
                self._bars[i] = ui.RoundBar(c, bx, bx + bar, bottom, ui.PRIMARY, r=min(bar / 2, 6))
            else:
                c.create_rectangle(bx, bottom - 2, bx + bar, bottom, fill=ui.DOT_OFF, outline="")
            if i % every == 0 and self.kind != "day" or (self.kind == "day" and i % 3 == 0):
                c.create_text(x0 + bw / 2, h - 9, text=_bucket_label(self.ps["kind"], lab), fill=ui.MUTED, font=ui.F("small"))
            label = _bucket_label(self.ps["kind"], lab)
            full = (share_gui._date(d) if d and self.kind in ("week", "month") else label)
            self.cells.append((x0, x0 + bw, f"{full}: {stats.fmt_long(v)}"))
        shown = self._shown
        if play and anim.enabled():
            same = shown is not None and shown[0] == self.kind and len(shown[1]) == n
            self._grow = {"from": list(shown[1]) if same else [0.0] * n, "to": targets, "p": 0.0}
            for i in self._bars:                                  # alturas de partida: nada de parpadeos
                self._bars[i].set_height(self._grow["from"][i])
            anim.tween(c, anim.D_PAGE + 120, self._chart_step, self._chart_done, key="chart", curve=lambda x: x,
                       delay=delay, guard=True, cost_ms=60.0)
        elif self._grow is not None and self._chart_running():
            self._grow["to"] = targets                           # sigue la animación en curso, con los datos al día
            self._grow["from"] = (self._grow["from"] + [0.0] * n)[:n]
            self._place_bars(self._grow["p"])
        else:
            anim.cancel(c, "chart")
            self._grow = None
            for i, bar in self._bars.items():
                bar.set_height(targets[i])
            self._shown = (self.kind, targets)

    def _chart_running(self):
        tok = self.canvas.__dict__.get("_anim_tokens", {}).get("chart")
        return tok is not None and not tok.dead

    def _place_bars(self, p):
        """Altura de cada barra cuando la animación va en `p` (0–1): cada una avanza un poco después de la anterior."""
        g = self._grow
        n = len(g["to"])
        for i, bar in self._bars.items():
            local = anim.ease_out(p * (1 + STAGGER) - STAGGER * i / max(n - 1, 1))
            h0, h1 = g["from"][i], g["to"][i]
            hh = h0 + (h1 - h0) * local
            if bar.height is None or abs(bar.height - hh) >= 0.25 or local >= 1.0:
                bar.set_height(hh if local < 1.0 else h1)
        self._shown = (self.kind, [(self._bars[i].height if i in self._bars else 0.0) for i in range(n)])

    def _chart_step(self, p):
        if self._grow is not None:
            self._grow["p"] = p
            self._place_bars(p)

    def _chart_done(self):
        g, self._grow = self._grow, None
        if g is not None:
            self._shown = (self.kind, list(g["to"]))

    def _hover(self, e):
        hit = None
        for i, (x1, x2, text) in enumerate(self.cells):
            if x1 <= e.x < x2:
                hit = i
                break
        self.tip_lbl.configure(text=self.cells[hit][2] if hit is not None else "")
        self._light(hit)

    def _leave(self, _e=None):
        self.tip_lbl.configure(text="")
        self._light(None)

    def _light(self, i):
        """La barra bajo el puntero se resalta (un tono más marcado); al salir vuelve a su color."""
        if i == self._hot:
            return
        old, self._hot = self._hot, i
        if old in self._bars:
            self._bars[old].recolor(ui.PRIMARY)
        if i in self._bars:
            self._bars[i].recolor(ui.mix(ui.PRIMARY, ui.INK, 0.2))

    def _paint_split(self):
        self._split_bars = []
        for card, rows in ((self.mode_card, self._mode_rows()), (self.tag_card, self._tag_rows())):
            for w in card.body.winfo_children()[1:]:
                w.destroy()
            if not rows:
                self.d._lbl(card.body, t("statSinDatos"), "muted", wraplength=300).pack(fill="x")
                continue
            top = max(r[1] for r in rows) or 1
            for name, secs, color in rows:
                line = tk.Frame(card.body, bg=ui.SURFACE)
                line.pack(fill="x", pady=3)
                head = tk.Frame(line, bg=ui.SURFACE)
                head.pack(fill="x")
                self.d._lbl(head, name, "body").pack(side="left")
                self.d._lbl(head, stats.fmt_long(secs), "muted").pack(side="right")
                bar = tk.Canvas(line, height=8, bg=ui.SURFACE, highlightthickness=0, bd=0)
                bar.pack(fill="x", pady=(2, 0))
                bar.sb_frac, bar.sb_color, bar.sb_grow, bar.sb_w = (secs / top if secs else 0.0), color, 1.0, 0
                self._split_bars.append(bar)
                ui.on_resize(bar, lambda e, b=bar: self._paint_split_bar(b, e.width), width_only=True)

    @staticmethod
    def _paint_split_bar(b, width=None):
        """Barra horizontal del desglose: la pista y, encima, el avance (`_grow` de 0 a 1 mientras crece)."""
        if width:
            b.sb_w = width
        w = b.sb_w or max(b.winfo_width(), 40)
        b.delete("all")
        ui.round_rect(b, 0, 0, w, 8, 4, fill=ui.TAG_BG, outline="")
        fw = max(8.0, w * b.sb_frac) * b.sb_grow if b.sb_frac else 0.0
        if fw >= 2:
            ui.round_rect(b, 0, 0, fw, 8, 4, fill=b.sb_color, outline="")

    def _grow_split(self, delay=0):
        """Las barras del desglose crecen desde cero, una tras otra."""
        if not anim.enabled():
            return
        for i, bar in enumerate(self._split_bars):
            def step(p, b=bar):
                b.sb_grow = p
                self._paint_split_bar(b)

            def done(b=bar):
                b.sb_grow = 1.0
                self._paint_split_bar(b)
            anim.tween(bar, anim.D_PAGE, step, done, key="grow", curve=anim.OUT, delay=delay + 70 * i)

    # ------------------------------------------------------------ informe por proyecto
    def _paint_report(self):
        ps = self.ps
        self.report = rep = report.build(self.d.log, ps["start"], ps["end"])
        for w in self.report_body.winfo_children():
            w.destroy()
        self.report_notice.set("", None)
        if not rep["projects"]:
            self.d._lbl(self.report_body, t("informeVacio"), "muted", wraplength=420).pack(fill="x")
            return
        top = max(p["seconds"] for p in rep["projects"]) or 1
        head = tk.Frame(self.report_body, bg=ui.SURFACE)
        head.pack(fill="x", pady=(0, 4))
        self.d._lbl(head, f"{t('informeTotal')}: {stats.fmt_long(rep['seconds'])}", "bold").pack(side="left")
        self.d._lbl(head, f"{rep['sessions']} {t('informeSesiones').lower()}", "muted").pack(side="right")
        for p in rep["projects"]:
            line = tk.Frame(self.report_body, bg=ui.SURFACE)
            line.pack(fill="x", pady=3)
            top_row = tk.Frame(line, bg=ui.SURFACE)
            top_row.pack(fill="x")
            self.d._lbl(top_row, p["name"] or t("informeSinProyecto"), "bold").pack(side="left")
            self.d._lbl(top_row, f"{stats.fmt_long(p['seconds'])}  ·  {p['share'] * 100:.0f}%", "muted").pack(side="right")
            bar = tk.Canvas(line, height=8, bg=ui.SURFACE, highlightthickness=0, bd=0)
            bar.pack(fill="x", pady=(2, 0))
            bar.sb_frac, bar.sb_color, bar.sb_grow, bar.sb_w = (p["seconds"] / top if p["seconds"] else 0.0), ui.PRIMARY, 1.0, 0
            self._split_bars.append(bar)
            ui.on_resize(bar, lambda e, b=bar: self._paint_split_bar(b, e.width), width_only=True)
            for tk_ in p["tasks"]:
                sub = tk.Frame(line, bg=ui.SURFACE)
                sub.pack(fill="x", padx=(16, 0))
                self.d._lbl(sub, tk_["name"] or t("informeSinTarea"), "muted").pack(side="left")
                self.d._lbl(sub, stats.fmt_long(tk_["seconds"]), "muted").pack(side="right")

    def _report_data(self):
        if self.report is None:
            self.report = report.build(self.d.log, self.ps["start"], self.ps["end"])
        return self.report

    def _report_name(self, ext):
        rep = self._report_data()
        return f"focus-relay-informe-{rep['start']:%Y%m%d}-{rep['end']:%Y%m%d}.{ext}"

    def _report_csv(self):
        from tkinter import filedialog
        path = filedialog.asksaveasfilename(parent=self.d.top, defaultextension=".csv", initialfile=self._report_name("csv"),
                                            filetypes=[("CSV", "*.csv")])
        if not path:
            return
        text = report.to_csv(self._report_data(), t("informeCSVEncabezado"), t("informeSinProyecto"), t("informeSinTarea"))
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:      # utf-8-sig: Excel lo abre bien
                f.write(text)
            self.report_notice.set(t("informeGuardado", p=path), "success")
        except OSError as exc:
            self.report_notice.set(t("informeError", e=str(exc) or exc.__class__.__name__), "error")

    def _report_html(self):
        import webbrowser
        from pathlib import Path
        from tkinter import filedialog
        path = filedialog.asksaveasfilename(parent=self.d.top, defaultextension=".html", initialfile=self._report_name("html"),
                                            filetypes=[("HTML", "*.html")])
        if not path:
            return
        labels = {"title": t("informeTitulo"), "period": t("informePeriodo"), "project": t("informeProyecto"),
                  "task": t("informeTarea"), "sessions": t("informeSesiones"), "time": t("informeTiempo"),
                  "share": t("informePorcentaje"), "total": t("informeTotal"), "none": t("informeSinProyecto"),
                  "no_task": t("informeSinTarea"), "empty": t("informeVacio"), "generated": t("informeGenerado"),
                  "lang": i18n.language()}
        try:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(report.to_html(self._report_data(), labels))
        except OSError as exc:
            self.report_notice.set(t("informeError", e=str(exc) or exc.__class__.__name__), "error")
            return
        try:
            opened = webbrowser.open(Path(path).resolve().as_uri())
        except Exception:
            opened = False
        self.report_notice.set(t("informeAbierto") if opened else t("informeGuardado", p=path), "success")

    def _mode_rows(self):
        bm = self.ps["by_mode"]
        names = {"T": "tipoTemporizador", "C": "tipoCronometro", "P": "tipoPomodoroTrabajo"}
        rows = [(t(names[k]), bm[k], self.d._mc(k)) for k in ("T", "C", "P") if bm[k]]
        return rows

    def _tag_rows(self):
        return [(name or t("statSinEtiqueta"), secs, ui.PRIMARY) for name, secs in [(a, b) for a, b in self._tags()][:6]]

    def _tags(self):
        out = []
        for name, v in self.ps["tags"]:
            secs = v["seconds"] if isinstance(v, dict) else v
            out.append((name, secs))
        return sorted(out, key=lambda x: -x[1])

    def _paint_streak(self):
        """Una sola línea con la racha y el avance de logros; el detalle vive en la pestaña de Logros."""
        body = self.ach_card.body
        for w in body.winfo_children():
            w.destroy()
        tot = self.tot
        ach = insights.achievements(tot)
        got = sum(1 for a in ach if a["unlocked"])
        row = tk.Frame(body, bg=ui.SURFACE)
        row.pack(fill="x")
        self.d._lbl(row, f"{t('statRachaActual')}: {t('statDias', n=tot['streak'])}", "bold").pack(side="left")
        self.d._lbl(row, f"   ·   {t('statLogros')} {t('statLogrosCuenta', a=got, b=len(ach))}", "muted").pack(side="left")
        ui.Button(row, t("shareRacha"), lambda: share_gui.open_share(self.d, "streak"), style="ghost", pady=4).pack(side="right")
        ui.Button(row, t("statLogros"), self.d._open_logros, style="ghost", pady=4).pack(side="right", padx=(0, 8))
