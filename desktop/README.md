# Focus Relay Desktop

Capa de bloqueo de **aplicaciones de escritorio** que complementa la
extensión de navegador "Focus Relay for ESP-01S". Corre en segundo
plano (ícono en la bandeja del sistema) y solo bloquea las apps que tú
elijas mientras el ESP-01S reporta una sesión de estudio activa
(`bloqueoActivo` en `/estado`). Funciona en **Windows** y **Linux**.

## Instalación

Requiere **Python 3.9 o superior** con tkinter.

```bash
cd desktop
pip install -r requirements.txt
python main.py
```

En **Linux** lo más fácil es `./install_linux.sh` (ver más abajo), que reconoce tu distribución. A mano, instala tkinter,
PyGObject + AppIndicator (ícono de bandeja) y `notify-send` (notificaciones) con el gestor de paquetes de tu distribución:

| Distribución | Comando |
|---|---|
| Debian, Ubuntu, Linux Mint, Pop!_OS… | `sudo apt install python3-tk python3-venv python3-gi gir1.2-ayatanaappindicator3-0.1 libnotify-bin` |
| Fedora, RHEL, Rocky, Alma… | `sudo dnf install python3-tkinter python3-gobject libayatana-appindicator-gtk3 libnotify` |
| Arch, Manjaro, EndeavourOS… | `sudo pacman -S tk python-gobject libayatana-appindicator libnotify` |
| openSUSE | `sudo zypper install python3-tk python3-gobject typelib-1_0-AyatanaAppIndicator3-0_1 libnotify-tools` |
| Alpine | `sudo apk add python3-tkinter py3-gobject3 libayatana-appindicator libnotify` (más `build-base python3-dev libffi-dev linux-headers` para compilar dependencias) |
| Void | `sudo xbps-install -S python3-tkinter python3-gobject libayatana-appindicator libnotify` |

(si no ves el ícono o las notificaciones, ejecuta `python3 main.py --diagnose`; el ícono de bandeja usa AppIndicator; si instalas en un entorno virtual, créalo con
`python3 -m venv --system-site-packages venv`). Al abrir con `python3 main.py` se muestra el
Panel; si no se logra crear el ícono, la app te avisa con el motivo y funciona desde esa
ventana (al cerrarla, el programa termina). El autoinicio usa `--background` para arrancar
solo en la bandeja.

## Qué hace (la app reemplaza a la página web del ESP-01S)

El ESP-01S ya **no sirve página web**: solo expone una API (JSON) y guarda el
registro de sesiones. Todo lo que hacía la página vive ahora en el **Panel**
(clic en el ícono de bandeja): reloj en vivo con modo/iniciar/detener/+5 min,
calendario, racha, resumen semanal, frase del día, historial con etiquetas,
exportar CSV, ajustes del dispositivo (Wi-Fi/duraciones/idioma OLED), nombre,
colores por modo, etiquetas y frases, **música** por modo (ruido generado en
local o radios SomaFM) y **premios** (mismas piezas que la extensión).
La extensión sigue teniendo música y premios.

- Configuración inicial del ESP: conéctate a la red Wi-Fi **configTemporizador**
  (la pantalla OLED lo indica) y elige tu Wi-Fi.
- Escribe la IP del ESP (o `temporizador.local`) en Panel → Ajustes. La app debe
  estar abierta para que el ESP detecte un cliente.
- Migración: etiquetas y frases guardadas en el ESP se importan solas la primera
  vez. Nombre y colores guardados en el navegador no se pueden migrar.
- Idioma: el Panel soporta es/en/fr/pt/zh; las ventanas de bloqueo y de
  sesiones sugeridas siguen en español.

Al ejecutarlo aparece un ícono en la bandeja. Clic derecho →
"Bloqueo de apps…" para:

1. Escribir la IP del ESP-01S (la misma de la extensión, sin `/estado`).
2. Elegir la **intensidad del bloqueo**:
   - **Estricto**: cierra la app apenas se detecta.
   - **Con aviso previo**: notifica y da unos segundos de gracia antes de cerrarla.
   - **Solo prevenir apertura**: no toca lo que ya estaba abierto al empezar; solo cierra lo que abras *después*.
3. Agregar apps a bloquear desde la lista de procesos activos o escribiendo el nombre del ejecutable a mano.
4. Opcional: elegir el **tipo de lista**. «Bloquear» (por defecto) cierra lo listado. «Permitir» (*allow list*) cierra toda aplicación **con una ventana a la vista** que no esté en la lista; nunca toca servicios, el escritorio, procesos protegidos, la propia app ni lo que abre una app permitida. Con la lista vacía, o en un escritorio que no permite saber qué ventanas hay (Wayland puro), no hace nada y la ventana lo avisa. Las apps de la Tienda de Windows (UWP) las aloja `ApplicationFrameHost` y no se pueden cerrar así.

