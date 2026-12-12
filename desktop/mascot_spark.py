"""«Luci», la segunda mascota de Focus Relay: una luciérnaga curiosa que brilla cuando te concentras.

Es un personaje original: cuerpo alargado (cabeza redonda y abdomen que brilla), alitas translúcidas, antenas con
lucecitas y brazos finos. Se dibuja con formas simples sobre la misma cuadrícula de 96 que Brote (`mascot.SIZE`), con
las mismas llamadas `create_*`, así que sirve en el canvas de Tk, en el suavizado y en el pixel art.

`draw(c, mood, frame, level, blink, poke, shadow, colors, fx)`: `colors` es (cuerpo, borde, brillo, mejilla) como en
`mascot.PALETTES`. `level` (0–3) crece con la racha: antenas más brillantes (1), aureola alrededor del abdomen (2) y
chispas que giran (3). Sin estado: todo depende de `frame`."""
import math

import ui

INK = "#3b2f2f"
GLOW, GLOW_EDGE, GLOW_HOT = "#ffe45e", "#e0a800", "#fffbd0"          # la luz del abdomen y de las antenas
GLOW_DIM, GLOW_DIM_EDGE = "#d8cf9c", "#b8ad7a"                       # apagada (somnolienta)
SPARK = "#ffd54a"
CONFETTI = ("#ff8fb1", "#ffd54a", "#7fd1ff", "#9be58f", "#c9a0ff")
CX = 48.0


def _star(c, x, y, r, color):
    c.create_polygon(x, y - r, x + r * 0.35, y - r * 0.35, x + r, y, x + r * 0.35, y + r * 0.35,
                     x, y + r, x - r * 0.35, y + r * 0.35, x - r, y, x - r * 0.35, y - r * 0.35,
                     fill=color, outline="")


def _heart(c, x, y, r, color):
    c.create_oval(x - r, y - r * 0.9, x, y + r * 0.1, fill=color, outline="")
    c.create_oval(x, y - r * 0.9, x + r, y + r * 0.1, fill=color, outline="")
    c.create_polygon(x - r * 0.95, y - r * 0.2, x + r * 0.95, y - r * 0.2, x, y + r * 1.05, fill=color, outline="")


def wing_points(px, py, side, angle_deg, length=19.0, width=8.5, steps=18):
    """Contorno de un ala: una elipse que sale de (px, py) hacia arriba y hacia el `side` (-1 izquierda, +1 derecha),
    inclinada `angle_deg` grados respecto de la vertical. Polígono (no óvalo) porque el óvalo de Tk no se puede girar."""
    a = math.radians(angle_deg)
    ux, uy = side * math.sin(a), -math.cos(a)                    # hacia donde apunta el ala
    nx, ny = -uy, ux
    cx, cy = px + ux * length, py + uy * length
    pts = []
    for k in range(steps):
        t = 2 * math.pi * k / steps
        pts += [cx + ux * length * math.cos(t) + nx * width * math.sin(t),
                cy + uy * length * math.cos(t) + ny * width * math.sin(t)]
    return pts


def wing_angle(mood, frame, poke):
    """Inclinación de las alas respecto de la vertical (grados): más abiertas y rápidas cuando está contenta."""
    if mood == "party" or poke > 0:
        return 52 + 20 * math.sin(frame / 0.9)
    if mood in ("invite", "hello"):
        return 44 + 9 * math.sin(frame / 1.4)
    if mood == "break":
        return 40 + 6 * math.sin(frame / 3.0)
    if mood == "focus":
        return 16 + 2 * math.sin(frame / 8.0)                    # recogidas: está concentrada
    if mood == "sleepy":
        return 8
    return 32 + 4 * math.sin(frame / 7.0)


def glow_colors(mood, frame, level):
    """(relleno, borde) de la luz del abdomen: pulsa en reposo, es estable y brillante al concentrarse, y se apaga al dormir."""
    if mood == "sleepy":
        return GLOW_DIM, GLOW_DIM_EDGE
    if mood == "focus":
        return ui.mix(GLOW, GLOW_HOT, 0.45), GLOW_EDGE
    pulse = 0.5 + 0.5 * math.sin(frame / 5.0)
    if mood in ("party", "invite", "hello") or level >= 1:
        pulse = 0.35 + 0.65 * pulse
    return ui.mix(GLOW, GLOW_HOT, 0.55 * pulse), GLOW_EDGE


