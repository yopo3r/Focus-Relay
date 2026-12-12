"""Movimiento de la interfaz (opcional), con el carácter de las animaciones de Apple.

Principios:
* Un solo reloj para todas las animaciones (≈60 cuadros/s, compensado por lo que tarda cada cuadro) y progreso
  medido con el reloj, no contando cuadros: si un cuadro se retrasa, la animación sigue a tiempo.
* Curvas de desaceleración suave (entran rápido y se asientan despacio) en vez de movimientos lineales; resortes
  críticamente amortiguados (casi sin rebote) para lo que «se mueve» (la píldora de un selector).
* Todo es interrumpible: una animación nueva en la misma `key` parte de donde está la anterior (no salta ni espera).
* Poco y corto: 110–440 ms. Se anima solo lo barato (posición de un elemento del canvas, color, transparencia de una
  ventana); lo que obliga a recalcular toda la página se limita y, si el equipo no da la talla, se salta.

Sin animaciones (Ajustes → «Animaciones de la interfaz») o con el modo ahorro, todo salta directo al valor final.
"""
import math
import time

_ENABLED = [True]
FRAME_MS = 16.0

# Duraciones (ms) comunes: así todo se mueve con el mismo ritmo. Algo más largas que lo «estándar» a propósito: en
# equipos de pocos recursos cada cuadro tarda más en pintarse y con tiempos más cortos casi no llegaría a verse.
D_PRESS, D_HOVER, D_BASE, D_PAGE, D_EXIT = 110, 180, 340, 440, 220


def set_enabled(on):
    _ENABLED[0] = bool(on)


def enabled():
    return _ENABLED[0]


def from_config(cfg):
    """Las animaciones corren si están activadas y no está el modo ahorro (equipos lentos)."""
    return bool((cfg or {}).get("ui_anim", True)) and not (cfg or {}).get("eco_mode")


# --- curvas -------------------------------------------------------------------------------------------------------
def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def bezier(x1, y1, x2, y2):
    """Curva cúbica de Bézier tipo CSS `cubic-bezier(x1, y1, x2, y2)`: t (0-1) -> progreso (0-1)."""
    cx = 3.0 * x1
    bx = 3.0 * (x2 - x1) - cx
    ax = 1.0 - cx - bx
    cy = 3.0 * y1
    by = 3.0 * (y2 - y1) - cy
    ay = 1.0 - cy - by

    def solve(x):
        s = x
        for _ in range(8):                                      # Newton
            e = ((ax * s + bx) * s + cx) * s - x
            if abs(e) < 1e-6:
                return s
            d = (3.0 * ax * s + 2.0 * bx) * s + cx
            if abs(d) < 1e-6:
                break
            s -= e / d
        lo, hi, s = 0.0, 1.0, x                                 # bisección si Newton no converge
        for _ in range(30):
            e = ((ax * s + bx) * s + cx) * s
            if abs(e - x) < 1e-6:
                break
            if e < x:
                lo = s
            else:
                hi = s
            s = (lo + hi) / 2.0
        return s

    def f(t):
        if t <= 0.0:
            return 0.0
        if t >= 1.0:
            return 1.0
        s = solve(t)
        return ((ay * s + by) * s + cy) * s
    return f


STANDARD = bezier(0.32, 0.72, 0.0, 1.0)     # la curva de las hojas y transiciones de iOS: arranque vivo, asiento largo
OUT = bezier(0.16, 1.0, 0.30, 1.0)          # entradas y colores: aún más suave al final
IN = bezier(0.50, 0.0, 0.75, 0.0)           # salidas: aceleran y se van
EASE = bezier(0.25, 0.10, 0.25, 1.0)        # estándar general


# --- reloj único --------------------------------------------------------------------------------------------------
_ACTIVE = []
_CLOCK = {"job": None, "host": None, "at": 0.0, "gen": 0}


class _Anim:
    """Una animación en marcha. `advance(now)` devuelve True cuando terminó."""

    guard = False

    def __init__(self, widget, key, step, done):
        self.widget, self.key, self.step, self.done = widget, key, step, done
        self.dead = False
        self.frames = 0
        self.slow = 0
        self.on_lag = None
        self.cost_ms = 50.0

    def finish(self):
        """Termina ya, en el valor final."""
        if self.dead:
            return
        self.dead = True
        self._release()
        try:
            self._final()
            if self.done:
                self.done()
        except Exception:                                       # el widget ya no existe
            pass

    def _release(self):
        tokens = self.widget.__dict__.get("_anim_tokens")
        if tokens is not None and tokens.get(self.key) is self:
            tokens.pop(self.key, None)

    def _final(self):
        raise NotImplementedError


