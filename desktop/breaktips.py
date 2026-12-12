"""Descanso guiado: una sugerencia breve para cada pausa (estirarse, tomar agua, mirar lejos, respirar…).

Es lógica pura (sin interfaz): la elección es estable durante toda la pausa, para que el texto no cambie cada vez que
se repinta el reloj, y distinta de una pausa a la siguiente. Los textos viven en el sistema de idiomas
(`descansoSugerencias`)."""
from datetime import date

import i18n


def is_break(estado):
    """True mientras corre la fase de descanso de un Pomodoro."""
    return bool(estado and estado.get("ejecutando") and estado.get("modo") == "P" and estado.get("fase") == "D")


def all_tips():
    """Las sugerencias del idioma actual (lista de textos no vacíos)."""
    raw = i18n.get("descansoSugerencias")
    if not isinstance(raw, list):
        return []
    return [s.strip() for s in raw if isinstance(s, str) and s.strip()]


def seed_for(estado, today=None):
    """Número que identifica «esta pausa»: cambia con cada fase de trabajo completada y con el día."""
    est = estado or {}
    try:
        run = int(est.get("idArranque") or 0)
    except (TypeError, ValueError):
        run = 0
    try:
        done = int(est.get("sesionesTrabajoCompletadas") or 0)
    except (TypeError, ValueError):
        done = 0
    return (run % 100003) * 31 + done * 7 + (today or date.today()).toordinal()


def tip_for(estado, tips=None, today=None):
    """La sugerencia de la pausa en curso ('' si no hay textos)."""
    tips = all_tips() if tips is None else tips
    if not tips:
        return ""
    return tips[seed_for(estado, today) % len(tips)]


def next_tip(current, tips=None):
    """La sugerencia que sigue a `current` (para «otra»). Si `current` no está en la lista, la primera."""
    tips = all_tips() if tips is None else tips
    if not tips:
        return ""
    try:
        return tips[(tips.index(current) + 1) % len(tips)]
    except ValueError:
        return tips[0]


def wanted(cfg):
    return bool((cfg or {}).get("break_tips", True))


def notice_tip(cfg, estado):
    """La idea para el aviso de «terminó el bloque de trabajo» ('' si no corresponde). `estado` es el estado ya en la pausa:
    así el aviso y el Panel muestran la misma idea."""
    if not wanted(cfg) or not is_break(estado):
        return ""
    return tip_for(estado)
