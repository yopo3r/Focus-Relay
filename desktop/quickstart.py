"""Inicio rápido de una sesión desde la mascota (sin abrir el Panel). Sin tkinter: se puede probar tal cual."""
import esp_client

TIMER_MINUTES = (15, 25, 45, 60)


def choices(cfg):
    """Qué ofrece el menú: [(tipo, minutos)], con None como separador.

    Pomodoro y Cronómetro solo existen en el modo «solo la app»: con el dispositivo, el modo lo elige su propio botón y
    desde aquí solo se puede lanzar un Temporizador con la duración que se pida (/inicio-rapido)."""
    out = []
    if esp_client.url_of(cfg) == esp_client.LOCAL:
        out += [("pomodoro", None), ("stopwatch", None), None]
    return out + [("timer", m) for m in TIMER_MINUTES]


def start(cfg, kind, minutes=25):
    """Inicia la sesión. Devuelve None si salió bien o la clave del texto que explica por qué no (iniciarOcupado,
    iniciarFirmware o iniciarError). La actividad es la «próxima actividad» de los ajustes, igual que en la bandeja."""
    url = esp_client.url_of(cfg)
    act = (cfg.get("next_activity") or "").strip()
    if kind in ("pomodoro", "stopwatch"):
        if url != esp_client.LOCAL:
            return "iniciarError"
        eng = esp_client._local().ENGINE
        if eng.snapshot()["ejecutando"]:
            return "iniciarOcupado"
        eng.set_mode("P" if kind == "pomodoro" else "C")
        eng.start(activity=esp_client.fit_activity(act) if act else "")
        return None
    status, _msg = esp_client.start_session(url, minutes, act)
    return {"ok": None, "busy": "iniciarOcupado", "old_firmware": "iniciarFirmware"}.get(status, "iniciarError")
