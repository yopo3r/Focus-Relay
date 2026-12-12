"""«No molestar» del escritorio mientras dura un bloque de enfoque.

Silencia las notificaciones del escritorio (Linux: Cinnamon, GNOME y XFCE) cuando empieza un Temporizador o la fase de
trabajo de un Pomodoro, y las devuelve a como estaban cuando termina. Reglas que no se rompen:

* Solo se toca algo si el escritorio ya tenía las notificaciones activas: si el usuario ya estaba en «No molestar», no
  se cambia nada y tampoco se «restaura» nada al terminar.
* Antes de cambiar el ajuste se anota su valor anterior en un archivo (`dnd_state.json`). Si la app se cierra de golpe
  con el modo activado, al abrirse de nuevo `recover()` lo devuelve a como estaba.
* Todo comando externo tiene tiempo máximo, y si falla no se reintenta en bucle.

Windows no ofrece una forma documentada y segura de activar la «Asistencia de concentración» desde una aplicación:
ahí no se toca nada y la interfaz solo explica cómo programarla en Windows. Esta parte es lógica sin interfaz (se prueba
con un ejecutor de comandos falso)."""
import json
import os
import platform
import shutil
import subprocess
import threading
import time

TIMEOUT = 3.0                 # segundos máximos por comando externo
RETRY_AFTER = 30.0            # tras un fallo no se vuelve a intentar antes de esto


def run_command(args, timeout=TIMEOUT):
    """(código, salida) de un comando; (127, '') si no existe o se pasa del tiempo."""
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or "").strip()
    except (OSError, subprocess.SubprocessError):
        return 127, ""


def desktop_name(env=None, system=None):
    """'windows', 'cinnamon', 'gnome', 'xfce', 'kde', 'mate', 'otro' o '' si no se puede saber."""
    if (system or platform.system()) == "Windows":
        return "windows"
    env = os.environ if env is None else env
    raw = ":".join(filter(None, (env.get("XDG_CURRENT_DESKTOP"), env.get("DESKTOP_SESSION")))).lower()
    tokens = {x for x in raw.replace(";", ":").split(":") if x}
    if tokens & {"x-cinnamon", "cinnamon"}:
        return "cinnamon"
    if tokens & {"gnome", "ubuntu", "gnome-xorg", "gnome-wayland"}:
        return "gnome"
    if "xfce" in tokens or "xubuntu" in tokens:
        return "xfce"
    if tokens & {"kde", "plasma"}:
        return "kde"
    if "mate" in tokens:
        return "mate"
    return "otro" if tokens else ""


class _GSettings:
    """Una clave booleana de gsettings (Cinnamon, GNOME)."""

    def __init__(self, name, schema, key, engaged, run):
        self.name, self.schema, self.key, self.engaged_value, self.run = name, schema, key, engaged, run

    def available(self):
        if not shutil.which("gsettings") and self.run is run_command:
            return False
        rc, out = self.run(["gsettings", "list-keys", self.schema])
        return rc == 0 and self.key in out.split()

    def read(self):
        rc, out = self.run(["gsettings", "get", self.schema, self.key])
        return out.strip() if rc == 0 and out.strip() in ("true", "false") else None

    def write(self, value):
        return self.run(["gsettings", "set", self.schema, self.key, value])[0] == 0


class _Xfconf:
    """La propiedad `/do-not-disturb` de xfce4-notifyd."""
    name, engaged_value = "xfce", "true"

    def __init__(self, run):
        self.run = run

    def available(self):
        if not shutil.which("xfconf-query") and self.run is run_command:
            return False
        return True

    def read(self):
        rc, out = self.run(["xfconf-query", "-c", "xfce4-notifyd", "-p", "/do-not-disturb"])
        if rc == 0 and out.strip() in ("true", "false"):
            return out.strip()
        return "false" if rc != 127 else None          # sin propiedad todavía: equivale a «apagado»

    def write(self, value):
        return self.run(["xfconf-query", "-c", "xfce4-notifyd", "-p", "/do-not-disturb", "-n", "-t", "bool", "-s", value])[0] == 0


