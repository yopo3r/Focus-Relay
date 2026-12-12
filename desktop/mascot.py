"""Mascota opcional de Focus Relay: «Brote», una criatura redonda con un retoño que crece con tu racha.

* Lógica pura (estado de ánimo, mensajes, nivel de crecimiento): se prueba sin interfaz.
* Dibujo en un Canvas de tkinter con formas simples (sin imágenes ni dependencias): `draw(canvas, ...)`.
* `MascotWindow` es una ventanita flotante, sin bordes, siempre al frente (opcional), que se arrastra a cualquier
  lugar de la pantalla y cambia de tamaño (rueda del mouse, menú con clic derecho o Ajustes).
  Clic: la anima y recibe un ánimo.
"""
import math
import os
import random
import sys
import threading
import time
from datetime import datetime

import ui
import xshape
from i18n import t

MOODS = ("idle", "focus", "break", "party", "sleepy", "wary", "invite", "hello")
PARTY_SECONDS = 4.5
INVITE_CHANCE = 0.5
ANIM_STALE = 8             # segundos sin dibujar un cuadro => el bucle de animación murió: se recrea
RESUME_GAP = 20            # segundos sin latido del reloj interno => el equipo estuvo en suspensión
MESSAGE_SECONDS = 120          # cada cuánto aparece un mensaje por sí sola
BUBBLE_SECONDS = 7


def anim_delay(mood, poke_left=0, eco=False, draw_ms=0.0):
    """Milisegundos hasta el próximo cuadro. Rápido solo cuando hay algo vistoso (fiesta, toque); en reposo basta con
    pocos cuadros por segundo, y si dibujar tarda mucho (equipo lento) se espacia más para no acaparar el procesador."""
    base = 90 if (mood == "party" or poke_left > 0) else 200
    if eco:
        base = max(base, 700)
    return int(min(1500, max(base, draw_ms * 8)))


def bubble_seconds(text):
    """Tiempo que el globo queda visible: más para los mensajes largos (lectura ~15 caracteres por segundo)."""
    return max(BUBBLE_SECONDS, 5 + len(text or "") / 15.0)


SLOW_DRAW_MS = 60.0        # dibujar con imagen tarda más que esto, de forma sostenida: se dibuja sin imagen (vectorial)
SMOOTH_LOW_MS = 25.0       # por encima, el suavizado baja de 3x a 2x
DRAW_WINDOW = 5            # cuadros recientes con los que se estima lo que tarda dibujar
DRAW_MIN_SAMPLES = 3       # con menos no se juzga (los primeros cuadros calientan Pillow y las fuentes)
SLOW_HOLD_S = 300.0        # una vez en el dibujo vectorial, se queda así este tiempo antes de volver a probar con imagen


