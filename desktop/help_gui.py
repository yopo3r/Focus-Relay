"""Pestaña "Ayuda": cómo sacarle provecho a la app y consejos generales para estudiar o trabajar."""
import tkinter as tk

import anim
import i18n
import ui
from i18n import t


def _wrapped(dash, parent, text, kind="body", **kw):
    """Etiqueta que ajusta su salto de línea al ancho disponible."""
    lbl = dash._lbl(parent, text, kind, **kw)
    lbl.pack(fill="x")
    ui.on_resize(parent, lambda e: lbl.configure(wraplength=max(240, e.width - 6)), width_only=True)
    return lbl


class HelpPage:
    def __init__(self, dash, parent):
        self.d = dash
        head = dash._card(parent)
        head.pack(fill="x", pady=(0, 14))
        dash._lbl(head.body, t("ayudaTitulo"), "title").pack(fill="x")
        _wrapped(dash, head.body, t("ayudaIntro"), "muted")
        ui.Button(head.body, t("tutVer"), dash.show_tutorial, style="ghost").pack(anchor="w", pady=(10, 0))

        self.for_you_host = tk.Frame(parent, bg=ui.CANVAS)
        self.for_you_host.pack(fill="x")
        self._for_you_sig = None
        self.render_for_you()
        for section, items in i18n.get("ayudaSecciones"):
            card = dash._card(parent, section)
            card.pack(fill="x", pady=(0, 14))
            for n, (title, body) in enumerate(items, 1):
                self._item(card.body, title, body, first=(n == 1))

    def render_for_you(self):
        """Reconstruye «Para ti» solo si cambió algo que lo afecta (historial, ajustes, tema): así se mantiene al día.
        Si se rehace con la pestaña a la vista, el contenido nuevo aparece con un fundido en vez de cambiar de golpe."""
        d = self.d
        log = d.log or []
        sig = (len(log), log[-1].get("epoch") if log else 0, d.log_loaded, d.cfg.get("adaptive", True),
               d.cfg.get("goal_daily_min"), ui.THEME, ui.PALETTE, ui.TEXT_SCALE)
        if sig == self._for_you_sig or not self.for_you_host.winfo_exists():
            return
        replaced = self._for_you_sig is not None
        self._for_you_sig = sig
        for w in self.for_you_host.winfo_children():
            w.destroy()
        self._build_for_you(self.for_you_host)
        if replaced and self.for_you_host.winfo_ismapped():
            anim.fade_text(self.for_you_host, ms=anim.D_BASE, key="foryou", guard=True)

    def _build_for_you(self, parent):
        """"Para ti": lo que la app aprendió de tu uso y consejos personalizados (todo calculado en tu equipo)."""
        import adaptive
        d = self.d
        card = d._card(parent, t("adTitulo"), info=t("adInfo"))
        card.pack(fill="x", pady=(0, 14))
        b = card.body
        try:
            prof = d.profile()
        except Exception:
            prof = None
        if prof is None:
            _wrapped(d, b, t("adApagado"), "muted")
            return
        if prof["ready"]:
            stats_line = [t("adResumenSesiones", n=prof["n"], rate=prof["rate"])]
            if prof["duration"]:
                stats_line.append(t("adResumenDuracion", m=prof["duration"]))
            if prof["best_hours"]:
                stats_line.append(t("adResumenHoras", h=", ".join(f"{h:02d}h" for h in sorted(prof["best_hours"]))))
            _wrapped(d, b, "  ·  ".join(stats_line), "bold")
        for i, (key, params) in enumerate(adaptive.tips(prof)):
            row = tk.Frame(b, bg=ui.SURFACE)
            row.pack(fill="x", pady=(10 if i else 8, 0))
            tk.Label(row, text="💡", bg=ui.SURFACE, font=ui.F("body")).pack(side="left", anchor="n", padx=(0, 8))
            holder = tk.Frame(row, bg=ui.SURFACE)
            holder.pack(side="left", fill="x", expand=True)
            _wrapped(d, holder, t(key, **params), "body")
        g = prof.get("goal")
        if g:
            ui.Button(b, t("adAplicarMeta", v=g["value"]), lambda: self._apply_goal(g["value"]),
                      style="ghost").pack(anchor="w", pady=(12, 0))
        msg, self._notice = getattr(self, "_notice", None), None
        if msg:                                                   # confirmación de la acción anterior, en la tarjeta nueva
            notice = ui.Notice(b, "success")
            notice.pack(fill="x", pady=(10, 0))
            notice.set(msg, "success")

    def _apply_goal(self, value):
        """Aplica la meta sugerida. Guardarla cambia el perfil y «Para ti» se rehace, así que el aviso de confirmación
        se deja anotado y lo dibuja la tarjeta nueva (antes se intentaba escribir en la vieja, ya destruida, y daba error)."""
        self._notice = t("adMetaAplicada", v=value)
        self.d._save_cfg(goal_daily_min=int(value))
        self.render_for_you()

    def _item(self, parent, title, body, first):
        """Título que se despliega al tocarlo: la página queda limpia y se lee solo lo que interesa. Al abrir, el texto
        crece y aparece con un fundido; al pasar el puntero por el título este toma el color de acento."""
        d = self.d
        head = d._lbl(parent, "▸  " + title, "bold", cursor="hand2")
        head.pack(fill="x", pady=(2 if first else 8, 0))
        holder = tk.Frame(parent, bg=ui.SURFACE)
        text = _wrapped(d, holder, body, "muted")
        state = {"open": False}

        def place():
            holder.pack(fill="x", padx=(20, 0), pady=(2, 4), after=head)

        def toggle(_e=None):
            state["open"] = not state["open"]
            head.configure(text=("▾  " if state["open"] else "▸  ") + title)
            if state["open"]:
                # El salto de línea normalmente se ajusta cuando el bloque ya está colocado; para medir su altura
                # antes de mostrarlo (y que no pegue un salto al terminar) se fija ya con el ancho que tendrá.
                text.configure(wraplength=max(240, parent.winfo_width() - 20 - 6))
                anim.reveal(holder, True, show=place, fade=True)
            else:
                anim.reveal(holder, False, done=holder.pack_forget)

        def hover(on):
            anim.animate(head, "hover", 1.0 if on else 0.0,
                         lambda v: head.configure(fg=ui.mix(ui.INK, ui.ACCENT, v)), ms=anim.D_HOVER, curve=anim.OUT)
        head.bind("<Button-1>", toggle)
        head.bind("<Enter>", lambda e: hover(True))
        head.bind("<Leave>", lambda e: hover(False))