class _Tween(_Anim):
    def __init__(self, widget, key, ms, step, done, curve, delay=0):
        super().__init__(widget, key, step, done)
        self.ms, self.curve, self.delay, self.t0 = max(1.0, float(ms)), curve, delay / 1000.0, None

    def _final(self):
        self.step(1.0)

    def advance(self, now):
        if self.dead:
            return True
        if self.t0 is None:
            self.t0 = now + self.delay                           # el reloj arranca en el primer cuadro, no antes
        if now < self.t0:
            return False
        p = (now - self.t0) * 1000.0 / self.ms
        if p >= 1.0:
            self.finish()
            return True
        self.step(self.curve(p))
        return False


class _Spring(_Anim):
    """Resorte amortiguado hacia `to`. `response` ≈ periodo en segundos; `damping` 1 = sin rebote."""

    def __init__(self, widget, key, state, to, step, done, response, damping, eps):
        super().__init__(widget, key, step, done)
        self.state, self.to, self.eps, self.last = state, to, eps, None
        w = 2.0 * math.pi / max(0.05, response)
        self.k, self.c = w * w, 2.0 * damping * w

    def _final(self):
        self.state[0], self.state[1] = self.to, 0.0
        self.step(self.to)

    def advance(self, now):
        if self.dead:
            return True
        dt = 0.0 if self.last is None else min(0.05, now - self.last)
        self.last = now
        x, v = self.state
        n = max(1, int(dt / 0.004) + 1)                          # subpasos: estable aunque un cuadro se alargue
        h = dt / n
        for _ in range(n):
            v += (-self.k * (x - self.to) - self.c * v) * h
            x += v * h
        self.state[0], self.state[1] = x, v
        if abs(x - self.to) < self.eps and abs(v) < self.eps * 8:
            self.finish()
            return True
        self.step(x)
        return False


def _host_of(widget):
    """El temporizador cuelga de la ventana raíz de Tk, que vive toda la sesión. Si colgara del widget que inició la
    animación (p. ej. un botón que se destruye al pulsarlo), tkinter borraría su callback y el reloj se detendría con
    las animaciones a medio camino."""
    try:
        return widget._root()
    except Exception:
        return widget


def _arm(widget, delay):
    host = _host_of(widget)
    try:
        _CLOCK["gen"] += 1
        gen = _CLOCK["gen"]
        _CLOCK["job"] = host.after(max(1, int(delay)), lambda: _tick(gen))
        _CLOCK["host"], _CLOCK["at"] = host, time.perf_counter()
        return True
    except Exception:
        _CLOCK["job"] = None
        return False


def _kick(widget):
    """Asegura que el reloj esté en marcha. Si lleva más de 120 ms sin avanzar (se perdió) se arma de nuevo; el número
    de generación evita que dos relojes corran a la vez."""
    if _CLOCK["job"] is not None and time.perf_counter() - _CLOCK["at"] < 0.12:
        return
    if not _arm(widget, 1):
        for a in list(_ACTIVE):
            if _arm(a.widget, 1):
                return
            _ACTIVE.remove(a)