La configuración se guarda en:
- Windows: `%APPDATA%\FocusRelayDesktop\config.json`
- Linux: `~/.config/FocusRelayDesktop/config.json`

## Tareas, estadísticas e imágenes para compartir

**Confirmación al terminar antes de tiempo.** Al pulsar *Detener* en un Temporizador o en el trabajo de un Pomodoro, la app pregunta si estás seguro, muestra cuánto llevas y una frase motivacional. Esc o Enter equivalen a «Seguir enfocado». Puedes marcar «No volver a preguntar» o activarlo de nuevo en *Ajustes → Comportamiento*. (El cronómetro y los descansos no preguntan.)

**Pestaña Tareas.** Lista del día: agrega, marca y borra tareas. Cada día la lista se renueva; lo que quedó pendiente pasa al día siguiente (marcado como «arrastrada») y lo ya hecho desaparece de la lista. En *Tareas automáticas* eliges un texto y los días de la semana (L M X J V S D): esa tarea aparece sola en tu lista esos días. Se guardan en `tasks.json` dentro de la carpeta de configuración.

**Pestaña Estadísticas.** Por día, semana (domingo a sábado), mes, año o todo el historial, con flechas para navegar: tiempo enfocado, sesiones, % terminadas, duración media, sesión más larga, días activos, mejor día, tareas hechas, comparación con el período anterior, gráfico, desglose por modo y por actividad, racha actual/mejor y 29 logros (racha, horas, sesiones, tareas, sesiones largas). «Tiempo enfocado» no cuenta los descansos.

**Imágenes para compartir.** Botón *Compartir…* (en Estadísticas, o pulsando un logro desbloqueado): racha, resumen del período o logro, en formato cuadrado o vertical (historias), con tu nombre opcional y un mensaje editable. Usa los colores del tema activo y solo muestra cifras generales, nunca tus actividades ni tareas. Se guarda como PNG.

**Confeti.** Al terminar una sesión de enfoque (Temporizador o trabajo del Pomodoro) y con la ventana abierta, cae confeti con una tarjeta de felicitación; un clic o Esc lo cierra. Se activa o desactiva en *Ajustes → Comportamiento* (hay un botón *Probar*). Con un ESP-01S el fin de sesión se deduce de las lecturas del dispositivo, así que puede fallar si la app no logra consultarlo justo al terminar.

**Cambiar el tiempo tocando el número.** En modo «Solo en la app», con el reloj en espera (Temporizador o trabajo del Pomodoro), toca el número grande, escribe los minutos (1–99) y pulsa Enter; Esc cancela. En ese modo la tarjeta de abajo solo ajusta el descanso del Pomodoro; con dispositivo conserva las tres duraciones.

**Tutorial de bienvenida.** Se muestra una sola vez al abrir el panel por primera vez (también a quien actualiza desde una versión anterior) y recorre las pestañas en 6 pasos. Se puede repetir desde *Acerca de → Ver tutorial*.

## Acerca de y privacidad

La pestaña **Acerca de** muestra la versión, la autoría (licencia MIT), un acceso a la carpeta donde se guardan tus datos, la **declaración de privacidad** (en los 5 idiomas) y los créditos. En resumen: todo se guarda solo en tu equipo; no hay cuentas, telemetría ni publicidad; la app solo se conecta a tu ESP-01S (red local), a la radio SomaFM si activas la música y al enlace de calendario que tú suscribas. Si cambias el comportamiento de red de la app, actualiza esa declaración (textos `privItems` en `i18n.py`).

## Ícono

El ícono (cronómetro con anillo de progreso) está en `assets/` (`icon.png`, `icon.ico`, …) y se
usa en las ventanas y en la bandeja (esta última toma los colores del tema activo). En Linux,
`python3 autostart/install_autostart.py --menu` crea la entrada "Focus Relay" en el menú de
aplicaciones con su ícono; `icon_art.py` regenera los archivos.

## Modo "Solo en la app" (sin dispositivo)

