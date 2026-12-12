"""Prueba de extremo a extremo de las reglas de bloqueo de la extensión en un Chromium real.

Levanta un «puente» falso en 127.0.0.1:8765 (lo que la app de escritorio sirve en /estado), carga la extensión sin empaquetar
y navega a decenas de direcciones (con usuario@, punto final, puerto, IDN, red local, listas de miles de dominios…) para ver
cuáles se redirigen a la página de bloqueo. Sale con código 1 si algún caso no es el esperado.

Requisitos: pip install playwright && playwright install chromium   (en Linux sin pantalla: xvfb-run -a …)
Uso:        python tools/e2e/extension_rules.py [carpeta de la extensión] [--big N]
"""
import http.server
import os
import json
import sys
import tempfile
import threading
import time

from playwright.sync_api import sync_playwright

ARGS = [a for a in sys.argv[1:] if not a.startswith("--") and not a.isdigit()]
EXT = ARGS[0] if ARGS else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "extension")
EXT = os.path.abspath(EXT)
BIG = int(sys.argv[sys.argv.index("--big") + 1]) if "--big" in sys.argv else 3000

STATE = {"segundos": 1500, "ejecutando": True, "actividad": "Prueba", "web": {}}


class Bridge(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?")[0] == "/estado":
            body = json.dumps(STATE).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8765), Bridge)
threading.Thread(target=srv.serve_forever, daemon=True).start()


def web(modo, dominios=(), permitidos=(), bloquear=True):
    return {"bloquear": bloquear, "pausado": False, "modo": modo,
            "dominios": list(dominios) if modo == "block" else [], "permitidos": list(permitidos)}


