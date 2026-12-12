"""Apagado del equipo: la app nunca debe retrasarlo ni bloquearlo.

- Linux/macOS: SIGTERM / SIGHUP / SIGINT (lo que envía el escritorio o systemd al apagar, reiniciar o cerrar sesión)
  terminan la app de inmediato, sin diálogos de confirmación ni despedida.
- Windows: una ventana oculta de primer nivel recibe WM_QUERYENDSESSION (se responde «sí» al instante, sin bloquear el
  apagado) y WM_ENDSESSION (termina el proceso de inmediato).

La app no deja nada a medias al cerrarse de golpe: los archivos se escriben de forma atómica y el candado de instancia
lo libera el sistema operativo al terminar el proceso."""
import signal
import sys
import threading

WM_QUERYENDSESSION, WM_ENDSESSION = 0x0011, 0x0016
_keep = []              # referencias vivas (ventana y callbacks de ctypes)


def install_signals(on_end, sigs=None):
    """Registra `on_end(motivo)` para las señales de cierre. Devuelve la lista de señales registradas."""
    if sigs is None:
        sigs = [getattr(signal, n) for n in ("SIGTERM", "SIGHUP", "SIGINT", "SIGQUIT") if hasattr(signal, n)]
    done = []
    for s in sigs:
        try:
            signal.signal(s, lambda num, _frame: on_end(f"señal {signal.Signals(num).name}"))
            done.append(s)
        except (ValueError, OSError):
            pass                                              # fuera del hilo principal o señal no permitida
    return done


def pump(root, ms=250):
    """Tk solo deja correr los manejadores de señales cuando ocurre algún evento: este latido barato asegura que
    se atiendan en menos de `ms` milisegundos aunque la app esté inactiva."""
    def beat():
        try:
            root.after(ms, beat)
        except Exception:
            pass
    beat()


def install_windows_hook(on_end):
    """Windows: escucha el fin de sesión (apagar, reiniciar, cerrar sesión) desde un hilo con su propia ventana oculta."""
    if not sys.platform.startswith("win"):
        return False

    def run():
        try:
            import ctypes
            from ctypes import wintypes
            user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
            LRESULT = ctypes.c_ssize_t
            WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
            user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            user32.DefWindowProcW.restype = LRESULT
            kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
            kernel32.GetModuleHandleW.restype = wintypes.HANDLE

            def proc(hwnd, msg, wparam, lparam):
                if msg == WM_QUERYENDSESSION:
                    return 1                                  # TRUE: no nos oponemos al apagado
                if msg == WM_ENDSESSION:
                    if wparam:
                        on_end("fin de sesión de Windows")
                    return 0
                return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

            cb = WNDPROC(proc)

            class WNDCLASSW(ctypes.Structure):
                _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                            ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HANDLE), ("hIcon", wintypes.HANDLE),
                            ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HANDLE),
                            ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]

            inst = kernel32.GetModuleHandleW(None)
            cls = WNDCLASSW()
            cls.lpfnWndProc, cls.hInstance, cls.lpszClassName = cb, inst, "FocusRelayEndSession"
            user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
            if not user32.RegisterClassW(ctypes.byref(cls)):
                return
            user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                               ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                               wintypes.HANDLE, wintypes.HANDLE, wintypes.LPVOID]
            user32.CreateWindowExW.restype = wintypes.HWND
            # ventana de primer nivel (no «solo mensajes», que no recibe los avisos de apagado) y nunca visible
            hwnd = user32.CreateWindowExW(0, "FocusRelayEndSession", "Focus Relay", 0, 0, 0, 0, 0, None, None, inst, None)
            if not hwnd:
                return
            _keep.extend([cb, cls, hwnd])
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception as exc:
            print(f"[Focus Relay] apagado: no se pudo escuchar el fin de sesión ({exc})")

    threading.Thread(target=run, name="end-session", daemon=True).start()
    return True


def install(root, on_end):
    """Instala todo lo necesario para esta plataforma."""
    install_signals(on_end)
    install_windows_hook(on_end)
    pump(root)