def draw_cost(samples):
    """Lo que tarda dibujar un cuadro (ms): la mediana de los últimos. Un tropiezo suelto (aparece el globo, cambia el
    foco, otra ventana se repinta) no la mueve; la lentitud de verdad, sostenida, sí. Antes era un promedio móvil y un
    solo cuadro de ~200 ms bastaba para pasar de golpe al dibujo vectorial: la mascota perdía su fondo transparente y su
    suavizado (un recuadro opaco de otro color) durante medio segundo, justo al hacerle clic."""
    if len(samples) < DRAW_MIN_SAMPLES:
        return 0.0
    return sorted(samples)[len(samples) // 2]
SIZE = 96                      # el dibujo está pensado en una cuadrícula de 96; `Scaled` lo adapta
MIN_PX, MAX_PX, DEFAULT_PX = 56, 240, 110
KEY_COLOR = "#010203"           # color transparente en Windows
SHAPE_REFRESH_S = 30.0          # Linux: cada cuánto se reenvía el mismo recorte por si el sistema lo perdió

# Colores del cuerpo: (relleno, borde, brillo, mejillas). El retoño siempre es verde.
PALETTES = {
    "peach": ("#ffd9b0", "#e3b27f", "#fff0dc", "#ff9aa2"),
    "mint": ("#bfeedd", "#7fc9ac", "#eafff6", "#ff9aa2"),
    "sky": ("#bfdcff", "#7fa9e0", "#eaf4ff", "#ff9aa2"),
    "lavender": ("#d9c8ff", "#a68de0", "#f1eaff", "#ff9aa2"),
    "rose": ("#ffc4d6", "#e08aa8", "#ffeaf1", "#ff7f9f"),
    "lemon": ("#fff0a8", "#e0c860", "#fffbe0", "#ff9aa2"),
    "cloud": ("#f1f1f5", "#b9b9c9", "#ffffff", "#ffa6b0"),
}
DEFAULT_PALETTE = "peach"

# Personajes: «spark» (Luci, una luciérnaga; el predeterminado), «sprout» (Brote, una criatura redonda con un retoño) y
# «volta» (Volta, un enchufe con carita y arco eléctrico). Todos se dibujan sobre la misma cuadrícula de 96 y con la
# misma firma que `draw`.
KINDS = ("spark", "sprout", "volta")
DEFAULT_KIND = "spark"


def kind_for(name):
    return name if name in KINDS else DEFAULT_KIND


def draw_spark(c, mood="idle", frame=0, level=0, blink=False, poke=0, shadow=None, palette=DEFAULT_PALETTE, fx=False):
    import mascot_spark
    mascot_spark.draw(c, mood, frame, level, blink=blink, poke=poke, shadow=shadow, colors=palette_for(palette), fx=fx)


def draw_volta(c, mood="idle", frame=0, level=0, blink=False, poke=0, shadow=None, palette=DEFAULT_PALETTE, fx=False):
    import mascot_volta
    mascot_volta.draw(c, mood, frame, level, blink=blink, poke=poke, shadow=shadow, colors=palette_for(palette), fx=fx)


def drawer_for(kind):
    """Función de dibujo del personaje (la de Brote es `draw`, definida más abajo)."""
    kind = kind_for(kind)
    return draw_spark if kind == "spark" else draw_volta if kind == "volta" else draw


def palette_for(name):
    return PALETTES.get(name) or PALETTES[DEFAULT_PALETTE]


def _composite(new, old, mask):
    """`new` donde la máscara vale 1 y `old` en el resto."""
    from PIL import Image
    return Image.composite(new, old, mask)


def shape_fill(name):
    """Linux: con la ventana recortada a la silueta, lo «transparente» no se ve, salvo un instante cuando la silueta crece
    y X11 aún no repinta esa zona (o un compositor la muestra con el cuadro anterior). Para que ese instante no sea un
    destello oscuro, el fondo de la ventana y lo recortado de la imagen llevan el color del contorno de la mascota."""
    return palette_for(name)[1]
INK_DARK = "#3b2f2f"
LEAF, LEAF_DARK = "#5cbf6e", "#3e9e54"
PETAL, PETAL_CORE, STAR = "#ff8fb1", "#ffd54a", "#ffd54a"


# --------------------------------------------------------------------------- lógica pura
def growth_level(streak):
    """0 brote, 1 dos hojas, 2 tres hojas, 3 flor: crece con los días seguidos de enfoque (2, 4 y 7)."""
    return 0 if streak < GROWTH_DAYS[0] else 1 if streak < GROWTH_DAYS[1] else 2 if streak < GROWTH_DAYS[2] else 3


GROWTH_DAYS = (2, 4, 7)


_WARY = {"until": 0.0}


def set_wary(on, seconds=300):
    """Brote te mira con sospecha mientras intentas terminar una sesión antes de tiempo (caduca sola por seguridad)."""
    _WARY["until"] = time.time() + seconds if on else 0.0


def is_wary(now=None):
    return (time.time() if now is None else now) < _WARY["until"]


def mood_for(estado, party_until=0.0, now=None, hour=None, wary=False):
    """Estado de ánimo según la sesión (`estado` del temporizador), una celebración reciente, la hora y si desconfía."""
    now = time.time() if now is None else now
    if now < party_until:
        return "party"
    if wary:
        return "wary"
    if estado and estado.get("ejecutando"):
        return "break" if estado.get("modo") == "P" and estado.get("fase") == "D" else "focus"
    hour = datetime.now().hour if hour is None else hour
    return "sleepy" if 0 <= hour < 5 else "idle"


def split_pool(text):
    """Los mensajes de cada estado viajan en una sola cadena separada por «|» (así encajan en el sistema de idiomas)."""
    return [p.strip() for p in str(text or "").split("|") if p.strip()]


def message_pool(mood, texts, custom=(), streak=0):
    """Mensajes posibles para `mood`. `texts` es {estado: cadena}; las frases propias del usuario se suman en
    reposo y en enfoque; con racha de 2 o más días se añade el recuento."""
    pool = split_pool(texts.get(mood, ""))
    if mood in ("idle", "focus"):
        pool += [c for c in custom if c]
    if mood == "idle" and streak >= 2 and texts.get("streak"):
        pool.append(texts["streak"].format(n=streak))
    return pool


def greeting_pool(texts, name="", hour=None, rng=random):
    """Saludo de bienvenida: por franja del día (mañana / tarde / noche) y, si hay nombre, a veces con él."""
    hour = time.localtime().tm_hour if hour is None else hour
    slot = "hello_m" if 5 <= hour < 12 else "hello_t" if 12 <= hour < 20 else "hello_n"
    name = (name or "").strip()
    if name and rng.random() < 0.6:
        pool = [s.format(name=name) for s in split_pool(texts.get("hello_name", "")) if "{name}" in s]
        if pool:
            return pool
    return split_pool(texts.get(slot, ""))


BYE_SECONDS = 2.4          # lo que dura la despedida antes de cerrar la app


def farewell_pool(texts, name="", rng=random):
    """Despedida al cerrar la app; si hay nombre, a veces con él."""
    name = (name or "").strip()
    if name and rng.random() < 0.6:
        pool = [m.format(name=name) for m in split_pool(texts.get("bye_name", "")) if "{name}" in m]
        if pool:
            return pool
    return split_pool(texts.get("bye", ""))


def pick(pool, last="", rng=random):
    """Elige un mensaje distinto del anterior cuando hay más de uno."""
    if not pool:
        return ""
    options = [m for m in pool if m != last] or pool
    return rng.choice(options)


# --------------------------------------------------------------------------- dibujo
def _star(c, x, y, r, color):
    c.create_polygon(x, y - r, x + r * 0.35, y - r * 0.35, x + r, y, x + r * 0.35, y + r * 0.35,
                     x, y + r, x - r * 0.35, y + r * 0.35, x - r, y, x - r * 0.35, y - r * 0.35,
                     fill=color, outline="")


def draw(c, mood="idle", frame=0, level=0, blink=False, poke=0, shadow=None, palette=DEFAULT_PALETTE, fx=False):
    """Dibuja a Brote en el canvas `c` (de SIZE x SIZE). `frame` anima el vaivén; `poke` > 0 lo hace saltar."""
    BODY, BODY_EDGE, SHINE, CHEEK = palette_for(palette)
    cx = SIZE / 2
    bob = 2 * math.sin(frame / 6.0)
    if mood == "party":
        bob = -abs(11 * math.sin(frame / 2.2))
    elif poke > 0:
        bob = -abs(7 * math.sin(frame / 1.6)) * min(1.0, poke / 4.0)
    elif mood == "sleepy":
        bob = 1.2 * math.sin(frame / 10.0)
    dy = bob
    sway = 2 * math.sin(frame / 9.0) * (1.8 if fx else 1)       # con animaciones extra, el retoño se mece más
    breathe = 1.3 * math.sin(frame / 7.0) if fx else 0.0        # y el cuerpo «respira»

    # sombra y pies
    c.create_oval(cx - 26, 88, cx + 26, 94, fill=shadow or ui.mix(ui.CANVAS, "#000000", 0.12), outline="")
    c.create_oval(cx - 20, 82 + dy / 2, cx - 4, 91, fill=BODY_EDGE, outline="")
    c.create_oval(cx + 4, 82 + dy / 2, cx + 20, 91, fill=BODY_EDGE, outline="")

    # retoño en la cabeza
    top = 36 + dy
    c.create_line(cx, top + 2, cx + sway / 2, top - 11, fill=LEAF_DARK, width=3, capstyle="round")
    tip_x, tip_y = cx + sway / 2, top - 11
    if level >= 3:                                              # flor
        for k in range(5):
            a = k * 2 * math.pi / 5 + frame / 40.0
            c.create_oval(tip_x + 6 * math.cos(a) - 4, tip_y - 3 + 6 * math.sin(a) - 4,
                          tip_x + 6 * math.cos(a) + 4, tip_y - 3 + 6 * math.sin(a) + 4, fill=PETAL, outline="")
        c.create_oval(tip_x - 4, tip_y - 7, tip_x + 4, tip_y + 1, fill=PETAL_CORE, outline="")
    else:
        c.create_oval(tip_x - 2, tip_y - 9, tip_x + 12, tip_y - 1, fill=LEAF, outline=LEAF_DARK)
        if level >= 1:
            c.create_oval(tip_x - 14, tip_y - 8, tip_x, tip_y, fill=LEAF, outline=LEAF_DARK)
        if level >= 2:
            c.create_oval(tip_x - 6, tip_y - 17, tip_x + 6, tip_y - 6, fill=LEAF, outline=LEAF_DARK)

    # brazos
    if (mood == "party" or poke > 0) and mood != "focus":      # leyendo, las manos ya sostienen el libro (si no, 4 brazos)
        c.create_oval(cx - 38, 42 + dy, cx - 26, 56 + dy, fill=BODY, outline=BODY_EDGE, width=2)
        c.create_oval(cx + 26, 42 + dy, cx + 38, 56 + dy, fill=BODY, outline=BODY_EDGE, width=2)
    elif mood in ("invite", "hello"):                            # una mano saluda, la otra queda abajo
        wave = 3 * math.sin(frame / 1.6)
        c.create_oval(cx - 36, 56 + dy, cx - 26, 72 + dy, fill=BODY, outline=BODY_EDGE, width=2)
        c.create_oval(cx + 26, 40 + dy + wave, cx + 37, 56 + dy + wave, fill=BODY, outline=BODY_EDGE, width=2)
    elif mood != "focus":                                        # leyendo, los brazos son las manos que sostienen el libro
        c.create_oval(cx - 36, 56 + dy, cx - 26, 72 + dy, fill=BODY, outline=BODY_EDGE, width=2)
        c.create_oval(cx + 26, 56 + dy, cx + 36, 72 + dy, fill=BODY, outline=BODY_EDGE, width=2)

    # cuerpo
    c.create_oval(cx - 31, top, cx + 31, 87 + dy / 2 + breathe, fill=BODY, outline=BODY_EDGE, width=2)
    c.create_oval(cx - 22, top + 6, cx - 10, top + 14, fill=SHINE, outline="")      # brillo

    # cara
    ey = 58 + dy
    happy = mood in ("party", "break", "hello") or poke > 0
    if mood == "wary":                                           # mirada de reojo, párpados a media altura
        look = 3.5 if (frame // 25) % 2 else -3.5
        for sx in (-12, 12):
            c.create_oval(cx + sx - 5, ey - 4, cx + sx + 5, ey + 5, fill="#ffffff", outline=INK_DARK, width=1)
            c.create_oval(cx + sx + look - 2, ey - 2, cx + sx + look + 2.5, ey + 3, fill=INK_DARK, outline="")
            c.create_rectangle(cx + sx - 6, ey - 6, cx + sx + 6, ey - 1, fill=BODY, outline="")
            c.create_line(cx + sx - 6, ey - 1, cx + sx + 6, ey - 1, fill=INK_DARK, width=2)
    elif mood == "invite" and not blink:                         # ojos grandes y brillantes, cejas arriba
        for sx in (-12, 12):
            c.create_oval(cx + sx - 5.5, ey - 6.5, cx + sx + 5.5, ey + 5.5, fill=INK_DARK, outline="")
            c.create_oval(cx + sx - 3, ey - 5, cx + sx + 0.5, ey - 1.5, fill="#ffffff", outline="")
            c.create_oval(cx + sx + 1.5, ey + 0.5, cx + sx + 3.5, ey + 2.5, fill="#ffffff", outline="")
            c.create_arc(cx + sx - 6, ey - 15, cx + sx + 6, ey - 7, start=30, extent=120, style="arc", outline=INK_DARK, width=2)
    elif mood == "sleepy":
        for sx in (-12, 12):
            c.create_arc(cx + sx - 5, ey - 3, cx + sx + 5, ey + 5, start=200, extent=140, style="arc",
                         outline=INK_DARK, width=2)
    elif happy:
        for sx in (-12, 12):
            c.create_arc(cx + sx - 5, ey - 4, cx + sx + 5, ey + 6, start=20, extent=140, style="arc",
                         outline=INK_DARK, width=2)
    elif blink:
        for sx in (-12, 12):
            c.create_line(cx + sx - 4, ey, cx + sx + 4, ey, fill=INK_DARK, width=2, capstyle="round")
    else:
        look = 1.6 * (((frame // 45) % 3) - 1) if fx else 0.0     # con animaciones extra, mira a los lados de vez en cuando
        for sx in (-12, 12):
            c.create_oval(cx + sx - 4 + look, ey - 5, cx + sx + 4 + look, ey + 5, fill=INK_DARK, outline="")
            c.create_oval(cx + sx - 2 + look, ey - 3, cx + sx + 0.5 + look, ey - 0.5, fill="#ffffff", outline="")
    if mood == "focus" and not blink:                            # cejas decididas
        c.create_line(cx - 17, ey - 10, cx - 8, ey - 10, fill=INK_DARK, width=2, capstyle="round")
        c.create_line(cx + 17, ey - 10, cx + 8, ey - 10, fill=INK_DARK, width=2, capstyle="round")
    c.create_oval(cx - 25, ey + 3, cx - 17, ey + 9, fill=CHEEK, outline="")
    c.create_oval(cx + 17, ey + 3, cx + 25, ey + 9, fill=CHEEK, outline="")
    if mood == "invite":                                         # sonrisa abierta
        c.create_arc(cx - 6, ey + 1, cx + 6, ey + 13, start=180, extent=180, style="chord", fill="#b5474f", outline=INK_DARK, width=2)
    elif mood == "party":
        c.create_oval(cx - 5, ey + 5, cx + 5, ey + 14, fill="#b5474f", outline=INK_DARK, width=1)
    elif mood == "wary":
        c.create_line(cx - 5, ey + 9, cx + 5, ey + 8, fill=INK_DARK, width=2, capstyle="round")
    elif mood == "sleepy":
        c.create_oval(cx - 2, ey + 7, cx + 2, ey + 11, fill=INK_DARK, outline="")
    else:
        c.create_arc(cx - 5, ey + 3, cx + 5, ey + 11, start=210, extent=120, style="arc", outline=INK_DARK, width=2)

    # accesorios según el ánimo
    if mood == "focus":                                          # libro sostenido frente a la cara: se ve su tapa trasera
        d = dy / 2
        cover = ui.PRIMARY
        edge = ui.mix(ui.PRIMARY, "#000000", 0.35)
        spine = ui.mix(ui.PRIMARY, "#000000", 0.22)
        c.create_rectangle(cx - 19, 66 + d, cx + 21, 69 + d, fill="#fffdf5", outline="#b9b3a0")      # canto de las páginas
        c.create_rectangle(cx - 22, 68 + d, cx + 22, 91 + d, fill=cover, outline=edge, width=2)       # tapa
        c.create_rectangle(cx - 22, 68 + d, cx - 16, 91 + d, fill=spine, outline=edge, width=1)       # lomo
        c.create_rectangle(cx - 9, 73 + d, cx + 15, 82 + d, fill="#fffdf5", outline="#b9b3a0")        # etiqueta del título
        c.create_line(cx - 6, 76 + d, cx + 12, 76 + d, fill="#a7a291", width=1)
        c.create_line(cx - 6, 79 + d, cx + 8, 79 + d, fill="#a7a291", width=1)
        c.create_oval(cx - 27, 77 + d, cx - 17, 88 + d, fill=BODY, outline=BODY_EDGE, width=2)       # manitas
        c.create_oval(cx + 17, 77 + d, cx + 27, 88 + d, fill=BODY, outline=BODY_EDGE, width=2)
    elif mood == "break":                                        # notas de música / calma
        c.create_text(cx + 38, 30 + 3 * math.sin(frame / 5.0), text="♪", fill=ui.MUTED, font=("TkDefaultFont", 13, "bold"))
    elif mood == "sleepy":
        c.create_text(cx + 34, 26 - (frame % 20) / 2.0, text="z", fill=ui.MUTED, font=("TkDefaultFont", 12, "bold"))
        c.create_text(cx + 42, 16 - (frame % 20) / 2.5, text="Z", fill=ui.MUTED, font=("TkDefaultFont", 9, "bold"))
    elif mood == "wary":                                         # gotita de sudor
        c.create_oval(cx + 28, 34 + dy + (frame % 12) / 3.0, cx + 35, 44 + dy + (frame % 12) / 3.0, fill="#9ed8ff",
                      outline="#5aa9de")
    elif mood == "invite":                                       # destellos de entusiasmo
        _star(c, cx - 36, 22 + 2 * math.sin(frame / 2.0), 4, STAR)
        _star(c, cx + 40, 26 + 2 * math.sin(frame / 2.0 + 1), 3, STAR)
    elif mood == "party":
        for k, (sx, sy) in enumerate(((-38, 20), (36, 14), (-30, 62), (40, 54))):
            _star(c, cx + sx, sy + 3 * math.sin(frame / 2.0 + k), 4 + (frame + k) % 3, STAR)
    if fx:
        draw_fx(c, mood, frame, level, poke, BODY, BODY_EDGE)




def _heart(c, x, y, r, color):
    c.create_oval(x - r, y - r * 0.9, x, y + r * 0.1, fill=color, outline="")
    c.create_oval(x, y - r * 0.9, x + r, y + r * 0.1, fill=color, outline="")
    c.create_polygon(x - r * 0.95, y - r * 0.2, x + r * 0.95, y - r * 0.2, x, y + r * 1.05, fill=color, outline="")


CONFETTI = ("#ff8fb1", "#ffd54a", "#7fd1ff", "#9be58f", "#c9a0ff")


def draw_fx(c, mood, frame, level, poke, body, edge):
    """Animaciones extra (opcionales) sin estado: todo depende solo de `frame`. Las partículas se achican al
    desvanecerse (no se usa transparencia, para que sirvan también en ventanas con color transparente)."""
    cx = SIZE / 2
    if level >= 1:                                               # una hojita se desprende del retoño de vez en cuando
        p = (frame % 70) / 70.0
        if p < 0.8:
            q = p / 0.8
            lx, ly = cx + 8 + 9 * math.sin(q * 7), 26 + q * 58
            r = 3.2 * (1 - 0.5 * q)
            c.create_oval(lx - r, ly - r * 0.6, lx + r, ly + r * 0.6, fill=PETAL if level >= 3 else LEAF, outline="")
    if poke > 0:                                                 # corazoncitos al acariciarlo
        for k in range(3):
            p = ((frame + k * 5) % 15) / 15.0
            _heart(c, cx + (-16, 2, 18)[k] + 3 * math.sin(p * 6), 40 - p * 30, 4.5 * (1 - 0.6 * p), PETAL)
        return
    if mood == "idle":
        for k, (sx, sy) in enumerate(((-40, 28), (42, 38), (-34, 70))):
            r = 4.0 * max(0.0, math.sin(frame / 7.0 + k * 2.1)) ** 2
            if r > 0.6:
                _star(c, cx + sx, sy, r, STAR)
    elif mood == "focus":                                        # ideas que suben
        for k, sx in enumerate((-36, 38, -2)):
            p = ((frame + k * 13) % 40) / 40.0
            _star(c, cx + sx + 3 * math.sin(p * 8), 48 - p * 38, 3.6 * (1 - p) + 0.5, STAR)
    elif mood == "break":                                        # notas flotando
        for k in range(2):
            p = ((frame + k * 11) % 24) / 24.0
            c.create_text(cx + 30 + k * 12 + 4 * math.sin(p * 6), 40 - p * 26, text="♪", fill="#8f95d6",
                          font=("TkDefaultFont", max(7, round(11 * (1 - 0.5 * p))), "bold"))
    elif mood == "sleepy":                                       # estrellitas de noche
        for k, (sx, sy) in enumerate(((-38, 24), (-30, 50), (40, 60))):
            r = 3.0 * max(0.0, math.sin(frame / 9.0 + k * 1.7)) ** 2
            if r > 0.5:
                _star(c, cx + sx, sy, r, "#bfc9ff")
    elif mood == "party":                                        # confeti que cae
        for k in range(10):
            x = cx + ((k * 37) % 90) - 45 + 2 * math.sin(frame / 3.0 + k)
            y = ((frame * 3 + k * 23) % 100) - 4
            c.create_rectangle(x - 1.8, y - 1.8, x + 1.8, y + 1.8, fill=CONFETTI[k % len(CONFETTI)], outline="")
    elif mood in ("hello", "invite"):                            # destellos junto a la mano que saluda
        for k in range(2):
            r = 3.4 * max(0.0, math.sin(frame / 2.5 + k * 2.4)) ** 2
            if r > 0.6:
                _star(c, cx + 44 + k * 4, 34 - k * 10, r, STAR)


def texts():
    """Mensajes por estado en el idioma actual (cadenas separadas por «|»)."""
    return {"idle": t("mascotaIdle"), "focus": t("mascotaFoco"), "break": t("mascotaDescanso"),
            "party": t("mascotaFiesta"), "wary": t("mascotaSospecha"), "sleepy": t("mascotaSueno"), "poke": t("mascotaToque"),
            "streak": t("mascotaRacha"), "invite": t("mascotaInvita"),
            "hello_m": t("mascotaSaludoM"), "hello_t": t("mascotaSaludoT"), "hello_n": t("mascotaSaludoN"),
            "hello_name": t("mascotaSaludoNombre"), "bye": t("mascotaDespedida"), "bye_name": t("mascotaDespedidaNombre")}


MIN_FONT, MAX_FONT, DEFAULT_FONT = 8, 22, 10


def clamp_font(pt):
    try:
        return max(MIN_FONT, min(MAX_FONT, int(pt)))
    except (TypeError, ValueError):
        return DEFAULT_FONT


def clamp_size(px):
    try:
        return max(MIN_PX, min(MAX_PX, int(px)))
    except (TypeError, ValueError):
        return DEFAULT_PX


def clamp_pos(x, y, w, h, screen_w, screen_h):
    """Mantiene la ventana dentro de la pantalla."""
    return max(0, min(int(x), max(0, screen_w - w))), max(0, min(int(y), max(0, screen_h - h)))


class Scaled:
    """Envuelve un canvas para dibujar en la cuadrícula de 96 a cualquier tamaño (coordenadas, grosores y fuentes)."""

    def __init__(self, canvas, px, tag=None):
        self.c, self.k, self.tag = canvas, px / float(SIZE), tag

    def delete(self, *a):
        self.c.delete(*a)

    def __getattr__(self, name):
        if not name.startswith("create_"):
            raise AttributeError(name)
        make, k, tag = getattr(self.c, name), self.k, self.tag

        def create(*args, **kw):
            args = [a * k if isinstance(a, (int, float)) else a for a in args]
            if "width" in kw:
                kw["width"] = max(1, round(kw["width"] * k))
            if "font" in kw and isinstance(kw["font"], tuple) and len(kw["font"]) > 1:
                kw["font"] = (kw["font"][0], max(6, round(kw["font"][1] * k))) + tuple(kw["font"][2:])
            if tag:
                kw["tags"] = tag
            return make(*args, **kw)
        return create


# --------------------------------------------------------------------------- estilo pixel art
PIXEL_GRID = 48              # el dibujo se rasteriza en 48x48 «píxeles» y se amplía sin suavizar
_GLYPHS = {"♪": ("..##.", "..#.#", "..#..", "..#..", "##...", "##..."),
           "z": ("###", "..#", ".#.", "#..", "###"),
           "Z": ("#####", "...#.", "..#..", ".#...", "#####")}


class PixelCanvas:
    """Imita los métodos `create_*` de un canvas pero dibuja en una imagen diminuta, sin suavizado: al ampliarla con
    «vecino más cercano» queda el aspecto de pixel art. Acepta los mismos dibujos que `draw`."""

    def __init__(self, bg, grid=PIXEL_GRID):
        from PIL import Image, ImageDraw
        self.n, self.k = grid, grid / float(SIZE)
        self.im = Image.new("RGB", (grid, grid), bg)
        self.d = ImageDraw.Draw(self.im)

    def _w(self, kw):
        return max(1, round(kw.get("width", 1) * self.k))

    def _box(self, x0, y0, x1, y1):
        k = self.k
        a, b = round(min(x0, x1) * k), round(min(y0, y1) * k)
        return [a, b, max(a, round(max(x0, x1) * k) - 1), max(b, round(max(y0, y1) * k) - 1)]

    def create_oval(self, x0, y0, x1, y1, fill="", outline="", **kw):
        self.d.ellipse(self._box(x0, y0, x1, y1), fill=fill or None, outline=outline or None, width=self._w(kw))

    def create_rectangle(self, x0, y0, x1, y1, fill="", outline="", **kw):
        self.d.rectangle(self._box(x0, y0, x1, y1), fill=fill or None, outline=outline or None, width=self._w(kw))

    def create_line(self, *pts, fill="#000000", **kw):
        self.d.line([round(v * self.k) for v in pts], fill=fill, width=self._w(kw))

    def create_polygon(self, *pts, fill="", outline="", **kw):
        self.d.polygon([round(v * self.k) for v in pts], fill=fill or None, outline=outline or None)

    def create_arc(self, x0, y0, x1, y1, start=0, extent=90, style="pieslice", fill="", outline="#000000", **kw):
        box, a0, a1 = self._box(x0, y0, x1, y1), -(start + extent), -start
        if style == "arc":
            self.d.arc(box, a0, a1, fill=outline, width=self._w(kw))
        elif style == "chord":
            self.d.chord(box, a0, a1, fill=fill or None, outline=outline or None, width=self._w(kw))
        else:
            self.d.pieslice(box, a0, a1, fill=fill or None, outline=outline or None, width=self._w(kw))

    def create_text(self, x, y, text="", fill="#000000", **kw):
        rows = _GLYPHS.get(text)
        if not rows:
            return
        px, py = round(x * self.k) - len(rows[0]) // 2, round(y * self.k) - len(rows) // 2
        for j, row in enumerate(rows):
            for i, ch in enumerate(row):
                if ch == "#":
                    self.d.point((px + i, py + j), fill=fill)

    def image(self, px):
        """Imagen PIL ampliada a `px` píxeles de lado (vecino más cercano)."""
        from PIL import Image
        self.last_img = self.im.resize((px, px), Image.NEAREST)
        return self.last_img

    def photo(self, px):
        """Imagen ampliada a `px` píxeles de lado (vecino más cercano) lista para un canvas de Tk."""
        from PIL import ImageTk
        return ImageTk.PhotoImage(self.image(px))


class SmoothCanvas(PixelCanvas):
    """Como `PixelCanvas`, pero dibuja `ss` veces más grande y reduce con filtro: bordes suaves (los óvalos y arcos de
    Tk no tienen suavizado, y a tamaños pequeños la mascota se veía «pixelada»)."""

    def __init__(self, px, ss=3):
        from PIL import Image, ImageDraw
        self.px, self.n = px, px * ss
        self.k = self.n / float(SIZE)
        self.im = Image.new("RGBA", (self.n, self.n), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def create_text(self, x, y, text="", fill="#000000", font=None, **kw):
        """♪ y z/Z como trazos vectoriales (no hay una fuente segura que traiga Pillow)."""
        size = (font[1] if font and len(font) > 1 else 11) / 11.0
        if text == "♪":
            u = size * 1.15
            self.create_oval(x - 3 * u, y + 1.2 * u, x + 1.2 * u, y + 4.8 * u, fill=fill, outline="")
            self.create_line(x + 0.9 * u, y + 3 * u, x + 0.9 * u, y - 5.5 * u, fill=fill, width=1.6 * u)
            self.create_line(x + 0.9 * u, y - 5.5 * u, x + 4.6 * u, y - 2.2 * u, fill=fill, width=1.6 * u)
        elif text in ("z", "Z"):
            u = size * (1.0 if text == "z" else 0.85)
            pts = (x - 3 * u, y - 3 * u, x + 3 * u, y - 3 * u, x - 3 * u, y + 3 * u, x + 3 * u, y + 3 * u)
            self.create_line(*pts, fill=fill, width=1.7 * u)

    def finish(self, mode="solid", bg="#ffffff", edge="#c9a77e"):
        """Imagen final del tamaño de la ventana. `solid`: sobre el color de fondo. `key` (Windows, color transparente):
        el contorno se mezcla con `edge` y lo casi transparente pasa a ser `bg`, para que no quede un halo claro.
        `rgba`: con transparencia real (macOS)."""
        from PIL import Image
        img = self.im.resize((self.px, self.px), Image.LANCZOS)
        if mode == "rgba":
            return img
        alpha = img.split()[3]
        if mode == "key":
            base = Image.new("RGB", img.size, edge)
            base.paste(img, mask=alpha)
            return Image.composite(base, Image.new("RGB", img.size, bg), alpha.point(lambda a: 255 if a >= 128 else 0))
        base = Image.new("RGB", img.size, bg)
        base.paste(img, mask=alpha)
        return base

    def image(self, mode="solid", bg="#ffffff", edge="#c9a77e"):
        self.last_img = self.finish(mode, bg, edge)
        return self.last_img

    def photo(self, mode="solid", bg="#ffffff", edge="#c9a77e"):
        from PIL import ImageTk
        return ImageTk.PhotoImage(self.image(mode, bg, edge))


def pixel_available():
    try:
        from PIL import Image, ImageDraw, ImageTk  # noqa: F401
        return True
    except Exception:
        return False


# --------------------------------------------------------------------------- ventana flotante
_LOCK = {"v": False, "at": 0.0, "busy": False}


def parse_lock_output(text):
    """Interpreta la salida de `cinnamon-screensaver-command -q`, `gnome-screensaver-command -q` o
    `loginctl show-session -p LockedHint`. Devuelve True/False, o None si no se entiende."""
    s = (text or "").strip().lower()
    if "lockedhint=yes" in s:
        return True
    if "lockedhint=no" in s:
        return False
    if "inactive" in s:
        return False
    if "active" in s:
        return True
    return None


def _poll_lock():
    import shutil
    import subprocess
    cmds = [["cinnamon-screensaver-command", "-q"], ["gnome-screensaver-command", "-q"]]
    sid = os.environ.get("XDG_SESSION_ID")
    if sid:
        cmds.append(["loginctl", "show-session", sid, "-p", "LockedHint"])
    try:
        for cmd in cmds:
            if not shutil.which(cmd[0]):
                continue
            try:
                out = subprocess.run(cmd, capture_output=True, text=True, timeout=2).stdout
            except Exception:
                continue
            res = parse_lock_output(out)
            if res is not None:
                _LOCK["v"] = res
                return
    finally:
        _LOCK["busy"] = False


def linux_locked():
    """Estado de bloqueo de sesión en Linux, refrescado cada ~2 s en un hilo (nunca bloquea la interfaz)."""
    now = time.time()
    if not _LOCK["busy"] and now - _LOCK["at"] > 2:
        import threading
        _LOCK["busy"], _LOCK["at"] = True, now
        threading.Thread(target=_poll_lock, daemon=True).start()
    return _LOCK["v"]


class MascotWindow:
    """Ventanita flotante con la mascota: sin bordes, arrastrable, redimensionable y (opcional) siempre al frente.

    Vive en la aplicación, no en el Panel: se ve aunque el Panel esté cerrado. Lee los ajustes cada par de segundos
    (`mascot`, `mascot_size`, `mascot_x/y`, `mascot_on_top`), así Ajustes y el menú de la bandeja solo escriben la
    configuración."""

    def __init__(self, root, get_state, get_cfg, save_cfg, get_texts, get_log, open_panel,
                 only_ui=False, quit_app=None, start_session=None):
        import tkinter as tk
        self.tk, self.root = tk, root
        # only_ui: la mascota es lo único a la vista (inicio automático «solo la mascota»): aparece aunque esté desactivada
        # en Ajustes, y su menú ofrece salir (no hay bandeja desde donde hacerlo).
        self.only_ui, self.quit_app, self.start_session = bool(only_ui), quit_app, start_session
        self._outbox, self._outbox_lock = [], threading.Lock()
        self.get_state, self.get_cfg, self.save_cfg = get_state, get_cfg, save_cfg
        self.get_texts, self.get_log, self.open_panel = get_texts, get_log, open_panel
        self.top = None
        self.cfg = {}
        self.streak = 0
        self.mood, self.estado, self.party_until = "idle", None, 0.0
        self.celebrate_seen = get_state()[1]
        self.message, self.message_at, self.bubble_until = "", 0.0, 0.0
        self.frame_no, self.poke_left, self.blink_until, self.next_blink = 0, 0, 0, 40
        self.mx = self.my = None            # esquina superior izquierda de la mascota (no de la ventana)
        self.size = DEFAULT_PX
        self.transparent = False
        self._shape = False                 # Linux: ventana recortada con la extensión Shape de X11 (fondo transparente)
        self._shape_key = None
        self._shape_cfg = True
        self._drag = None
        self._cfg_pos = (None, None)
        self._last_lift = 0.0
        self._retry_at = 0.0
        self._shown = False
        self._topmost = None
        self._draw_ms = 0.0
        self._costs, self._costing, self._plain_until = [], None, 0.0       # ver draw_cost y _use_image
        self.invite_until = 0.0
        self.hello_until = 0.0
        self._last_tick = time.time()
        self._last_mono = time.monotonic()
        self._anim_at = time.time()
        self._screen = None
        self._scr = None
        self._was_locked = False
        self._bad_win = 0
        self._bubble_t0 = 0.0
        self._bye_until = 0.0
        self._photo = None
        self._greeted = False
        self._font_pt = None
        self.bwin = None                    # ventana aparte del globo: así la mascota nunca cambia de tamaño
        self._bubble_on = False
        self._streak_at = 0.0
        self._tick()

    # -- ciclo de vida
    def _tick(self):
        try:
            self.cfg = self.get_cfg()
            now = time.time()
            mono = time.monotonic()
            if self.top is not None:
                why = self._needs_recreate(now, mono)
                if why:
                    print(f"[Focus Relay] mascota: se recrean las ventanas ({why})")
                    self._destroy()
                    self._retry_at = time.time() + 3            # se espera a que la pantalla termine de despertar
            self._last_tick, self._last_mono = now, mono
            if self.top is not None and not self._alive():      # otra parte de la app la cerró (p. ej. al cambiar de tema)
                self._destroy()
            self._flush_outbox()
            if self._enabled(self.cfg):
                if self.top is None and time.time() >= self._retry_at:
                    self._create()
                if self.top is not None:
                    self._sync()
            elif self.top is not None:
                self._destroy()
        except Exception as exc:
            print(f"[Focus Relay] mascota: {exc}")
        self.root.after(1000, self._tick)

    def _enabled(self, cfg):
        return self.only_ui or bool((cfg or {}).get("mascot", True))

    def tell(self, text):
        """Dice algo en un globo aunque los textos estén apagados (lo usa la app para avisos cuando no hay bandeja ni
        notificaciones del sistema). Se puede llamar desde cualquier hilo: el globo se muestra en el próximo ciclo."""
        if text:
            with self._outbox_lock:
                self._outbox = (self._outbox + [str(text)])[-3:]

    def _flush_outbox(self):
        with self._outbox_lock:
            texts, self._outbox = self._outbox, []
        if texts and self.top is not None:
            self.message = texts[-1]
            self._show_bubble(texts[-1], force=True)

    def _needs_recreate(self, now, mono):
        """Motivos para reconstruir las ventanas: suspensión/hibernación (también la «espera moderna», en la que la app
        sigue corriendo y no hay saltos de reloj), bloqueo de sesión, cambio de pantallas o animación detenida."""
        gap = now - self._last_tick
        if sys.platform.startswith("linux") and bool(self.cfg.get("mascot_shape", True)) != self._shape_cfg:
            return "cambió el ajuste de fondo transparente"
        if gap > RESUME_GAP:
            return f"reloj saltó {int(gap)} s"
        if gap - (mono - self._last_mono) > 10:                 # el reloj monotónico no cuenta el tiempo dormido
            return "el equipo estuvo suspendido"
        locked = self._session_locked()
        was, self._was_locked = self._was_locked, locked
        if was and not locked:
            return "se desbloqueó la sesión"
        screen = self._screen_sig()
        old, self._screen = self._screen, screen
        if old is not None and screen != old:
            return f"cambió la pantalla {old} -> {screen}"
        if now - self._anim_at > ANIM_STALE and not locked:
            return "la animación se detuvo"
        return None

    def _screen_sig(self):
        try:
            if sys.platform.startswith("win"):
                import ctypes
                gm = ctypes.windll.user32.GetSystemMetrics
                return (gm(76), gm(77), gm(78), gm(79), gm(80))    # origen y tamaño del escritorio virtual + monitores
            return (self.top.winfo_screenwidth(), self.top.winfo_screenheight())
        except Exception:
            return self._screen

    @staticmethod
    def _session_locked():
        """Windows: con la pantalla de bloqueo / inicio de sesión activa no se puede abrir el escritorio de entrada.
        Linux: se consulta (en segundo plano) al protector de pantalla del escritorio (Cinnamon/GNOME) o a logind."""
        if sys.platform.startswith("linux"):
            return linux_locked()
        if not sys.platform.startswith("win"):
            return False
        try:
            import ctypes
            u = ctypes.windll.user32
            h = u.OpenInputDesktop(0, False, 0x0100)           # DESKTOP_SWITCHDESKTOP
            if not h:
                return True
            u.CloseDesktop(h)
            return False
        except Exception:
            return False

    def _real_visible(self, win):
        """Windows: ¿la ventana está realmente visible (no solo «mapeada» para Tk)? En otros sistemas, siempre True."""
        if not sys.platform.startswith("win"):
            return True
        try:
            import ctypes
            hwnd = int(win.wm_frame(), 16) or win.winfo_id()
            return bool(ctypes.windll.user32.IsWindowVisible(hwnd))
        except Exception:
            return True

    def _alive(self):
        try:
            return bool(self.top.winfo_exists()) and bool(self.bwin.winfo_exists())
        except self.tk.TclError:
            return False

    def _create(self):
        tk = self.tk
        top = tk.Toplevel(self.root)
        self.top = top
        try:
            top.withdraw()                                    # se muestra ya colocada, sin parpadear en la esquina (0, 0)
            top.overrideredirect(True)
            top.title("Focus Relay")
            self.transparent = False
            self._shape, self._shape_key = False, None
            self._shape_cfg = bool((self.cfg or {}).get("mascot_shape", True))
            bg = ui.CANVAS
            try:
                if sys.platform.startswith("win"):
                    top.attributes("-transparentcolor", KEY_COLOR)
                    bg, self.transparent = KEY_COLOR, True
                elif sys.platform == "darwin":
                    top.attributes("-transparent", True)
                    bg, self.transparent = "systemTransparent", True
                elif sys.platform.startswith("linux") and self._shape_cfg and pixel_available() and xshape.available():
                    bg, self.transparent, self._shape = KEY_COLOR, True, True    # se recorta la ventana (ver _apply_shape)
            except tk.TclError:
                bg, self.transparent, self._shape = ui.CANVAS, False, False
            top.configure(bg=bg)
            self.frame = tk.Frame(top, bg=bg)
            self.frame.pack()
            self._font_pt = None                              # el globo nuevo no tiene aún la letra elegida
            self._make_bubble()
            self.canvas = tk.Canvas(self.frame, width=DEFAULT_PX, height=DEFAULT_PX, highlightthickness=0, bd=0,
                                    bg=bg, cursor="fleur")
            self.canvas.pack(side="bottom")
            self.bg = bg
            self._fill = self._cbg = None
            self._nobg = False
            if self._shape:
                self._set_fill(shape_fill(self.cfg.get("mascot_color", DEFAULT_PALETTE)))
            self._bind_drag(self.canvas)
        except Exception as exc:                              # no dejar una ventana a medias (se vería como un cuadro vacío)
            print(f"[Focus Relay] mascota: no se pudo crear la ventana: {exc}")
            self._destroy()
            self._retry_at = time.time() + 30
            return
        self.size = 0
        self._anim_at = time.time()
        self._bad_win = 0
        self._geom = None
        self._bgeom = None
        self.mx = self.my = None
        self._shown = False
        self._topmost = None
        self._bubble_on = False
        if not self._greeted:                            # al abrir la app, Brote saluda (una sola vez por sesión de la app)
            self._greeted = True
            self._greet()
        else:
            self._say(self.mood)
        self._anim()

    def _bind_drag(self, w):
        w.bind("<ButtonPress-1>", self._press)
        w.bind("<B1-Motion>", self._motion)
        w.bind("<ButtonRelease-1>", self._release)
        w.bind("<Double-Button-1>", self._double)
        w.bind("<Button-3>", self._menu)
        w.bind("<Button-2>", self._menu)
        w.bind("<MouseWheel>", self._wheel)
        w.bind("<Button-4>", lambda e: self._resize(+8))
        w.bind("<Button-5>", lambda e: self._resize(-8))

    def _make_bubble(self):
        """Crea la ventana del globo (sin mostrarla) y descarta la anterior. Se hace una ventana nueva cada vez que el
        globo aparece: así, aunque el sistema haya dejado inservible la anterior (suspensión, bloqueo de sesión), el
        texto siguiente siempre sale en una ventana recién creada."""
        tk = self.tk
        old = self.bwin
        bwin = tk.Toplevel(self.root)
        bwin.withdraw()
        bwin.overrideredirect(True)
        label = tk.Label(bwin, text="", bg=ui.SURFACE, fg=ui.INK, font=ui.F("small"), justify="left",
                         wraplength=230, padx=10, pady=6, bd=1, relief="solid")
        label.pack()
        self._bind_drag(label)
        self.bwin, self.bubble = bwin, label
        self._bgeom = None
        if self._font_pt:
            label.configure(font=(ui.F("small")[0], self._font_pt), wraplength=int(self._font_pt * 24))
        if self._topmost is not None:
            try:
                bwin.attributes("-topmost", self._topmost)
            except tk.TclError:
                pass
        if old is not None:
            try:
                old.destroy()
            except tk.TclError:
                pass

    def _destroy(self):
        for w in (self.bwin, self.top):
            if w is not None:
                try:
                    w.destroy()
                except self.tk.TclError:
                    pass
        self.top = self.bwin = None
        self._shown = False
        self._bubble_on = False
        self._shape_key = None

    def _shape_split(self, img, fill):
        """De la imagen (fondo = color llave) saca la silueta (máscara de 1 bit) y devuelve también la imagen con lo
        transparente relleno de `fill` en lugar del color llave casi negro."""
        from PIL import Image, ImageChops
        mask = (ImageChops.difference(img, Image.new("RGB", img.size, KEY_COLOR)).convert("L")
                .point(lambda v: 255 if v else 0).convert("1"))
        return mask, Image.composite(img, Image.new("RGB", img.size, fill), mask)

    def _set_fill(self, fill):
        """Color de fondo de la ventana recortada (ver `shape_fill`)."""
        if fill == self._fill:
            return
        self._fill = self._cbg = fill
        self._nobg = False
        try:
            for w in (self.top, self.frame, self.canvas):
                w.configure(bg=fill)
        except self.tk.TclError:
            pass

    def _apply_shape(self, mask):
        """Linux: recorta la ventana con la silueta de la mascota (lo transparente deja de dibujarse y los clics lo
        atraviesan). Se aplica cuando cambia la silueta o la ventana acaba de mostrarse (Tk le crea entonces su marco);
        el mismo recorte no se reenvía (cada envío hace que X11 repinte toda la zona) salvo muy de vez en cuando por si
        el sistema lo perdió. Antes se deja que Tk pinte el cuadro nuevo: si el recorte cambiara primero, la zona recién
        descubierta mostraría un instante el cuadro anterior. Si falla, se vuelve al fondo sólido de siempre."""
        data = mask.tobytes()
        now = time.time()
        key = (data, self._shown)
        boost = self._shape_boost > 0                              # justo tras mostrarla: Tk crea su marco, se reaplica
        if key == self._shape_key and now - self._shape_at < SHAPE_REFRESH_S and not boost:
            return
        if boost:
            self._shape_boost -= 1
        try:
            self.top.update_idletasks()                            # Tk pinta el cuadro nuevo y envía sus peticiones: la
        except self.tk.TclError:                                   # ventana ya existe en el servidor para nuestra otra conexión
            return
        if xshape.set_mask(self.top.winfo_id(), mask):
            self._shape_key, self._shape_at = key, now
            if (boost or not self._nobg) and self.top.winfo_viewable():    # sin fondo propio: la zona recién descubierta
                try:                                                       # no se pinta con un color mientras Tk la repinta
                    self._nobg = xshape.no_background([self.top.winfo_id(), self.frame.winfo_id(),
                                                       self.canvas.winfo_id()])
                except self.tk.TclError:
                    pass
        else:
            self._disable_shape("no se pudo recortar la ventana")

    _shape_at = 0.0
    _shape_boost = 0
    _last_mask = None
    _prev_img = None
    _fill = None
    _cbg = None
    _nobg = False

    def _reshape(self, before_show=False):
        """Al mostrar la ventana: la recorta antes de mapearla (así no aparece un cuadro entero) y de nuevo ya mostrada,
        con su marco creado (y unos cuadros más, por si Tk tarda)."""
        mask = self._last_mask
        if not self._shape or mask is None:
            return
        if before_show:
            if mask.size == (self.size, self.size):                 # la silueta es de otro tamaño: espera al cuadro siguiente
                self._apply_shape(mask)
            return
        self._shape_boost = 6
        self._apply_shape(mask)

    def _disable_shape(self, why):
        """Vuelve al fondo sólido (sin transparencia) en esta ventana."""
        print(f"[Focus Relay] mascota: sin fondo transparente ({why})")
        try:
            xshape.clear(self.top.winfo_id())
        except Exception:
            pass
        self._shape, self.transparent, self.bg = False, False, ui.CANVAS
        self._shape_key = None
        self._fill = self._cbg = None
        self._prev_img = None
        try:
            self.top.configure(bg=ui.CANVAS)
            self.frame.configure(bg=ui.CANVAS)
            self.canvas.configure(bg=ui.CANVAS)
        except self.tk.TclError:
            pass

    def _sync(self):
        """Aplica ajustes (tamaño, posición, al frente) y el estado del temporizador."""
        cfg = self.cfg
        size = clamp_size(cfg.get("mascot_size", DEFAULT_PX))
        pos = (cfg.get("mascot_x"), cfg.get("mascot_y"))
        if size != self.size:                    # el tamaño va primero: _place() depende de él
            self.size = size
            self.canvas.configure(width=size, height=size)
            self._geom = None
        sw, sh = self.top.winfo_screenwidth(), self.top.winfo_screenheight()
        if sw < 400 or sh < 300:                 # pantalla en transición (p. ej. recién despertado de la suspensión)
            return
        if self._scr != (sw, sh):                # cambió el tamaño de pantalla: se recalcula desde lo guardado, no desde lo ya recortado
            self._scr = (sw, sh)
            if self._drag is None:
                self.mx = None
        if self.mx is None or (self._drag is None and pos != self._cfg_pos):      # primera vez o posición cambiada en Ajustes
            x, y = pos if None not in pos else (sw - size - 40, sh - size - 110)
            self.mx, self.my = clamp_pos(x, y, size, size, sw, sh)
            self._cfg_pos = pos
            self._geom = None
        fpt = clamp_font(cfg.get("mascot_font", DEFAULT_FONT))
        if fpt != self._font_pt:                  # tamaño de la letra del globo
            self._font_pt = fpt
            self.bubble.configure(font=(ui.F("small")[0], fpt), wraplength=int(fpt * 24))
            self._bgeom = None
        self._place()
        on_top = bool(cfg.get("mascot_on_top", True))
        if on_top != self._topmost:
            self._topmost = on_top
            self.top.attributes("-topmost", on_top)
            self.bwin.attributes("-topmost", on_top)
        now = time.time()
        if not self._shown:
            self._shown = True
            self._reshape(before_show=True)
            self.top.deiconify()
            self._reshape()
        if self._shown and not self.top.winfo_viewable():          # el sistema la ocultó (escritorio, cambio de ventanas…)
            self._reshape(before_show=True)
            self.top.deiconify()
            self._geom = None
            self._place()
            self._reshape()
        if self._shown and not self._real_visible(self.top):       # Tk cree que se ve, pero el sistema la ocultó
            self._bad_win += 1
            self._dbg("la mascota no era visible para el sistema; se vuelve a mostrar", always=True)
            self.top.withdraw()
            self.top.deiconify()
            self._geom = None
            self._place()
            if self._bad_win >= 3:                                 # no se arregla remapeándola: se reconstruye
                self._bad_win = 0
                print("[Focus Relay] mascota: se recrean las ventanas (invisible para el sistema)")
                self._destroy()
                return
        else:
            self._bad_win = 0
        self._ensure_bubble_visible()
        if on_top and sys.platform.startswith("win") and now - self._last_lift > 5:
            # Otras ventanas «al frente» (video a pantalla completa, administrador de tareas) pueden quitarle el puesto.
            self._last_lift = now
            self.top.attributes("-topmost", True)
            self.top.lift()
            if self._bubble_on:
                self.bwin.attributes("-topmost", True)
                self.bwin.lift()
        if on_top and not sys.platform.startswith(("win", "darwin")) and now - self._last_lift > 1:
            # En X11 una ventana sin bordes queda tapada en cuanto otra se levanta: se vuelve a subir cada segundo.
            self._last_lift = now
            self.top.lift()
            if self._bubble_on:
                self.bwin.lift()
        estado, celebrate = self.get_state()
        self.estado = estado
        if celebrate != self.celebrate_seen:
            self.celebrate_seen = celebrate
            self.party_until = now + PARTY_SECONDS
            self._say("party")
        if now < self._bye_until:
            return                                                    # despidiéndose: nada cambia el mensaje
        mood = mood_for(estado, self.party_until, wary=is_wary(now))
        if mood != self.mood:
            self.mood = mood
            self._say(mood)
        elif now - self.message_at > MESSAGE_SECONDS:
            self._say(mood)
        if now - self._streak_at > 60:
            self._streak_at = now
            self._load_streak()

    def _load_streak(self):
        import threading

        def work():
            try:
                self.streak = int(self.get_log() or 0)
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    # -- mensajes
    def say_goodbye(self):
        """Despedida al cerrar la app: saluda con la mano y (si el texto está activo) se despide. Devuelve los segundos
        que conviene esperar antes de cerrar (0 si la mascota no está visible o la opción está apagada)."""
        try:
            cfg = self.get_cfg()
            if self.top is None or not self._enabled(cfg) or not cfg.get("mascot_bye", True):
                return 0.0
            self._bye_until = time.time() + BYE_SECONDS
            self.party_until = 0.0
            text = pick(farewell_pool(self.get_texts(), cfg.get("user_name", "")))
            if text:
                self.message = text
                self._show_bubble(text)
            return BYE_SECONDS
        except Exception as exc:
            print(f"[Focus Relay] mascota: {exc}")
            return 0.0

    def _greet(self):
        pool = greeting_pool(self.get_texts(), (self.cfg or {}).get("user_name", ""))
        text = pick(pool)
        if not text:
            self._say(self.mood)
            return
        self.message = text
        self.hello_until = time.time() + bubble_seconds(text)
        self._show_bubble(text)

    def _say(self, mood):
        pool = message_pool(mood, self.get_texts(), (self.cfg or {}).get("phrases", []), self.streak)
        if mood == "idle" and random.random() < INVITE_CHANCE:       # a veces, en reposo, propone empezar una sesión
            invite = message_pool("invite", self.get_texts())
            if invite:
                choice = pick(invite, self.message)
                pool = [choice]
                self.invite_until = time.time() + bubble_seconds(choice)
        self.message = pick(pool, self.message) or self.message
        self._show_bubble(self.message)

    def _show_bubble(self, text, force=False):
        now = time.time()
        self.message_at = now
        if not text or not (force or (self.cfg or {}).get("mascot_text", True)):
            return
        was_on = self._bubble_on
        if not was_on and self.bwin is not None and self.mx is not None and self.size:
            try:
                self._make_bubble()                          # ventana nueva en cada aparición (ver _make_bubble)
            except self.tk.TclError as exc:
                self._dbg(f"no se pudo renovar el globo: {exc}", always=True)
        self.bubble.configure(text=text)
        self.bubble_until = now + bubble_seconds(text)
        if not was_on:
            self._bubble_t0 = time.time()
        self._bubble_on = True
        self._place()                                    # se coloca antes de mostrarla
        if not was_on and self.bwin is not None and self.mx is not None and self.size:
            self.bwin.withdraw()                         # al mostrarla se vuelve a mapear siempre: tras suspender, el
            self.bwin.deiconify()                        # sistema puede dar por «visible» una ventana que ya no se ve
        self._ensure_bubble_visible()

    def _dbg(self, msg, always=False):
        """Pistas para diagnosticar fallos del globo: salen por consola (siempre las autorreparaciones; el resto con
        FOCUS_RELAY_DEBUG=1)."""
        if always or os.environ.get("FOCUS_RELAY_DEBUG") == "1":
            print(f"[Focus Relay] mascota: {msg}")

    def _ensure_bubble_visible(self):
        """Si el globo debería verse pero no se ve (ventana oculta, movida o tapada por el sistema), lo repara."""
        if not self._bubble_on or self.bwin is None or self.mx is None or not self.size:
            return
        try:
            if not self.bwin.winfo_viewable():
                self._dbg("el globo estaba oculto por el sistema; se vuelve a mostrar",
                          always=time.time() - self._bubble_t0 > 1.5)
                self.bwin.withdraw()
                self.bwin.deiconify()
            elif self._bgeom and "+" in self._bgeom and time.time() - self._bubble_t0 > 1.5:
                ex, ey = (int(v) for v in self._bgeom.lstrip("+").split("+"))
                if abs(self.bwin.winfo_rootx() - ex) > 4 or abs(self.bwin.winfo_rooty() - ey) > 4:
                    self._dbg("el globo estaba fuera de su sitio; se recoloca", always=True)
                    self._bgeom = None
                    self._place()
            if (self.cfg or {}).get("mascot_on_top", True):
                self.bwin.attributes("-topmost", True)       # tras ocultar/mostrar, Windows puede perder el «al frente»
                self.bwin.lift()
        except (self.tk.TclError, ValueError):
            pass

    def _hide_bubble(self, reason="expiró"):
        if self._bubble_on:
            self._dbg(f"globo oculto ({reason})")
            self._bubble_on = False
            self.bwin.withdraw()

    # -- geometría
    def _place(self):
        """La ventana de la mascota tiene tamaño fijo; el globo es otra ventana pegada encima (o debajo si no cabe)."""
        if self.top is None or self.mx is None or not self.size:
            return
        sw, sh = self.top.winfo_screenwidth(), self.top.winfo_screenheight()
        size = self.size
        x, y = clamp_pos(self.mx, self.my, size, size, sw, sh)
        geom = f"{size}x{size}+{x}+{y}"
        if geom != self._geom:
            self._geom = geom
            self.top.geometry(geom)
        if self._bubble_on and self.bwin is not None:
            self.bwin.update_idletasks()
            bw, bh = self.bwin.winfo_reqwidth(), self.bwin.winfo_reqheight()
            right = x + size / 2 > sw / 2                # en la mitad derecha el globo se alinea al borde derecho
            bx = x + size - bw if right else x
            by = y - bh - 2
            if by < 0:                                   # sin espacio arriba: va debajo
                by = y + size + 2
            bx, by = clamp_pos(bx, by, bw, bh, sw, sh)
            geom = f"+{bx}+{by}"
            if geom != self._bgeom:
                self._bgeom = geom
                self.bwin.geometry(geom)
                self.bwin.update_idletasks()             # que el sistema la reciba ya colocada: si no, la primera vez
                                                         # aparece un instante en la esquina (0, 0) antes de moverse

    @staticmethod
    def _photo_of(img):
        from PIL import ImageTk
        return ImageTk.PhotoImage(img)

    # -- animación
    def _use_image(self):
        """¿Este cuadro se dibuja con imagen (suavizado, fondo transparente)? Sí, salvo que falte Pillow o que dibujar
        con imagen sea lento de forma sostenida en este equipo (ver `_note_cost`): entonces se pasa al dibujo vectorial
        un buen rato, no de a un cuadro (cada cambio de modo se nota: recuadro opaco, bordes sin suavizar)."""
        if not pixel_available():
            return False
        return bool(self.cfg.get("mascot_pixel")) or time.time() >= self._plain_until

    def _note_cost(self, with_image, ms):
        """Registra lo que tardó un cuadro y actualiza la estimación (`draw_cost`). Lo medido en un modo de dibujo no
        sirve para el otro, así que al cambiar se empieza de cero."""
        if with_image != self._costing:
            self._costing, self._costs = with_image, []
        self._costs = (self._costs + [max(0.0, ms)])[-DRAW_WINDOW:]
        self._draw_ms = draw_cost(self._costs)
        if with_image and not self.cfg.get("mascot_pixel") and self._draw_ms >= SLOW_DRAW_MS:
            self._plain_until = time.time() + SLOW_HOLD_S
            self._dbg(f"dibujar con imagen tarda {self._draw_ms:.0f} ms por cuadro: se usa el dibujo vectorial", always=True)

    def _anim(self):
        if self.top is None:
            return
        started = time.perf_counter()
        self._anim_at = time.time()
        mood_now = mood_for(self.estado, self.party_until, wary=is_wary())
        if time.time() < self._bye_until:                                          # despedida al cerrar la app
            mood_now = "hello"
        elif mood_now in ("idle", "break") and time.time() < self.hello_until:        # saludo de bienvenida
            mood_now = "hello"
        elif mood_now == "idle" and time.time() < self.invite_until:         # cara de «¿empezamos?» mientras dura la invitación
            mood_now = "invite"
        delay = anim_delay(mood_now, self.poke_left, bool((self.cfg or {}).get("eco_mode")), self._draw_ms)
        try:
            self.frame_no += max(1, round(delay / 120.0))           # la animación conserva su ritmo aunque haya menos cuadros
            if self.frame_no >= self.next_blink:
                self.blink_until = self.frame_no + 2
                self.next_blink = self.frame_no + random.randint(28, 60)
            if self.poke_left > 0:
                self.poke_left = max(0, self.poke_left - max(1, round(delay / 120.0)))
            if time.time() > self.bubble_until:
                self._hide_bubble()
            elif not (self.cfg or {}).get("mascot_text", True):
                self._hide_bubble("texto desactivado")
            level = growth_level(self.streak)
            pil_ok = self._use_image()                              # se decide una vez por cuadro (ver _use_image)
            plain = self._shape and not pil_ok                     # sin imagen no hay silueta que recortar: fondo sólido
            if plain and self._shape_key is not None:
                xshape.clear(self.top.winfo_id())
                self._shape_key = None
            shadow = "#b9b9c4" if (self.transparent and not plain) else None
            c = self.canvas
            palette = self.cfg.get("mascot_color", DEFAULT_PALETTE)
            if self._shape:
                self._set_fill(shape_fill(palette))                # (cambia si se elige otro color de mascota)
            cbg = ui.CANVAS if plain else (self._fill if self._shape else self.bg)
            if cbg != self._cbg:                                   # solo si cambia: cada configure() le devuelve a la
                self._cbg = cbg                                    # ventana su fondo y la hace repintarse entera
                self._nobg = False
                c.configure(bg=cbg)
            # Doble búfer: se dibuja el cuadro nuevo y recién entonces se borra el anterior (así no parpadea).
            fx = bool(self.cfg.get("mascot_fx")) and not self.cfg.get("eco_mode")
            draw = drawer_for(self.cfg.get("mascot_kind"))
            blink = self.frame_no < self.blink_until
            photo = None
            side = self.size or DEFAULT_PX
            shape_ms = 0.0
            if pil_ok:
                if self.cfg.get("mascot_pixel"):                   # pixel art: sin suavizado, ampliado «a vecino más cercano»
                    px = PixelCanvas(self.bg)
                    draw(px, mood_now, self.frame_no, level, blink=blink, poke=self.poke_left, shadow=shadow,
                         palette=palette, fx=fx)
                    img = px.image(side)
                else:                                              # normal: con suavizado (dibujo ampliado y reducido)
                    px = SmoothCanvas(side, 2 if self._draw_ms > SMOOTH_LOW_MS else 3)
                    draw(px, mood_now, self.frame_no, level, blink=blink, poke=self.poke_left, shadow=shadow,
                         palette=palette, fx=fx)
                    mode = ("key" if sys.platform.startswith("win") or self._shape else "rgba") if self.transparent \
                        else "solid"
                    img = px.image(mode, self.bg, palette_for(palette)[1])
                mask = None
                if self._shape:                                    # silueta aparte; lo recortado se rellena discretamente
                    mask, img = self._shape_split(img, self._fill)
                    self._last_mask = mask
                    prev, self._prev_img = self._prev_img, img
                    if prev is not None and prev.size == img.size:
                        # Lo que se pinta es el cuadro nuevo sobre el anterior: entre pintar y recortar (o si un compositor
                        # muestra el recorte viejo con el contenido nuevo) nunca queda a la vista el relleno: la zona que
                        # aún no se recorta sigue con los píxeles del cuadro anterior.
                        img = _composite(img, prev, mask)
                photo = self._photo_of(img)
                c.create_image(0, 0, anchor="nw", image=photo, tags="new")
                if mask is not None:
                    t_shape = time.perf_counter()
                    self._apply_shape(mask)                        # después de pintar (ver _apply_shape)
                    shape_ms = (time.perf_counter() - t_shape) * 1000.0    # (ahí Tk atiende lo pendiente de TODAS las ventanas)
            else:
                draw(Scaled(c, side, tag="new"), mood_now, self.frame_no, level, blink=blink,
                     poke=self.poke_left, shadow=shadow, palette=palette, fx=fx)
            c.delete("old")
            c.addtag_withtag("old", "new")
            c.dtag("new", "new")
            self._photo = photo                                   # Tk no conserva la imagen: hay que mantener la referencia
            self._note_cost(pil_ok, (time.perf_counter() - started) * 1000.0 - shape_ms)
        except self.tk.TclError:
            self._destroy()                                       # la ventana se cerró: se libera y _tick la recreará
            return
        except Exception as exc:                                  # un error de dibujo no debe congelar a la mascota
            print(f"[Focus Relay] mascota: {exc}")
        try:
            self.top.after(delay, self._anim)
        except self.tk.TclError:
            self._destroy()

    # -- interacción
    def _press(self, e):
        self._drag = {"x": e.x_root, "y": e.y_root, "mx": self.mx, "my": self.my, "moved": False}

    def _motion(self, e):
        d = self._drag
        if not d:
            return
        dx, dy = e.x_root - d["x"], e.y_root - d["y"]
        if not d["moved"] and abs(dx) + abs(dy) < 8:
            return
        d["moved"] = True
        sw, sh = self.top.winfo_screenwidth(), self.top.winfo_screenheight()
        self.mx, self.my = clamp_pos(d["mx"] + dx, d["my"] + dy, self.size, self.size, sw, sh)
        self._place()

    def _double(self, _e=None):
        """Doble clic / doble toque: abre el Panel."""
        self._drag = None
        try:
            self.open_panel()
        except Exception as exc:
            print(f"[Focus Relay] mascota: {exc}")

    def _release(self, e):
        d, self._drag = self._drag, None
        if not d:
            return
        if d["moved"]:
            self._cfg_pos = (int(self.mx), int(self.my))
            self.save_cfg(mascot_x=int(self.mx), mascot_y=int(self.my))
        else:
            self.poke_left = 14
            self._say("poke")

    def _wheel(self, e):
        self._resize(+8 if e.delta > 0 else -8)

    def _resize(self, delta):
        size = clamp_size(self.size + delta)
        if size != self.size:
            self.save_cfg(mascot_size=size)
            self.cfg["mascot_size"] = size

    def _session_running(self):
        try:
            est = self.get_state()[0]
        except Exception:
            return True                                       # sin saberlo, mejor no ofrecer iniciar otra
        return bool(est and est.get("ejecutando"))

    def _quick_menu(self, menu):
        """Submenú «Iniciar sesión»: solo cuando no hay una en marcha."""
        import quickstart
        sub = self.tk.Menu(menu, tearoff=0)
        for item in quickstart.choices(self.cfg):
            if item is None:
                sub.add_separator()
                continue
            kind, minutes = item
            label = (t("durPomodoro") if kind == "pomodoro" else t("iniciarCronometro") if kind == "stopwatch"
                     else t("iniciarTemporizadorMin", m=minutes))
            sub.add_command(label=label, command=lambda k=kind, m=minutes: self.start_session(k, m))
        menu.add_cascade(label=t("trayIniciar"), menu=sub)

    def _menu(self, e):
        tk = self.tk
        menu = tk.Menu(self.top, tearoff=0)
        if self.start_session and not self._session_running():
            self._quick_menu(menu)
        menu.add_command(label=t("trayAbrir"), command=self.open_panel)
        menu.add_separator()
        for key, px in (("mascotaTamPeq", 72), ("mascotaTamMed", 110), ("mascotaTamGra", 160), ("mascotaTamEnorme", 220)):
            label = ("● " if abs(self.size - px) < 12 else "   ") + t(key)
            menu.add_command(label=label, command=lambda px=px: self._set_size(px))
        menu.add_separator()
        on_top = bool(self.cfg.get("mascot_on_top", True))
        menu.add_command(label=("✓ " if on_top else "   ") + t("mascotaAlFrente"),
                         command=lambda: self.save_cfg(mascot_on_top=not on_top))
        if self.only_ui and self.quit_app:                    # sin bandeja, la mascota es la única forma de salir
            menu.add_command(label=t("mascotaSalir"), command=self.quit_app)
        elif not self.only_ui:
            menu.add_command(label=t("mascotaOcultar"), command=lambda: self.save_cfg(mascot=False))
        try:
            menu.tk_popup(e.x_root, e.y_root)
        finally:
            menu.grab_release()

    def _set_size(self, px):
        self.save_cfg(mascot_size=px)
        self.cfg["mascot_size"] = px