BLOCK_CASES = [  # (url, ¿debe bloquearse?)
    ("http://youtube.com/", True),
    ("https://www.youtube.com/watch?v=1", True),
    ("https://m.youtube.com:8443/x", True),
    ("https://YOUTUBE.COM/", True),
    ("https://user@youtube.com/", True),
    ("https://user:pw@www.youtube.com/a", True),
    ("https://youtube.com./", True),
    ("https://www.youtube.com./x", True),
    ("https://" + "olé.com".encode("idna").decode() + "/", True),   # dominio IDN (olé.com) en punycode
    ("https://www." + "olé.com".encode("idna").decode() + "./x", True),
    ("https://music.youtube.com/", False),          # excepción
    ("https://a.music.youtube.com/", False),        # la excepción cubre subdominios
    ("https://notyoutube.com/", False),
    ("https://youtube.com.evil.com/", False),
    ("https://evil.com/?u=youtube.com", False),
    ("https://evil.com/youtube.com/", False),
    ("https://youtube.community/", False),
    ("https://xyoutube.com/", False),
    ("https://evil.com@example.org/", False),
]
ALLOW_CASES = [
    ("https://uchile.cl/", False),
    ("https://www.uchile.cl/x?y=1", False),
    ("https://u@uchile.cl/", False),
    ("https://uchile.cl./", False),
    ("http://localhost:8080/", False),
    ("http://127.0.0.1:8765/estado", False),
    ("http://192.168.1.50/", False),
    ("http://10.0.0.5:3000/", False),
    ("http://172.20.0.1/", False),
    ("http://printer.local/", False),
    ("http://[::1]:3000/", False),
    ("http://admin:admin@192.168.0.1/", False),
    ("http://localhost./", False),
    ("http://evil.com@localhost/", False),
    ("http://localhost@evil.com/", True),
    ("http://user@printer.local:631/", False),
    ("https://youtube.com/", True),
    ("https://evil.com/?x=uchile.cl", True),
    ("https://evil.com/uchile.cl", True),
    ("https://uchile.cl.evil.com/", True),
    ("https://notuchile.cl/", True),
    ("http://172.32.0.1/", True),
    ("http://evil.com/x.local", True),
    ("http://192.168.1.50.evil.com/", True),
    ("http://localhost.evil.com/", True),
]

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        tempfile.mkdtemp(prefix="frext_"), headless=False,
        args=[f"--disable-extensions-except={EXT}", f"--load-extension={EXT}", "--no-proxy-server",
              "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost"])
    sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker", timeout=15000)
    print("service worker:", sw.url)
    print("limits:", sw.evaluate("() => ({regex: chrome.declarativeNetRequest.MAX_NUMBER_OF_REGEX_RULES, dyn: chrome.declarativeNetRequest.MAX_NUMBER_OF_DYNAMIC_RULES, unsafe: chrome.declarativeNetRequest.MAX_NUMBER_OF_UNSAFE_DYNAMIC_RULES})"))
    def apply(w):
        STATE["web"] = w
        sw.evaluate("async () => { await poll(); await new Promise(r => setTimeout(r, 80)); await poll(); }")

    def blocked(url):
        pg = ctx.new_page()                      # una pestaña nueva por caso: así no queda la URL de la anterior
        try:
            try:
                pg.goto(url, wait_until="commit", timeout=8000)
            except Exception:
                pass
            time.sleep(0.05)
            u = pg.url
            return u.startswith("chrome-extension://") and "/blocked.html" in u, u
        finally:
            pg.close()

    def run(title, w, cases):
        apply(w)
        rules = sw.evaluate("() => chrome.declarativeNetRequest.getDynamicRules()")
        print(f"\n== {title}: {len(rules)} reglas")
        bad = 0
        for url, should in cases:
            got, final = blocked(url)
            ok = got == should
            bad += not ok
            print(f"  {'ok ' if ok else 'MAL'} {'bloquea' if got else 'deja pasar':10s} (esperado {'bloquear' if should else 'dejar pasar':11s}) {url}")
        return bad

    bad = 0
    bad += run("modo bloquear", web("block", ["youtube.com", "olé.com".encode("idna").decode()], ["music.youtube.com"]), BLOCK_CASES)
    bad += run("modo solo permitidos", web("allow", [], ["uchile.cl"]), ALLOW_CASES)

    # sin sesión: nada bloqueado
    bad += run("sin sesión", web("block", ["youtube.com"], [], bloquear=False), [("https://youtube.com/", False)])

    if BIG:
        doms = [f"sitio{i}.example" for i in range(BIG)]
        w = web("block", doms + ["youtube.com"], ["music.youtube.com"])
        STATE["web"] = w
        err = sw.evaluate("async () => { try { await pollOnce(); return null; } catch (e) { return String(e); } }")
        n = sw.evaluate("async () => (await chrome.declarativeNetRequest.getDynamicRules()).length")
        got, _ = blocked("https://youtube.com/")
        print(f"\n== {BIG + 1} dominios bloqueados: reglas={n}, error={err}, youtube.com bloqueado={got}")
        bad += (not got)
        w = web("allow", [], doms)
        STATE["web"] = w
        err = sw.evaluate("async () => { try { await pollOnce(); return null; } catch (e) { return String(e); } }")
        n = sw.evaluate("async () => (await chrome.declarativeNetRequest.getDynamicRules()).length")
        got_ok, _ = blocked("https://sitio7.example/")
        got_bad, _ = blocked("https://youtube.com/")
        print(f"== {BIG} dominios permitidos: reglas={n}, error={err}, sitio7 pasa={not got_ok}, youtube bloqueado={got_bad}")
        bad += (got_ok or not got_bad)


    # Navegación iniciada por una página (clic en un enlace) y regreso al terminar la sesión
    class Site(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = b'<a id="l" href="https://example.org/x">ir</a><a id="m" href="https://www.example.org:444/">otro</a>'
            self.send_response(200); self.send_header("Content-Type", "text/html"); self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)
        def log_message(self, *a):
            pass
    site = http.server.ThreadingHTTPServer(("127.0.0.1", 8766), Site)
    threading.Thread(target=site.serve_forever, daemon=True).start()
    apply(web("block", ["example.org"], []))
    pg = ctx.new_page()
    pg.goto("http://127.0.0.1:8766/")
    pg.click("#l")
    pg.wait_for_timeout(1200)
    ok1 = pg.url.startswith("chrome-extension://") and "blocked.html?site=example.org" in pg.url
    print(f"\n== clic en un enlace: {'ok ' if ok1 else 'MAL'} {pg.url}")
    txt = pg.inner_text("body")
    print("   texto de la página de bloqueo:", " | ".join(x for x in txt.split("\n") if x.strip())[:200])
    STATE["web"] = web("block", ["example.org"], [], bloquear=False)       # termina la sesión: la página vuelve al sitio
    pg.wait_for_timeout(2600)
    ok2 = not pg.url.startswith("chrome-extension://")      # salió de la página de bloqueo hacia el sitio (que aquí no resuelve)
    print(f"== al terminar la sesión: {'ok ' if ok2 else 'MAL'} {pg.url}")
    bad += (not ok1) + (not ok2)
    # un parámetro «site» que no es un dominio no se sigue
    STATE["web"] = web("block", ["example.org"], [])
    pg2 = ctx.new_page()
    pg2.goto(f"chrome-extension://{sw.url.split('/')[2]}/blocked.html?site=evil.com/phish%3Fx")
    pg2.wait_for_timeout(300)
    STATE["web"] = web("block", ["example.org"], [], bloquear=False)
    pg2.wait_for_timeout(2600)
    ok3 = "evil.com" not in pg2.url and "http" not in pg2.url.split(":")[0]
    print(f"== «site» que no es un dominio: {'ok ' if ok3 else 'MAL'} {pg2.url}")
    bad += (not ok3)

    print(f"\nRESULTADO: {bad} casos mal")
    ctx.close()
    sys.exit(1 if bad else 0)