def _tick(gen=None):
    if gen is not None and gen != _CLOCK["gen"]:
        return                                                  # un reloj más nuevo ya tomó el relevo
    _CLOCK["job"] = None
    t0 = time.perf_counter()
    for a in list(_ACTIVE):
        try:
            if a.advance(t0):
                _drop(a)
            else:
                a.frames += 1
        except Exception:                                       # widget destruido a mitad de camino
            a.dead = True
            a._release()
            _drop(a)
    if not _ACTIVE:
        return
    host = _CLOCK["host"]
    try:
        host.update_idletasks()                                 # una sola vez por cuadro, no una por animación
    except Exception:
        for a in _ACTIVE:
            try:
                a.widget.update_idletasks()
                break
            except Exception:
                continue
    cost = (time.perf_counter() - t0) * 1000.0
    if cost > FRAME_MS * 1.5:
        # El primer cuadro de una animación paga el diseño pendiente (una pestaña recién armada, una tarjeta nueva): en un
        # equipo lento puede tardar cientos de ms. El reloj de esas animaciones arranca cuando ese cuadro ya está en
        # pantalla; si no, se consumiría media animación antes de que se viera nada.
        shift = (cost - FRAME_MS) / 1000.0
        for a in _ACTIVE:
            if a.frames == 1 and getattr(a, "t0", None) is not None:
                a.t0 += shift
    for a in list(_ACTIVE):
        if a.guard and a.frames > 1 and cost > a.cost_ms:        # el 1.er cuadro paga el diseño pendiente de la página
            a.slow += 1
            if a.slow >= 2:                                      # no da para animar aquí: mejor sin animación que a tirones
                if a.on_lag:
                    try:
                        a.on_lag()
                    except Exception:
                        pass
                a.finish()
                _drop(a)
    if _ACTIVE:
        delay = FRAME_MS - (time.perf_counter() - t0) * 1000.0
        if not _arm(host, delay):
            for a in list(_ACTIVE):
                if _arm(a.widget, delay):
                    break


def _drop(a):
    try:
        _ACTIVE.remove(a)
    except ValueError:
        pass


def _start(a, widget, key):
    tokens = widget.__dict__.setdefault("_anim_tokens", {})
    old = tokens.get(key)
    if old is not None and not old.dead:
        old.dead = True                                         # la reemplaza sin saltar: la nueva parte de donde está
        _drop(old)
    tokens[key] = a
    _ACTIVE.append(a)
    _kick(widget)


# --- API ----------------------------------------------------------------------------------------------------------
def tween(widget, ms, step, done=None, key="a", curve=STANDARD, delay=0, guard=False, on_lag=None, cost_ms=50.0):
    """Llama a `step(p)` con p de 0 a 1 (ya con la curva aplicada) durante `ms`; después `done()`. Una animación nueva
    con la misma `key` en el mismo widget reemplaza a la anterior. Sin animaciones salta directo al final.
    Con `guard=True`, si dibujar un cuadro cuesta más de `cost_ms` dos veces seguidas (página pesada, equipo lento) se
    termina en el acto y se avisa con `on_lag()`: mejor sin animación que a tirones."""
    if not enabled() or ms <= 0:
        widget.__dict__.get("_anim_tokens", {}).pop(key, None)
        step(1.0)
        if done:
            done()
        return None
    a = _Tween(widget, key, ms, step, done, curve, delay)
    a.guard, a.on_lag, a.cost_ms = guard, on_lag, cost_ms
    try:
        step(0.0)                                               # posición inicial ya, sin esperar al primer cuadro
    except Exception:
        return None
    _start(a, widget, key)
    return a


def animate(widget, key, to, step, ms=D_BASE, curve=STANDARD, frm=None, done=None):
    """Lleva un valor numérico hasta `to` llamando a `step(valor)`. Si ya hay uno en marcha con la misma `key` parte
    del valor actual (se puede invertir a mitad de camino sin saltos). `frm` es el valor inicial la primera vez."""
    vals = widget.__dict__.setdefault("_anim_vals", {})
    cur = vals.get(key, to if frm is None else frm)
    if not enabled() or ms <= 0 or cur == to:
        cancel(widget, key)
        vals[key] = to
        step(to)
        if done:
            done()
        return None

    def go(p):
        v = cur + (to - cur) * p
        vals[key] = v
        step(v)
    a = _Tween(widget, key, ms, go, done, curve)
    a.step = go
    _start(a, widget, key)
    return a


def spring(widget, key, to, step, response=0.34, damping=0.9, frm=None, done=None, eps=0.002):
    """Como `animate`, pero con un resorte: conserva la velocidad al cambiar de objetivo a mitad de camino."""
    states = widget.__dict__.setdefault("_anim_springs", {})
    st = states.get(key)
    if st is None:
        st = states[key] = [to if frm is None else frm, 0.0]
    if not enabled() or (abs(st[0] - to) < eps and abs(st[1]) < eps * 8):
        cancel(widget, key)
        st[0], st[1] = to, 0.0
        step(to)
        if done:
            done()
        return None
    a = _Spring(widget, key, st, to, step, done, response, damping, eps)
    _start(a, widget, key)
    return a


