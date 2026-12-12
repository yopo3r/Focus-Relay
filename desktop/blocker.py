"""Motor de bloqueo de aplicaciones de escritorio.

Funciona igual en Windows y Linux gracias a psutil. No depende de
hooks del sistema operativo: se basa en revisar periódicamente los
procesos activos, así que la "intensidad" del bloqueo se traduce en
distintas estrategias sobre esa misma lista de procesos:

- strict:         cierra cualquier proceso bloqueado apenas se detecta.
- warn:           avisa (notificación) y da unos segundos de gracia
                   antes de cerrar, para no cortar de golpe.
- prevent_launch: no toca lo que ya estaba abierto al iniciar la sesión
                   de estudio; solo cierra procesos bloqueados que
                   aparezcan DESPUÉS de que la sesión empezó.

Lista de bloqueados (por defecto) o lista de permitidos (`apps_list_mode = "allow"`): en el segundo caso se cierran las
aplicaciones con una ventana a la vista que NO están en la lista (ver appwin.py), con las mismas tres intensidades.
"""
import os
import time

import appwin
import psutil


def list_running_processes():
    """Nombres únicos de procesos corriendo ahora mismo, para el picker."""
    names = {}
    for p in psutil.process_iter(["name"]):
        try:
            name = p.info.get("name")
            if name:
                names[name.lower()] = name
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return sorted(names.values(), key=str.lower)


def list_window_apps():
    """Nombres de las aplicaciones con una ventana a la vista (para elegir las permitidas); None si no se puede saber."""
    pids = appwin.windowed_pids()
    if pids is None:
        return None
    names = {}
    for pid in pids:
        try:
            name = psutil.Process(pid).name()
        except (psutil.Error, OSError):
            continue
        if name and name.lower() not in PROTECTED:
            names[name.lower()] = name
    return sorted(names.values(), key=str.lower)


# Nunca se cierran, aunque el usuario los agregue por error a la lista (cerrarlos dejaría el sistema inutilizable).
PROTECTED = frozenset({
    "explorer.exe", "winlogon.exe", "csrss.exe", "wininit.exe", "services.exe", "lsass.exe", "svchost.exe",
    "dwm.exe", "smss.exe", "system", "taskmgr.exe", "systemd", "init", "launchd", "kernel_task", "loginwindow",
    "xorg", "xwayland", "gnome-shell", "plasmashell", "kwin_x11", "kwin_wayland", "dbus-daemon", "sshd",
})


def _own_pids():
    """PID de esta app y de sus procesos padre (por ejemplo la terminal o el lanzador que la abrió)."""
    pids = set()
    try:
        p = psutil.Process(os.getpid())
        while p is not None and p.pid not in pids:
            pids.add(p.pid)
            p = p.parent()
    except (psutil.Error, OSError):
        pids.add(os.getpid())
    return pids


# Piezas del escritorio y del sistema que pueden tener una ventana pero nunca son «una aplicación»: en el modo de lista
# de permitidos tampoco se tocan, aunque el usuario no las haya incluido.
SHELL_COMPONENTS = frozenset({
    "applicationframehost.exe", "textinputhost.exe", "shellexperiencehost.exe", "startmenuexperiencehost.exe",
    "searchhost.exe", "searchapp.exe", "sihost.exe", "ctfmon.exe", "lockapp.exe", "logonui.exe", "fontdrvhost.exe",
    "runtimebroker.exe", "dllhost.exe", "widgets.exe", "securityhealthsystray.exe", "csrss.exe", "conhost.exe",
    "cinnamon", "cinnamon-session", "cinnamon-launcher", "cinnamon-screensaver", "cinnamon-panel", "muffin", "nemo-desktop",
    "xfce4-panel", "xfdesktop", "xfwm4", "mate-panel", "marco", "plasma-desktop", "budgie-panel", "budgie-wm", "lxpanel",
    "lxsession", "openbox", "i3", "sway", "polybar", "tint2", "mutter", "ibus-daemon", "fcitx", "fcitx5",
    "xdg-desktop-portal", "gnome-keyring-daemon", "polkit-gnome-authentication-agent-1", "nm-applet", "blueman-applet",
    "pipewire", "pulseaudio", "wireplumber", "gvfsd", "at-spi-bus-launcher",
})


def _key(name):
    """Nombre sin mayúsculas ni «.exe», para que «Chrome» y «chrome.exe» sean la misma aplicación."""
    n = str(name or "").strip().lower()
    return n[:-4] if n.endswith(".exe") else n


