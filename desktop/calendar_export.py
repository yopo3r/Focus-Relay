"""Sesiones planificadas → calendario (.ics).

Tres formas de llevar las sesiones que agregaste a tu agenda a otra aplicación de calendario, todas locales y sin
cuentas: exportar un archivo .ics cuando quieras; mantener un archivo .ics siempre al día (por ejemplo dentro de una
carpeta que ya sincronizas con otra herramienta); y un enlace de suscripción en este equipo (127.0.0.1) para los
calendarios de escritorio que se pueden suscribir a una dirección (Thunderbird, Evolution/GNOME Calendar, KOrganizer…).
Son funciones puras salvo `write_file`: se prueban sin interfaz. Formato: RFC 5545 (líneas de hasta 75 bytes, CRLF, texto
escapado, horas en UTC para que no dependan del huso de quien importa)."""
import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

PRODID = "-//Focus Relay//Sesiones planificadas//ES"
CALNAME = "Focus Relay"
DEFAULT_ALARM_MIN = 5
FEED_PATH = "/calendario/"


def escape_text(text):
    """Escapado de valores TEXT: barra, punto y coma, coma y saltos de línea."""
    return (str(text or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n"))


def fold_line(line, limit=75):
    """Parte una línea larga en varias de a lo más `limit` bytes (UTF-8), sin cortar un carácter por la mitad; las
    continuaciones empiezan con un espacio."""
    raw = line.encode("utf-8")
    if len(raw) <= limit:
        return line
    parts, cur, size = [], "", 0
    room = limit
    for ch in line:
        n = len(ch.encode("utf-8"))
        if size + n > room:
            parts.append(cur)
            cur, size, room = "", 0, limit - 1            # el espacio inicial de la continuación también cuenta
        cur += ch
        size += n
    parts.append(cur)
    return "\r\n ".join(parts)


def _utc(dt):
    """Hora local sin zona (así se guardan las sesiones) → UTC con sufijo Z."""
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def uid_for(session_id):
    return hashlib.sha1(str(session_id).encode("utf-8")).hexdigest()[:24] + "@focus-relay"


def planned_sessions(cfg):
    """Las sesiones planificadas válidas de la configuración, ordenadas por hora:
    [{'uid', 'start', 'end', 'minutes', 'title', 'kind', 'subject'}]. Las que no se pueden leer se saltan."""
    out = []
    for p in (cfg or {}).get("planned_sessions", []) or []:
        try:
            start = datetime.strptime(p["start"], "%Y-%m-%dT%H:%M")
            minutes = max(1, int(p.get("minutes", 25)))
        except (KeyError, ValueError, TypeError):
            continue
        title = str(p.get("title") or "").strip() or "Focus Relay"
        out.append({"uid": uid_for(p.get("id") or p["start"] + "|" + title), "start": start,
                    "end": start + timedelta(minutes=minutes), "minutes": minutes, "title": title,
                    "kind": str(p.get("kind") or ""), "subject": str(p.get("subject") or "")})
    out.sort(key=lambda s: (s["start"], s["title"]))
    return out


def clamp_alarm(value, default=DEFAULT_ALARM_MIN):
    try:
        return max(0, min(1440, int(value)))
    except (TypeError, ValueError):
        return default


def signature(sessions, alarm_min):
    """Huella del contenido (sin la hora de creación): sirve para no reescribir el archivo si nada cambió."""
    h = hashlib.sha1()
    h.update(str(clamp_alarm(alarm_min)).encode())
    for s in sessions:
        h.update(f"{s['uid']}|{s['start']:%Y%m%dT%H%M}|{s['minutes']}|{s['title']}|{s['subject']}\n".encode("utf-8"))
    return h.hexdigest()


def build_ics(sessions, now=None, alarm_min=DEFAULT_ALARM_MIN, description="", name=CALNAME):
    """Texto .ics (CRLF) con una cita por sesión. `alarm_min` 0 = sin recordatorio."""
    stamp = _utc((now or datetime.now()))
    alarm_min = clamp_alarm(alarm_min)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{PRODID}", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             f"X-WR-CALNAME:{escape_text(name)}", "REFRESH-INTERVAL;VALUE=DURATION:PT1H", "X-PUBLISHED-TTL:PT1H"]
    for s in sessions:
        lines += ["BEGIN:VEVENT", f"UID:{s['uid']}", f"DTSTAMP:{stamp}", f"DTSTART:{_utc(s['start'])}",
                  f"DTEND:{_utc(s['end'])}", f"SUMMARY:{escape_text(s['title'])}"]
        desc = description
        if s.get("subject"):
            desc = (desc + " · " if desc else "") + s["subject"]
        if desc:
            lines.append(f"DESCRIPTION:{escape_text(desc)}")
        lines += ["CATEGORIES:Focus Relay", "TRANSP:OPAQUE", "STATUS:CONFIRMED", "SEQUENCE:0"]
        if alarm_min:
            lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{escape_text(s['title'])}",
                      f"TRIGGER:-PT{alarm_min}M", "END:VALARM"]
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold_line(x) for x in lines) + "\r\n"


def build_from_cfg(cfg, description="", now=None):
    cfg = cfg or {}
    return build_ics(planned_sessions(cfg), now=now, alarm_min=cfg.get("ics_alarm_min", DEFAULT_ALARM_MIN),
                     description=description)


def write_file(path, text):
    """Escritura atómica: nunca queda un archivo a medias (otra aplicación podría estar leyéndolo)."""
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:      # newline="": que los CRLF salgan tal cual
        f.write(text)
    os.replace(tmp, path)


def export_to(path, cfg, description="", now=None):
    """Escribe un .ics con las sesiones planificadas de `cfg` y devuelve cuántas hay. Con 0 sesiones no escribe nada
    (un calendario vacío no sirve y sobrescribiría uno bueno)."""
    sessions = planned_sessions(cfg)
    if not sessions:
        return 0
    write_file(path, build_ics(sessions, now=now, alarm_min=(cfg or {}).get("ics_alarm_min", DEFAULT_ALARM_MIN),
                               description=description))
    return len(sessions)


def new_token():
    return secrets.token_urlsafe(16)


def feed_url(port, token):
    return f"http://127.0.0.1:{port}{FEED_PATH}{token}.ics"


class FileSync:
    """Mantiene al día el archivo .ics elegido. `tick(cfg)` se llama a menudo y solo escribe cuando algo cambió."""

    def __init__(self, description=""):
        self.description = description
        self._sig = None
        self._path = None
        self.error = ""              # último error al escribir ('' = bien)
        self.last_write = 0.0

    def tick(self, cfg, now=None):
        path = ((cfg or {}).get("ics_file") or "").strip()
        if not path or not (cfg or {}).get("ics_file_on", False):
            self._sig, self._path, self.error = None, None, ""
            return False
        sessions = planned_sessions(cfg)
        sig = signature(sessions, (cfg or {}).get("ics_alarm_min", DEFAULT_ALARM_MIN)) + "|" + self.description
        if sig == self._sig and path == self._path and os.path.exists(path):
            return False
        try:
            write_file(path, build_ics(sessions, now=now, alarm_min=(cfg or {}).get("ics_alarm_min", DEFAULT_ALARM_MIN),
                                       description=self.description))
        except OSError as exc:
            self.error = str(exc) or exc.__class__.__name__
            self._sig = None                                   # reintenta en el siguiente ciclo
            return False
        self._sig, self._path, self.error = sig, path, ""
        self.last_write = (now or datetime.now()).timestamp()
        return True