En Panel → Ajustes → General → *Modo de funcionamiento* (arriba a la derecha) puedes elegir **Solo en la app**: el Temporizador,
el Cronómetro y el Pomodoro corren dentro del programa, sin ESP-01S. Funciona igual que el
firmware (descanso largo cada N ciclos, tope 99:59, sesiones de menos de 5 s no se registran) y
mantiene el bloqueo de apps (durante el trabajo del Pomodoro y, por defecto, también en el Temporizador y, si lo activas, en el Cronómetro; se puede ajustar en «Bloqueo»). Al bloquear una app aparece una ventanita de aviso. Con el modo estricto y una sesión en marcha, cerrar la app pide escribir un código, premios, música, calendario y
estadísticas. El historial se guarda en `local_sessions.json`, en la carpeta de configuración, y los
fines de bloque avisan con una notificación. Los tiempos corren con la hora del sistema, así que
siguen exactos aunque el equipo se suspenda; si cierras la app, la sesión en curso se pierde.

**Duraciones:** la tarjeta *Duraciones* del Panel cambia el tiempo del Temporizador, del trabajo
y del descanso del Pomodoro, tanto del dispositivo (se guarda en el ESP-01S) como del modo local.
Descanso largo y ciclos se editan en Ajustes.

## Temas de color

Además de Claro / Oscuro / Sistema, en Panel → Ajustes → *Tema de color* puedes elegir entre
7 temas (Dracula, Gruvbox, Nord, Solarized, Tokyo Night, Turquoise y Dark Red) y el
original "Yopo", con vista previa. **Importar tema…** acepta archivos `.theme` (formato v1 de
Notification Bridge). Cambian el encabezado, botones, tarjetas, ícono de bandeja y los
colores por defecto de los modos; "Usar colores del tema" descarta colores de modo personalizados.
Cada tema solo define 7 colores y el resto se deriva con contraste legible garantizado
(mismo motor que la extensión). Créditos de licencias en `THIRD_PARTY_NOTICES.md`.

## Apariencia

Las ventanas usan la misma paleta que la extensión y la página del ESP-01S
(índigo `#5b5bd6`, tarjetas sobre fondo azulado, encabezado en degradado) y
tienen tres temas: **Claro**, **Oscuro** y **Sistema** (sigue el tema de
Windows/macOS/GNOME). Se elige en Configuración → Apariencia y se guarda en
`config.json` (`"theme"`); al cambiarlo, las ventanas abiertas se reconstruyen.
En modo Sistema el tema se vuelve a leer cada vez que abres una ventana.

Usan la fuente Inter si está instalada y, si no, la del sistema (Segoe UI en
Windows, la sans-serif por defecto en Linux).

## Pausa de 5 minutos

Clic derecho en el ícono → "Pausar bloqueo 5 min" (y "Reanudar bloqueo"
para volver antes). No está disponible en modo Estricto, igual que en la
extensión. Al reanudar, el modo "prevenir apertura" vuelve a tomar como
punto de partida lo que esté abierto en ese momento.

## Calendario y sesiones sugeridas

Clic derecho en el ícono → "Sesiones sugeridas…" (o el botón dentro de
la ventana de configuración). La app propone sesiones de trabajo en tus
huecos libres, por ejemplo *"Estudiar Cálculo · 35 min"*. Al seleccionar
una sesión se explica el motivo.

### Cómo cargar tu calendario (botón «Calendario…»)

- **Suscripción por enlace (recomendada):** pegas una vez el enlace iCal y
  la app lo descarga sola al abrirse y cada N minutos (por defecto 60). La
  lista se actualiza sola cuando llegan cambios.
  - Google Calendar: ⋮ junto al calendario → Configuración y uso compartido →
    «Dirección secreta en formato iCal».
  - Outlook: Configuración → Calendario → Calendarios compartidos →
    «Publicar un calendario» → enlace ICS.
  - **El enlace funciona como una contraseña**: quien lo tenga puede ver tu
    calendario (en Google puedes restablecerlo). Se guarda solo en
    `config.json` (permisos 600 en Linux), se muestra oculto y nunca aparece
    en mensajes de error. Solo se aceptan enlaces https/http/webcal.
  - Google y Outlook pueden tardar horas en reflejar un cambio nuevo, y en
    cuentas institucionales el administrador puede haber desactivado la
    dirección secreta.
  - Si una descarga falla, se conserva la última copia buena.
- **Archivo .ics:** «Subir archivo…» (Google Calendar: Configuración →
  Importar y exportar → Exportar; Outlook y Apple Calendar también exportan
  `.ics`). Subir un archivo reemplaza la suscripción.

### Eventos manuales (botón «Eventos manuales…»)

Para lo que tu calendario no trae (típicamente controles y entregas):
título, tipo (evaluación / entrega / clase / otro), fecha, hora y
duración. Se mezclan con el calendario al recomendar, y los que terminaron
hace más de una semana se limpian solos.

