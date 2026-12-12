"""Tutorial de bienvenida: una guía de pasos que lleva por las pestañas principales (se muestra una vez)."""
import tkinter as tk

import i18n
import anim
import ui
from i18n import t


def show(dash):
    steps = i18n.get("tutPasos")
    n = len(steps)
    state = {"i": 0}

    def build(body, close):
        holder = tk.Frame(body, bg=ui.SURFACE)
        holder.pack(fill="both", expand=True)

        # Cabecera fija: los puntos de avance (el punto activo se desliza) y «Paso x de n».
        top = tk.Frame(holder, bg=ui.SURFACE)
        top.pack(fill="x")
        dots = tk.Canvas(top, width=n * 16, height=10, bg=ui.SURFACE, highlightthickness=0)
        dots.pack(side="left")
        step_lbl = ui.label(top, "", kind="muted", bg=ui.SURFACE)
        step_lbl.pack(side="right")

        def draw_dots(x):
            dots.delete("all")
            for k in range(n):
                ui.oval(dots, k * 16 + 1, 1, k * 16 + 9, 9, fill=ui.DOT_OFF, outline="")
            ui.oval(dots, x, 1, x + 8, 9, fill=ui.PRIMARY, outline="")

        # Contenido: título y texto cambian de lugar sin que la ventana cambie de tamaño (el cuadro del texto mide
        # lo que el paso más largo), y aparecen con un fundido del texto.
        content = tk.Frame(holder, bg=ui.SURFACE)
        content.pack(fill="x")
        title_lbl = ui.label(content, "", kind="title", bg=ui.SURFACE)
        title_lbl.pack(fill="x", pady=(14, 0))
        text_box = tk.Frame(content, bg=ui.SURFACE)
        text_box.pack(fill="x", pady=(8, 0))
        text_box.pack_propagate(False)
        text_lbl = ui.label(text_box, "", bg=ui.SURFACE, wraplength=420)
        text_lbl.pack(fill="x", anchor="n")
        probe = ui.label(text_box, "", bg=ui.SURFACE, wraplength=420)
        tallest = 0
        for _title, text, _tab in steps:
            probe.configure(text=text)
            tallest = max(tallest, probe.winfo_reqheight())
        probe.destroy()
        text_box.configure(height=tallest)
        row = tk.Frame(holder, bg=ui.SURFACE)
        row.pack(fill="x", pady=(20, 0))

        def render(first=False):
            title, text, tab = steps[state["i"]]
            try:                                           # muestra de fondo la pestaña de la que se habla
                dash.tabs.set(tab)
                dash._show_tab(tab)
            except tk.TclError:
                pass
            step_lbl.configure(text=t("tutPaso", a=state["i"] + 1, b=n))
            title_lbl.configure(text=title)
            text_lbl.configure(text=text)
            for w in row.winfo_children():
                w.destroy()
            last = state["i"] == n - 1
            ui.Button(row, t("tutEmpezar") if last else t("tutSiguiente"),
                      (lambda: close(True)) if last else (lambda: go(1)), style="primary").pack(side="right")
            if state["i"] > 0:
                ui.Button(row, t("tutAtras"), lambda: go(-1), style="ghost").pack(side="right", padx=(0, 8))
            if not last:
                ui.Button(row, t("tutSaltar"), lambda: close(False), style="ghost").pack(side="left")
            x = state["i"] * 16 + 1
            if first:
                draw_dots(x)
                anim.animate(dots, "dot", x, lambda v: None, frm=x)
            else:
                anim.animate(dots, "dot", x, draw_dots, ms=anim.D_BASE, curve=anim.STANDARD)
                anim.fade_text(content, ms=anim.D_BASE + 40)   # el texto del paso aparece con un fundido

        def go(d):
            new = max(0, min(n - 1, state["i"] + d))
            if new == state["i"]:
                return
            state["i"] = new
            render()
        render(first=True)

    ui._modal(dash.top, t("tutVer"), build, width=480)
    try:                                                   # al terminar vuelve al Panel
        dash.tabs.set("panel")
        dash._show_tab("panel")
    except tk.TclError:
        pass
