"""RoundBar y rr_recolor (ui.py) sin pantalla: se carga `ui` con un tkinter de mentira y un lienzo que anota lo que se
dibuja. Así se comprueba la geometría de las piezas, que no se acumulen elementos al crecer y el cambio de color."""
import importlib
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class TclError(Exception):
    pass


def _fake_tk():
    tk = types.ModuleType("tkinter")
    tk.TclError = TclError
    for name in ("Canvas", "Frame", "Label", "Toplevel", "Tk", "Widget", "Button", "Misc", "StringVar", "IntVar",
                 "BooleanVar", "Entry", "Text"):
        setattr(tk, name, type(name, (), {"__init__": lambda self, *a, **k: None}))
    tk.font, tk.ttk = types.ModuleType("tkinter.font"), types.ModuleType("tkinter.ttk")
    return tk


class FakeCanvas:
    """Anota cada elemento: tipo, coordenadas y opciones; `delete` lo quita de verdad."""

    def __init__(self):
        self.items, self._n = {}, 0

    def _new(self, kind, coords, kw):
        self._n += 1
        self.items[self._n] = {"type": kind, "coords": list(coords), **kw}
        return self._n

    def create_image(self, x, y, **kw):
        return self._new("image", (x, y), kw)

    def create_rectangle(self, *c, **kw):
        return self._new("rectangle", c, kw)

    def create_polygon(self, pts, **kw):
        return self._new("polygon", pts, kw)

    def coords(self, item, *c):
        self.items[item]["coords"] = list(c)

    def delete(self, item):                                      # como Tk: un elemento que no existe se ignora
        self.items.pop(item, None)

    def itemconfigure(self, item, **kw):
        if item in self.items:
            self.items[item].update(kw)

    def type(self, item):
        return self.items[item]["type"] if item in self.items else None

    def visible(self):
        return [i for i in self.items.values() if i.get("state") != "hidden"]


