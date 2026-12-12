"""Trofeos: piezas de colección y logros.

* **Piezas**: una por cada sesión de enfoque terminada (Temporizador o fase de trabajo del Pomodoro de al menos 5 min; un cronómetro
  cuenta si dura al menos 15 min). En modo app se deducen del historial de sesiones, así que es imposible perder o
  duplicar una pieza: cada sesión se registra una sola vez (`data["rewarded"]`). Con dispositivo, el Pomodoro sigue
  la regla del firmware (ver rewards.py) y el Temporizador se detecta al terminar.
* **Logros**: metas por familia (rachas, tiempo de enfoque, tareas completadas, largo de sesiones). Cuando se
  alcanza una por primera vez queda guardada con su fecha y se avisa.
"""
import time
from datetime import date

import insights
import rewards

CHRONO_MIN_SECONDS = 15 * 60
MIN_PIECE_SECONDS = 5 * 60          # un Temporizador o una fase de trabajo solo dan pieza si duran 5 min o más
MAX_REWARDED = 2000

# Secciones de la pestaña Logros: (id, [familias de insights.FAMILIES])
SECTIONS = [
    ("streak", ["streak"]),
    ("focus", ["hours", "sessions"]),
    ("tasks", ["tasks"]),
    ("length", ["marathon"]),
]


def session_key(s):
    return f"{int(s.get('epoch', 0))}|{s.get('modo', '')}|{int(s.get('duracion_seg', 0))}"


def earns_piece(s):
    if s.get("modo") in ("T", "W"):
        return s.get("completada") is True and int(s.get("duracion_seg", 0) or 0) >= MIN_PIECE_SECONDS
    if s.get("modo") == "C":
        return int(s.get("duracion_seg", 0)) >= CHRONO_MIN_SECONDS
    return False


def award_from_log(log, data, categories):
    """Entrega las piezas de las sesiones aún no premiadas. Modifica `data`; devuelve las piezas nuevas."""
    seen = set(data.get("rewarded", []))
    won = []
    for s in sorted(log, key=lambda x: x.get("epoch", 0)):
        if not earns_piece(s):
            continue
        key = session_key(s)
        if key in seen:
            continue
        seen.add(key)
        piece = rewards.make_piece("L", key, categories)
        piece["date"] = int(s.get("epoch") or time.time())
        won.append(piece)
    if won:
        data["rewards"] = (list(data.get("rewards", [])) + won)[-rewards.MAX_KEPT:]
    data["rewarded"] = sorted(seen)[-MAX_REWARDED:]
    return won


def check_achievements(tot, data, today=None):
    """Registra los logros recién alcanzados en `data["achievements"]` ({id: fecha ISO}) y los devuelve.

    La primera vez solo se toma la foto de lo que ya estaba desbloqueado (sin avisos de golpe)."""
    today = (today or date.today()).isoformat()
    got = data.setdefault("achievements", {})
    first = not data.get("ach_init")
    new = []
    for a in insights.achievements(tot):
        if a["unlocked"] and a["id"] not in got:
            got[a["id"]] = "" if first else today
            if not first:
                new.append(a)
    data["ach_init"] = True
    return new


def progress(tot):
    """[(sección, [(familia, valor, [(meta, ¿alcanzada?)], próxima_meta)])] para dibujar la pestaña Logros."""
    out = []
    for sec, fams in SECTIONS:
        rows = []
        for fam, metric, goals in insights.FAMILIES:
            if fam not in fams:
                continue
            v = tot.get(metric, 0)
            nxt = next((g for g in goals if v < g), None)
            rows.append((fam, v, [(g, v >= g) for g in goals], nxt))
        out.append((sec, rows))
    return out


def overall(tot, data=None):
    """(desbloqueados, total, próxima meta más cercana como (familia, meta, valor) o None)."""
    ach = insights.achievements(tot)
    got = sum(1 for a in ach if a["unlocked"])
    best = None
    for fam, metric, goals in insights.FAMILIES:
        v = tot.get(metric, 0)
        nxt = next((g for g in goals if v < g), None)
        if nxt is not None:
            frac = v / nxt
            if best is None or frac > best[0]:
                best = (frac, fam, nxt, v)
    return got, len(ach), (best[1:] if best else None)