def make_backend(desktop, run=run_command):
    if desktop == "cinnamon":
        return _GSettings("cinnamon", "org.cinnamon.desktop.notifications", "display-notifications", "false", run)
    if desktop == "gnome":
        return _GSettings("gnome", "org.gnome.desktop.notifications", "show-banners", "false", run)
    if desktop == "xfce":
        return _Xfconf(run)
    return None


class Controller:
    """Activa y devuelve el «No molestar». `update(quiere)` es idempotente: se puede llamar en cada sondeo."""

    def __init__(self, state_path, desktop=None, run=run_command, clock=time.time):
        self.path = state_path
        self.run = run
        self.clock = clock
        self.desktop = desktop_name() if desktop is None else desktop
        self.backend = make_backend(self.desktop, run)
        self.engaged = False
        self.respecting_user = False      # el usuario ya tenía «No molestar»: se respeta hasta que termine el bloque
        self.last_error = ""
        self._retry_at = 0.0

    # ---- estado para la interfaz
    def status(self):
        """('ok', escritorio) si se puede usar; si no ('windows' | 'sin-herramienta' | 'no-compatible', escritorio)."""
        if self.desktop == "windows":
            return "windows", self.desktop
        if self.backend is None:
            return "no-compatible", self.desktop
        if not self.backend.available():
            return "sin-herramienta", self.desktop
        return "ok", self.desktop

    # ---- archivo de respaldo del valor anterior
    def _save_state(self, prior):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"desktop": self.desktop, "prior": prior, "since": int(self.clock())}, f)
        os.replace(tmp, self.path)

    def _load_state(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) and data.get("prior") in ("true", "false") else None
        except (OSError, ValueError):
            return None

    def _drop_state(self):
        try:
            os.remove(self.path)
        except OSError:
            pass

    # ---- operaciones
    def engage(self):
        """Silencia las notificaciones. False si no se pudo o si el usuario ya estaba en «No molestar» (no se toca nada)."""
        if self.engaged:
            return True
        be = self.backend
        if be is None or self.desktop == "windows":
            return False
        if self.clock() < self._retry_at:
            return False
        if not be.available():
            return self._fail("sin-herramienta")
        prior = be.read()
        if prior is None:
            return self._fail("lectura")
        if prior == be.engaged_value:                 # ya estaba silenciado por el usuario: se respeta y no se restaura nada
            self.respecting_user = True
            self.last_error = ""
            return False
        try:
            self._save_state(prior)                   # primero la nota de cómo estaba, después el cambio
        except OSError:
            return self._fail("estado")
        if not be.write(be.engaged_value):
            self._drop_state()
            return self._fail("escritura")
        self.engaged = True
        self.last_error = ""
        return True

    def release(self):
        """Devuelve el ajuste a como estaba. No hace nada si esta instancia no lo había cambiado."""
        state = self._load_state()
        if not self.engaged and state is None:
            return False
        self.engaged = False
        # Se restaura con el escritorio que anotó el valor (si cambió la sesión, no se escribe en otro lado)
        be = make_backend(state["desktop"], self.run) if state and state.get("desktop") else self.backend
        if state is None or be is None:
            self._drop_state()
            return False
        ok = True
        if be.read() != state["prior"]:
            ok = be.write(state["prior"])
        if ok:
            self._drop_state()                        # si falló, el archivo queda para que `recover()` lo reintente
        else:
            self.last_error = "restaurar"
        return ok

    def recover(self):
        """Al abrir la app: si una sesión anterior se cerró con el modo activado, lo deja como estaba."""
        if self._load_state() is None:
            return False
        self.engaged = True                           # así `release()` aplica el valor guardado
        return self.release()

    def pending(self, want):
        """¿`update(want)` tendría algo que hacer? Barato: sirve para no despertar un hilo sin motivo."""
        if self.backend is None:                      # Windows u otro escritorio sin soporte: nunca hay nada que hacer
            return False
        if want:
            return not self.engaged and not self.respecting_user
        return self.engaged or self.respecting_user

    def update(self, want):
        """Pone el modo según `want` (¿hay un bloque de enfoque en marcha y la opción está activa?)."""
        if want:
            if not self.engaged and not self.respecting_user:
                self.engage()
        else:
            self.respecting_user = False
            if self.engaged:
                self.release()
        return self.engaged

    def _fail(self, why):
        self.last_error = why
        self._retry_at = self.clock() + RETRY_AFTER
        return False