def draw(c, mood="idle", frame=0, level=0, blink=False, poke=0, shadow=None, colors=None, fx=False):
    BODY, EDGE, SHINE, _CHEEK = colors or ("#ffd9b0", "#e3b27f", "#fff0dc", "#ff9aa2")
    bob = 2 * math.sin(frame / 6.0)
    if mood == "party":
        bob = -abs(10 * math.sin(frame / 2.2))
    elif poke > 0:
        bob = -abs(7 * math.sin(frame / 1.6)) * min(1.0, poke / 4.0)
    elif mood == "sleepy":
        bob = 1.2 * math.sin(frame / 10.0)
    dy = bob
    breathe = 1.2 * math.sin(frame / 7.0) if fx else 0.0
    glow, glow_edge = glow_colors(mood, frame, level)
    wing_fill = ui.mix(SHINE, "#ffffff", 0.55)

    c.create_oval(CX - 24, 88, CX + 24, 94, fill=shadow or ui.mix(ui.CANVAS, "#000000", 0.12), outline="")

    # aureola de la luz (racha de 2 días o más): detrás del cuerpo, asoma unos píxeles alrededor del abdomen
    if level >= 2 and mood != "sleepy":
        c.create_oval(CX - 22, 56 + dy, CX + 22, 91 + dy / 2, fill=ui.mix(glow, "#ffffff", 0.55), outline="")

    # alas (detrás del cuerpo)
    ang = wing_angle(mood, frame, poke)
    for side in (-1, 1):
        c.create_polygon(*wing_points(CX + side * 6, 54 + dy, side, ang), fill=wing_fill, outline=EDGE)
        if level >= 2:                                           # nervadura
            a = math.radians(ang)
            c.create_line(CX + side * 6, 54 + dy, CX + side * (6 + 30 * math.sin(a)), 54 + dy - 30 * math.cos(a),
                          fill=EDGE, width=1)

    # patitas
    for side in (-1, 1):
        c.create_line(CX + side * 8, 84 + dy / 2, CX + side * 10, 91, fill=EDGE, width=3, capstyle="round")

    # brazos finos (el derecho saluda al invitar)
    waving = mood in ("invite", "hello")
    cheer = (mood == "party" or poke > 0) and mood != "focus"
    for side in (-1, 1):
        sx, sy = CX + side * 17, 62 + dy
        if (waving and side == 1):
            hx, hy = CX + 31, 46 + dy + 3 * math.sin(frame / 1.6)
        elif cheer:
            hx, hy = CX + side * 29, 46 + dy
        elif mood == "focus":
            hx, hy = CX + side * 15, 74 + dy                     # las manos juntas al frente, sujetando el cuaderno
        else:
            hx, hy = CX + side * 25, 72 + dy
        c.create_line(sx, sy, hx, hy, fill=EDGE, width=3, capstyle="round")
        c.create_oval(hx - 3.4, hy - 3.4, hx + 3.4, hy + 3.4, fill=BODY, outline=EDGE, width=2)

    # abdomen con su luz
    c.create_oval(CX - 17, 50 + dy, CX + 17, 86 + dy / 2 + breathe, fill=BODY, outline=EDGE, width=2)
    c.create_arc(CX - 17, 50 + dy, CX + 17, 86 + dy / 2 + breathe, start=205, extent=130, style="chord",
                 fill=glow, outline=glow_edge, width=2)
    c.create_oval(CX - 9, 70 + dy, CX - 3, 75 + dy, fill=ui.mix(glow, "#ffffff", 0.7), outline="")      # destello

    # cuaderno (concentrada): lo sostiene frente al abdomen
    if mood == "focus":
        cover = ui.PRIMARY
        edge = ui.mix(ui.PRIMARY, "#000000", 0.35)
        d = dy / 2
        c.create_rectangle(CX - 13, 66 + d, CX + 13, 84 + d, fill=cover, outline=edge, width=2)
        c.create_rectangle(CX - 13, 66 + d, CX - 9, 84 + d, fill=ui.mix(ui.PRIMARY, "#000000", 0.22), outline=edge, width=1)
        c.create_line(CX - 5, 72 + d, CX + 8, 72 + d, fill="#fffdf5", width=1)
        c.create_line(CX - 5, 76 + d, CX + 5, 76 + d, fill="#fffdf5", width=1)

    # cabeza
    c.create_oval(CX - 22, 20 + dy, CX + 22, 56 + dy, fill=BODY, outline=EDGE, width=2)
    c.create_oval(CX - 15, 24 + dy, CX - 6, 30 + dy, fill=SHINE, outline="")

    # antenas con su lucecita (la luz crece con la racha y cae cuando duerme)
    droop = 7 if mood == "sleepy" else 0
    sway = 2 * math.sin(frame / 8.0)
    bulb = 4.2 if level >= 1 else 3.2
    bulb_fill = GLOW_DIM if mood == "sleepy" else (ui.mix(GLOW, GLOW_HOT, 0.5) if level >= 1 else GLOW)
    for side in (-1, 1):
        x0, y0 = CX + side * 8, 22 + dy
        x1, y1 = CX + side * (13 + sway * side * 0.4), 11 + dy + droop * 0.5
        x2, y2 = CX + side * (19 + sway * side * 0.6), 8 + dy + droop
        c.create_line(x0, y0, x1, y1, x2, y2, fill=EDGE, width=2, capstyle="round")
        c.create_oval(x2 - bulb, y2 - bulb, x2 + bulb, y2 + bulb, fill=bulb_fill,
                      outline=GLOW_DIM_EDGE if mood == "sleepy" else GLOW_EDGE, width=1)

    _face(c, mood, frame, blink, poke, dy, BODY)

    # accesorios según el ánimo
    if mood == "break":
        c.create_text(CX + 36, 24 + 3 * math.sin(frame / 5.0), text="♪", fill=ui.MUTED, font=("TkDefaultFont", 13, "bold"))
    elif mood == "sleepy":
        c.create_text(CX + 32, 20 - (frame % 20) / 2.0, text="z", fill=ui.MUTED, font=("TkDefaultFont", 12, "bold"))
        c.create_text(CX + 40, 10 - (frame % 20) / 2.5, text="Z", fill=ui.MUTED, font=("TkDefaultFont", 9, "bold"))
    elif mood == "wary":
        c.create_oval(CX + 24, 24 + dy + (frame % 12) / 3.0, CX + 31, 34 + dy + (frame % 12) / 3.0, fill="#9ed8ff",
                      outline="#5aa9de")
    elif mood == "invite":
        _star(c, CX - 36, 30 + 2 * math.sin(frame / 2.0), 4, SPARK)
        _star(c, CX + 40, 30 + 2 * math.sin(frame / 2.0 + 1), 3, SPARK)
    elif mood == "party":
        for k, (sx, sy) in enumerate(((-38, 20), (36, 14), (-30, 62), (40, 54))):
            _star(c, CX + sx, sy + 3 * math.sin(frame / 2.0 + k), 4 + (frame + k) % 3, SPARK)

    # racha de una semana: tres chispas giran alrededor
    if level >= 3 and mood != "sleepy":
        for k in range(3):                                       # solo se ven a los lados (al pasar por delante taparían la cara)
            a = frame / 14.0 + k * 2 * math.pi / 3
            beside = (abs(math.cos(a)) - 0.55) / 0.25
            if beside > 0:
                _star(c, CX + 42 * math.cos(a), 52 + dy + 10 * math.sin(a) - 4, (3.0 + (k == 0)) * min(1.0, beside), SPARK)
    if fx:
        draw_fx(c, mood, frame, level, poke, dy, glow)


