"""«Volta», la tercera mascota de Focus Relay: un enchufe simpático con carita, dos puntas que se encienden, un cable
con cola que se menea y un medidor de carga que se llena con tu racha.

Es un personaje original (el cuerpo es un enchufe redondeado con brazos y pies, no se parece a ninguna mascota
conocida) y el más colorido: puntas metálicas con la punta encendida, un arco eléctrico celeste entre ellas, cable
rosa con hilos de cobre y un medidor de cuatro tramos de colores. Se dibuja con formas simples sobre la misma cuadrícula
de 96 que los otros personajes (`mascot.SIZE`), con las mismas llamadas `create_*`.

`draw(c, mood, frame, level, blink, poke, shadow, colors, fx)`: `colors` es (cuerpo, borde, brillo, mejilla) como en
`mascot.PALETTES`; solo el cuerpo cambia con la paleta, los demás colores son fijos. `level` (0–3) crece con la racha:
medidor más lleno (1 a 4 tramos), arco eléctrico entre las puntas (1+, cada vez más seguido), aureola (2) y descargas
a los lados (3). Sin estado: todo depende de `frame`."""
import math

import ui

INK = "#3b2f2f"
METAL, METAL_EDGE = "#e6ebf4", "#8794ad"                              # las puntas del enchufe
GLOW, GLOW_HOT, GLOW_EDGE = "#ffd23f", "#fffbd0", "#f08a00"           # el extremo encendido de las puntas
GLOW_DIM, GLOW_DIM_EDGE = "#cfc9ac", "#a39c7e"                        # apagado (somnoliento)
ARC, ARC_CORE = "#4fd8ff", "#ffffff"                                  # el arco eléctrico
CABLE, CABLE_EDGE, COPPER = "#ff5d8f", "#c93a6b", "#ff9e3d"
CAP, CAP_EDGE = "#d9dfec", "#8794ad"                                  # la tapa metálica de donde salen las puntas
BAND, BAND_EDGE = "#4f7cff", "#2f4fd0"                                # la base azul (el «agarre» del enchufe)
SLOT, SLOT_OFF = "#1f2742", "#46506f"                                 # caja del medidor y tramo apagado
METER = ("#ff6b57", "#ffb02e", "#ffe14a", "#5fe08a")                  # de rojo a verde: cuatro tramos
SPARK = "#ffd54a"
CONFETTI = ("#ff8fb1", "#ffd54a", "#7fd1ff", "#9be58f", "#c9a0ff")
CX = 48.0
BODY_L, BODY_R, BODY_TOP, BODY_BOT, RADIUS = 24.0, 72.0, 38.0, 84.0, 15.0


def _star(c, x, y, r, color):
    c.create_polygon(x, y - r, x + r * 0.35, y - r * 0.35, x + r, y, x + r * 0.35, y + r * 0.35,
                     x, y + r, x - r * 0.35, y + r * 0.35, x - r, y, x - r * 0.35, y - r * 0.35,
                     fill=color, outline="")


def _heart(c, x, y, r, color):
    c.create_oval(x - r, y - r * 0.9, x, y + r * 0.1, fill=color, outline="")
    c.create_oval(x, y - r * 0.9, x + r, y + r * 0.1, fill=color, outline="")
    c.create_polygon(x - r * 0.95, y - r * 0.2, x + r * 0.95, y - r * 0.2, x, y + r * 1.05, fill=color, outline="")


