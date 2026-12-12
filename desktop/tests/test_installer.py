import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "packaging"))
import installer_gui as ig  # noqa: E402  (no importa tkinter hasta main())


class InstallerGuiTests(unittest.TestCase):
    def test_every_text_has_every_language(self):
        for key, row in ig._T.items():
            self.assertEqual(len(row), len(ig.LANGS), key)
            self.assertTrue(all(x.strip() for x in row), key)

    def test_detect_lang(self):
        self.assertEqual(ig.detect_lang({"LANG": "fr_FR.UTF-8"}), "fr")
        self.assertEqual(ig.detect_lang({"FR_LANG": "ja", "LANG": "es_CL"}), "ja")
        self.assertEqual(ig.tr("install", "xx"), "Install")

    def test_plan_follows_options(self):
        base = [k for k, _ in ig.plan({}, "/app", "py")]
        self.assertEqual(base, ["step_env", "step_deps", "step_links"])
        steps = dict(ig.plan({"startup": True, "tasks": True}, "/app", "py"))
        self.assertEqual(len(steps["step_startup"]), 2)
        self.assertIn("startup_tasks=True", steps["step_startup"][1][2])

    def test_shortcut_script_quotes_paths(self):
        s = ig.shortcut_script("C:\\Users\\O'Brien\\Focus", True)
        self.assertIn("O''Brien", s)
        self.assertIn("'Desktop'", s)
        self.assertNotIn("'Desktop'", ig.shortcut_script("C:\\x", False))


LANGS = ("es", "en", "fr", "pt", "de", "it", "nl", "ru", "ja", "ko", "zh")
ROOT = os.path.dirname(HERE)
SCRIPTS = ("install_linux.sh", os.path.join("packaging", "install_linux_bundle.sh"))


class LinuxScriptsTests(unittest.TestCase):
    def test_scripts_parse_in_every_posix_shell_and_translate_every_message(self):
        shells = [s for s in (shutil.which("dash"), shutil.which("bash"), shutil.which("sh")) if s]
        for rel in SCRIPTS:
            path = os.path.join(ROOT, rel)
            for shell in shells:
                self.assertEqual(subprocess.call([shell, "-n", path]), 0, (rel, shell))
            with open(path, encoding="utf-8") as f:
                text = f.read()
            self.assertTrue(text.startswith("#!/bin/sh"), rel)          # sin bashismos: Alpine, Void… no traen bash
            keys = set(re.findall(r"^\s+\*:(\w+)\)", text, re.M))
            self.assertTrue({"DONE"} <= keys, rel)
            for key in keys:
                for code in LANGS:                                      # el inglés es el valor por defecto («*:»)
                    prefix = r"\*" if code == "en" else code
                    self.assertRegex(text, rf"(?m)^\s+{prefix}:{key}\) echo \"", (rel, key, code))
            for bashism in ("[[", "pipefail", "${LANG_CODE:0:2}", "local "):
                self.assertNotIn(bashism, text, (rel, bashism))


