"""Notificaciones de escritorio y diagnóstico de la bandeja.

`pystray` solo sabe mostrar notificaciones en Windows y macOS: en Linux (AppIndicator, GTK o Xorg) su
`icon.notify()` siempre falla. Aquí se usa el servicio estándar de notificaciones del escritorio
(freedesktop, el de Cinnamon/GNOME/KDE/XFCE) con `notify-send` o, si no está, `gdbus`; ambos vienen
instalados en Linux Mint.
"""
import os
import shutil
import subprocess
import sys

APP_NAME = "Focus Relay"
IS_LINUX = sys.platform.startswith("linux")
ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon-64.png")
TIMEOUT_MS = 8000


def _env():
    from config import system_env
    return system_env()


def _run(cmd, timeout=5):
    """(código, salida) de un comando; (None, error) si no se pudo ejecutar."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=_env())
        return r.returncode, (r.stdout or r.stderr or "").strip()
    except (OSError, subprocess.SubprocessError) as exc:
        return None, str(exc)


def _icon():
    return ICON if os.path.exists(ICON) else "appointment-soon"


def send_linux(title, message):
    """True si el escritorio aceptó la notificación."""
    if shutil.which("notify-send"):
        code, _out = _run(["notify-send", "-a", APP_NAME, "-i", _icon(), "-t", str(TIMEOUT_MS), "--", title, message])
        if code == 0:
            return True
    if shutil.which("gdbus"):
        code, _out = _run(["gdbus", "call", "--session", "--dest", "org.freedesktop.Notifications",
                           "--object-path", "/org/freedesktop/Notifications",
                           "--method", "org.freedesktop.Notifications.Notify",
                           APP_NAME, "0", _icon(), title, message, "[]", "{}", str(TIMEOUT_MS)])
        if code == 0:
            return True
    return False


def send(title, message, tray_icon=None):
    """Muestra una notificación por el mejor camino disponible. True si alguno funcionó."""
    if IS_LINUX and send_linux(title, message):
        return True
    if tray_icon is not None:                       # Windows / macOS (y último intento en Linux)
        try:
            tray_icon.notify(message, title)
            return True
        except Exception:
            pass
    return False


def _os_release():
    """Datos de /etc/os-release como diccionario (vacío si no existe)."""
    out = {}
    try:
        with open("/etc/os-release", encoding="utf-8") as f:
            for line in f:
                key, sep, val = line.strip().partition("=")
                if sep:
                    out[key] = val.strip().strip('"').strip("'")
    except OSError:
        pass
    return out


# familia de distribución -> comando para instalar PyGObject, AppIndicator y notify-send
_INSTALL_HINTS = (
    ({"debian", "ubuntu", "linuxmint", "pop", "elementary", "zorin", "kali", "raspbian", "neon", "mint"},
     "sudo apt install python3-gi gir1.2-ayatanaappindicator3-0.1 libnotify-bin"),
    ({"fedora", "rhel", "centos", "rocky", "almalinux", "nobara", "amzn", "ol"},
     "sudo dnf install python3-gobject libayatana-appindicator-gtk3 libnotify"),
    ({"arch", "manjaro", "endeavouros", "cachyos", "garuda", "artix"},
     "sudo pacman -S python-gobject libayatana-appindicator libnotify"),
    ({"opensuse", "opensuse-leap", "opensuse-tumbleweed", "suse", "sles", "sled"},
     "sudo zypper install python3-gobject typelib-1_0-AyatanaAppIndicator3-0_1 libnotify-tools"),
    ({"alpine", "postmarketos"}, "sudo apk add py3-gobject3 libayatana-appindicator libnotify"),
    ({"void"}, "sudo xbps-install -S python3-gobject libayatana-appindicator libnotify"),
)


def install_hint(os_release=None):
    """Comando que instala lo que falta para la bandeja y las notificaciones en esta distribución de Linux (se reconoce por
    /etc/os-release, también las derivadas). Si no se reconoce, dice qué instalar con los nombres genéricos."""
    info = _os_release() if os_release is None else os_release
    ids = {info.get("ID", "").lower()} | set(info.get("ID_LIKE", "").lower().split())
    for family, cmd in _INSTALL_HINTS:
        if ids & family:
            return cmd
    return ("instala con el gestor de paquetes de tu distribución: PyGObject (python3-gi / python3-gobject), "
            "AppIndicator (libayatana-appindicator) y notify-send (libnotify / libnotify-bin)")


def tray_watcher():
    """¿Hay en el escritorio quien muestre íconos AppIndicator (StatusNotifierWatcher)? True / False / None si no se sabe."""
    if not IS_LINUX or not shutil.which("gdbus"):
        return None
    code, out = _run(["gdbus", "call", "--session", "--dest", "org.freedesktop.DBus",
                      "--object-path", "/org/freedesktop/DBus", "--method", "org.freedesktop.DBus.NameHasOwner",
                      "org.kde.StatusNotifierWatcher"])
    if code != 0:
        return None
    return "true" in out


def diagnose():
    """Texto con lo necesario para entender por qué no hay ícono o notificaciones (python3 main.py --diagnose)."""
    lines = ["Focus Relay · diagnóstico de bandeja y notificaciones",
             f"Python {sys.version.split()[0]} en {sys.platform}"]
    for var in ("XDG_CURRENT_DESKTOP", "XDG_SESSION_TYPE", "DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS"):
        lines.append(f"  {var} = {os.environ.get(var, '(vacío)')}")
    if not IS_LINUX:
        lines.append("Sistema no Linux: las notificaciones usan el ícono de la bandeja.")
        return "\n".join(lines)
    lines.append("Notificaciones:")
    for tool in ("notify-send", "gdbus"):
        lines.append(f"  {tool}: {shutil.which(tool) or 'NO instalado'}")
    code, out = _run(["gdbus", "call", "--session", "--dest", "org.freedesktop.DBus", "--object-path",
                      "/org/freedesktop/DBus", "--method", "org.freedesktop.DBus.NameHasOwner",
                      "org.freedesktop.Notifications"]) if shutil.which("gdbus") else (None, "")
    lines.append(f"  servicio de notificaciones activo: {('sí' if 'true' in out else 'NO') if code == 0 else 'no se pudo comprobar'}")
    ok = send_linux(APP_NAME, "Prueba de notificación: si ves esto, funcionan.")
    lines.append(f"  notificación de prueba: {'enviada (debería verse en pantalla)' if ok else 'FALLÓ'}")
    lines.append("Ícono de bandeja:")
    try:
        import pystray  # noqa: F401
        lines.append("  pystray: sí")
    except Exception as exc:
        lines.append(f"  pystray: NO ({type(exc).__name__}) → pip3 install --break-system-packages -r requirements.txt")
    for mod, ns in (("gi", None), ("AyatanaAppIndicator3", "0.1"), ("AppIndicator3", "0.1")):
        try:
            if ns is None:
                import gi  # noqa: F401
                lines.append("  python3-gi (gi): sí")
            else:
                import gi
                gi.require_version(mod, ns)
                lines.append(f"  {mod}: sí")
        except Exception as exc:
            lines.append(f"  {mod}: NO ({str(exc).splitlines()[0][:70] if str(exc) else type(exc).__name__})")
    w = tray_watcher()
    lines.append(f"  escritorio con soporte AppIndicator (StatusNotifierWatcher): "
                 f"{'sí' if w else ('NO' if w is False else 'no se pudo comprobar')}")
    if w is False:
        lines.append("  → Cinnamon: clic derecho en el panel › Applets › activa «System Tray» o «XApp Status Applet».")
    if "XFCE" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper():
        lines.append("  → XFCE: si la notificación de prueba no se ve, revisa «No molestar» en el plugin de notificaciones del panel "
                     "o en `xfce4-notifyd-config`; y agrega al panel el plugin «Área de notificación».")
    try:
        import emoji_img
        import rewards
        icons = [i for pool in rewards.POOLS.values() for i in pool]
        bad, why = emoji_img.diagnose(icons)
        lines.append("Emoji de los premios: " + ("todos se dibujan bien" if not bad else
                     f"{len(bad)} de {len(icons)} no se dibujan como imagen ({why or ' '.join(bad)}); se usa texto"))
    except Exception as exc:
        lines.append(f"Emoji de los premios: no se pudo comprobar ({exc})")
    lines.append("Si falta algo:  " + install_hint())
    return "\n".join(lines)