def _face(c, mood, frame, blink, poke, dy, body):
    """Cara en la cabeza (ojos a ±10 de la línea central). Gafas redondas cuando se concentra."""
    ey = 40 + dy
    happy = mood in ("party", "break", "hello") or poke > 0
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


def draw_fx(c, mood, frame, level, poke, dy, glow):
    """Animaciones extra (opcionales): motas de luz que suben del abdomen, corazones al acariciarla, confeti. Se achican
    al desvanecerse (sin transparencia, para que sirvan también en ventanas con color transparente)."""
    if poke > 0:
        for k in range(3):
            p = ((frame + k * 5) % 15) / 15.0
            _heart(c, CX + (-16, 2, 18)[k] + 3 * math.sin(p * 6), 34 - p * 28, 4.5 * (1 - 0.6 * p), "#ff8fb1")
        return
    if mood == "party":
        for k in range(10):
            x = CX + ((k * 37) % 90) - 45 + 2 * math.sin(frame / 3.0 + k)
            y = ((frame * 3 + k * 23) % 100) - 4
            c.create_rectangle(x - 1.8, y - 1.8, x + 1.8, y + 1.8, fill=CONFETTI[k % len(CONFETTI)], outline="")
        return
    if mood == "sleepy":
        return
    for k in range(3):                                           # motas de luz que se escapan del abdomen
        p = ((frame + k * 17) % 50) / 50.0
        r = 2.6 * (1 - p) + 0.5
        x = CX + (-14, 12, 0)[k] + 6 * math.sin(p * 7 + k)
        y = 78 + dy - p * 62
        c.create_oval(x - r, y - r, x + r, y + r, fill=glow, outline="")
