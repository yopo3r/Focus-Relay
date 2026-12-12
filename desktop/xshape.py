"""Ventanas con forma en Linux (X11): fondo realmente transparente sin necesitar un compositor.

Tk no sabe de transparencia por píxel en Linux, pero el servidor X sí puede recortar una ventana con una máscara de
1 bit (extensión Shape): lo que queda fuera de la máscara no se dibuja y los clics lo atraviesan. Se usa por ctypes
(libX11 + libXext, que ya están en cualquier escritorio X11), en una conexión propia al servidor, y todo se protege:
si algo falla, `available()` pasa a False y la mascota vuelve a su fondo sólido de siempre.

Solo se usa en Linux; en Windows (color transparente) y macOS (`-transparent`) esto no interviene."""
import ctypes
import ctypes.util
import sys

_S = {"tried": False, "ok": False, "x11": None, "xext": None, "dpy": None, "errors": 0, "handler": None}


def _init():
    if _S["tried"]:
        return _S["ok"]
    _S["tried"] = True
    if not sys.platform.startswith("linux"):
        return False
    try:
        x11 = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
        xext = ctypes.CDLL(ctypes.util.find_library("Xext") or "libXext.so.6")
        vp, ci, cu, cl = ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_ulong
        x11.XOpenDisplay.argtypes, x11.XOpenDisplay.restype = [ctypes.c_char_p], vp
        x11.XCreateBitmapFromData.argtypes = [vp, cl, ctypes.c_char_p, cu, cu]
        x11.XCreateBitmapFromData.restype = cl
        x11.XFreePixmap.argtypes, x11.XFreePixmap.restype = [vp, cl], ci
        x11.XSync.argtypes, x11.XSync.restype = [vp, ci], ci
        x11.XSetErrorHandler.argtypes, x11.XSetErrorHandler.restype = [vp], vp
        x11.XQueryTree.argtypes = [vp, cl, ctypes.POINTER(cl), ctypes.POINTER(cl), ctypes.POINTER(vp),
                                   ctypes.POINTER(cu)]
        x11.XQueryTree.restype = ci
        x11.XFree.argtypes, x11.XFree.restype = [vp], ci
        x11.XSetWindowBackgroundPixmap.argtypes, x11.XSetWindowBackgroundPixmap.restype = [vp, cl, cl], ci
        xext.XShapeQueryExtension.argtypes = [vp, ctypes.POINTER(ci), ctypes.POINTER(ci)]
        xext.XShapeQueryExtension.restype = ci
        xext.XShapeCombineMask.argtypes = [vp, cl, ci, ci, ci, cl, ci]
        xext.XShapeCombineMask.restype = None
        dpy = x11.XOpenDisplay(None)
        if not dpy:
            return False
        ev, er = ci(), ci()
        if not xext.XShapeQueryExtension(dpy, ctypes.byref(ev), ctypes.byref(er)):
            return False

        class _XError(ctypes.Structure):                        # XErrorEvent (para saber qué falló)
            _fields_ = [("type", ci), ("display", vp), ("resourceid", cl), ("serial", cl),
                        ("error_code", ctypes.c_ubyte), ("request_code", ctypes.c_ubyte),
                        ("minor_code", ctypes.c_ubyte)]

        def swallow(_display, event):                           # un error de X no debe terminar la aplicación
            _S["errors"] += 1
            try:
                e = ctypes.cast(event, ctypes.POINTER(_XError)).contents
                _S["last_error"] = (e.error_code, e.request_code, e.minor_code, e.resourceid)
            except Exception:
                pass
            return 0
        _S["handler"] = ctypes.CFUNCTYPE(ci, vp, vp)(swallow)
        _S.update(x11=x11, xext=xext, dpy=dpy, ok=True)
    except Exception:
        _S["ok"] = False
    return _S["ok"]


def available():
    """¿Se puede recortar ventanas con la extensión Shape en este equipo?"""
    return _init()


def _chain(x11, dpy, win):
    """La ventana y su «envoltorio»: Tk mete cada ventana de nivel superior dentro de un marco propio, y es ese marco
    (el hijo directo de la raíz) el que hay que recortar; la ventana interior se recorta igual por si acaso."""
    out = [win]
    root, parent, kids, n = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p(), ctypes.c_uint()
    if x11.XQueryTree(dpy, win, ctypes.byref(root), ctypes.byref(parent), ctypes.byref(kids), ctypes.byref(n)):
        if kids.value:
            x11.XFree(kids)
        if parent.value and parent.value != root.value:
            out.append(parent.value)
    return out


def _apply(win_id, pixmap_maker):
    """Ejecuta el recorte con el manejador de errores de X reemplazado un instante (así un error no mata el proceso)."""
    x11, xext, dpy = _S["x11"], _S["xext"], _S["dpy"]
    before = _S["errors"]
    old = x11.XSetErrorHandler(ctypes.cast(_S["handler"], ctypes.c_void_p))
    pix = 0
    try:
        pix = pixmap_maker(x11, dpy, win_id)
        for target in _chain(x11, dpy, win_id):
            xext.XShapeCombineMask(dpy, target, 0, 0, 0, pix, 0)    # ShapeBounding, sin desplazamiento, ShapeSet
        x11.XSync(dpy, 0)
    finally:
        if pix:
            x11.XFreePixmap(dpy, pix)
        x11.XSetErrorHandler(old)
    return _S["errors"] == before


def set_mask(win_id, mask):
    """Recorta la ventana `win_id` con `mask` (imagen PIL de modo «1»: 1 = se ve, 0 = transparente).
    Devuelve False si no se pudo (y entonces conviene volver al fondo sólido)."""
    if not _init():
        return False
    try:
        w, h = mask.size
        data = mask.tobytes("raw", "1;R")                         # filas rellenadas a bytes, bit menos significativo primero

        def make(x11, dpy, win):
            return x11.XCreateBitmapFromData(dpy, win, data, w, h)
        return _apply(int(win_id), make)
    except Exception:
        return False


def clear(win_id):
    """Quita el recorte: la ventana vuelve a ser un rectángulo."""
    if not _init():
        return False
    try:
        return _apply(int(win_id), lambda x11, dpy, win: 0)
    except Exception:
        return False


def no_background(win_ids):
    """Quita el fondo de esas ventanas (y del envoltorio de la primera): cuando el recorte crece, X11 deja la zona nueva
    como estaba en pantalla (lo que hay detrás) hasta que Tk la repinta, en vez de pintarla un instante con el color de
    fondo. Es lo que evita el destello de color al animar. Devuelve False si no se pudo (no es grave)."""
    if not _init():
        return False
    try:
        x11, dpy = _S["x11"], _S["dpy"]
        before = _S["errors"]
        old = x11.XSetErrorHandler(ctypes.cast(_S["handler"], ctypes.c_void_p))
        try:
            ids = [int(w) for w in win_ids]
            targets = list(ids) + [w for w in _chain(x11, dpy, ids[0]) if w not in ids]
            for target in targets:
                x11.XSetWindowBackgroundPixmap(dpy, target, 0)          # None
            x11.XSync(dpy, 0)
        finally:
            x11.XSetErrorHandler(old)
        return _S["errors"] == before
    except Exception:
        return False
