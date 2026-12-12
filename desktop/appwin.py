"""Qué aplicaciones tienen una ventana abierta (la base del modo «lista de permitidos» para apps).

Con una lista de bloqueados basta mirar los procesos; con una de permitidos hay que decidir qué es «una aplicación»
y qué es el sistema (servicios, el escritorio, el audio, el teclado…), porque cerrar «todo lo que no esté en la
lista» dejaría el equipo inutilizable. La regla es: solo cuentan los procesos que tienen una ventana normal a la
vista, de las que salen en la barra de tareas. El resto nunca se toca.

- Windows: `EnumWindows` (ventanas visibles, sin dueño, sin ser de herramientas ni estar «ocultas» por el sistema).
- Linux (X11, incluido XWayland si el escritorio lo expone): la lista de ventanas del gestor (`_NET_CLIENT_LIST`),
  sin paneles, escritorio, menús ni avisos.
- Sin forma de saberlo (Wayland puro, otro sistema): `windowed_pids()` devuelve None y el modo no hace nada; la app
  lo dice en vez de adivinar.

Todo se protege: ante cualquier error se devuelve None (nada se cierra por error)."""
import ctypes
import sys
import threading

WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
GW_OWNER = 4
GWL_EXSTYLE = -20
DWMWA_CLOAKED = 14

# Tipos de ventana de X11 que no son una aplicación a la vista (paneles, fondo de escritorio, menús, avisos…)
X_IGNORED_TYPES = frozenset({
    "_NET_WM_WINDOW_TYPE_DOCK", "_NET_WM_WINDOW_TYPE_DESKTOP", "_NET_WM_WINDOW_TYPE_MENU",
    "_NET_WM_WINDOW_TYPE_DROPDOWN_MENU", "_NET_WM_WINDOW_TYPE_POPUP_MENU", "_NET_WM_WINDOW_TYPE_TOOLTIP",
    "_NET_WM_WINDOW_TYPE_NOTIFICATION", "_NET_WM_WINDOW_TYPE_COMBO", "_NET_WM_WINDOW_TYPE_DND",
    "_NET_WM_WINDOW_TYPE_SPLASH", "_NET_WM_WINDOW_TYPE_UTILITY", "_NET_WM_WINDOW_TYPE_TOOLBAR",
})


def win_counts(visible, has_owner, ex_style, title_len, cloaked):
    """¿Esta ventana de Windows es una aplicación a la vista? (la regla, sin llamadas al sistema, para poder probarla)"""
    if not visible or has_owner or cloaked or title_len <= 0:
        return False
    if ex_style & WS_EX_TOOLWINDOW and not ex_style & WS_EX_APPWINDOW:
        return False
    return True


def x_counts(types, states, pid):
    """¿Esta ventana de X11 es una aplicación a la vista? `types` y `states` son los nombres de átomos que declara."""
    if not pid or pid <= 0:
        return False
    if any(ty in X_IGNORED_TYPES for ty in types):
        return False
    return "_NET_WM_STATE_SKIP_TASKBAR" not in states


# ----------------------------------------------------------------------------------------------- Windows
def _windows_pids():
    from ctypes import wintypes
    user32, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [enum_proc, wintypes.LPARAM]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindow.argtypes, user32.GetWindow.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
    user32.GetWindowLongW.argtypes, user32.GetWindowLongW.restype = [wintypes.HWND, ctypes.c_int], ctypes.c_long
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    pids = set()

    def visit(hwnd, _lparam):
        try:
            cloaked = wintypes.DWORD(0)
            if dwm.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked)) != 0:
                cloaked = wintypes.DWORD(0)
            if win_counts(bool(user32.IsWindowVisible(hwnd)), bool(user32.GetWindow(hwnd, GW_OWNER)),
                          user32.GetWindowLongW(hwnd, GWL_EXSTYLE), user32.GetWindowTextLengthW(hwnd),
                          bool(cloaked.value)):
                pid = wintypes.DWORD(0)
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value:
                    pids.add(int(pid.value))
        except Exception:
            pass
        return True
    user32.EnumWindows(enum_proc(visit), 0)
    return pids


# ----------------------------------------------------------------------------------------------- Linux (X11)
_X = {"tried": False, "lib": None, "dpy": None, "root": None, "atoms": {}, "handler": None, "errors": 0}
_lock = threading.Lock()


