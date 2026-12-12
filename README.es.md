# Focus Relay

🇬🇧 [English](README.md) · 🇪🇸 Español

[![CI](https://github.com/yopo3r/Focus-Relay/actions/workflows/ci.yml/badge.svg)](https://github.com/yopo3r/Focus-Relay/actions/workflows/ci.yml) [![Firmware](https://github.com/yopo3r/Focus-Relay/actions/workflows/firmware.yml/badge.svg)](https://github.com/yopo3r/Focus-Relay/actions/workflows/firmware.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Repositorio:** [https://github.com/yopo3r/Focus-Relay](https://github.com/yopo3r/Focus-Relay) — [versiones (actualizaciones)](https://github.com/yopo3r/Focus-Relay/releases) · [reportar un error](https://github.com/yopo3r/Focus-Relay/issues/new?template=bug_report.yml) · [proponer una mejora](https://github.com/yopo3r/Focus-Relay/issues/new?template=feature_request.yml)

Ecosistema de temporizador de estudio (Pomodoro, temporizador y cronómetro) con tres piezas que se pueden usar juntas o por separado:

| Carpeta | Qué es |
|---|---|
| [`desktop/`](desktop) | App de escritorio (Python + tkinter, Windows y Linux): panel, tareas, estadísticas, agenda, calendario, bloqueo de apps, música y premios. Funciona **sin hardware** en modo «Solo en la app». |
| [`extension/`](extension) | Extensión de Chrome mínima: bloquea sitios durante la sesión según lo que indique la app de escritorio. |
| [`firmware/`](firmware) | Sketch de Arduino para el **ESP-01S** (o un ESP32-C3 / S3 / ESP32) con pantalla OLED que hace de temporizador físico (API JSON en tu red local). Placas, conexiones y comandos de compilación en [firmware/README.md](firmware/README.md). |

![Panel](docs/dashboard.png)
![Ajustes](docs/settings.png)

## Inicio rápido (app de escritorio)

```bash
cd desktop
pip install -r requirements.txt     # Python 3.9+
python main.py
```

En Linux: `./install_linux.sh` (Debian/Ubuntu/Mint, Fedora, Arch, openSUSE, Alpine, Void) o los paquetes de tu distribución a mano (tabla en [desktop/README.md](desktop/README.md)).
Al abrir por primera vez se muestra un tutorial; elige «Solo en la app» si no tienes el dispositivo.

## Características
- Pomodoro (con descanso corto/largo y ciclos), temporizador y cronómetro; edición del tiempo tocando el número grande.
- Tareas del día con tareas automáticas por día de la semana, sesión dedicada a una tarea (▶) y tiempo acumulado por tarea.
- Estadísticas por día/semana/mes/año, metas diaria y semanal, racha, imágenes para compartir (con frase aleatoria).
- Sonido suave al terminar una sesión o cambiar de modo en el Pomodoro, y pestaña de **Ayuda** con consejos para estudiar y sacarle provecho a la app.
- Calendario sincronizado (enlace iCal), sesiones sugeridas y **Agenda** de los próximos 14 días; tus sesiones planificadas se pueden exportar a `.ics` (una vez, como archivo que se mantiene al día o como enlace de suscripción local para calendarios de escritorio; sin sincronización directa con Google/Outlook).
- **Descanso guiado** (una idea breve en cada pausa del Pomodoro), **informe por proyecto** (etiqueta las sesiones como `Proyecto / Tarea`; exporta CSV o una página HTML imprimible) y **No molestar** opcional mientras te concentras (Linux con Cinnamon, GNOME y XFCE; no disponible en Windows).
- Bloqueo de aplicaciones de escritorio (con protección para procesos críticos; aviso en una ventanita) y de sitios web (ventana propia + extensión), también durante el Cronómetro si lo eliges. Cada lista puede ser de **bloqueo** (se cierra lo listado) o de **permitidos** («allow list»: solo se puede usar lo listado; en apps, solo cuentan las que tienen una ventana a la vista).
- **Modo estricto**: confirmaciones (1 a 100) y, opcionalmente, un código aleatorio para terminar antes de tiempo; ajustes y cierre de la app protegidos durante la sesión.
- Etiqueta o tarea de las próximas sesiones elegible desde el Panel; menú de la bandeja que cambia según el estado. Puede iniciarse con el equipo **mostrando solo la mascota** (sin Panel ni ícono en la bandeja; se sale desde su menú).
- Mascota flotante opcional, a elegir entre **Luci** (una luciérnaga, la predeterminada), **Volta** (un enchufe con arco eléctrico y medidor de carga) y «Brote» (un retoño): arrástrala, cambia su tamaño y mantenla sobre las demás apps; te anima, celebra tus sesiones, crece con tu racha y, con clic derecho, **inicia una sesión al instante** (Pomodoro, Cronómetro o un Temporizador de 15 a 60 min).
- 11 idiomas (es, en, fr, pt, de, it, nl, ru, ja, ko, zh), 8 temas, tamaño de texto ajustable, respaldo/restauración de datos.
- Sin cuentas, sin telemetría: todo queda en tu equipo. Ver [PRIVACY.md](PRIVACY.md) y [SECURITY.md](SECURITY.md).

## Compatibilidad
- **App de escritorio:** Windows 10/11 y Linux (desarrollada en Windows y Linux Mint Cinnamon; X11: en sesiones solo Wayland la lista de permitidos de aplicaciones no ve las ventanas, no hace nada y lo avisa). Python 3.9 – 3.14 con Tk 8.6 o 9.0; la integración continua prueba 3.9, 3.12 y 3.14.
- **Extensión:** Chrome y Edge (Manifest V3) y Firefox 140+.
- **Firmware:** ESP8266 (ESP-01S, ESP-01, NodeMCU, D1 mini) y ESP32 / ESP32-S3 / ESP32-C3. El sketch se compila para las cuatro en cada cambio; el ESP-01S es la placa para la que se diseñó el proyecto y las variantes ESP32 aún no se han probado en hardware real.

## Desarrollo
Ver [CONTRIBUTING.md](CONTRIBUTING.md) y [CHANGELOG.md](CHANGELOG.md). Licencia [MIT](LICENSE); avisos de terceros en [desktop/THIRD_PARTY_NOTICES.md](desktop/THIRD_PARTY_NOTICES.md).
