# Política de privacidad / Privacy policy — Focus Relay

**Versión de esta política:** 1.2 · **Fecha:** 2026-11-22 · **Aplica a:** Focus Relay 4.3.0 y la extensión 4.3.0

## En breve
Focus Relay **no recoge, envía ni almacena tus datos fuera de tu equipo**. No tiene cuentas, telemetría, analítica, publicidad ni rastreadores. El autor no recibe ningún dato tuyo y no opera ningún servidor para la app.

## Qué se guarda (solo en tu equipo)
En la carpeta de datos de la app (`%APPDATA%\FocusRelayDesktop` en Windows, `~/.config/FocusRelayDesktop` en Linux; permisos restringidos al usuario en Linux/macOS): ajustes y nombre (opcional), actividades y frases, historial de sesiones, tareas, piezas de recompensa, copia del calendario que importes y eventos manuales, y, si usas No molestar, un archivo `dnd_state.json` con el valor anterior de las notificaciones del escritorio (se borra al restaurarlo). La extensión guarda solo su estado y el puerto de la app en el almacenamiento del navegador.

## Conexiones de red (todas iniciadas por ti o necesarias para la función que activas)
| Destino | Cuándo | Qué ve el tercero |
|---|---|---|
| Tu ESP-01S (red local, HTTP sin cifrar) | Si usas el dispositivo | Hora, duraciones, estado y registro de sesiones (solo en tu red) |
| `ice5.somafm.com` | Si activas la música de radio | Tu dirección IP |
| Enlace de calendario que suscribas (https) | Si lo configuras | Tu IP, ante quien aloje el enlace |
| `api.github.com` | Solo si pulsas «Buscar actualizaciones» | Tu IP; no se envía ningún dato tuyo |
| `127.0.0.1:8765` (puente local) | Siempre, solo dentro de tu equipo; si activas el enlace de suscripción, también sirve tus sesiones planificadas aquí | Nada sale del equipo |

Esos terceros tratan tus datos según sus propias políticas; el autor no tiene acceso.

## Bloqueo de apps y sitios
La app lee los nombres de procesos en ejecución para cerrar los de tu lista; la extensión consulta el dominio de la pestaña para bloquear los de tu lista. Se usa en el momento, localmente; no se guarda ni se envía.

**Lista de permitidas (opcional, 4.1):** con el modo «permitir» para aplicaciones, la app consulta además qué programas tienen una ventana abierta (en Windows, las ventanas visibles; en Linux, la lista de ventanas de tu escritorio) y cierra los que no están en tu lista; nunca toca la propia app, los procesos críticos del sistema ni lo que no tiene ventana. Con el modo «permitir» para sitios web, la extensión recibe de la app (solo dentro de tu equipo) la lista de sitios permitidos y bloquea el resto, salvo tu red local. Nada de esto se guarda ni se envía.

## Funciones nuevas de 4.0 (todas locales y opcionales)
- **No molestar:** en Linux la app ejecuta en tu equipo `gsettings` o `xfconf-query` para silenciar los avisos del escritorio mientras haces una sesión y los devuelve al terminar. No se envía nada. En Windows no está disponible.
- **Exportar sesiones planificadas:** crea un archivo `.ics` donde tú elijas (una vez, o mantenido al día). Los archivos exportados son tuyos: una vez fuera de la app, ya no los controla. El enlace de suscripción local es opcional y solo escucha en `127.0.0.1`; su clave no se incluye en los respaldos. Google Calendar y Outlook web no pueden leerlo: ahí se importa el archivo a mano.
- **Informe por proyecto y descanso guiado:** el informe se genera en tu equipo y se guarda como CSV o HTML donde tú elijas; las ideas de descanso son textos de la propia app.

## Otras opciones de 4.1 (locales)
- **Personaje de la mascota** (Luci, Volta o Brote), **inicio rápido de una sesión desde la mascota** e **inicio con el equipo mostrando solo la mascota**: son ajustes de la interfaz; no cambian qué datos se guardan ni qué sale de tu equipo.

## Tus derechos y cómo ejercerlos (acceso, rectificación, supresión, oposición, portabilidad, bloqueo)
Como todo queda en tu equipo, los ejerces tú directamente:
- **Acceso y portabilidad:** Ajustes → Datos → exportar respaldo (.zip) y exportar CSV; o abre la carpeta de datos.
- **Rectificación:** edita ajustes, tareas, actividades y eventos en la app.
- **Supresión:** borra el historial desde la pestaña Historial, o **Ajustes → Datos → «Borrar todos mis datos…»**.
- **Oposición / bloqueo:** desactiva la música, quita el enlace del calendario, usa el modo «Solo en la app» o no actives el bloqueo.

## Seguridad
Datos en archivos locales con permisos restringidos (Linux/macOS), escritura atómica, puente local solo en 127.0.0.1 con validación de `Host` y sin CORS. El enlace de calendario suscrito y la clave del enlace local nunca van en respaldos ni en registros. Limitación conocida: la comunicación con el ESP-01S es HTTP sin cifrar dentro de tu red local.

## Menores
La app no recoge datos de nadie, incluidos menores. Si un menor la usa, sus datos siguen solo en su equipo.

## Soporte y reportes públicos
Los *issues* de GitHub son públicos: no pegues datos personales, rutas con tu nombre, enlaces de calendario ni el contenido de `hang.log` sin revisarlo.

## Cambios
Esta política se actualizará en el repositorio y quedará reflejada en «Acerca de → Privacidad». Contacto: abre un issue en https://github.com/yopo3r/Focus-Relay (sin datos sensibles).

---
*English summary:* Focus Relay collects nothing and sends nothing to the author. All data stays on your device. Optional network calls (radio stream, calendar link, update check, your own ESP-01S) are listed above. You can export (Settings → Data), edit, or erase everything (Settings → Data → "Delete all my data…"). New in 4.0, all local and optional: Do Not Disturb (Linux only; runs your desktop's own gsettings/xfconf-query commands), .ics export of planned sessions (an optional subscription link listens only on 127.0.0.1, its key is excluded from backups), project reports (CSV/HTML saved where you choose).