class BlockEngine:
    def __init__(self, notifier=None, on_block=None):
        # notifier(title, message) -> None ; opcional, para notificaciones.
        # on_block(nombre, tipo, gracia) -> None ; avisa con una ventanita: tipo «warn» (se cerrará) o «closed» (se cerró).
        self.notifier = notifier
        self.on_block = on_block
        self._baseline_pids = set()   # usado en modo prevent_launch
        self._warned = {}             # pid -> timestamp límite (modo warn)
        self._session_active = False

    def _matching_processes(self, blocked_names):
        blocked = {b.strip().lower() for b in blocked_names if b and b.strip()}
        if not blocked:
            return []
        matches = []
        own = _own_pids()
        attrs = ["pid", "name"] if os.name == "nt" else ["pid", "name", "exe"]   # en Windows pedir la ruta de cada proceso es lento
        for p in psutil.process_iter(attrs):
            try:
                if p.pid in own:
                    continue
                name = (p.info.get("name") or "").lower()
                exe = p.info.get("exe") or ""
                exe_base = os.path.basename(exe).lower() if exe else ""
                if name in PROTECTED or exe_base in PROTECTED:
                    continue
                if name in blocked or exe_base in blocked:
                    matches.append(p)
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        return matches

    def _allowed_pids(self, allowed):
        """PID de los procesos permitidos (por nombre) más el de esta app: lo que ellos abren también se permite."""
        pids = {os.getpid()}
        for p in psutil.process_iter(["pid", "name"]):
            try:
                if _key(p.info.get("name")) in allowed:
                    pids.add(p.pid)
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        return pids

    def _intruders(self, allowed_names):
        """Modo «lista de permitidos»: procesos con una ventana de aplicación a la vista que no están en la lista.
        Lista vacía o escritorio sin lista de ventanas: no se hace nada (cerrar «todo» sería un desastre)."""
        allowed = {_key(a) for a in allowed_names if a and str(a).strip()}
        if not allowed:
            return []
        pids = appwin.windowed_pids()
        if not pids:
            return []
        own = _own_pids()
        trusted = self._allowed_pids(allowed)
        out = []
        for pid in pids:
            if pid in own:
                continue
            try:
                p = psutil.Process(pid)
                name = _key(p.name())
                try:
                    exe = _key(os.path.basename(p.exe()))
                except (psutil.Error, OSError):
                    exe = ""
                if {name, exe} & {_key(x) for x in PROTECTED | SHELL_COMPONENTS}:
                    continue
                if name in allowed or exe in allowed:
                    continue
                if any(par.pid in trusted for par in p.parents()):          # lo que abre una app permitida, se permite
                    continue
                out.append(p)
            except (psutil.Error, OSError):
                continue
        return out

    def _targets(self, config):
        """Procesos sobre los que actuar ahora, según el tipo de lista."""
        if config.get("apps_list_mode") == "allow":
            return self._intruders(config.get("allowed_apps", []))
        return self._matching_processes(config.get("blocked_apps", []))

    def _announce(self, name, kind, grace=0):
        if self.on_block:
            try:
                self.on_block(name, kind, grace)
            except Exception:
                pass
            return True
        return False

    def _kill(self, proc, suffix=""):
        try:
            name = proc.name()
        except Exception:
            name = "?"
        self._announce(name, "closed" + suffix)
        try:
            proc.terminate()
            try:
                proc.wait(timeout=1.5)
            except psutil.TimeoutExpired:
                proc.kill()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    def _notify(self, title, message):
        if self.notifier:
            try:
                self.notifier(title, message)
            except Exception:
                pass

    def enforce(self, config, block_active):
        """Un ciclo de revisión. Llamar periódicamente desde un loop."""
        mode = config.get("mode", "warn")
        grace = float(config.get("grace_seconds", 10) or 0)

        if not block_active:
            if self._session_active:
                self._baseline_pids.clear()
                self._warned.clear()
            self._session_active = False
            return

        if not self._session_active:
            # La sesión de estudio recién empezó.
            self._session_active = True
            self._warned.clear()
            if mode == "prevent_launch":
                self._baseline_pids = {p.pid for p in self._targets(config)}

        matches = self._targets(config)
        now = time.time()
        sfx = "_allow" if config.get("apps_list_mode") == "allow" else ""      # el aviso dice «no está en tu lista de permitidas»

        for proc in matches:
            pid = proc.pid
            if mode == "strict":
                self._kill(proc, sfx)
            elif mode == "prevent_launch":
                if pid not in self._baseline_pids:
                    self._kill(proc, sfx)
            else:  # "warn"
                if pid not in self._warned:
                    self._warned[pid] = now + grace
                    try:
                        name = proc.name()
                    except Exception:
                        name = "una aplicación bloqueada"
                    if not self._announce(name, "warn" + sfx, int(grace)):
                        self._notify(
                            "Focus Relay",
                            f"{name} se cerrará en {int(grace)}s (sesión de estudio activa).",
                        )
                elif now >= self._warned[pid]:
                    self._kill(proc, sfx)

        # Limpia el seguimiento de procesos que ya no existen.
        alive = {p.pid for p in matches}
        for pid in list(self._warned.keys()):
            if pid not in alive:
                del self._warned[pid]