class LinuxInstallerTests(unittest.TestCase):
    """install_linux.sh con gestores de paquetes simulados: no instala nada en el equipo que corre las pruebas."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.work = os.path.join(self.tmp, "app")                      # copia: el script hace cd a su carpeta
        os.makedirs(self.work)
        shutil.copy(os.path.join(ROOT, "install_linux.sh"), self.work)
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        self.log = os.path.join(self.tmp, "calls.log")
        for tool in ("dirname", "cut", "id", "sh", "rm", "echo", "cat"):   # lo mínimo que usa el script
            src = shutil.which(tool, path="/usr/bin:/bin") or shutil.which(tool)       # el binario real, no un envoltorio del PATH
            if src and tool != "id":
                os.symlink(src, os.path.join(self.bin, tool))

    @staticmethod
    def _read(path):
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as f:
            return f.read().splitlines()

    def stub(self, name, body):
        path = os.path.join(self.bin, name)
        with open(path, "w") as f:
            f.write("#!/bin/sh\n" + body)
        os.chmod(path, 0o755)

    def run_script(self, *args, env=None, uid="0"):
        self.stub("id", f'echo {uid}\n')
        e = {"PATH": self.bin, "HOME": self.tmp, "FR_LANG": "en", "LC_ALL": "", "LANG": ""}
        e.update(env or {})
        r = subprocess.run([shutil.which("sh"), os.path.join(self.work, "install_linux.sh"), *args],
                           capture_output=True, text=True, env=e, timeout=60)
        calls = self._read(self.log)
        return r, calls

    def pm_stub(self, name, fail_on=()):
        """Gestor de paquetes falso: anota cada llamada y falla si se le pide alguno de los paquetes `fail_on`."""
        cond = " ".join(f'*"{p}"*) exit 1;;' for p in fail_on)
        self.stub(name, f'echo "{name} $*" >> "{self.log}"\ncase "$*" in {cond} esac\nexit 0\n')

    def test_dry_run_shows_the_right_command_for_each_family(self):
        expected = {"apt-get": "apt-get install -y python3 python3-venv python3-pip python3-tk",
                    "dnf": "dnf install -y python3 python3-pip python3-tkinter",
                    "yum": "yum install -y python3 python3-pip python3-tkinter",
                    "pacman": "pacman -S --needed --noconfirm python python-pip tk",
                    "zypper": "zypper --non-interactive install python3 python3-pip python3-tk",
                    "apk": "apk add python3 py3-pip python3-tkinter",
                    "xbps-install": "xbps-install -Sy python3 python3-pip python3-tkinter"}
        for pm, cmd in expected.items():
            r, _ = self.run_script("--packages-only", env={"FR_PM": pm, "FR_DRY_RUN": "1"})
            self.assertEqual(r.returncode, 0, (pm, r.stderr))
            self.assertIn("+ " + cmd, r.stdout, pm)
            self.assertIn("libnotify", r.stdout, pm)                   # notify-send con el nombre de cada distribución

    def test_package_manager_is_detected_from_the_system(self):
        self.pm_stub("pacman")
        r, calls = self.run_script("--packages-only")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0].startswith("pacman -S --needed --noconfirm python python-pip tk python-gobject"))

    def test_everything_goes_in_one_command_when_all_packages_exist(self):
        self.pm_stub("dnf")
        r, calls = self.run_script("--packages-only")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(calls), 1)                                # una sola contraseña
        self.assertIn("libayatana-appindicator-gtk3", calls[0])

    def test_an_unavailable_optional_package_does_not_abort_the_installation(self):
        """En Ubuntu 20.04 no existe gir1.2-ayatanaappindicator3-0.1: se instala lo demás y la alternativa."""
        self.pm_stub("apt-get", fail_on=("gir1.2-ayatanaappindicator3-0.1",))
        r, calls = self.run_script("--packages-only")
        self.assertEqual(r.returncode, 0, r.stderr)
        joined = "\n".join(calls)
        self.assertIn("apt-get update", joined)                       # listas viejas: se refrescan (una sola vez)
        self.assertEqual(sum(1 for c in calls if c == "apt-get update"), 1)
        self.assertIn("apt-get install -y python3 python3-venv python3-pip python3-tk\n", joined + "\n")
        self.assertIn("apt-get install -y gir1.2-appindicator3-0.1", joined)
        self.assertIn("apt-get install -y libnotify-bin", joined)

    def test_unknown_package_manager_lists_what_to_install_by_hand(self):
        r, calls = self.run_script("--packages-only", env={"FR_PM": "nix"})
        self.assertEqual(r.returncode, 0)
        self.assertEqual(calls, [])
        self.assertIn("Could not recognise your package manager", r.stdout)
        self.assertIn("tkinter", r.stdout)
        self.assertIn("notify-send", r.stdout)
        r, _ = self.run_script("--packages-only", env={"FR_PM": "nix", "FR_LANG": "ja"})
        self.assertIn("パッケージマネージャー", r.stdout)               # en el idioma pedido

    def test_without_root_sudo_or_doas_it_prints_the_command_to_run_as_root(self):
        self.pm_stub("pacman")
        r, calls = self.run_script("--packages-only", uid="1000")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(calls, [])                                    # no intentó instalar nada
        self.assertIn("neither sudo nor doas", r.stdout)
        self.assertIn("pacman -S --needed --noconfirm python", r.stdout)

    def test_uses_sudo_or_doas_when_not_root(self):
        self.pm_stub("apk")
        self.stub("doas", f'echo "doas $*" >> "{self.log}"\nexec "$@"\n')
        r, calls = self.run_script("--packages-only", uid="1000")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(calls[0].startswith("doas apk add python3 py3-pip python3-tkinter"), calls)
        self.stub("sudo", f'echo "sudo $*" >> "{self.log}"\nexec "$@"\n')
        os.remove(self.log)
        r, calls = self.run_script("--packages-only", uid="1000")
        self.assertTrue(calls[0].startswith("sudo apk add"), calls)    # sudo tiene prioridad sobre doas
        self.assertIn("password", r.stdout)

    def test_no_packages_flag_and_env_skip_the_system_step(self):
        self.pm_stub("apt-get")
        for args, env in ((("--no-packages",), {}), ((), {"FR_NO_PACKAGES": "1"})):
            if os.path.exists(self.log):
                os.remove(self.log)
            self.run_script(*args, env=env)                            # falla después (sin Python), pero sin instalar
            self.assertFalse(os.path.exists(self.log), (args, env))

    def test_python_too_old_or_without_tkinter_stops_with_a_clear_message(self):
        self.stub("python3", "exit 1\n")                              # ni siquiera es 3.9
        r, _ = self.run_script("--no-packages", env={"PYTHON": "python3"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("Python 3.9 or newer is required", r.stdout)
        self.stub("python3", 'case "$*" in *tkinter*) exit 1;; esac\nexit 0\n')   # 3.9+ pero sin tkinter
        r, _ = self.run_script("--no-packages", env={"FR_LANG": "es", "PYTHON": "python3"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("Falta el módulo tkinter", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.work, ".venv")))

    def test_a_python_with_tkinter_is_preferred_over_one_that_shadows_it_without(self):
        self.stub("python3", 'case "$*" in *tkinter*) exit 1;; esac\nexit 0\n')      # p. ej. el de pyenv
        self.stub("python3.12", 'case "$1" in -m) mkdir -p "$4/bin"; printf "#!/bin/sh\\nexit 0\\n" > "$4/bin/python"; '
                  f'chmod +x "$4/bin/python"; echo "venv con python3.12" >> "{self.log}"; exit 0;; esac\nexit 0\n')
        r, calls = self.run_script("--no-packages")
        self.assertIn("venv con python3.12", calls)                    # el venv se crea con el que sí tiene tkinter

    def test_a_broken_venv_is_rebuilt(self):
        os.makedirs(os.path.join(self.work, ".venv", "bin"))
        with open(os.path.join(self.work, ".venv", "bin", "python"), "w") as f:
            f.write("#!/nonexistent/python\n")                        # intérprete que ya no existe (cambió la distribución)
        os.chmod(os.path.join(self.work, ".venv", "bin", "python"), 0o755)
        self.stub("python3", 'case "$1" in -m) echo "venv nuevo" >> "' + self.log + '"; exit 1;; esac\nexit 0\n')
        r, calls = self.run_script("--no-packages", env={"FR_LANG": "fr"})
        self.assertIn("venv nuevo", calls)                             # se rehízo en vez de reutilizarlo
        self.assertIn("Impossible de créer l'environnement virtuel", r.stdout)


if __name__ == "__main__":
    unittest.main()