def on_resize(widget, fn, width_only=False):
    """Como `widget.bind("<Configure>", fn)`, pero solo llama a `fn` cuando cambia el tamaño (o solo el ancho).
    Tk también envía <Configure> cuando el widget solo se mueve; sin este filtro, al desplegar un bloque todo lo que
    queda debajo se redibujaba por completo en cada cuadro de la animación."""
    last = [None]

    def handler(e):
        key = e.width if width_only else (e.width, e.height)
        if key != last[0]:
            last[0] = key
            return fn(e)
    widget.bind("<Configure>", handler, add="+")


def busy():
    """¿Hay alguna animación en marcha?"""
    return bool(_ACTIVE)


def place_spring(widget, key, x):
    """Coloca el resorte `key` en `x`, en reposo (para empezar desde donde está un elemento quieto)."""
    cancel(widget, key)
    widget.__dict__.setdefault("_anim_springs", {})[key] = [x, 0.0]


def cancel(widget, key="a"):
    tokens = widget.__dict__.get("_anim_tokens")
    if tokens:
        old = tokens.pop(key, None)
        if old is not None:
            old.dead = True
            _drop(old)


def value(widget, key, default=0.0):
    """Valor actual de una animación `animate` (o `default` si no hay)."""
    return widget.__dict__.get("_anim_vals", {}).get(key, default)


def _sync_lagging(widget):
    """Los widgets que ajustan su tamaño al llegar un evento (las tarjetas) nacen con una altura provisoria. Antes de medir
    un bloque que aún no se ha colocado se les pide que pongan ya la definitiva: primero los más internos."""
    found = []

    def walk(w):
        for c in w.winfo_children():
            walk(c)
        if hasattr(w, "sync_height"):
            found.append(w)
    try:
        walk(widget)
        for w in found:
            w.sync_height()
    except Exception:
        pass
    return bool(found)


def _running(widget, key):
    tok = widget.__dict__.get("_anim_tokens", {}).get(key)
    return tok is not None and not tok.dead


def reveal(clip, opening, ms=None, done=None, show=None, fade=False):
    """Despliega (`opening`) o pliega la altura de `clip`, un marco que contiene al contenido ya empaquetado.
    Al terminar de desplegar el marco vuelve a ajustarse solo al contenido. Cambiar la altura obliga a recolocar todo
    lo que hay debajo, así que se vigila: si el equipo no puede con ello, se completa de golpe.

    Al abrir, `show` es la función que coloca el marco en su contenedor (`clip.pack(..., after=...)`). Se llama DESPUÉS de
    medir el contenido y de dejar el marco a 1 px: así el bloque nunca llega a dibujarse completo (antes se veía un
    destello del contenido entero justo antes de empezar a crecer). Si se abre mientras se está cerrando, parte de la altura
    que tenía en ese momento, sin saltos. Con `fade` el texto de las etiquetas aparece con un fundido mientras crece."""
    if not enabled():
        if show:
            show()
        if done:
            done()
        return
    ms = ms or (D_PAGE if opening else D_BASE)
    shown = clip.winfo_ismapped()
    cur = max(1, clip.winfo_height()) if shown else 1
    if opening:
        if shown and _running(clip, "reveal") and clip.__dict__.get("_reveal_full"):
            full, start = clip.__dict__["_reveal_full"], cur                # se invierte a mitad de camino: no salta
        else:
            clip.pack_propagate(True)                           # para medir lo que pide el contenido
            clip.update_idletasks()                             # con el marco aún sin colocar no se dibuja nada
            if _sync_lagging(clip):                             # tarjetas dentro: su altura se ajusta por evento
                clip.update_idletasks()
            full, start = max(1, clip.winfo_reqheight()), 1
            clip._reveal_full = full
        clip.pack_propagate(False)
        clip.configure(height=start)
        if show:
            show()
        goal = full
    else:
        clip.pack_propagate(False)
        start, goal = cur, 1
        clip.configure(height=start)

    def step(p):
        clip.configure(height=max(1, round(start + (goal - start) * p)))

    def finish():
        if opening:
            clip.pack_propagate(True)
        if done:
            done()

    def lag():
        clip.configure(height=goal)
    if opening and fade:
        fade_text(clip, ms=ms)
    tween(clip, ms, step, finish, key="reveal", curve=STANDARD if opening else EASE, guard=True, on_lag=lag,
          cost_ms=56.0)