### Cómo decide qué recomendar

Reglas simples y locales (no se envía nada a ningún servicio):

- **Evaluaciones** (prueba, control, examen, certamen, C1/C2…) → "Estudiar X".
  Se reparte en varios días: ~25 min diarios si falta más de una semana,
  ~45 min a 3-5 días y ~60 min cuando faltan 1-2 días.
- **Entregas** (entrega, tarea, informe, proyecto…) → "Avanzar X", con el
  mismo reparto.
- **Clases** (cátedra, auxiliar, laboratorio, ayudantía…) → "Repasar X"
  hasta 6 h después de terminar la clase.
- Las sesiones caben en los huecos entre eventos, con margen de 10 min
  antes y 5 después, dentro de tu horario de estudio. La duración se
  ajusta al hueco (por eso salen 35, 45 o 50 min según el espacio).
- Entiende eventos repetidos (semanales, diarios, mensuales), excepciones,
  clases canceladas/movidas y zonas horarias. Los eventos que no son clase,
  evaluación ni entrega (reuniones, almuerzo…) solo cuentan como tiempo ocupado.

### Iniciar la sesión en el ESP-01S

Selecciona una sesión y pulsa **"Iniciar sesión"** (o haz doble clic):
el dispositivo arranca un Temporizador con esa duración (p. ej. 35 min),
la sesión queda etiquetada en su historial con el nombre de la materia
(*Cálculo en Varias Variables*, *Tarea 2*…) y el bloqueo de aplicaciones
se activa solo.

Esto **requiere el firmware actualizado** (`focus_timer_esp01s.ino`
incluido junto a este programa): `POST /inicio-rapido` ahora acepta
`minutos` (1-99) y `actividad`, sin modificar el tiempo guardado del
temporizador. Sin parámetros sigue iniciando 5 min, así que el botón
"Inicio rápido" de la página del ESP no cambia. Si el firmware es el
antiguo, la app lo detecta y avisa (el dispositivo arrancaría solo 5 min).

Límites: la clasificación se basa en palabras del título del evento (si
algo no se detecta, ponle una palabra como "Control" o "Entrega"). El
calendario se guarda solo en este computador (`calendar.ics` junto a
`config.json`).

## Instalar como una aplicación normal

Hay tres caminos, de más fácil a más técnico:

1. **Programa independiente (recomendado para usuarios).** No requiere Python ni instalar nada más.
   - **Windows:** ejecuta `FocusRelay-Setup.exe` (instalador con acceso en el menú Inicio y, si quieres, en el escritorio).
   - **Linux:** descomprime `FocusRelay-linux.tar.gz`, entra a la carpeta y ejecuta `./instalar.sh`; aparece «Focus Relay» en el menú de aplicaciones. Para quitarlo: `./instalar.sh --quitar`.
   - Se generan al subir una etiqueta `v*` a GitHub (pestaña *Actions* → *Release* → descargar los artefactos), o a mano en cada sistema con `packaging\build_windows.bat` / `packaging/build_linux.sh` (usan PyInstaller con `focus_relay.spec`; no se puede compilar para Windows desde Linux ni al revés).
2. **Instalador de un clic desde el código fuente** (necesita Python): `install_windows.bat` (doble clic: abre un asistente gráfico con elección de idioma, opciones y barra de progreso) o `./install_linux.sh` (mensajes en el idioma del sistema; se fuerza con `FR_LANG=fr`). Crean un entorno propio, instalan las dependencias y dejan el acceso «Focus Relay» con su ícono. El de Linux funciona en Debian/Ubuntu/Mint, Fedora/RHEL, Arch/Manjaro, openSUSE, Alpine y Void (`apt`, `dnf`/`yum`, `pacman`, `zypper`, `apk`, `xbps`): instala en una sola orden los paquetes del sistema (con `sudo`, `doas` o directamente si ya eres root), no se detiene si algún paquete opcional no existe en tu versión, y en otras distribuciones te dice qué instalar a mano. Es `sh` POSIX (no necesita bash). Opciones: `--no-packages` (no toca el sistema: NixOS, sin permisos o paquetes ya instalados), `--packages-only`, `PYTHON=python3.12 ./install_linux.sh` (otro intérprete, 3.9 o superior), `FR_PM=dnf` (forzar el gestor) y `FR_DRY_RUN=1` (solo mostrar los comandos).
3. **A mano:** `pip install -r requirements.txt` y `python main.py`.