def rounded_points(x0, y0, x1, y1, r, steps=6):
    """Contorno de un rectángulo de esquinas redondeadas (el canvas de Tk no lo trae, y así sirve en los tres modos)."""
    r = max(0.0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for k in range(steps + 1):
            a = math.radians(a0 + 90.0 * k / steps)
            pts += [cx + r * math.cos(a), cy + r * math.sin(a)]
    return pts


def _rrect(c, x0, y0, x1, y1, r, fill, edge, w=1.6):
    """Rectángulo redondeado con borde: el borde es una copia más grande debajo (grosor igual en todos los modos)."""
    c.create_polygon(*rounded_points(x0 - w, y0 - w, x1 + w, y1 + w, r + w), fill=edge, outline="")
    c.create_polygon(*rounded_points(x0, y0, x1, y1, r), fill=fill, outline="")


def clip_below(pts, ycut):
    """Parte de un polígono (lista plana x, y, x, y…) que queda por debajo de y = ycut (Sutherland–Hodgman con un solo borde)."""
    xy = list(zip(pts[0::2], pts[1::2]))
    out = []
    for i, (x1, y1) in enumerate(xy):
        x0, y0 = xy[i - 1]
        in1, in0 = y1 >= ycut, y0 >= ycut
        if in1 != in0:
            t = (ycut - y0) / (y1 - y0)
            out.append((x0 + (x1 - x0) * t, ycut))
        if in1:
            out.append((x1, y1))
    return [v for p in out for v in p]


def _band(c, x0, y0, x1, y1, r, cut, w):
    """Base de color del enchufe: la parte del cuerpo por debajo de `cut`, con su propio borde."""
    outer = clip_below(rounded_points(x0 - w, y0 - w, x1 + w, y1 + w, r + w), cut)
    inner = clip_below(rounded_points(x0, y0, x1, y1, r), cut)
    if len(outer) >= 6 and len(inner) >= 6:
        c.create_polygon(*outer, fill=BAND_EDGE, outline="")
        c.create_polygon(*inner, fill=BAND, outline="")
        c.create_line(x0 + 1, cut, x1 - 1, cut, fill=BAND_EDGE, width=2)


def curve(points, per=5):
    """Suaviza una línea quebrada (Catmull-Rom): el cable se ve como cable y no como una poligonal."""
    if len(points) < 3:
        return [v for p in points for v in p]
    ext = [points[0]] + list(points) + [points[-1]]
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for k in range(per):
            t = k / float(per)
            t2, t3 = t * t, t * t * t
            out += [0.5 * ((2 * p1[j]) + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2
                           + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)]
    out += list(points[-1])
    return out


def tip_colors(mood, frame, level):
    """(relleno, borde) del extremo encendido de las puntas: late en reposo, es fijo y cálido al concentrarse, destella en
    la fiesta y se apaga al dormir."""
    if mood == "sleepy":
        return GLOW_DIM, GLOW_DIM_EDGE
    if mood == "focus":
        return ui.mix(GLOW, GLOW_HOT, 0.4), GLOW_EDGE
    if mood == "party":
        return ui.mix(GLOW, GLOW_HOT, 0.5 + 0.5 * abs(math.sin(frame / 1.3))), GLOW_EDGE
    pulse = 0.5 + 0.5 * math.sin(frame / 5.0)
    if mood in ("invite", "hello") or level >= 1:
        pulse = 0.35 + 0.65 * pulse
    return ui.mix(GLOW, GLOW_HOT, 0.55 * pulse), GLOW_EDGE


def arc_strength(mood, frame, level, poke):
    """Cuánto salta el arco entre las puntas (0 = nada, 1 = muy vivo). Es lo que más cambia con la racha."""
    if mood == "sleepy":
        return 0.0
    if mood == "party" or poke > 0:
        return 1.0
    if mood == "focus":
        return 0.0 if level < 2 else (0.45 if (frame // 3) % 4 else 0.0)        # concentrada: casi sin chispazos
    if level >= 3:
        return 0.8 if (frame // 2) % 5 else 0.0
    if level == 2 or mood in ("invite", "hello"):
        return 0.6 if (frame // 2) % 3 else 0.0
    if level == 1:
        return 0.4 if frame % 24 < 4 else 0.0
    return 0.0


def zigzag(x0, x1, y, strength, frame, n=7):
    """Puntos de un rayo entre (x0, y) y (x1, y) que se curva hacia arriba y tiembla con `frame`."""
    pts = []
    amp = 2.0 + 4.0 * strength
    for k in range(n + 1):
        t = k / float(n)
        jitter = math.sin(frame * 2.3 + k * 2.1) * math.cos(frame * 1.1 + k * 3.7) * amp * 0.9 * (0 < k < n)
        pts += [x0 + (x1 - x0) * t, max(1.5, y - 5.0 * math.sin(math.pi * t) * (0.5 + strength) + jitter)]   # sin salirse del dibujo
    return pts


def _bolt(c, x, y, size, sign, frame, color=ARC, core=ARC_CORE):
    """Una pequeña descarga en zigzag (para el nivel 3), hacia el lado `sign`."""
    j = 1.0 if (frame // 3) % 2 else -1.0
    pts = (x, y, x + sign * size * 0.55, y + size * 0.35 * j, x + sign * size * 0.2, y + size * 0.55,
           x + sign * size * 0.95, y + size * 1.05)
    c.create_line(*pts, fill=color, width=3, capstyle="round")
    c.create_line(*pts, fill=core, width=1)


def draw(c, mood="idle", frame=0, level=0, blink=False, poke=0, shadow=None, colors=None, fx=False):
    BODY, EDGE, SHINE, CHEEK = colors or ("#ffd9b0", "#e3b27f", "#fff0dc", "#ff9aa2")
    bob = 2 * math.sin(frame / 6.0)
    if mood == "party":
        bob = -abs(10 * math.sin(frame / 2.2))
    elif poke > 0:
        bob = -abs(7 * math.sin(frame / 1.6)) * min(1.0, poke / 4.0)
    elif mood == "sleepy":
        bob = 1.2 * math.sin(frame / 10.0)
    dy = bob
    breathe = 1.2 * math.sin(frame / 7.0) if fx else 0.0
    top, bot = BODY_TOP + dy, BODY_BOT + dy / 2 + breathe
    tip_fill, tip_edge = tip_colors(mood, frame, level)

    c.create_oval(CX - 26, 88, CX + 26, 94, fill=shadow or ui.mix(ui.CANVAS, "#000000", 0.12), outline="")

    _cord(c, mood, frame, dy, level)

    # aureola de la carga (racha de 2 días o más): detrás del cuerpo
    if level >= 2 and mood != "sleepy":
        c.create_oval(CX - 33, top - 8, CX + 33, 91 + dy / 2, fill=ui.mix(tip_fill, "#ffffff", 0.6), outline="")

    # descargas a los lados (racha de una semana)
    if level >= 3 and mood != "sleepy":
        _bolt(c, CX - 31, top + 2, 9, -1, frame)
        _bolt(c, CX + 31, top + 2, 9, 1, frame + 2)

    # puntas del enchufe (detrás del cuerpo); al dormir se encogen y se apagan
    droop = 6.0 if mood == "sleepy" else 0.0
    spread = 2.0 if (mood == "party" or poke > 0) else 0.0
    tops = []
    for side in (-1, 1):
        x = CX + side * (12 + spread)
        yt = 19 + dy + droop
        _rrect(c, x - 4.4, yt, x + 4.4, top + 8, 2.2, METAL, METAL_EDGE)
        c.create_polygon(*rounded_points(x - 4.4, yt, x + 4.4, yt + 8, 2.2), fill=tip_fill, outline="")
        c.create_line(x - 2.6, yt + 10, x - 2.6, top + 1, fill="#ffffff", width=1)          # brillo del metal
        tops.append((x, yt))

    # arco eléctrico entre las puntas
    s = arc_strength(mood, frame, level, poke)
    if s > 0:
        pts = zigzag(tops[0][0] + 4, tops[1][0] - 4, tops[0][1] + 3, s, frame)
        c.create_line(*pts, fill=ARC, width=3 if s > 0.5 else 2, capstyle="round")
        c.create_line(*pts, fill=ARC_CORE, width=1)

    # patitas
    for side in (-1, 1):
        c.create_oval(CX + side * 12 - 8, 83 + dy / 2, CX + side * 12 + 8, 92, fill=EDGE, outline="")

    # brazos (el derecho saluda al invitar)
    waving = mood in ("invite", "hello")
    cheer = (mood == "party" or poke > 0) and mood != "focus"
    for side in (-1, 1):
        sx, sy = CX + side * 23, 62 + dy
        if waving and side == 1:
            hx, hy = CX + 36, 46 + dy + 3 * math.sin(frame / 1.6)
        elif cheer:
            hx, hy = CX + side * 34, 47 + dy
        elif mood == "focus":
            hx, hy = CX + side * 14, 76 + dy                     # las manos al frente, sujetando el cuaderno
        else:
            hx, hy = CX + side * 31, 73 + dy
        c.create_line(sx, sy, hx, hy, fill=EDGE, width=3, capstyle="round")
        c.create_oval(hx - 3.6, hy - 3.6, hx + 3.6, hy + 3.6, fill=BODY, outline=EDGE, width=2)

    # cuerpo del enchufe: tapa metálica arriba (de donde salen las puntas) y base azul abajo
    _rrect(c, BODY_L, top, BODY_R, bot, RADIUS, BODY, EDGE, w=2.0)
    _band(c, BODY_L, top, BODY_R, bot, RADIUS, bot - 12.5, 2.0)
    _rrect(c, BODY_L + 3, top - 4, BODY_R - 3, top + 5, 3.5, CAP, CAP_EDGE, w=1.4)
    c.create_oval(CX - 17, top + 8, CX - 10, top + 13, fill=SHINE, outline="")                      # brillo
    c.create_line(BODY_L + 6, top + 20, BODY_L + 6, top + 29, fill=SHINE, width=2, capstyle="round")

    _face(c, mood, frame, blink, poke, dy, BODY, CHEEK)

    # medidor de carga: cuatro tramos de colores, se llena con la racha (la somnolienta está «sin batería»)
    if mood == "focus":
        _book(c, dy)
    else:
        lit = 0 if mood == "sleepy" else level + 1
        _meter(c, bot, lit, frame)

    # accesorios según el ánimo
    if mood == "break":
        c.create_text(CX + 38, 24 + 3 * math.sin(frame / 5.0), text="♪", fill=ui.MUTED, font=("TkDefaultFont", 13, "bold"))
    elif mood == "sleepy":
        c.create_text(CX + 32, 24 - (frame % 20) / 2.0, text="z", fill=ui.MUTED, font=("TkDefaultFont", 12, "bold"))
        c.create_text(CX + 40, 13 - (frame % 20) / 2.5, text="Z", fill=ui.MUTED, font=("TkDefaultFont", 9, "bold"))
    elif mood == "wary":
        c.create_oval(CX + 26, 40 + dy + (frame % 12) / 3.0, CX + 33, 50 + dy + (frame % 12) / 3.0, fill="#9ed8ff",
                      outline="#5aa9de")
    elif mood == "invite":
        _star(c, CX - 38, 30 + 2 * math.sin(frame / 2.0), 4, SPARK)
        _star(c, CX + 42, 26 + 2 * math.sin(frame / 2.0 + 1), 3, SPARK)
    elif mood == "party":
        for k, (sx, sy) in enumerate(((-38, 22), (38, 16), (-34, 66), (42, 58))):
            _star(c, CX + sx, sy + 3 * math.sin(frame / 2.0 + k), 4 + (frame + k) % 3, SPARK)
    if fx:
        draw_fx(c, mood, frame, level, poke, dy, tops)


def _cord(c, mood, frame, dy, level):
    """Cable con cola: sale de abajo, se tiende en el suelo y se curva hacia arriba; la punta se menea y termina en hilos
    de cobre. Va detrás del cuerpo."""
    speed = 2.4 if (mood == "party") else 1.0
    if mood == "sleepy":
        wag1 = wag2 = 0.0
    else:
        wag1, wag2 = 1.5 * math.sin(frame / 5.0 * speed), 3.2 * math.sin(frame / 5.0 * speed + 1.0)
    lift = 0 if mood == "sleepy" else 1
    pts = [(CX + 9, 80 + dy / 2), (CX + 17, 90.5), (CX + 30, 89.5), (CX + 39, 84 + wag1), (CX + 43, 76 - 3 * lift + wag2)]
    line = curve(pts)
    c.create_line(*line, fill=CABLE_EDGE, width=6.5, capstyle="round")
    c.create_line(*line, fill=CABLE, width=3.6, capstyle="round")
    tx, ty = pts[-1]
    for k, a in enumerate((-60, -90, -120)):                      # tres hilos de cobre abiertos en abanico
        ar = math.radians(a + 6 * math.sin(frame / 4.0 + k))
        ex, ey = tx + 6.5 * math.cos(ar), ty + 6.5 * math.sin(ar)
        c.create_line(tx, ty, ex, ey, fill=COPPER, width=2, capstyle="round")
        c.create_oval(ex - 1.5, ey - 1.5, ex + 1.5, ey + 1.5, fill="#ffd27a", outline="")
    if level >= 3 and mood != "sleepy" and (frame // 3) % 2:
        _star(c, tx + 1, ty - 11, 3.2, ARC)


def _meter(c, bot, lit, frame):
    """Caja oscura con cuatro tramos de color; `lit` es cuántos están encendidos (el último parpadea al estrenarse)."""
    y0, y1 = bot - 9.5, bot - 2.5
    _rrect(c, CX - 16, y0, CX + 16, y1, 2.6, SLOT, SLOT, w=1.0)
    w = (30.0 - 3 * 1.4) / 4
    for k in range(4):
        x = CX - 15 + k * (w + 1.4)
        on = k < lit and not (k == lit - 1 and lit == 4 and (frame // 4) % 3 == 0)
        c.create_rectangle(x, y0 + 1.4, x + w, y1 - 1.4, fill=METER[k] if on else SLOT_OFF, outline="")


def _book(c, dy):
    """Cuaderno (concentrado): lo sostiene frente al cuerpo, en lugar del medidor."""
    cover = ui.PRIMARY
    edge = ui.mix(ui.PRIMARY, "#000000", 0.35)
    d = dy / 2
    c.create_rectangle(CX - 14, 68 + d, CX + 14, 85 + d, fill=cover, outline=edge, width=2)
    c.create_rectangle(CX - 14, 68 + d, CX - 10, 85 + d, fill=ui.mix(ui.PRIMARY, "#000000", 0.22), outline=edge, width=1)
    c.create_line(CX - 5, 74 + d, CX + 9, 74 + d, fill="#fffdf5", width=1)
    c.create_line(CX - 5, 78 + d, CX + 5, 78 + d, fill="#fffdf5", width=1)


def _face(c, mood, frame, blink, poke, dy, body, cheek):
    """Cara en el cuerpo (ojos a ±10 de la línea central). Mejillas de color y gafas redondas cuando se concentra."""
    ey = 55 + dy
    happy = mood in ("party", "break", "hello") or poke > 0
    if mood != "sleepy":
        for sx in (-18, 18):
            c.create_oval(CX + sx - 4.2, ey + 4, CX + sx + 4.2, ey + 10.5, fill=cheek, outline="")
    if mood == "wary":                                           # mira de reojo, párpados a media altura
        look = 3.0 if (frame // 25) % 2 else -3.0
        for sx in (-10, 10):
            c.create_oval(CX + sx - 5.5, ey - 5, CX + sx + 5.5, ey + 5, fill="#ffffff", outline=INK, width=1)
            c.create_oval(CX + sx + look - 2.2, ey - 2.5, CX + sx + look + 2.6, ey + 3, fill=INK, outline="")
            c.create_rectangle(CX + sx - 7, ey - 7, CX + sx + 7, ey - 1, fill=body, outline="")
            c.create_line(CX + sx - 6, ey - 1, CX + sx + 6, ey - 1, fill=INK, width=2)
    elif mood == "invite" and not blink:                         # ojos enormes y brillantes
        for sx in (-10, 10):
            c.create_oval(CX + sx - 6, ey - 7, CX + sx + 6, ey + 6, fill=INK, outline="")
            c.create_oval(CX + sx - 3.4, ey - 5.4, CX + sx + 0.4, ey - 1.6, fill="#ffffff", outline="")
            c.create_oval(CX + sx + 1.6, ey + 0.6, CX + sx + 3.8, ey + 2.8, fill="#ffffff", outline="")
    elif mood == "sleepy":
        for sx in (-10, 10):
            c.create_arc(CX + sx - 5, ey - 3, CX + sx + 5, ey + 5, start=200, extent=140, style="arc", outline=INK, width=2)
    elif happy:
        for sx in (-10, 10):
            c.create_arc(CX + sx - 5, ey - 4, CX + sx + 5, ey + 6, start=20, extent=140, style="arc", outline=INK, width=2)
    elif blink:
        for sx in (-10, 10):
            c.create_line(CX + sx - 4.5, ey, CX + sx + 4.5, ey, fill=INK, width=2, capstyle="round")
    else:
        for sx in (-10, 10):
            c.create_oval(CX + sx - 4.6, ey - 5.6, CX + sx + 4.6, ey + 5.6, fill=INK, outline="")
            c.create_oval(CX + sx - 2.4, ey - 3.6, CX + sx + 0.6, ey - 0.6, fill="#ffffff", outline="")
    if mood == "focus":                                          # gafas redondas y cejas decididas
        for sx in (-10, 10):
            c.create_oval(CX + sx - 8.5, ey - 8.5, CX + sx + 8.5, ey + 8.5, fill="", outline=INK, width=2)
        c.create_line(CX - 2, ey, CX + 2, ey, fill=INK, width=2)
        if not blink:
            c.create_line(CX - 15, ey - 11, CX - 6, ey - 11, fill=INK, width=2, capstyle="round")
            c.create_line(CX + 15, ey - 11, CX + 6, ey - 11, fill=INK, width=2, capstyle="round")
    if mood == "invite":
        c.create_arc(CX - 6, ey + 5, CX + 6, ey + 17, start=180, extent=180, style="chord", fill="#b5474f", outline=INK, width=2)
    elif mood == "party":
        c.create_oval(CX - 5, ey + 8, CX + 5, ey + 16, fill="#b5474f", outline=INK, width=1)
    elif mood == "wary":
        c.create_line(CX - 5, ey + 12, CX + 5, ey + 11, fill=INK, width=2, capstyle="round")
    elif mood == "sleepy":
        c.create_oval(CX - 2, ey + 10, CX + 2, ey + 14, fill=INK, outline="")
    else:
        c.create_arc(CX - 5, ey + 5, CX + 5, ey + 13, start=210, extent=120, style="arc", outline=INK, width=2)


def draw_fx(c, mood, frame, level, poke, dy, tops):
    """Animaciones extra (opcionales): corazones al acariciarlo, confeti, y electrones que suben desde las puntas. Se achican
    al desvanecerse (sin transparencia, para que sirvan también en ventanas con color transparente)."""
    if poke > 0:
        for k in range(3):
            p = ((frame + k * 5) % 15) / 15.0
            _heart(c, CX + (-16, 2, 18)[k] + 3 * math.sin(p * 6), 40 - p * 30, 4.5 * (1 - 0.6 * p), "#ff8fb1")
        return
    if mood == "party":
        for k in range(10):
            x = CX + ((k * 37) % 90) - 45 + 2 * math.sin(frame / 3.0 + k)
            y = ((frame * 3 + k * 23) % 100) - 4
            c.create_rectangle(x - 1.8, y - 1.8, x + 1.8, y + 1.8, fill=CONFETTI[k % len(CONFETTI)], outline="")
        return
    if mood == "sleepy":
        return
    for k, (x0, y0) in enumerate((tops[0], tops[1], tops[0])):      # electrones que se escapan de las puntas
        p = ((frame + k * 17) % 46) / 46.0
        r = 2.4 * (1 - p) + 0.5
        x = x0 + (-5, 5, 2)[k] + 5 * math.sin(p * 7 + k)
        y = y0 - 2 - p * 12
        if y > 1:
            c.create_oval(x - r, y - r, x + r, y + r, fill=ARC, outline="")