def fade_text(widget, ms=D_PAGE, key="fadetext", delay=0, guard=False):
    """Hace aparecer el texto de todas las etiquetas dentro de `widget`: pasan del color del fondo al suyo. No cambia
    la disposición, así que es muy barato. Lo que está oculto (marcos sin colocar, como el cuerpo de un desplegable
    cerrado) se salta. Con `delay` empieza más tarde (el texto queda oculto hasta entonces: sirve para escalonar
    varias tarjetas); con `guard`, si el equipo no da la talla se muestra todo de golpe."""
    items = []

    def walk(w, top=True):
        try:
            if not top and w.winfo_manager() == "":
                return
            if w.winfo_class() == "Label":
                # Si ya había un fundido en curso, el color verdadero es el guardado (no el intermedio actual).
                items.append((w, w.__dict__.setdefault("_fade_fg", w.cget("fg")), w.cget("bg")))
            for c in w.winfo_children():
                walk(c, False)
        except Exception:
            pass
    walk(widget)
    if not items or not enabled():
        return

    def rgb(w, col):
        r, g, b = w.winfo_rgb(col)
        return r >> 8, g >> 8, b >> 8
    try:
        pairs = [(w, rgb(w, bg), rgb(w, fg), fg) for w, fg, bg in items]
    except Exception:
        return

    def step(p):
        for w, a, b, fg in pairs:
            try:
                if p >= 1.0:
                    w.configure(fg=fg)
                else:
                    w.configure(fg="#%02x%02x%02x" % tuple(round(x + (y - x) * p) for x, y in zip(a, b)))
            except Exception:
                pass

    def restore():
        for w, _a, _b, fg in pairs:
            try:
                w.configure(fg=fg)
                w.__dict__.pop("_fade_fg", None)
            except Exception:
                pass
    a = tween(widget, ms, step, restore, key=key, curve=OUT, delay=delay, guard=guard)

    def failsafe():                                             # por si algo frena el reloj: el texto nunca queda oculto
        if a is not None and not a.dead:
            a.finish()
            _drop(a)
    try:
        _host_of(widget).after(int(ms + delay) + 400, failsafe)
    except Exception:
        pass


# --- entrada de página: el texto aparece de arriba hacia abajo ------------------------------------------------------
CASCADE_FADE_MS = D_BASE          # lo que tarda en aparecer cada texto
CASCADE_RATE = 0.6                # ms de retraso por píxel de altura: lo que está más abajo aparece un poco después
CASCADE_SPREAD_MS = 360           # retraso máximo (la última línea de lo que se ve al entrar)


def finish(widget, key="a"):
    """Termina ya la animación `key` de `widget` dejándola en su valor final (`cancel`, en cambio, la deja donde esté)."""
    tok = widget.__dict__.get("_anim_tokens", {}).get(key)
    if tok is not None and not tok.dead:
        tok.finish()
        _drop(tok)


def _hex(a, b, p):
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * p) for x, y in zip(a, b))


class _Text:
    """Un texto que aparece: una etiqueta (`item` None) o un texto dibujado en un canvas."""
    __slots__ = ("w", "item", "fg", "bg", "a", "b", "delay", "shown", "done")

    def __init__(self, w, item, fg, bg, a, b, delay):
        self.w, self.item, self.fg, self.bg, self.a, self.b, self.delay = w, item, fg, bg, a, b, delay
        self.shown, self.done = bg, False

    def get(self):
        return self.w.cget("fg") if self.item is None else self.w.itemcget(self.item, "fill")

    def put(self, color):
        if self.item is None:
            self.w.configure(fg=color)
        else:
            self.w.itemconfigure(self.item, fill=color)

    def release(self):
        """Las etiquetas guardan su color verdadero mientras aparecen (otros fundidos lo consultan: ver `fade_text`)."""
        if self.item is None and self.w.__dict__.get("_fade_fg") == self.fg:
            self.w.__dict__.pop("_fade_fg", None)