class Worker:
    """Aplica `Controller.update` en un hilo aparte: los comandos externos pueden tardar unos segundos y el sondeo de la
    app (que también hace cumplir el bloqueo) no debe esperarlos. `set_want` se llama en cada sondeo y es barato."""

    def __init__(self, controller, start=True, clock=time.time):
        self.ctl = controller
        self.clock = clock
        self._want = False
        self._test_until = 0.0
        self._pause_until = 0.0
        self._wake = threading.Event()
        self._lock = threading.Lock()
        self._closed = False
        self._thread = None
        if start:
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()

    def _effective(self):
        if self.clock() < self._pause_until:          # la propia app va a avisar de algo: ese aviso tiene que verse
            return False
        return self._want or self.clock() < self._test_until

    def set_want(self, want):
        self._want = bool(want)
        if self.ctl.pending(self._effective()):
            self._wake.set()

    def step(self):
        """Un ciclo del hilo (separado para poder probarlo sin hilos)."""
        with self._lock:
            if not self._closed:
                self.ctl.update(self._effective())

    def _loop(self):
        while not self._closed:
            self._wake.wait(timeout=0.5 if (self._test_until or self._pause_until) else None)
            self._wake.clear()
            if self._pause_until and self.clock() >= self._pause_until:
                self._pause_until = 0.0
            if self._test_until and self.clock() >= self._test_until:
                self._test_until = 0.0
            try:
                self.step()
            except Exception:
                pass

    def pause(self, seconds=8.0):
        """Antes de que la app envíe una notificación propia (fin de bloque, aviso previo…): devuelve las notificaciones
        ya mismo y no las vuelve a silenciar hasta pasados `seconds` segundos. Si no está activo, no hace nada."""
        if not self.ctl.engaged:
            return False
        with self._lock:
            self._pause_until = self.clock() + seconds
            self.ctl.update(False)
        self._wake.set()                               # el hilo vigila cuándo termina la pausa
        return True

    def test(self, seconds=5.0, done=None):
        """Silencia las notificaciones `seconds` segundos para comprobar que funciona. `done(resultado)` recibe
        'ok', 'ya-activo' (el usuario ya lo tenía: no se cambia nada) o 'fallo'; se llama desde otro hilo."""
        def run():
            with self._lock:
                ok = self.ctl.engage()
                if ok:
                    self._test_until = self.clock() + seconds
            result = "ok" if ok else ("fallo" if (self.ctl.last_error or self.ctl.backend is None) else "ya-activo")
            if done:
                done(result)
            if ok:
                time.sleep(seconds)
                self._test_until = 0.0
                self._wake.set()
                if self._thread is None:
                    self.step()
        threading.Thread(target=run, daemon=True).start()

    def shutdown(self, timeout=2.0):
        """Devuelve el ajuste a como estaba antes de salir. Si los comandos tardan más que `timeout`, el archivo de
        respaldo queda y `recover()` lo restaura en el próximo inicio."""
        def run():
            with self._lock:
                self._closed = True
                self.ctl.update(False)
        th = threading.Thread(target=run, daemon=True)
        th.start()
        th.join(timeout)
        return not th.is_alive()