def _x_init():
    if _X["tried"]:
        return _X["dpy"] is not None
    _X["tried"] = True
    try:
        import ctypes.util
        lib = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
        vp, ci, cl = ctypes.c_void_p, ctypes.c_int, ctypes.c_ulong
        lib.XOpenDisplay.argtypes, lib.XOpenDisplay.restype = [ctypes.c_char_p], vp
        lib.XDefaultRootWindow.argtypes, lib.XDefaultRootWindow.restype = [vp], cl
        lib.XInternAtom.argtypes, lib.XInternAtom.restype = [vp, ctypes.c_char_p, ci], cl
        lib.XGetAtomName.argtypes, lib.XGetAtomName.restype = [vp, cl], ctypes.c_void_p
        lib.XGetWindowProperty.argtypes = [vp, cl, cl, ctypes.c_long, ctypes.c_long, ci, cl, ctypes.POINTER(cl),
                                           ctypes.POINTER(ci), ctypes.POINTER(cl), ctypes.POINTER(cl),
                                           ctypes.POINTER(vp)]
        lib.XGetWindowProperty.restype = ci
        lib.XFree.argtypes, lib.XFree.restype = [vp], ci
        lib.XSync.argtypes, lib.XSync.restype = [vp, ci], ci
        lib.XSetErrorHandler.argtypes, lib.XSetErrorHandler.restype = [vp], vp
        dpy = lib.XOpenDisplay(None)
        if not dpy:
            return False

        def swallow(_display, _event):                          # una ventana que desaparece a mitad de lectura no mata la app
            _X["errors"] += 1
            return 0
        _X["handler"] = ctypes.CFUNCTYPE(ci, vp, vp)(swallow)
        _X.update(lib=lib, dpy=dpy, root=lib.XDefaultRootWindow(dpy))
        return True
    except Exception:
        _X["dpy"] = None
        return False


def _atom(name):
    cache = _X["atoms"]
    if name not in cache:
        cache[name] = _X["lib"].XInternAtom(_X["dpy"], name.encode(), 0)
    return cache[name]


def _x_prop(win, name, req_type=0):
    """Valores (enteros de 32 bits) de una propiedad de la ventana; None si no existe."""
    lib, dpy = _X["lib"], _X["dpy"]
    actual, fmt, n, rest, data = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p()
    status = lib.XGetWindowProperty(dpy, win, _atom(name), 0, 4096, 0, req_type or 0, ctypes.byref(actual),
                                    ctypes.byref(fmt), ctypes.byref(n), ctypes.byref(rest), ctypes.byref(data))
    try:
        if status != 0 or not actual.value or fmt.value != 32 or not data.value:
            return None
        arr = ctypes.cast(data, ctypes.POINTER(ctypes.c_ulong))                 # formato 32 = «long» de C
        return [int(arr[i]) for i in range(n.value)]
    finally:
        if data.value:
            lib.XFree(data)


def _atom_name(value):
    lib = _X["lib"]
    ptr = lib.XGetAtomName(_X["dpy"], value)
    if not ptr:
        return ""
    try:
        return ctypes.cast(ptr, ctypes.c_char_p).value.decode("ascii", "replace")
    finally:
        lib.XFree(ptr)


def _x11_pids():
    with _lock:
        if not _x_init():
            return None
        lib, dpy = _X["lib"], _X["dpy"]
        old = lib.XSetErrorHandler(ctypes.cast(_X["handler"], ctypes.c_void_p))
        try:
            clients = _x_prop(_X["root"], "_NET_CLIENT_LIST")
            if clients is None:                                  # sin gestor de ventanas moderno no hay lista fiable
                return None
            pids = set()
            for win in clients:
                pid = (_x_prop(win, "_NET_WM_PID") or [0])[0]
                types = [_atom_name(a) for a in (_x_prop(win, "_NET_WM_WINDOW_TYPE") or [])]
                states = [_atom_name(a) for a in (_x_prop(win, "_NET_WM_STATE") or [])]
                if x_counts(types, states, pid):
                    pids.add(pid)
            lib.XSync(dpy, 0)
            return pids
        finally:
            lib.XSetErrorHandler(old)


def windowed_pids():
    """PID de los procesos con una ventana de aplicación a la vista; None si en este equipo no se puede saber."""
    try:
        if sys.platform.startswith("win"):
            return _windows_pids()
        if sys.platform.startswith("linux"):
            return _x11_pids()
    except Exception:
        pass
    return None


def supported():
    return windowed_pids() is not None