def _collect(root, top, bottom):
    """Los textos visibles de `root` cuya posición en pantalla cae entre `top` y `bottom`: [(widget, item, color, fondo,
    y)]. Etiquetas y texto dibujado en canvas (botones, avisos, selectores…). Se salta lo que ya está en un fundido
    propio (`_fade_fg`), lo invisible, y los canvas pesados o de degradado (la cabecera): no se animan."""
    found = []

    def add(w, item, y, fg, bg):
        if fg and fg != bg and top - 40 <= y < bottom:
            found.append((w, item, fg, bg, max(0, y - top)))

    def walk(w, top_level=True):
        try:
            if not top_level and not w.winfo_manager():        # oculto (sin colocar). No se mira `winfo_ismapped`: una página
                return                                         # recién colocada no se marca como mapeada hasta el siguiente evento
            cls = w.winfo_class()
            if cls == "Label":
                text = w.cget("text")
                if text and "_fade_fg" not in w.__dict__ and w.winfo_rooty() < bottom:
                    add(w, None, w.winfo_rooty(), w.cget("fg"), w.cget("bg"))
            elif cls == "Canvas" and type(w).__name__ not in ("Hero", "Card"):
                ids = w.find_all()
                if 0 < len(ids) <= 120:
                    face, base, ry = w.__dict__.get("_text_face"), w.cget("bg"), w.winfo_rooty()
                    for i in ids:
                        if w.type(i) == "text" and w.itemcget(i, "state") != "hidden" and w.itemcget(i, "text"):
                            c = face.get(i) if isinstance(face, dict) else face
                            box = w.bbox(i)
                            if box:
                                add(w, i, ry + box[1], w.itemcget(i, "fill"), c or base)
            for c in w.winfo_children():
                walk(c, False)
        except Exception:
            pass
    walk(root)
    return found


def cascade(widget, root, top, bottom, ms=CASCADE_FADE_MS, key="enter", on_lag=None):
    """Entrada de una página: todo su texto aparece con un fundido, de arriba hacia abajo (cada texto empieza un poco
    después que el que tiene encima). `root` es el contenido de la página y `top`/`bottom` los bordes de lo que se ve (en
    coordenadas de pantalla): lo que queda más abajo no se toca. No cambia la disposición ni mueve nada, así que es muy
    barato: solo cambia el color de cada texto (del color del fondo al suyo). Si alguien más cambia el color de un texto
    mientras tanto (un fundido propio, un repintado), ese texto se suelta y queda como lo dejó el otro. Si el equipo no
    da la talla se muestra todo de golpe y se avisa con `on_lag()`."""
    finish(widget, key)
    if not enabled():
        return None
    recs = []
    try:
        for w, item, fg, bg, y in _collect(root, top, bottom):
            r, g, b = (v >> 8 for v in w.winfo_rgb(bg))
            r2, g2, b2 = (v >> 8 for v in w.winfo_rgb(fg))
            recs.append(_Text(w, item, fg, bg, (r, g, b), (r2, g2, b2), min(CASCADE_SPREAD_MS, y * CASCADE_RATE)))
        for r in recs:                                          # todo oculto de entrada; las etiquetas guardan su color
            if r.item is None:
                r.w.__dict__["_fade_fg"] = r.fg
            r.put(r.bg)
    except Exception:
        for r in recs:
            try:
                r.put(r.fg)
                r.release()
            except Exception:
                pass
        return None
    if not recs:
        return None
    fade = float(ms)
    total = max(r.delay for r in recs) + fade

    def step(p):
        t = p * total
        for r in recs:
            if r.done or t <= r.delay:
                continue
            q = (t - r.delay) / fade
            try:
                if r.get() != r.shown:                          # otro cambió el color: ya no es nuestro
                    r.done = True
                    continue
                if q >= 1.0:
                    r.put(r.fg)
                    r.done = True
                    r.release()
                else:
                    col = _hex(r.a, r.b, OUT(q))
                    if col != r.shown:
                        r.put(col)
                        r.shown = col
            except Exception:
                r.done = True

    def restore():
        for r in recs:
            try:
                r.release()
            except Exception:
                pass
    a = tween(widget, total, step, restore, key=key, curve=lambda p: p, guard=True, on_lag=on_lag, cost_ms=50.0)

    def failsafe():                                             # por si algo frena el reloj: el texto nunca queda oculto
        if a is not None and widget.__dict__.get("_anim_tokens", {}).get(key) is a:     # y no toca una entrada posterior
            finish(widget, key)
    try:
        _host_of(widget).after(int(total) + 400, failsafe)
    except Exception:
        pass
    return a