En el programa independiente de Linux el ícono de la bandeja usa el modo clásico (Xorg), que funciona en Mint/XFCE/Cinnamon y KDE; en GNOME puro hace falta la extensión AppIndicator. Las notificaciones usan `notify-send` (paquete `libnotify-bin` en Debian/Ubuntu/Mint, `libnotify` en Fedora/Arch/Alpine/Void, `libnotify-tools` en openSUSE). El programa independiente se compila en Ubuntu 22.04 (glibc 2.35): en distribuciones más antiguas o con musl (Alpine) usa el instalador desde el código fuente.

**Iniciar con el sistema:** interruptor en *Ajustes* («Iniciar Focus Relay con el sistema»); equivale a `autostart/install_autostart.py` y también funciona en el programa independiente. Con él se puede elegir además «Al iniciar con el sistema, mostrar solo la mascota»: no abre el Panel ni crea el ícono de la bandeja, la mascota aparece aunque esté desactivada y desde su menú (clic derecho) se abre el Panel, se inicia una sesión o se sale. Es excluyente con «abrir el Panel en Tareas».

## Sincronización con la extensión

La app publica el estado de la sesión y la lista de sitios a bloquear en `127.0.0.1:8765/estado` (solo lectura, solo este equipo; se desactiva o cambia de puerto en *Ajustes → Avanzado*; la extensión debe usar el mismo puerto en sus *Opciones*). La extensión solo aplica el bloqueo: la lista de sitios y las excepciones se editan en *Ajustes → Bloqueo → Sitios web* (no se pueden modificar durante una sesión) y el botón «Bloquear este sitio» del popup solo agrega (`POST /sitios`, con cabecera propia). Si el puerto está ocupado, la app lo avisa en la consola y la extensión no la encuentra.

## Arranque automático

```bash
python autostart/install_autostart.py          # instalar
python autostart/install_autostart.py --remove # quitar
```

- Windows: lanzador `.vbs` (sin consola) en la carpeta Inicio.
- Linux: `.desktop` en `~/.config/autostart/`.

## Cómo detecta la sesión de estudio

Igual que la extensión, consulta `http://<ip-esp>/estado` cada ~1.5 s.
Si el ESP no responde, no se bloquea nada (mismo comportamiento
"fail-open" de Focus Relay).

## Limitaciones

- No usa hooks del SO: revisa procesos cada ~1 s, así que "prevenir apertura" cierra la app apenas aparece, no impide el instante exacto de apertura.
- El nombre debe coincidir con el del Administrador de tareas (Windows, con `.exe`) o `ps`/`htop` (Linux, normalmente sin extensión).
- Procesos de otros usuarios o de sistema no se pueden cerrar sin privilegios (el error se ignora).
- Es una capa independiente de la extensión del navegador; ambas leen el mismo `/estado`.

## Agenda (v3.4.0)
- En el calendario del Panel, el botón **📅 Agenda** abre los próximos 14 días: tareas pendientes (se pueden marcar), eventos del calendario sincronizado, tareas automáticas y las sesiones sugeridas que agregaste.
- En «Sesiones sugeridas…» el botón **Agregar a mi agenda** marca una sesión para que aparezca en la Agenda.
- La frase motivacional ahora está arriba y en grande.
- Cambiar de modo (Pomodoro/Temporizador/Cronómetro) es inmediato; si hay una sesión corriendo pide confirmación.
- **Ajustes → Apariencia → Tamaño del texto** (Pequeño / Normal / Grande / Muy grande): escala todos los textos y el tamaño de las ventanas; se aplica al instante.

## Novedades v3.5.0
- **Ajustes en subpestañas:** General, Apariencia, Temporizador y metas, Bloqueo, Datos (recuerda la última abierta).
- **Sesión sobre una tarea:** el botón ▶ de cada tarea de hoy inicia una sesión etiquetada con esa tarea (respeta el modo actual en modo app) y la tarea muestra el tiempo dedicado. La etiqueta es el texto de la tarea (máx. 24 bytes, límite del ESP), así que también aparece en las estadísticas por etiqueta.
- **Metas de enfoque** diaria y semanal (barra en el Panel) y **aviso previo** "faltan N min".
- **Datos y respaldo:** exportar/restaurar un .zip (sin el enlace secreto del calendario; los archivos reemplazados quedan como .bak), exportar CSV y abrir la carpeta de datos.
- **Configuración con `schema_version`** y valores fuera de rango corregidos al cargar.
- **Pruebas:** `python -m unittest discover -s tests` (lógica pura, no toca tu configuración).
