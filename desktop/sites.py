"""Sitios web que bloquea la extensión del navegador (lista central de la app). Funciones puras."""
import re

MAX_SITES = 300
_DOMAIN = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,24}|xn--[a-z0-9-]{2,20})$")


def normalize(raw):
    """«https://www.YouTube.com/watch?v=1» → «youtube.com». Devuelve "" si no es un dominio válido."""
    s = str(raw or "").strip().lower()
    s = re.sub(r"^[a-z][a-z0-9+.-]*://", "", s)
    s = re.split(r"[/?#]", s, maxsplit=1)[0].split("@")[-1].split(":")[0].strip(".")
    s = re.sub(r"^www\.", "", s)
    try:                                                   # dominios con acentos (ñandú.cl) → punycode, como los ve el navegador
        s = s.encode("idna").decode("ascii")
    except UnicodeError:
        return ""
    return s if len(s) <= 100 and _DOMAIN.match(s) else ""


def parse_list(text_or_list):
    """Texto (uno por línea o separado por comas) o lista → dominios válidos, sin repetir, en orden."""
    items = text_or_list if isinstance(text_or_list, list) else re.split(r"[\n,;]+", str(text_or_list or ""))
    out = []
    for it in items:
        d = normalize(it)
        if d and d not in out:
            out.append(d)
    return out[:MAX_SITES]


def add(existing, raw):
    """Agrega un dominio. Devuelve (lista, agregado: bool)."""
    d = normalize(raw)
    cur = list(existing)
    if not d or d in cur or len(cur) >= MAX_SITES:
        return cur, False
    return cur + [d], True


def is_blocked(host, blocked, allowed):
    """¿Se bloquea `host`? Un dominio cubre sus subdominios; las excepciones ganan."""
    h = normalize(host)
    covers = lambda lst: any(h == d or h.endswith("." + d) for d in lst)
    return bool(h) and covers(blocked) and not covers(allowed)


def web_rules(cfg):
    """Lo que la extensión debe aplicar ahora, según el tipo de lista elegido.

    - «block» (por defecto): se bloquean los sitios de `blocked_sites`, salvo las excepciones de `allowed_sites`.
    - «allow»: se bloquea todo menos `allowed_sites` (y la red local). Con la lista vacía no se bloquea nada: sería
      dejar al navegador sin internet por un descuido. En este modo `dominios` va vacío, así una extensión antigua (que no
      conoce «modo») no bloquea nada en vez de aplicar la lista equivocada.
    Devuelve {"modo", "activo", "dominios", "permitidos"}."""
    allowed = list(cfg.get("allowed_sites", []) or [])
    if cfg.get("sites_list_mode") == "allow":
        return {"modo": "allow", "activo": bool(allowed), "dominios": [], "permitidos": allowed}
    return {"modo": "block", "activo": True, "dominios": list(cfg.get("blocked_sites", []) or []), "permitidos": allowed}