class UiBarsTests(unittest.TestCase):
    def setUp(self):
        mods = {"tkinter": _fake_tk(), "tkinter.font": types.ModuleType("tkinter.font"),
                "tkinter.ttk": types.ModuleType("tkinter.ttk")}
        patcher = mock.patch.dict(sys.modules, mods)
        patcher.start()
        self.addCleanup(patcher.stop)
        sys.modules.pop("ui", None)
        self.ui = importlib.import_module("ui")
        self.addCleanup(sys.modules.pop, "ui", None)
        self.sizes = []

        def corners(r, fill, outline, bw):
            self.sizes.append((r, fill))
            return [f"img{r}{fill}{i}" for i in range(4)]
        self.corner_patch = mock.patch.object(self.ui, "_corner_photos", side_effect=corners)
        self.corner_patch.start()
        self.addCleanup(self.corner_patch.stop)
        self.c = FakeCanvas()

    def bar(self, **kw):
        return self.ui.RoundBar(self.c, kw.pop("x1", 10), kw.pop("x2", 30), kw.pop("bottom", 100), "#5b5bd6", **kw)

    def test_full_height_pieces_tile_the_bar(self):
        b = self.bar(r=6)
        b.set_height(60)
        imgs = [i for i in self.c.items.values() if i["type"] == "image"]
        rects = [i for i in self.c.items.values() if i["type"] == "rectangle"]
        self.assertEqual(len(imgs), 4)
        self.assertEqual(len(rects), 3)
        self.assertEqual([i["coords"] for i in imgs], [[10, 40], [24, 40], [10, 94], [24, 94]])
        self.assertEqual([r["coords"] for r in rects],
                         [[16, 40, 24, 100], [10, 46, 16, 94], [24, 46, 30, 94]])

    def test_small_heights_shrink_the_corners_and_never_leak_items(self):
        b = self.bar(r=6)
        for h in (0, 0.4, 1, 2, 3, 5, 7, 9, 11, 12, 30, 12, 7, 3, 1, 0):
            b.set_height(h)
            self.assertLessEqual(len(self.c.items), 7, f"altura {h}")
        b.set_height(8)
        self.assertEqual(self.sizes[-1][0], 4)                   # con 8 px de alto el radio no pasa de 4
        self.assertEqual(len(self.c.items), 7)

    def test_under_one_pixel_is_hidden_and_comes_back(self):
        b = self.bar()
        b.set_height(20)
        self.assertEqual(len(self.c.visible()), 7)
        b.set_height(0.5)
        self.assertEqual(self.c.visible(), [])
        b.set_height(20)
        self.assertEqual(len(self.c.visible()), 7)

    def test_bar_is_anchored_to_the_bottom(self):
        b = self.bar()
        for h in (4, 17, 42):
            b.set_height(h)
            tops = [i["coords"][1] for i in self.c.items.values() if i["type"] == "rectangle"][:1]
            bottoms = [i["coords"][3] for i in self.c.items.values() if i["type"] == "rectangle"][:1]
            self.assertEqual(tops, [100 - h])
            self.assertEqual(bottoms, [100])

    def test_recolor_keeps_height_and_changes_fill(self):
        b = self.bar()
        b.set_height(40)
        b.recolor("#ff0000")
        self.assertEqual(b.height, 40)
        rects = [i for i in self.c.items.values() if i["type"] == "rectangle"]
        self.assertTrue(all(r["fill"] == "#ff0000" for r in rects))
        self.assertEqual(self.sizes[-1][1], "#ff0000")
        self.assertEqual(len(self.c.items), 7)
        n = len(self.sizes)
        b.recolor("#ff0000")                                     # mismo color: no rehace nada
        self.assertEqual(len(self.sizes), n)

    def test_fractional_coordinates_are_rounded(self):
        b = self.ui.RoundBar(self.c, 10.4, 29.6, 99.7, "#5b5bd6", r=6)
        b.set_height(50)
        self.assertEqual((b.x1, b.x2, b.bottom), (10, 30, 100))

    def test_without_pillow_it_falls_back_to_a_single_polygon(self):
        self.corner_patch.stop()
        with mock.patch.object(self.ui, "_corner_photos", return_value=None):
            b = self.bar(r=6)
            b.set_height(40)
            b.set_height(25)
        self.assertEqual([i["type"] for i in self.c.items.values()], ["polygon"])
        pts = list(self.c.items.values())[0]["coords"]
        self.assertEqual(len(pts), 24)
        xs, ys = pts[0::2], pts[1::2]
        self.assertEqual((min(xs), max(xs), min(ys), max(ys)), (10, 30, 75, 100))
        self.corner_patch.start()

    def test_delete_removes_everything(self):
        b = self.bar()
        b.set_height(33)
        b.delete()
        self.assertEqual(self.c.items, {})
        b.delete()                                               # idempotente

    def test_rr_recolor_swaps_the_image_or_the_polygon_fill(self):
        c = FakeCanvas()
        img = c.create_image(0, 0, image="old")
        poly = c.create_polygon([0, 0, 1, 1], fill="#fff")
        with mock.patch.object(self.ui, "_rr_photo", return_value="new") as rr:
            self.ui.rr_recolor(c, img, 50.2, 40, 9, "#abcdef", "#111111", 2)
            rr.assert_called_once_with(50, 40, 9, "#abcdef", "#111111", 2)
            self.assertEqual(c.items[img]["image"], "new")
            self.ui.rr_recolor(c, poly, 50, 40, 9, "#abcdef")
            self.assertEqual(c.items[poly]["fill"], "#abcdef")
        with mock.patch.object(self.ui, "_rr_photo", return_value=None):
            self.ui.rr_recolor(c, img, 50, 40, 9, "#000000")     # sin Pillow no toca nada
            self.assertEqual(c.items[img]["image"], "new")

    def test_shrink_matches_lanczos_closely_and_has_a_fallback(self):
        """`_shrink` (reduce por bloques) reemplaza a LANCZOS al suavizar los bordes redondeados: debe dar el tamaño pedido,
        verse igual (diferencia mínima sobre un fondo) y no romperse si Pillow no tiene `reduce`."""
        try:
            from PIL import Image, ImageChops, ImageDraw
        except ImportError:
            self.skipTest("sin Pillow")
        w, h, ss = 100, 36, 4
        big = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
        ImageDraw.Draw(big).rounded_rectangle([0, 0, w * ss - 1, h * ss - 1], radius=11 * ss, fill="#5b5bd6")
        out = self.ui._shrink(big, ss, (w, h))
        self.assertEqual(out.size, (w, h))
        ref = big.resize((w, h), Image.LANCZOS)
        on_bg = []
        for im in (out, ref):
            bg = Image.new("RGBA", (w, h), "#f4f5fa")
            bg.alpha_composite(im)
            on_bg.append(bg.convert("RGB"))
        diff = ImageChops.difference(*on_bg)
        self.assertLess(max(e[1] for e in diff.getextrema()), 30)            # como mucho unos pocos niveles en el borde
        self.assertEqual(out.getpixel((w // 2, h // 2))[:3], (0x5b, 0x5b, 0xd6))   # el relleno no se tiñe
        self.assertEqual(out.getpixel((0, 0))[3], 0)                          # la esquina sigue transparente

        class NoReduce:
            size = big.size

            def reduce(self, _f):
                raise AttributeError("sin reduce")

            def resize(self, size, resample):
                self.called = (size, resample)
                return big.resize(size, resample)
        fake = NoReduce()
        self.assertEqual(self.ui._shrink(fake, ss, (w, h)).size, (w, h))
        self.assertEqual(fake.called, ((w, h), Image.LANCZOS))

    def test_rr_recolor_ignores_a_vanished_item(self):
        c = FakeCanvas()
        self.ui.rr_recolor(c, 999, 50, 40, 9, "#abcdef")          # no lanza


if __name__ == "__main__":
    unittest.main()
