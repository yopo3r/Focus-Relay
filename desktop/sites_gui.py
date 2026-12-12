"""Ventana «Bloqueo de sitios web»: lista de sitios que bloquea la extensión del navegador durante las sesiones.

Igual que el bloqueo de apps, no se puede modificar mientras hay un Temporizador o Pomodoro en marcha."""
import tkinter as tk

import guard
import sites
import ui
from config import load_config, save_config
from i18n import t

_window = {"top": None}


def open_sites_window(root, shared_state, state_lock):
    top = _window["top"]
    if top is not None and top.winfo_exists():
        top.deiconify()
        top.lift()
        top.focus_force()
        return
    ui.refresh_theme()
    cfg = load_config()
    win, hero, content = ui.make_window(root, "Focus Relay · " + t("subSitios"), "620x640", t("subSitios"), minsize=(520, 560))
    _window["top"] = win

    footer = tk.Frame(win, bg=ui.CANVAS)
    footer.pack(side="bottom", fill="x", padx=18, pady=(0, 16))
    notice = ui.Notice(footer, "success")
    notice.pack(fill="x", pady=(0, 10))
    content.pack_forget()
    content.pack(fill="both", expand=True, padx=18, pady=(16, 10))

    card = ui.Card(content)
    card.pack(fill="both", expand=True)

    mode = {"cur": cfg.get("sites_list_mode") if cfg.get("sites_list_mode") in ("block", "allow") else "block"}

    def make_box(parent, height):
        w = tk.Text(parent, height=height, wrap="word", relief="flat", bg=ui.FIELD_BG, fg=ui.INK,
                    insertbackground=ui.INK, font=ui.F("body"), highlightthickness=1, highlightbackground=ui.LINE,
                    highlightcolor=ui.PRIMARY, padx=8, pady=6)
        return w

    kind_row = tk.Frame(card.body, bg=ui.SURFACE)
    kind_row.pack(fill="x", pady=(0, 12))
    ui.label(kind_row, t("listaModo"), kind="muted", bg=ui.SURFACE).pack(anchor="w", pady=(0, 4))
    help_lbl = ui.label(card.body, "", kind="muted", bg=ui.SURFACE, wraplength=520)
    help_lbl.pack(fill="x", pady=(0, 12))

    blocked_host = tk.Frame(card.body, bg=ui.SURFACE)             # lista de bloqueados (solo en el modo «bloquear»)
    ui.label(blocked_host, t("sitiosBloqueados"), kind="title", bg=ui.SURFACE).pack(fill="x", pady=(0, 4))
    blocked_box = make_box(blocked_host, 7)
    blocked_box.insert("1.0", "\n".join(cfg.get("blocked_sites", [])))
    blocked_box.pack(fill="both", expand=True)

    allowed_host = tk.Frame(card.body, bg=ui.SURFACE)             # excepciones (modo «bloquear») o únicos permitidos (modo «permitir»)
    allowed_title = ui.label(allowed_host, "", kind="title", bg=ui.SURFACE)
    allowed_title.pack(fill="x", pady=(0, 4))
    allowed_box = make_box(allowed_host, 4)
    allowed_box.insert("1.0", "\n".join(cfg.get("allowed_sites", [])))
    allowed_box.pack(fill="both", expand=True)
    empty_lbl = ui.label(card.body, t("sitiosPermitidosVacia"), kind="muted", bg=ui.SURFACE, wraplength=520)
    empty_lbl.configure(fg=ui.DANGER)

    def paint():
        """Distribuye las listas según el tipo elegido: «bloquear» (bloqueados + excepciones) o «permitir» (solo permitidos)."""
        allow = mode["cur"] == "allow"
        for w in (blocked_host, allowed_host, empty_lbl):
            w.pack_forget()
        help_lbl.configure(text=t("sitiosPermitidosSolo") if allow else t("sitiosAyuda"))
        allowed_title.configure(text=t("sitiosPermitidosTitulo") if allow else t("sitiosPermitidos"))
        if allow:
            allowed_host.pack(fill="both", expand=True)
            if not sites.parse_list(allowed_box.get("1.0", "end")):
                empty_lbl.pack(fill="x", pady=(8, 0))
        else:
            blocked_host.pack(fill="both", expand=True)
            allowed_host.pack(fill="x", pady=(14, 0))
        allowed_box.configure(height=12 if allow else 4)

    def pick(key):
        if key == mode["cur"]:
            return
        if locked():
            kind_sel.set(mode["cur"])
            notice.set(t("sitiosBloqueadoSesion"), "error")
            return
        mode["cur"] = key
        paint()

    kind_sel = ui.Segmented(kind_row, [("block", t("listaModoBloquear")), ("allow", t("listaModoPermitir"))],
                            mode["cur"], pick, padx=12)
    kind_sel.pack(anchor="w")
    allowed_box.bind("<KeyRelease>", lambda e: paint() if mode["cur"] == "allow" else None)
    paint()

    def locked():
        with state_lock:
            return guard.block_settings_locked(shared_state.get("estado"), load_config())

    def save():
        if locked():
            notice.set(t("sitiosBloqueadoSesion"), "error")
            return
        blocked = sites.parse_list(blocked_box.get("1.0", "end"))
        allowed = sites.parse_list(allowed_box.get("1.0", "end"))
        fresh = load_config()
        fresh["blocked_sites"], fresh["allowed_sites"], fresh["sites_list_mode"] = blocked, allowed, mode["cur"]
        save_config(fresh)
        for w, items in ((blocked_box, blocked), (allowed_box, allowed)):      # muestra lo que quedó (válido y sin repetir)
            w.delete("1.0", "end")
            w.insert("1.0", "\n".join(items))
        paint()
        if mode["cur"] == "allow":
            notice.set(t("sitiosGuardadoPerm", n=len(allowed)), "success")
        else:
            notice.set(t("sitiosGuardado", n=len(blocked)), "success")

    save_btn = ui.Button(footer, t("guardar"), save)
    save_btn.pack(side="right")
    state = {"locked": None}

    def tick():
        if not win.winfo_exists():
            return
        on = locked()
        if on != state["locked"]:
            state["locked"] = on
            for w in (blocked_box, allowed_box):
                w.configure(state="disabled" if on else "normal")
            save_btn.configure(state="disabled" if on else "normal")
            notice.set(t("sitiosBloqueadoSesion") if on else "", "error")
        win.after(1000, tick)
    tick()

    def on_close():
        _window["top"] = None
        win.destroy()
    win.protocol("WM_DELETE_WINDOW", on_close)
