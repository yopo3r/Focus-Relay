# Changelog

## 4.3.0 — extensión 4.3.0

Revisión completa de mantenimiento antes de publicar el proyecto: el firmware compila también para ESP32 y cuenta el tiempo sin atrasarse, el bloqueo de sitios de la extensión ya no se puede esquivar con direcciones poco comunes, y el repositorio queda listo para GitHub (integración continua, análisis de seguridad, formularios de incidencias y publicación con sumas de verificación). Lo que se pudo medir o probar está marcado como tal; lo que solo se razonó a partir del código, también.

### Firmware (4.3.0)
- **Compatible con ESP32 (C3, S3 y clásico) además del ESP8266.** Una capa de placa al inicio del sketch aísla lo que cambia entre los dos núcleos (cabeceras, servidor web, mDNS, radio, pines I2C). Los pines salen del núcleo (o se fijan con `-DFR_PIN_SDA=… -DFR_PIN_SCL=…`); en ESP32 el sistema de archivos se formatea solo la primera vez. Compila **sin avisos del sketch** para ESP8266 (núcleo 3.1.2), ESP32-C3, ESP32-S3 y ESP32 (núcleo 3.0.7). **Las variantes ESP32 solo se compilaron: no se han probado en hardware real.** `/config` devuelve además `fw` y `placa`.
- **La cuenta ya no se atrasa.** Cada segundo se esperaba con «100 × `delay(10)`» después de redibujar, sin contar lo que tardan el OLED por I2C, los botones y el servidor web; por el código se estima que la cuenta corría un 10-15 % lenta (un Pomodoro de 25 min duraba cerca de 28). Ahora cada segundo se mide contra un plazo absoluto de `millis()`: no acumula deriva, se pone al día si algo bloquea el lazo y es correcto cuando `millis()` da la vuelta. *Estimado a partir del código; no se midió en el aparato.*
- **El registro de sesiones resiste cortes de luz.** Etiquetar una sesión o rellenar fechas reescribía `registro.log` en el sitio: un corte a medias lo dejaba truncado. Ahora se escribe un archivo temporal, se comprueba el espacio libre y el tamaño escrito, y solo entonces se renombra; si la luz se va en medio, al arrancar se recupera la copia buena.
- **`/datos` ya no arma todo en RAM:** se envía por trozos leyendo el archivo línea a línea (el `String` completo agotaba el heap, ~40 KB libres en el ESP8266, con unos cientos de sesiones).
- **Protección contra páginas web maliciosas (CSRF).** Las rutas que cambian algo (iniciar/detener, ajustar tiempo, etiquetar, borrar, idioma, hora, configuración, modo) rechazan con 403 cualquier petición que lleve la cabecera `Origin`, que los navegadores añaden siempre en peticiones entre sitios: una página que visites ya no puede iniciar, detener ni borrar nada en el temporizador desde dentro de tu red. La app de escritorio y `curl` no la envían, así que siguen funcionando.
- La hora aproximada (sin reloj RTC) avanza su base en cada consulta: sin saltos al dar la vuelta `millis()`. Sin avisos de compilación (`char buf[8]`, `(void)wm`).
- `firmware/README.md` reescrito: placas y FQBN, pines, bibliotecas y versiones comprobadas, API HTTP, comandos de compilación y estado de verificación.

### Extensión (4.3.0)
- **El bloqueo de sitios no se esquivaba solo con direcciones raras, pero sí con estas** (reproducido en un Chromium real con un puente falso): cada sitio usaba una expresión regular sobre la URL completa, y por eso **`https://usuario@sitio.com/`** y **`https://sitio.com./`** (punto final) **no se bloqueaban**, y en el modo «solo permitidos» esas mismas formas dejaban fuera a un sitio permitido y **`http://admin:clave@192.168.0.1/`** (routers y NAS) quedaba bloqueado. Ahora se usa `requestDomains` (el nombre del servidor ya interpretado por el navegador): funciona con usuario, puerto, punto final, mayúsculas y dominios con acentos (IDN → punycode), cubre subdominios y las excepciones siguen ganando.
- **Listas muy largas:** el navegador rechaza más de 1000 reglas con regex y, si pasaba, **no se bloqueaba nada** (el error se tragaba en silencio); además los números de regla de «bloquear» y «permitir» se pisaban pasadas 500 entradas. Con las listas de la app (máximo 300) no se llegaba a eso, pero un `config.json` editado a mano sí: ahora hay hasta 1500 sitios por lista con regla propia y el resto va en reglas por lotes (probado con 12 000 dominios; la prueba incluida usa 3000 para ir rápido). Un nombre inválido se ignora en vez de hacer que el navegador rechace todas las reglas.
- La página de bloqueo solo vuelve a un sitio si el parámetro es un nombre de dominio, y cuando no sabe cuál era (modo «solo permitidos», listas enormes) vuelve a la página anterior al terminar la sesión.
- Pruebas nuevas: `node --test extension/tests/*.test.js` (8 pruebas sin navegador) y `tools/e2e/extension_rules.py` (50 comprobaciones en un Chromium real: 45 direcciones, listas enormes, clic en un enlace, regreso al terminar la sesión y un parámetro inválido).

### App de escritorio
- **El puente local (extensión ↔ app) respondía cortando la conexión** ante un JSON muy anidado (Python ≤ 3.12: `RecursionError` sin capturar) o un fallo al guardar la lista de sitios. Ahora contesta 400 o 500 y sigue funcionando. Reproducido y con prueba.
- Revisión de rendimiento con `py-spy` y `psutil` en un perfil aislado: sin fugas de memoria en reposo; el mayor consumo sigue siendo la animación de la mascota, que ya usaba el ritmo de cuadros adaptativo, así que no se tocó. (Nota de método: `py-spy` en modo bloqueante distorsiona los tiempos de la mascota y activaba el dibujo de emergencia; se midió con `--nonblocking`.)
- `ui.py`: los colores del tema se enlazan de forma explícita, así que ya no hace falta la excepción `F821` en la integración continua, y se ligaron variables de bucle capturadas (`B023`) en `dashboard_gui.py` y en una prueba. Sin cambios al ejecutar.
- Probado con Python 3.9, 3.12, 3.13 y 3.14 (Tk 8.6 y 9.0).

### Pruebas
- **452 pruebas** (las 444 de antes + 2 del puente local + 6 de coherencia de versiones) pasan en Python 3.9, 3.12, 3.13 y 3.14, con la interfaz real bajo Xvfb; además 8 pruebas de las reglas de la extensión en Node y 50 comprobaciones en un Chromium real.
- Las pruebas que buscan y cierran procesos por nombre (`test_allowlist.py`) se ponen en fila con un candado de archivo: al lanzar dos ejecuciones a la vez (Python 3.13 y 3.14) cada una veía los procesos de la otra y fallaban 2 pruebas al azar. Descubierto al hacer esta revisión.
- `test_release_consistency.py`: la versión de la app, de ambos manifiestos, la primera entrada del CHANGELOG, `PRIVACY.md` y las notas de la extensión tienen que coincidir.

### Publicación en GitHub
- **Integración continua:** Ruff (`pyproject.toml`: errores de sintaxis, pyflakes y `B023`, sin excepciones), pruebas de escritorio en Windows y Linux (Python 3.9 y 3.12; 3.14 en Linux), pruebas con la interfaz real bajo Xvfb, extensión (sintaxis, pruebas, idiomas, empaquetado) y extensión en un Chromium real, firmware para las cuatro placas, CodeQL (Python y JavaScript) y Dependabot (Actions y pip). Los flujos pasan `actionlint`; GitHub Actions no se pudo ejecutar desde aquí, así que el primer push los estrena.
- **Release:** al subir una etiqueta `v*` comprueba que coincida con `APP_VERSION` y que el CHANGELOG tenga su entrada, compila el instalador de Windows y el paquete de Linux, empaqueta la extensión y deja un **borrador** de release con `SHA256SUMS.txt` para revisarlo antes de publicar.
- Formularios de incidencias en YAML (error y mejora), plantilla de pull request, `CODE_OF_CONDUCT.md` (Contributor Covenant 2.1), `.editorconfig`, `.gitattributes`.
- `SECURITY.md`, `desktop/THIRD_PARTY_NOTICES.md` (firmware, PyInstaller, pystray/LGPL), `README.md` y `README.es.md` (insignias, compatibilidad; se quitó el bloque «English» duplicado del español) y `CONTRIBUTING.md` (comandos, pasos de publicación) actualizados.

## 4.2.1 — extensión 4.2.0 (sin cambios)

Cuatro retoques pedidos (privacidad, «Iniciar sesión», orden de Ajustes → General y calendario más fluido) y un arreglo de las mascotas al hacerles clic.

- **Mascotas: ya no «cambian de color» al hacerles clic (las tres).** Causa, reproducida: la mascota decidía si dibujar con imagen (suavizada y con fondo transparente) o con el dibujo vectorial de emergencia con un promedio móvil del tiempo de cada cuadro, y **un solo cuadro lento** (200 ms bastaban; al hacer clic aparece el globo, cambia el foco y otras ventanas se repintan) lo subía por encima de 60 ms. Los siguientes ~0,5 s la mascota se veía como **un recuadro opaco del color de la interfaz, sin suavizado y con otros tonos**, y después volvía. Ahora la estimación es la **mediana de los últimos 5 cuadros** (un tropiezo suelto no la mueve; hacen falta 3 cuadros lentos de 5), el tiempo de recortar la ventana ya no cuenta (ahí Tk atiende lo pendiente de *todas* las ventanas) y, si de verdad el equipo es lento, pasa al dibujo vectorial **5 minutos seguidos** en vez de ir y venir cada pocos cuadros. El pixel art nunca cae al vectorial. En consola se avisa («dibujar con imagen tarda N ms por cuadro…») cuando eso ocurre.
- **Acerca de → Privacidad:** se quitó el botón «Borrar mis datos: Ajustes → Datos» de la declaración (clave `privIrADatos` en los 11 idiomas y el método `go_to_data`). «Borrar todos mis datos…» sigue en Ajustes → Avanzado → Datos, con la misma confirmación.
- **Sesiones sugeridas:** el botón «Iniciar en el ESP» pasa a **«Iniciar sesión»** (y los avisos dicen «sesión»). Hace lo mismo que antes.
- **Ajustes → General:** **«Modo de funcionamiento»** queda arriba a la derecha (a la altura de «Inicio automático») y **«Días de la racha»** justo debajo; lo demás de esa columna sigue más abajo.
- **Calendario del Panel, más fluido.** Medido en Xvfb: cuando el mes cambiaba de 5 a 6 semanas (o a 4) cada cuadro del deslizamiento costaba el doble (5,5–6,7 ms, con picos de 13–14,5 ms frente a ~3 ms) porque se redimensionaba el lienzo en cada cuadro y Tk reacomodaba toda la página; además, pasar de mes rehacía sin necesidad la leyenda, la racha, las metas y la frase. Ahora:
  - **El alto del calendario es fijo** (246 px, el de un mes de 5 semanas, el caso común) y **las filas se ajustan**: 5 semanas = 44 px como siempre, 6 semanas ≈ 37 px (el número y los puntos de actividad se colocan en proporción, sin chocar) y 4 semanas hasta 50 px. Lo que está debajo del calendario ya no sube y baja al cambiar de mes.
  - Pasar de mes ya no rehace la leyenda, la racha, las metas ni la frase (no dependen del mes); los refrescos de datos sí las rehacen.
  - Resultado medido: 2,7–3,3 ms por cuadro en todos los casos, con máximo 4,6 ms (antes 14,5), en ~28 cuadros por deslizamiento de 440 ms.
  - Es un cambio de diseño que no se pidió así de explícito: si prefieres que el alto vuelva a cambiar con el mes, se puede.
- **Pruebas (444 en total: 393 sin interfaz + 51 con la interfaz real, `FOCUS_RELAY_GUI_TESTS=1`).** Nuevas para el aviso de la declaración sin botón, «Iniciar sesión», la posición de las tarjetas de General, el alto fijo (nunca se llama a `configure(height=…)`), que 4, 5 y 6 semanas caben y se llenan, que número y puntos no se tocan, que pasar de mes no rehace la leyenda ni las metas (y un refresco sí), y para la mascota: la mediana, que un cuadro lento suelto no cambia el modo ni quita el recorte, que la lentitud sostenida sí lo cambia y se mantiene sin oscilar, el pixel art, la calidad del suavizado y que el tiempo de recorte no cuenta. Mutaciones: 14 de la mascota, 7 de los tres retoques de interfaz y 10 del calendario; al principio sobrevivían 2, 1 y 3 y se cubrieron con pruebas (ahora se detectan las 31).
- **Límites de lo comprobado:** el cambio de color de la mascota lo reproduje inyectando un cuadro lento de 200 ms en Xvfb (Linux) con las tres mascotas; **no pude ver tu clic real** en un Linux Mint ni en un Windows, así que si después de esto aún notas algún cambio de color, avísame con el sistema que usas y qué ves (¿un recuadro?, ¿el cuerpo más claro u oscuro?). El calendario se midió en Xvfb: en un equipo más lento los milisegundos serán mayores, pero la mejora relativa (sin reacomodo por cuadro) debería mantenerse; no lo medí en un Linux Mint ni en un Windows reales.

## 4.2.0 — extensión 4.2.0 (sin cambios)

- **Tercer personaje: «Volta», un enchufe con carita y a todo color.** Dibujo original en `mascot_volta.py` (mismas llamadas `create_*` que los otros dos, así que sirve en el canvas de Tk, en el suavizado y en el pixel art). Un enchufe redondeado con tapa metálica, dos puntas planas con el extremo encendido, brazos y pies, mejillas de color, **base azul**, **cable rosa con cola que se menea y termina en hilos de cobre** y un **medidor de carga de cuatro tramos de colores** (rojo, naranja, amarillo, verde). Solo el cuerpo sigue la paleta que elijas en Ajustes; los demás colores son fijos. Tiene los mismos ánimos que los otros (concentrado con gafas y cuaderno, descanso, fiesta, somnoliento, receloso, invitación, saludo), los corazones al acariciarlo y el confeti de la fiesta.
  - **Crece con la racha:** el medidor se llena (1 tramo al empezar y uno más a los 2, 4 y 7 días; el último parpadea al completarse), entre las puntas salta un **arco eléctrico** cada vez más seguido, a los 4 días lo rodea una aureola y a los 7 días le salen descargas a los lados y una chispa en el cable. Al dormir las puntas se apagan, el arco no salta y el medidor queda «sin batería»; al concentrarse casi no chispea y el cuaderno tapa el medidor.
  - Se elige en **Ajustes → Mascota y mensajes → Personaje** (ahora con tres botones: Luci, Brote y Volta; `mascot_kind`: `spark`, `sprout` o `volta`). La mascota predeterminada sigue siendo Luci. Textos nuevos en los 11 idiomas, también el de cómo crece cada personaje.
  - **Sobre «Chispa»/Chispita:** se pidió una mascota inspirada en Chispita, la mascota de marca de Chilectra. No la dibujé: es un personaje protegido, y cambiarle colores o pose no lo vuelve propio. Volta es un diseño original que no toma nada de ese personaje ni de ningún otro. Nombre y dibujo son tuyos para cambiarlos. No soy abogado y no puedo garantizar que no haya conflictos de marca: «Volta» es un nombre corriente (por Alessandro Volta) y conviene revisarlo si publicas el proyecto.
- **Pruebas (432 en total: 387 sin interfaz + 45 con la interfaz real, `FOCUS_RELAY_GUI_TESTS=1`).** Para Volta: dibujo en todos los ánimos, niveles, cuadros, paletas y opciones; que nada se salga de la cuadrícula; el medidor y el arco según la racha; la aureola y las descargas; mejillas, puntas y paleta; las ayudas de forma (esquinas redondeadas, recorte, curva del cable, rayo); y el dibujo con Pillow (suavizado y pixel art). Con la interfaz real: el selector de tres personajes (guarda la elección, cambia el texto de crecimiento y **cabe en la ventana**) y la **ventana real de la mascota** con cada personaje en pixel art, suavizado y transparente, comprobando que cada uno dibuja lo suyo. De 36 mutaciones del código nuevo, 8 sobrevivían al principio y se cubrieron con pruebas (ahora se detectan las 36). Abrí además la app real en Xvfb con «solo mascota» y Volta, y apareció solo la mascota.
- **Límites de lo comprobado:** Volta se vio en capturas bajo Xvfb (Linux), en las ocho posturas y con varias paletas y fondos, no en un Linux Mint ni en un Windows reales; el modo de transparencia de Windows (color clave) se probó solo con el dibujo en memoria. Las pruebas de la ventana real de la mascota tienen una trampa que ya está resuelta en la prueba: cada ventana se reprograma sola, así que hay que apagarla al terminar.

## 4.1.0 — extensión 4.2.0

Cinco cambios pedidos por el usuario: la entrada de las pestañas, un segundo personaje para la mascota, inicio rápido desde la mascota, el modo «lista de permitidos» y el inicio con el equipo mostrando solo la mascota.

- **Entrada de las pestañas, más parecida a la de Ayuda.** Se quitó el desplazamiento: al cambiar de pestaña (y de sección en Ajustes) el texto aparece con un fundido suave de **arriba hacia abajo** (`anim.cascade`), sin movimiento brusco. Solo se anima lo que está a la vista, se completa de golpe si el equipo va lento y, si cambias de pestaña a mitad, todo queda en su color final. Ayuda también dejó de deslizarse. Límite: el fundido no alcanza a los widgets `ttk` ni a la cabecera de color (aparecen de golpe).
- **Segundo personaje: «Luci», una luciérnaga original.** Dibujo propio (cabeza redonda, abdomen que brilla, alitas translúcidas, antenas con lucecitas) en `mascot_spark.py`, con los mismos estados de ánimo, paletas, parpadeo y modos de dibujo que Brote. Crece con la racha: antenas más brillantes (2 días), aureola y alas con nervaduras (4) y chispas que giran (7). **Luci es ahora la mascota predeterminada**; «Brote» sigue disponible en Ajustes → Mascota → Personaje (`mascot_kind`: `spark` o `sprout`) y el texto de crecimiento cambia según el personaje.
  - Aviso: Brote se parece mucho a un personaje de Nintendo. Cambiar el predeterminado reduce el problema pero **no lo elimina mientras Brote siga en la app**; si vas a publicar el proyecto, lo prudente es retirarlo o rediseñarlo. No soy abogado y no puedo garantizar que Luci esté libre de conflictos, solo que es un dibujo propio que no copia a ningún personaje conocido.
- **Iniciar una sesión desde la mascota.** Clic derecho → «Iniciar sesión»: Pomodoro, Cronómetro o un Temporizador de 15, 25, 45 o 60 min, sin abrir el Panel. Usa la «próxima actividad» de los ajustes, igual que la bandeja. No se ofrece si ya hay una sesión (o si no se puede saber). **Con el dispositivo (ESP) conectado solo se ofrecen Temporizadores** (depende de `/inicio-rapido` del firmware; si es antiguo, la mascota lo dice) porque Pomodoro y Cronómetro los elige su propio botón.
- **Modo «lista de permitidos» (allow list)** para aplicaciones y sitios web. En cada ventana de bloqueo se elige entre **Bloquear** (lo de siempre) y **Permitir**; cada tipo conserva su propia lista.
  - **Aplicaciones:** durante la sesión se cierran las aplicaciones **con una ventana a la vista** que no estén en la lista. Está pensado para no romper el equipo: nunca toca servicios ni procesos sin ventana, el escritorio, los procesos protegidos, la propia app, sus procesos padre ni lo que abre una aplicación permitida; con la lista vacía no hace nada (en vez de cerrarlo todo). Funciona con los tres modos de bloqueo (estricto, con aviso y solo prevenir apertura) y la ventanita de aviso dice «no está en tu lista de permitidas». Al elegir las permitidas se ofrece la lista de apps con ventana abierta.
  - **Sitios web:** la extensión bloquea todo menos los sitios permitidos y tu red local (`localhost`, `127.x`, `192.168.x`, `10.x`, `172.16-31.x`, `.local`) para no cortar el puente con la app. Con la lista vacía no bloquea nada. La página de bloqueo explica el modo. Con una extensión antigua el modo «permitir» simplemente no bloquea (la app no le manda dominios).
  - **Arreglo de paso:** en el modo «bloquear» las excepciones de la extensión ahora también cubren los **subdominios** (permitir `google.com` deja pasar `mail.google.com`).
  - Como el resto del bloqueo, no se puede cambiar el tipo ni las listas mientras corre una sesión.
- **Inicio con el equipo mostrando solo la mascota** (Ajustes → General): al iniciar con el sistema no se abre el Panel ni se crea el ícono de la bandeja; aparece la mascota —aunque esté desactivada— y desde su menú se abre el Panel, se inicia una sesión o se **sale de la app** (que sin bandeja no tendría otra forma). Los avisos que iban a la bandeja salen como globo de la mascota si no hay notificaciones del sistema. Es excluyente con «abrir las Tareas al iniciar»; el inicio manual sigue abriendo el Panel.
- **Textos:** claves nuevas en los 11 idiomas (en `locales/*.json` e `i18n.py`); la declaración de privacidad de Acerca de incluye una sección sobre las listas de permitidos. `PRIVACY.md` pasa a 1.2 y `SECURITY.md` explica por qué el modo «permitir» de apps es el más delicado y qué protecciones tiene.
- **Tests (417 en total: 374 sin interfaz + 43 con la interfaz real, `FOCUS_RELAY_GUI_TESTS=1`).** Nuevos: `test_allowlist` (reglas de ventanas de Windows y X11, reglas de sitios, configuración y el motor con procesos reales: solo con ventana, nombres sin mayúsculas ni `.exe`, lista vacía, sin lista de ventanas, protegidos y componentes del escritorio, la propia app, lo que abre una app permitida, aviso previo, solo prevenir apertura), `test_mascot_kinds` (dibujo de Luci en todos los estados con Pillow, registro de personajes, inicio rápido, menú de la mascota, mascota como única interfaz) y, con la interfaz real, entrada de las pestañas, selector de personaje, casillas de inicio, y las ventanas de apps y de sitios (cambiar de tipo, guardar, aviso de lista vacía). Revisé 52 mutaciones del código nuevo; 8 sobrevivían y se cubrieron con pruebas (ahora se detectan las 52). Además arranqué la app real en Xvfb con `--background` y comprobé que con «solo mascota» aparece únicamente la mascota. La extensión se probó en un Chrome for Testing real (modo permitir, subdominios, red local, lista vacía).
- **Límites de lo comprobado:** todo se probó con pruebas automáticas y en Xvfb, no en un Linux Mint ni en un Windows reales. **La lista de ventanas de Windows (`EnumWindows`, ventanas «cloaked») nunca se ejecutó en Windows**: solo se probó su regla con datos simulados; en X11 se probó contra Xvfb con una lista de clientes simulada. En **Wayland puro** no se puede saber qué ventanas hay: el modo «permitir» para apps no hace nada y la ventana lo avisa. Las apps de la Tienda de Windows (UWP) las aloja `ApplicationFrameHost` y no se pueden cerrar así. La extensión se probó solo en Chrome (no en Firefox ni Edge). En modo «permitir» la página de bloqueo no muestra el nombre del sitio. Con «solo mascota» no hay ícono en la bandeja; en Linux los avisos del sistema siguen saliendo por `notify-send` y en Windows salen como globo de la mascota.

## 4.0.0 — extensión 4.1.0

Versión mayor: cuatro funciones nuevas, el botón de borrar datos pasa a Ajustes → Datos y el número de versión salta a 4.0.0. Las cuatro funciones son locales y opcionales (las dos que tocan el sistema —No molestar y el enlace de calendario— vienen apagadas); no agregan conexiones a internet.

- **Descanso guiado.** En cada pausa del Pomodoro (corta o larga) el Panel muestra una idea breve —regla 20-20-20, estirarte, tomar agua, respirar, mirar por la ventana…— con un botón «Otra idea», y el aviso de fin de trabajo la incluye. La idea es estable durante la pausa (no cambia al repintar) y cambia de una pausa a la siguiente. Se activa/desactiva en Ajustes → Temporizador («Descanso guiado», activado por defecto, `break_tips`). 12 ideas, traducidas a los 11 idiomas.
- **Informe por proyecto.** En Estadísticas → «Más detalles», una tarjeta suma el tiempo de enfoque del período por proyecto y, dentro de cada uno, por tarea. Un proyecto se marca en la etiqueta con una barra: «Tesis / Capítulo 2» es la tarea «Capítulo 2» del proyecto «Tesis» (sin barra = proyecto sin desglose; mayúsculas y espacios de más no separan proyectos). Solo cuentan sesiones de enfoque, no descansos. Se exporta como **CSV** (UTF-8 con BOM para que Excel respete las tildes; las celdas que empiezan con `=`, `+`, `-` o `@` se neutralizan para que no se ejecuten como fórmulas) o como **página HTML imprimible** (todo texto escapado; se abre en el navegador y de ahí «Imprimir → Guardar como PDF»). No genera PDF por sí sola.
- **No molestar.** Opcional (Ajustes → Bloqueo, apagado por defecto): mientras corre un Temporizador o la fase de trabajo de un Pomodoro, silencia las notificaciones del escritorio y las devuelve al terminar. **Funciona en Cinnamon (Linux Mint), GNOME y XFCE**, con los comandos del propio escritorio (`gsettings` / `xfconf-query`, argumentos fijos). Cuidados: guarda el valor anterior en `dnd_state.json` *antes* de cambiar nada y lo restaura al terminar, al cerrar la app, al borrar los datos y —si la app se cerró de golpe— al abrirla de nuevo; si ya tenías «No molestar» activado no toca nada ni lo apaga después; si falla, reintenta cada 30 s en vez de insistir; corre en un hilo aparte (un comando lento no congela la ventana) y se suelta ~8 s antes de las notificaciones de la propia app para que sí se vean. Botón «Probar 5 s» para comprobarlo. **En Windows no existe una forma de activarlo desde una aplicación**: la tarjeta lo dice y ofrece abrir los ajustes de notificaciones de Windows (conviene programar la Asistencia de concentración). KDE, MATE y otros escritorios: no compatibles todavía (la tarjeta lo indica).
- **Sesiones planificadas → calendario.** Las «Sesiones sugeridas» que agregaste a tu agenda se pueden llevar a otra aplicación de calendario (Ajustes → Avanzado → «Sesiones planificadas en tu calendario»):
  - **Exportar .ics…** cuando quieras (formato RFC 5545: líneas de hasta 75 bytes sin cortar caracteres UTF-8, texto escapado, horas en UTC, identificadores estables para que reimportar actualice en vez de duplicar, recordatorio configurable de 0 a 1440 min). Con 0 sesiones no escribe nada.
  - **Mantener al día un archivo .ics:** se reescribe solo cuando cambian tus sesiones (escritura atómica), pensado para una carpeta que ya sincronizas (Drive, Nextcloud, Syncthing…) y de ahí a tu calendario.
  - **Enlace de suscripción en este equipo** (apagado por defecto): `http://127.0.0.1:<puerto>/calendario/<clave>.ics` para calendarios de escritorio que se suscriben a una dirección (Thunderbird, Evolution/GNOME Calendar…). Clave aleatoria de 16 bytes, comparada en tiempo constante; clave equivocada o función apagada → 404; se valida `Host`; sin CORS; «Cambiar enlace» invalida el anterior.
  - **Límite importante:** esto **no es una sincronización directa con Google Calendar ni Outlook**. Sus servidores no pueden leer una dirección `127.0.0.1`, así que ahí solo sirve importar el archivo .ics a mano. No implementé CalDAV ni inicio de sesión con esas cuentas (exigiría credenciales/OAuth y un servicio externo, contra el «sin cuentas» de la app). La sincronización en sentido contrario (tu calendario → la app) ya existía y no cambió.
- **«Borrar todos mis datos…» ahora está en Ajustes → Datos**, junto al respaldo y la exportación (con una línea que explica qué borra y que tus .ics/CSV exportados no se tocan). Acerca de → Privacidad conserva un botón «Borrar mis datos: Ajustes → Datos» que te lleva allí. Mismo diálogo de confirmación de siempre; si había «No molestar» activo, las notificaciones se devuelven antes de borrar.
- **Respaldos:** los ajustes propios de cada equipo (`calendar_url`, `ics_feed_token`, `ics_file`, `ics_file_on`, `ics_feed_on`) no viajan en el .zip y, al restaurar, se conservan los de este equipo. Los ajustes comunes (No molestar, descanso guiado, recordatorio) sí viajan.
- **Privacidad:** `PRIVACY.md` pasa a la versión 1.1 (2026-11-19), la declaración dentro de la app (Acerca de) incluye las funciones nuevas en los 11 idiomas y `SECURITY.md` describe la clave del enlace local y los comandos de No molestar. Ajustes → Datos es ahora la ruta de supresión en todos los textos.
- **Tests (349 en total: 317 sin interfaz + 32 con la interfaz real, `FOCUS_RELAY_GUI_TESTS=1`).** Nuevos: `test_breaktips` (9), `test_report` (14), `test_dnd` (33, incluidos el hilo real, la pausa, el reintento y que una prueba en curso no se corte), `test_calendar_export` (31: escapado, plegado, UID estable, escritura atómica, token y 404 del enlace, huella de `FileSync`), `test_erase` (restauración de DND al borrar, respaldos sin claves de equipo) y 8 de interfaz (tarjetas de Ajustes, informe con CSV/HTML, aviso de descanso, borrado en Datos…). Las pruebas de `test_erase` ahora usan una carpeta de datos propia por prueba (compartían la de otros archivos y fallaban según el orden). Se validaron con **42 mutaciones** (p. ej. no guardar la nota antes de cambiar, no restaurar, aceptar cualquier clave, no escapar HTML, no neutralizar fórmulas, contar descansos, reescribir siempre el archivo): primero sobrevivieron 4 —las reforcé— y ahora se detectan las 42.
- **Límites de lo comprobado:** todo se probó con pruebas automáticas y en Xvfb, no en un Linux Mint ni en un Windows reales. **No molestar** se probó contra simulaciones de `gsettings`/`xfconf-query`, no contra un Cinnamon, GNOME o XFCE de verdad (los nombres de las claves de configuración son los que conozco de esos escritorios y no pude confirmarlos en uno real; si en tu Mint el botón «Probar 5 s» dice que falló, dímelo con tu versión de Cinnamon). El archivo .ics y el enlace local se verificaron contra la especificación y con pruebas, **no importándolos en Thunderbird, Google Calendar u Outlook reales**. El informe HTML no lo vi impreso como PDF. La ventana «Sesiones sugeridas» sigue solo en español (no la toqué), así que los textos nuevos la mencionan por ese nombre.

## 3.34.0 — extensión 4.1.0

- **Cambio de pestaña: ahora se mide cuánto tarda cada una en cargar y se ataca lo que retrasaba el movimiento.** Medí, pestaña por pestaña, el tiempo desde el clic hasta que el movimiento puede partir (la animación siempre empieza cuando todo está ya dibujado, y eso estaba bien: el contenido no cambia de tamaño ni se completa a medias después). El problema era **cuánto tardaba en llegar a ese punto** la primera vez que entrabas a una pestaña: la precarga que arma las pestañas en segundo plano empezaba a los 1,4 s, avanzaba una pestaña cada 0,9 s y **se pausaba mientras movías el mouse**, así que en uso normal casi nunca llegaba a correr. Cada primera visita se armaba al hacer clic, con la ventana congelada antes de que arrancara cualquier movimiento. Medido en Xvfb navegando por las siete pestañas desde que abre la app: **7 clics «en frío» con pausas de 27 a 306 ms** (Ajustes ~300, Estadísticas ~140–195, Acerca ~90) — en un equipo más lento esos números se multiplican; **ahora 0 clics en frío y el peor clic es de ~50 ms**.
  - **Precarga rehecha.** Empieza 0,35 s después de abrir (antes 1,4 s), arma una pestaña por turno con 40 ms de pausa entre turnos (antes 0,9 s) y ya no se queda esperando para siempre al mouse: cede el turno dos veces (~0,25 s) antes de empezar una pestaña y sigue igual; no se mueve mientras haya una animación en marcha. En ese banco, las siete pestañas quedan listas ~0,65 s después de abrir (antes, 6,8 s en el mejor caso: 1,4 s + 6 × 0,9 s).
  - **Ajustes se arma en trozos.** Es la pestaña más pesada (~140 ms con todo en caché, ~240 ms la primera vez): ahora se construye por grupos de tarjetas (17 pasos, de hasta ~40 ms cada uno en el banco) entre eventos, en vez de un bloque único. Si entras a mitad de construcción se termina en el acto y queda idéntica; si un trozo falla, se descarta entera (nunca se muestra una página incompleta ni se reintenta en bucle) y al visitarla se ve el error de siempre.
  - **Bordes redondeados ~5× más rápidos de dibujar.** Botones y tarjetas suavizan sus esquinas dibujándolas más grandes y reduciéndolas; ahora se reducen por bloques exactos (`Image.reduce`) en vez de LANCZOS. Diferencia visual medida sobre fondo claro y oscuro: en algún píxel del borde hasta ~19 niveles de 255 y en promedio ~1 (el borde queda apenas más suave); el relleno y la transparencia de las esquinas quedan igual. Con Pillow antiguo sin `reduce` vuelve a LANCZOS.
  - **Entrada interrumpida.** Si cambiabas de pestaña a mitad de la entrada de otra, esa página podía quedar corrida unos píxeles (se notaba si luego desactivabas las animaciones). Ahora la que se va queda en su sitio (`ScrollFrame.settle`), y `slide_in` también la deja quieta cuando no anima.
  - Comprobado además con un equipo simulado lento (150 ms de pausa al dibujar cada pestaña): el movimiento arranca cuando termina de dibujarse y dura lo mismo (~450 ms, 29 cuadros), no se «come» el principio.
- **Tests:** unitaria de `_shrink` (tamaño, parecido a LANCZOS con tolerancia de 30 niveles, relleno y esquina intactos, respaldo sin `reduce`) y, con la interfaz real (`FOCUS_RELAY_GUI_TESTS=1`): Ajustes en pasos y terminada a mitad de construcción da la misma página (mismo número de widgets), la precarga completa con el puntero siempre en movimiento, cede ante una animación, descarta un trozo que falla sin reintentar, la página que se va queda en su sitio, `slide_in` sin animaciones, y movimiento de duración completa con un primer cuadro lento. Cada prueba nueva se validó con mutaciones (terminar a medias sin hacerlo, esperar al mouse sin tope, no ceder ante animaciones, no marcar/destruir al fallar, no asentar, duración recortada).
- **Límites de lo comprobado:** todo se midió en Xvfb (rápido y sin compositor), no en un Linux Mint ni en un Windows reales, y no puedo ver ni «sentir» la animación en tu pantalla. Los tiempos absolutos serán mayores en tu equipo; lo que cambió es que ya no dependen de que esa pestaña esté precargada. Lo que no toqué: la animación en sí (deslizamiento de 16 px en 0,44 s) ni las entradas propias de Estadísticas/Ayuda/Panel; si después de esto la entrada de alguna pestaña sigue sin convencerte, dime cuál y qué ves (pausa antes de moverse, tirones durante, o contenido que aparece tarde) y lo afino con eso.

## 3.33.0 — extensión 4.1.0

- **Fix: la animación de «más información» (el botón «i» de las tarjetas, «Más detalles» de Estadísticas y los desplegables de Ajustes) se veía mal.** Había tres causas, las tres en el motor de animación:
  - Al abrir, el bloque se dibujaba un instante **completo** antes de colapsarse y empezar a crecer (un destello del texto entero). Ahora se mide con el bloque aún sin colocar y se coloca ya a 1 px, así que nunca llega a verse completo.
  - En «Más detalles» de Estadísticas la altura medida era menos de la mitad de la real (las tarjetas de dentro ajustan su alto cuando llega un evento, y nacen con 40 px), así que al terminar la animación el contenido pegaba un **salto** de un centenar de píxeles. Ahora las tarjetas se sincronizan antes de medir (`Card.sync_height`).
  - Si cerrabas y volvías a abrir a mitad de camino, el bloque caía a 1 px y volvía a crecer. Ahora continúa desde la altura que tenía.
  Además, el texto de las notas «i» aparece con un fundido mientras el bloque crece.
- **Animaciones en la pestaña Ayuda.** Al entrar, el texto de cada tarjeta aparece con un fundido, una tras otra de arriba abajo (solo lo que está a la vista; se completa de golpe si el equipo va lento). Los títulos desplegables se abren con la misma animación que el resto (crece y aparece el texto, ya con el salto de línea ajustado al ancho para que no pegue un salto al terminar), y el título toma el color de acento al pasar el puntero. «Para ti» aparece con un fundido cuando se rehace con la pestaña a la vista.
- **La frase motivacional también puede estar en Tareas.** La frase del día (la misma del Panel) aparece arriba de la pestaña Tareas. Se puede apagar en Ajustes → Frases → «Mostrar también la frase del día en Tareas» (opción `phrase_in_tasks`, activada por defecto; al volver a activarla el texto aparece con un fundido). Al agregar o quitar frases propias se actualizan las dos tarjetas. Texto nuevo en los 11 idiomas.
- **Fix (Ayuda → Para ti): «Usar N min como meta diaria» daba error y no mostraba la confirmación.** Al guardar la meta la tarjeta se rehace, y el aviso de confirmación se escribía en la tarjeta vieja, ya destruida (`TclError`). Ahora el aviso lo dibuja la tarjeta nueva.
- **Por dentro:** `anim.reveal(..., show=, fade=)` (el bloque se coloca desde `show`, después de medirlo; con `fade` el texto aparece), `anim.fade_text(..., delay=, guard=)` (ya salta lo que está oculto, p. ej. el cuerpo de un desplegable cerrado) y `ui.Card.sync_height()`. Los llamadores (`_card`, `_collapsible`, Estadísticas, Ayuda) pasan su función de colocar.
- **Tests:** motor (el bloque se mide antes de colocarse y nunca se coloca a tamaño completo, reabrir a mitad de cierre, `fade`, `delay` y salto de lo oculto) y, con la interfaz real (`FOCUS_RELAY_GUI_TESTS=1`): «i» nace a 1 px y termina en la altura medida (comprobando que se mide sin colocar), reabrir a mitad de cierre, el desplegable de Ayuda de texto más largo sin salto final, el fundido de entrada sin dejar texto oculto (incluso saliendo a mitad), «Más detalles» con la altura medida igual a la final, aplicar la meta de «Para ti» y la frase en Tareas con su opción. Las pruebas nuevas se verificaron con mutaciones (medir con el bloque colocado, sin sincronizar tarjetas, sin fijar el salto de línea, reabrir desde 1 px). Probado también con un equipo simulado lento: la entrada de Ayuda termina en 0,6 s sin dejar texto oculto.
- **Límites de lo comprobado:** las animaciones se midieron en Xvfb, no en un Linux Mint ni en Windows reales; no pude ver tu pantalla, así que corregí lo que medí (destello, salto de altura, caída a 1 px). Si todavía ves algo raro en algún desplegable concreto, dime cuál.

## 3.32.0 — extensión 4.1.0

- **Instalador de Linux para otras distribuciones.** `install_linux.sh` pasa a ser POSIX `sh` (ya no exige `bash`) y detecta el gestor de paquetes: **apt** (Debian, Ubuntu, Mint…), **dnf/yum** (Fedora, RHEL y derivadas), **pacman** (Arch, Manjaro…), **zypper** (openSUSE), **apk** (Alpine) y **xbps** (Void). Instala Python con `venv`/`pip`, **tkinter**, los enlaces de GTK para el icono de la bandeja (AppIndicator, con el nombre de paquete que corresponda a cada distro) y `notify-send`; si falta algo opcional, la app funciona igual y el instalador dice qué se pierde. Elige un Python que tenga tkinter (no se deja engañar por un `python3` suelto sin él), reconstruye el entorno virtual si quedó roto y, si falla el `pip install`, explica qué hacer. Mensajes en los 11 idiomas. Opciones nuevas: `--no-packages` (no toca paquetes del sistema), `--packages-only`, y variables `FR_LANG`, `FR_PM`, `FR_DRY_RUN`, `PYTHON`. El instalador del paquete autónomo (`install_linux_bundle.sh`) ya no da por hecho que hay `apt`.
- **Avisos con el comando correcto para tu distro.** Cuando falta la bandeja o las notificaciones, la app (`diagnose()` y el aviso de inicio) sugiere el comando de tu gestor de paquetes leyendo `/etc/os-release`, en vez de un `apt install` fijo.
- **Fix (Linux Mint): la mascota transparente a veces se veía oscura por un instante.** Al cambiar la silueta cada cuadro, el servidor gráfico dejaba descubierta una zona que se rellenaba con el color de fondo de la ventana (oscuro) hasta que llegaba la imagen nueva, y con compositor se veía el cuadro anterior bajo la silueta nueva. Ahora el cuadro nuevo se pinta primero sobre el anterior y recién después se recorta; la ventana no vuelve a poner su fondo en cada cuadro y la zona recortada usa un color discreto, parecido al de la mascota; el recorte se reaplica cada 30 s por si el escritorio lo perdió. Se mide en Xvfb con y sin compositor (xcompmgr).
- **Animaciones un poco más lentas** para que se vean bien en equipos con pocos recursos, donde los elementos de cada pestaña tardan más en cargar: duraciones comunes de 110–440 ms (antes 90–340 ms) y resorte del selector más suave. Además, si el primer cuadro de una animación tarda mucho (equipo ocupado cargando), el reloj la re-ancla en ese cuadro en vez de «comerse» el principio, que era lo que hacía que a veces se viera un salto.
- **Calendario del panel animado.** Al pasar de mes, los días nuevos entran empujando a los del mes anterior (lado según avances o retrocedas), el alto del calendario pasa suavemente de 4, 5 o 6 semanas, y el nombre del mes aparece con un fundido. El día bajo el puntero se tiñe con un resalte que aparece y se va con suavidad. Las barras de metas crecen desde lo que mostraban (o desde cero al volver a la pestaña). Con clics rápidos nunca quedan días fantasma, y si el equipo no da la talla el deslizamiento se completa de golpe.
- **Estadísticas animadas.** Al entrar en la pestaña, las barras del gráfico crecen escalonadas, las cifras principales suben contando y el período y la variación aparecen con un fundido. Al cambiar de período o navegar, las barras pasan de las anteriores a las nuevas (si hay las mismas cubetas) o crecen desde cero. La barra bajo el puntero se resalta. «Más detalles» se despliega con la misma animación que el resto y las barras del desglose crecen una tras otra. Los datos que llegan mientras miras la pestaña se actualizan sin repetir la animación, y un cambio de tamaño de la ventana a mitad de camino no la corta.
- **Por dentro:** `ui.RoundBar` (barra redondeada que cambia de altura cada cuadro con cuatro esquinas en caché y tres rectángulos, sin generar imágenes nuevas) y `ui.rr_recolor` (cambia el color de un rectángulo redondeado ya dibujado). El calendario ya no se re-dibuja cuando cambia solo su alto (`on_resize(..., width_only=True)`). Todo respeta Ajustes → «Animaciones de la interfaz».
- **Tests:** instalador (detección por distro, paquetes de cada gestor, `--no-packages`, `FR_DRY_RUN`, el script se interpreta con dash, bash y sh; además se revisó con shellcheck a mano), pistas de instalación según `os-release`, cuadros oscuros de la mascota (recorte, color de relleno, sin reaplicar de más), motor de animación (nuevo re-anclaje del primer cuadro), `RoundBar`/`rr_recolor` sin pantalla (geometría, sin fugas de elementos, color, respaldo sin Pillow; probado con mutaciones) y, con la interfaz real (`FOCUS_RELAY_GUI_TESTS=1`), deslizamiento de mes idéntico a un dibujo estático, clics rápidos, final anticipado, resalte, metas, gráfico de Estadísticas (también cambiando de período y de tamaño a mitad de camino), desglose y modo sin animaciones.
- **Límites de lo comprobado:** el instalador se probó en Ubuntu y con gestores simulados (no en Fedora, Arch, openSUSE, Alpine ni Void reales: los nombres de paquete salen de la documentación de cada distro); la mascota y las animaciones se midieron en Xvfb, no en un Mint real.

## 3.31.0 — extensión 4.1.0

- **Linux: la mascota ahora tiene el fondo transparente.** En Windows ya lo tenía (color transparente de la ventana) y en macOS también, pero en Linux se veía dentro de un recuadro de color. Ahora, en Linux, la ventana se recorta con la silueta de la mascota usando la extensión **Shape de X11** (vía `ctypes`, sin dependencias nuevas): lo que no es mascota deja de dibujarse y los clics lo atraviesan. Funciona con o sin compositor (no depende de que el escritorio soporte transparencia), también en pixel art y en todos los tamaños.
- **Se puede desactivar:** Ajustes → Mascota → «Fondo transparente» (solo aparece en Linux, activada por defecto). Si algo no te gusta, se vuelve al recuadro de siempre al instante.
- **Con red de seguridad:** si el servidor gráfico no tiene la extensión, si no está Pillow o si el recorte falla en cualquier momento, la mascota vuelve sola al fondo sólido de antes (se avisa por la consola) y no se vuelve a intentar en esa ventana. Los errores de X11 durante el recorte se capturan, nunca cierran la aplicación.
- **Detalles:** el borde del recorte es de 1 bit (sin semitransparencia), así que el contorno queda nítido pero no suavizado; la sombra bajo la mascota es plana, como en Windows; el globo de texto sigue siendo una ventana rectangular aparte. Windows y macOS no cambian en nada (el código nuevo solo se ejecuta si `sys.platform` es Linux).
- Textos del ajuste en los 11 idiomas. Tests: modo recortado, ajuste desactivado, caída al fondo sólido si falla el recorte, Windows sin tocar Shape, reconstrucción de la ventana al cambiar el ajuste y máscara que no se reenvía si la silueta no cambia.

## 3.30.1 — extensión 4.1.0

- **Fix (Linux Mint): el tutorial dejaba el texto invisible y el punto de avance a medio camino desde el 2.º paso.** Causa: el reloj de animación colgaba del primer widget que lo iniciaba; al pulsar «Siguiente» con el ratón, el propio botón iniciaba su animación de pulsación y luego se destruía al cambiar de paso, y tkinter borra los temporizadores de un widget destruido, así que el reloj se detenía con el fundido del texto y el deslizamiento del punto a medio camino. Ahora el reloj cuelga de la ventana raíz (que vive toda la sesión), se vuelve a armar solo si se pierde (con número de generación para que nunca corran dos) y el fundido de texto tiene un seguro: termina como máximo 400 ms después de lo previsto y siempre deja los colores verdaderos (también si se encadenan dos fundidos). Esto afectaba a cualquier animación cuyo widget se destruyera a mitad de camino, no solo al tutorial.
- Prueba de regresión con pulsaciones reales de ratón (opcional, `FOCUS_RELAY_GUI_TESTS=1`): comprueba que ningún texto del tutorial queda del color del fondo y que el punto activo calza con los demás; se verificó que falla con el comportamiento anterior y pasa con el arreglo.

## 3.30.0 — extensión 4.1.0

Rediseño completo de las animaciones de la interfaz (opcionales: Ajustes → Comportamiento → Más opciones → «Animaciones de la interfaz»), con el estilo de las de Apple y medidas sobre la interfaz real, no a ojo.

- **Motor nuevo (`anim.py`).** Un solo reloj de ≈60 cuadros/s para todo (antes cada animación llevaba su propio temporizador), con progreso medido por el reloj y no contando cuadros. Curvas de desaceleración tipo iOS (arranque vivo, asiento largo) en lugar de movimientos lineales, y resortes casi críticamente amortiguados para lo que «se mueve». Todo es **interrumpible**: si cambias de idea a mitad de una animación, la nueva parte de donde está (sin saltos ni esperas). Duraciones comunes (90–340 ms) para que todo tenga el mismo ritmo.
- **Causa real de los tirones al desplegar, corregida.** Tk avisa `<Configure>` también cuando un widget solo se *mueve*; tarjetas, botones, avisos, gráficos y textos que quedaban debajo de un bloque que se desplegaba se redibujaban por completo en cada cuadro (hasta 40–50 ms en Ajustes). Ahora solo se redibujan si cambia su tamaño (`on_resize`). Además, las tarjetas se dibujan en «nueve partes» (cuatro esquinas suaves en caché + rectángulos lisos): se ven igual, pero ya no se genera una imagen enorme nueva por cada altura (≈16 ms por cuadro). Resultado medido: cuadros de 2–8 ms en desplegables que antes costaban 15–50 ms.
- **Primera visita a cada pestaña sin pausa.** Armar Ajustes (≈450 ms) o Estadísticas (≈220 ms) congelaba la interfaz justo al cambiar. Ahora las demás pestañas se construyen por adelantado, de una en una, solo cuando no hay nada moviéndose y el puntero está quieto. Se comprobó que quedan idénticas píxel a píxel a las construidas al visitarlas.
- **Selector de pestañas/secciones:** la píldora es un resorte (rebote casi imperceptible) que conserva su inercia si cambias de opción a mitad de camino, y el color del texto se mezcla a medida que la píldora lo cubre.
- **Botones:** el color de hover aparece y se va con un fundido (8 pasos), y al pulsar se oscurecen un poco y vuelven suavemente al soltar.
- **Páginas:** al cambiar de pestaña, el contenido entra deslizándose 16 px desde el lado hacia el que avanzas (izquierda/derecha según el orden de las pestañas), con la curva de iOS. Si una página es demasiado pesada para el equipo (un cuadro cuesta más de ≈34 ms dos veces), se salta y se recuerda para esa página. El cambio de sección dentro de Ajustes no desliza la página (la barra de secciones queda fija).
- **Desplegables:** abrir/cerrar un bloque usa la misma curva; si se invierte a mitad de camino parte de la altura actual; si el equipo no da la talla (cuadros > ≈42 ms) se completa de golpe.
- **Tutorial:** el punto de avance activo se desliza hacia el siguiente, el título y el texto de cada paso aparecen con un fundido y la ventana ya no cambia de tamaño entre pasos (el cuadro del texto mide lo que el paso más largo). Los diálogos entran con un fundido y salen con otro más corto.
- Tests: `test_anim.py` reescrito (curvas, reloj único, reversión sin saltos, resortes, vigilancia de rendimiento, `on_resize`); nueva prueba de humo opcional con la interfaz real: `FOCUS_RELAY_GUI_TESTS=1 python -m unittest tests.test_gui_smoke` (usa carpetas temporales).

## 3.29.4 — extensión 4.1.0

- **Fix: the Settings section bar jumped for an instant when switching sections** (animations on). The slide moved the whole page, including the bar. Switching sections in Settings no longer slides the page, so the bar stays fixed (its selector pill still animates).

## 3.29.3 — extensión 4.1.0

- **Fix: animations stuttering, especially on heavy tabs (Statistics).** Every animation now measures how long each frame costs; if the page is too heavy for the machine (frame > 45 ms or a stalled loop) the animation jumps to its end instead of dragging along in jerks. Tab slides remember per page when they're too heavy and are skipped there from then on. The first frame no longer pays for the page's pending layout, so light tabs keep animating.
- **Fix: `AttributeError: 'str' object has no attribute 'winfo_class'`** when touching/dragging over some widgets (e.g. a Combobox's drop-down list): the touch-scroll handlers now ignore events whose widget isn't a real Tk widget.
- **Tutorial animations** (if "UI animations" is on): each step slides in from the side you're moving towards, and dialogs (tutorial included) fade out when they close, not just in.
- **Fix (Linux Mint): mascot text vanished after the PC suspended and the session was unlocked.** The speech bubble is now a brand-new window each time it appears, so it can never depend on a window the system left unusable; the session lock is also detected on Linux (Cinnamon/GNOME screensaver or logind, polled in the background) and the mascot is rebuilt right after unlocking. Also fixed: the bubble's font size was lost after the windows were rebuilt.

## 3.29.2 — extensión 4.1.0

- **Fix: tab-change animation not visible / animations stuttering.** The tab page was drawn *during* the animation, so the heavy redraw consumed the whole time and the slide ended before it was seen. Now the page is drawn first, and every animation's clock starts when the event loop regains control (first frame is drawn immediately at its start position). Tab and Settings-section selectors (`Segmented`) now slide their pill between options; "unfold" animations run at ~45 fps to limit re-layout cost.

## 3.29.1 — extensión 4.1.0

- **Fix: tab-change animation crashed** (`AttributeError` in `_show_tab` on Linux): `slide_in` had been added to the wrong class (`ScrollList`) instead of `ScrollFrame`. Moved.
- **Fix: pixelated circles in the Panel** (mode dot, status dot, legend dots, connection dots, day/colour swatches, task check circles, achievement timeline dots). All use the new anti-aliased `ui.oval`.

## 3.29.0 — extensión 4.1.0

- **Fix: pixelated edges.** Tk doesn't anti-alias its own shapes, so (a) the mascot looked jagged at small sizes and (b) buttons, cards, bars and pills had stair-stepped corners. The mascot (normal style) is now drawn 3× larger with Pillow and downsampled; on Windows' transparent window the outline blends with the body edge colour so no light halo remains. Every rounded rectangle in the UI (`ui.round_rect`: buttons, cards, progress bars, pills, tiles…) is now rendered the same way (4×/3×/2× supersampling, cached). Falls back to the old drawing without Pillow, for huge shapes, or if the mascot is slow to draw (>60 ms/frame).
- **New: interface animations** (Settings → Behavior → More options → "Interface animations"; on by default, off automatically in power-saving mode): tab changes and Settings sections slide in, "More options" and ⓘ notes unfold/fold smoothly, dialogs fade in, toasts drop in, and buttons fade between normal and hover colours. New `anim.py` (tweens that never block and cancel/replace each other).

## 3.28.0 — extensión 4.1.0

- **Fast, reliable system shutdown (Linux and Windows).** The app must never delay or block a shutdown, restart or log-off. New `shutdown.py`: on Linux/macOS, SIGTERM/SIGHUP/SIGINT/SIGQUIT (what the desktop/systemd send) exit immediately — no confirmation dialogs, no farewell, no waiting for threads — with a 250 ms pump so Tk lets the handler run even when idle; on Windows, a hidden top-level window answers `WM_QUERYENDSESSION` with "yes" instantly and exits on `WM_ENDSESSION`. After a normal quit, a 2 s hard-exit timer guarantees no stray thread keeps the process alive. Nothing is lost: files are written atomically and the instance lock is released by the OS.
- **New mascot option: pixel-art style** (Settings → Mascot). The same character is rasterized on a 48×48 grid with no smoothing and enlarged with nearest-neighbour, for a crisp pixel look (needs Pillow, otherwise it falls back to the normal style).
- **New mascot option: extra animations** (Settings → Mascot; off by default, disabled in power-saving mode): the sprout sways more, the body breathes, the eyes look around, a leaf/petal drifts off the sprout, twinkling stars when idle, rising ideas while focusing, floating notes on breaks, night stars when sleepy, falling confetti at celebrations, hearts when you pet it and sparkles beside the waving hand. Works with both styles.

## 3.27.0 — extensión 4.1.0

- **The mascot can say goodbye when the app closes** (Settings → Mascot, "Say goodbye when the app closes"; on by default). It waves with its happy face and, if its text is on, says a farewell (sometimes with your name), and the app closes about 2.4 s later. Translated into all 11 languages.

## 3.26.1 — extensión 4.1.0

- **Optional simple confirmation when quitting the app during a session** (Settings → Behavior, "Ask for confirmation when quitting the app during a session"; on by default). Applies when strict mode is off and a session is running (strict mode keeps its code); the mascot shows its wary face while you decide. Translated into all 11 languages.

## 3.26.0 — extensión 4.1.0

- **Fix: the mascot now shows its wary face when you try to quit the app mid-session** from the tray icon (strict mode's quit code dialog); before, only the early-stop dialogs triggered it.
- **New option "Codes are case-sensitive (mixed upper and lower case)"** (Settings → Behavior, strict mode). Random codes (turn off strict mode, finish early, quit the app) then mix upper- and lower-case letters, always at least one of each, using only letters whose two forms look clearly different (no K/k, S/s, V/v…), and must be typed with the exact case. Off by default; can't be changed while a session is running. Translated into all 11 languages.

## 3.25.1 — extensión 4.1.0

- **Fix: the first speech bubble flashed in the opposite corner for an instant.** The initial greeting is requested before the mascot's position is known, and the bubble window was mapped before the window system had received its geometry, so on first show it appeared at (0, 0) and then jumped. The geometry is now flushed (`update_idletasks`) before the bubble is shown; the position self-check also waits 1.5 s after a bubble appears.

## 3.25.0 — extensión 4.1.0

- **Fix (Linux Mint): mascot and its text vanished after the PC suspended and resumed.** After waking, the screen can briefly report a wrong size, which left the mascot at a clamped, off-place position until it was hidden/shown from Settings. Now the position is always recomputed from the saved one when the screen size changes (transient tiny screens are ignored), windows are rebuilt a few seconds after resume, and suspension is also detected through the monotonic clock (which doesn't count sleep), session unlock, screen changes, a stalled animation loop and (Windows) windows the OS reports as not visible. Each rebuild prints a `[Focus Relay] mascota: se recrean las ventanas (motivo)` line.
- **Privacy / data-protection (Chile, Ley 21.719):** new **Settings → About → "Delete all my data…"** (right of erasure; removes settings, history, tasks, rewards, calendar, caches and `hang.log`, then closes the app); data folder now `0700` on Linux/macOS; new `PRIVACY.md` (versioned policy with rights and network connections) and `docs/CUMPLIMIENTO-DATOS-CL.md` (technical compliance review); `SECURITY.md` corrected (calendar sync is independent of music); privacy warning in the bug-report template.

## 3.24.1 — extensión 4.1.0

- **Fix: weekday circles looked pixelated** (streak days in Settings and the automatic-task day chips). Tk doesn't anti-alias its ovals, so they're now drawn smoothly with Pillow (4x supersampled), falling back to the plain oval if Pillow isn't available.

## 3.24.0 — extensión 4.1.0

- **Configurable streak days** (Settings → General → "Streak days"). Pick the weekdays you work; unmarked days neither add to nor break your streak (and still count if you study on them). E.g. weekdays only: a weekend without the app keeps the streak. Applies everywhere the streak is used (panel, achievements, share images, mascot growth, best streak). Default: all 7 days, so nothing changes unless you opt in. Translated into all 11 languages.

## 3.23.3 — extensión 4.1.0

- **Windows touchscreen / trackpad scrolling.** Tk on Windows does not always receive wheel events from touch or precision touchpads, so scrollable areas (settings, calendar list…) now also scroll by dragging a finger/pointer over them (8 px threshold so clicks are unaffected; inputs, sliders and scrollbars are excluded), by `<TouchpadScroll>` where Tk supports it, and with PageUp/PageDown.

## 3.23.2 — extensión 4.1.0

- **Fix: four arms when poking the mascot while it studies.** In focus mood the hands already hold the book, so the extra raised arm is no longer drawn.
- **Fix: mascot text missing after the PC wakes from sleep.** If the internal clock jumps (suspend/resume) the mascot windows are recreated; the bubble is also remapped when it is shown.
- **Speech bubble hardening** (it still vanished occasionally): on every tick the bubble's mapped state and position are verified; if the system hid or moved it, it is restored, with `-topmost` re-asserted. Self-repairs print a `[Focus Relay] mascota: ...` line to the console (`FOCUS_RELAY_DEBUG=1` prints more), to help find the cause.
- **Fix (Windows): stray border around the logo in the title header** — removed the extra outline drawn over the icon.
- **Fix (Windows): trackpad scrolling.** Precision touchpads send small wheel deltas that were rounded to zero, and the wheel binding was lost when the pointer moved over child widgets. Deltas are now accumulated and the wheel works anywhere over the scrollable area (also in the calendar list).

## 3.23.1 — extensión 4.1.0

- **Fix: the mascot vanished after changing theme or language** (`bad window path name ".!toplevel"`). Rebuilding the Panel closes every top-level window, including the mascot's; it now notices that its window is gone and recreates it on the next tick (with the new theme colours, without greeting again).

## 3.23.0 — extensión 4.1.0

- **Mascot greets you when the app opens** (once per launch): a morning / afternoon / evening greeting, and sometimes one with your name ("Your name" setting), with a happy face and a waving hand. Translated into all 11 languages.

## 3.22.2 — extensión 4.1.0

- **Freeze watchdog**: if the window stops responding for 8 s, the app writes the stack of every thread to `hang.log` in the data folder (Settings → About → Open folder). If it ever freezes again, that file shows exactly where it got stuck.
- Offline banner (radio cannot play): its text is only updated when it changes and it no longer re-wraps itself on every resize event — the likeliest suspect for a layout loop that froze the window, the mascot and the tray menu while a session was running.

## 3.22.1 — extensión 4.1.0

- **Fix: the app could freeze offline** (connected to a network with no internet, e.g. a session running while changing the music). The connectivity check resolved a host name via DNS — which can hang for tens of seconds — and ran inside the background poll loop. Now:
  - `has_internet()` probes public IPs in parallel without DNS and returns within ~1.5 s;
  - the periodic online check runs in the music thread, never in the poll loop (blocking enforcement, trophies, tray);
  - connecting to a radio has a hard 8 s deadline (urllib's timeout does not cover DNS);
  - if the connection drops right while connecting, the Panel shows the offline banner.

## 3.22.0 — extensión 4.1.0

- **Mascot invites you to start a session**: when idle, Brote sometimes suggests starting one and shows an eager face (big shiny eyes, open smile, waving hand, sparkles).
- **Mascot growth is easier to see**: the leaves and flower now appear after 2, 4 and 7 days in a row with focus (before 3, 7, 14), and the Mascot settings show your current streak and the stages.
- **Focus-mode book redesigned again**: the book is held in front of the face showing its back cover (spine, title label, page edge) and the side arms are hidden, so Brote has just two hands.
- **Settings → General**: the secondary behaviour options (confetti, low-power mode, adaptation, minimise) moved into a collapsible **More options** section.
- **GitHub repository** (https://github.com/yopo3r/Focus-Relay): new card in About with *Open on GitHub*, *Check for updates* (on demand only; compares with the latest release), *Report a bug* and *Suggest an improvement*. README, CONTRIBUTING, SECURITY, the extension manifests and the issue templates now point to it; privacy statement updated (11 languages).

## 3.21.2 — extensión 4.1.0

- Mascot: the focus-mode book is now an open book held with both hands (two tilted pages with lines of text, spine, cover edge and a red bookmark ribbon).

## 3.21.1 — extensión 4.1.0

- **Mascot no longer disappears by itself**: a watchdog re-shows the window if the system hides it, and on Windows it re-asserts "always on top" every few seconds (full-screen video or other top-most windows could push it behind).
- **Click always shows a message**: the bubble window is re-shown if it was hidden by the system or never mapped (e.g. the very first message), and the click-vs-drag threshold is more tolerant (8 px) so a slightly shaky click is not taken as a drag.
- New setting: **text size** of the mascot's speech bubble (8–22 pt).

## 3.21.0 — extensión 4.1.0

- **Performance on slow computers**:
  - The mascot animates at ~5 fps at rest (fast only for party/poke) and spaces its frames further apart if drawing is slow on that machine.
  - The process scan of the blocker no longer asks Windows for every process's executable path (the slowest part) and runs only at its own interval; with the Panel open it is no longer forced to run twice a second.
  - In app mode the background poll runs once a second while the Panel is open (the Panel already reads the clock directly).
  - `load_config()` is cached by file modification time (it is called many times per second).
  - The clock ring is rendered at 3× instead of 4× and in 0.5° steps.
- New **Low-power mode** (Settings → General): fewer mascot frames and less frequent checks.

## 3.20.0 — extensión 4.1.0

- **Settings → General is lighter**: the mascot options moved to a new **Mascot & messages** section, together with Phrases and Your name. General keeps start-up, mode, behaviour and labels.
- **Double-click (double-tap) the mascot to open the Panel.**

## 3.19.0 — extensión 4.1.0

- **Mascot bubble in its own window**: the mascot window now has a fixed size and the speech bubble is a separate window above it (below if there is no room), so nothing resizes when the text appears or disappears — this removes the flash of text on Linux.
- **Graphical Windows installer** (`install_windows.bat` → `packaging/installer_gui.py`): a wizard with language picker (11 languages), options (desktop shortcut, start with the system, open Tasks at startup, open when finished), progress bar and log; shows a message box if Python is missing.
- **Linux installers in 11 languages** (`install_linux.sh`, `packaging/install_linux_bundle.sh`): messages follow the system language, or `FR_LANG=fr`.
- The compiled Windows installer (Inno Setup) now offers 9 languages.

## 3.18.0 — extensión 4.1.0

- **Mascot is wary**: while you go through the early-stop confirmations Brote gives you a side-eye (half-closed eyes, flat mouth, a drop of sweat) and says something doubtful.
- **Open Tasks at startup** (opt-in, Settings → Startup): when the app starts with the system it opens the Panel on the Tasks page so you can plan the day first.
- Mascot: selectable body colour (7 palettes, `mascot_color`, swatches in Settings); hiding the bubble now clears it before resizing the window to avoid a one-frame ghost.
- Mascot: fixed the constant flicker after the bubble expired (re-packing the hidden bubble toggled the window height every frame) and a leaked window when a Tk error occurred during animation.
- Mascot: the speech bubble now stays visible longer (scaled to the message length) and can be turned off in Settings (`mascot_text`).
- Mascot: fixed it appearing in two places at once on Linux (first placement used a not-yet-set size; geometry is now applied once, complete `WxH+X+Y`, only when it changes).

## 3.17.0 — extensión 4.1.0

- **Aviso de bloqueo en ventana**: al bloquear una app aparece una ventanita (abajo a la derecha, se cierra sola) en vez de una notificación; avisa tanto del cierre próximo (modo aviso) como de que ya se cerró.
- **Bloqueo durante el Cronómetro**: nueva opción en Bloqueo («Bloquear también durante el Cronómetro»). Con ella activa, la lista de apps y sitios queda bloqueada para editar mientras corre el cronómetro.
- **Cerrar la app en modo estricto**: con una sesión en marcha (también Cronómetro) y modo estricto activo, «Salir» y cerrar la app piden escribir un código largo.
- **«Para ti» en vivo**: Ayuda se actualiza al terminar sesiones o cambiar la meta, sin reiniciar la app.
- **Puerto protegido en sesión**: durante una sesión no se puede cambiar el puerto ni apagar la conexión con la extensión, ni en la app (Avanzado) ni en las Opciones de la extensión (que también usa el último estado conocido si la app no responde; además, el servicio de fondo restituye el puerto si se cambia en plena sesión desde una página de opciones que ya estaba abierta).
- **Premios**: un Temporizador o una fase de trabajo del Pomodoro solo dan pieza si duran 5 min o más (también con dispositivo).
- **Panel**: selector de etiqueta o tarea para las próximas sesiones, bajo el reloj.
- **Bandeja dinámica y traducida**: «Pausar bloqueo» solo aparece con el bloqueo actuando; «Iniciar sesión» solo sin sesión; el menú se actualiza con el estado.
- **Modo estricto**: opción de pedir además un código aleatorio al terminar antes de tiempo (no editable durante sesiones).
- **Auditoría de calidad**: archivos renombrados al inglés (`help_gui`, `achievements_gui`, `install_*`, carpeta del firmware, imágenes); el Pomodoro ya no «recupera» fases ficticias tras suspender el equipo; racha y resumen semanal ignoran descansos; CSV protegido contra inyección de fórmulas; restaurar respaldos bloqueado en sesión y con lectura acotada; escritura de config con candado; tareas con campos faltantes no rompen; sitios con acentos (IDN → punycode) en app y extensión; la extensión serializa sus consultas (evita colisión de reglas) y consulta al abrir/cambiar pestaña (Chrome limita las alarmas a 30 s); puente con tiempo de espera por conexión.
- Documentación para GitHub: README en inglés y español, CONTRIBUTING, plantillas de issue y PR, README del firmware, CI con comprobaciones de la extensión.
- **Extensión para Firefox** (MV3, Firefox 140+): `extension/manifest.firefox.json` y `tools/build_extension.py` generan los paquetes de Chrome y Firefox; botón «Dar permiso» cuando Firefox no concede el acceso a los sitios.
- **Mascota «Brote»** (opcional): una criatura con un retoño que flota sobre tus demás ventanas, **sin bordes, arrastrable a cualquier lugar de la pantalla, redimensionable** (rueda del mouse, clic derecho o Ajustes › Comportamiento) y con opción de **mantenerse siempre al frente**, también cuando abres el navegador. Anima en reposo, enfoque y descanso, celebra al terminar sesiones, duerme de madrugada y crece con tu racha (brote → hojas → flor). Mensajes en 11 idiomas con tus frases personalizadas; clic para saludarla. Se muestra u oculta también desde la bandeja. En Windows y macOS el fondo es transparente; en Linux es un recuadro del color de la app, y en Wayland puro algunos escritorios ignoran «siempre al frente».
- **Historial unificado**: al cambiar entre «solo app» y «con dispositivo» ya no se pierden sesiones. El historial muestra juntas las sesiones de la app y las del dispositivo (ordenadas por fecha); las del dispositivo se guardan en una caché local al conectarse y siguen visibles sin conexión. Etiquetar va a la fuente correcta, «Borrar historial» limpia todo y los logros cuentan ambas.
- **Mascota más robusta (Windows y Linux)**: dibujo sin parpadeo (doble búfer), la ventana ya no aparece en la esquina (0, 0) antes de colocarse, un fallo al crearla no deja ventanas vacías ni reintenta cada segundo, un error de dibujo no la congela, y en Linux se vuelve a subir cada segundo porque X11 tapa las ventanas sin bordes.
- «Tu nombre» pasó a la columna derecha de Ajustes › General, bajo las frases motivacionales.
- «Datos» ahora está dentro de Ajustes › Avanzado.
- Panel: los trofeos usan texto de respaldo si el emoji no se puede dibujar; `--diagnose` informa del estado del emoji.
- Ventana propia para configurar los sitios bloqueados (como la de apps), bloqueada durante sesiones.
- Extensión 4.1.0: idioma, tema (claro/oscuro/automático según el navegador) y pestañas «Cómo funciona» y «Acerca de».

## 3.16.0 · extensión 4.0.0
- **La app es la central de control; la extensión queda mínima (4.0.0)**: solo bloquea sitios cuando la app lo indica. Se quitaron de la extensión la música, los trofeos, los temas, las notificaciones, el ESP directo y las opciones de bloqueo; la app envía qué bloquear, y las pausas y el modo estricto siguen siendo los de la app.
- Novedades de la extensión: botón **«Bloquear este sitio»** en el popup (solo agrega), página de bloqueo con la tarea en curso que vuelve sola al sitio al terminar, punto ● en el ícono mientras bloquea e importación única de la lista antigua. Nuevo ícono: el de la app.
- **Sitios web** en *Ajustes → Bloqueo* (lista y excepciones); la sincronización de trofeos con la extensión se retiró al no haber colección en el navegador.
- **El bloqueo de apps y de sitios no se puede modificar durante una sesión** (Temporizador o Pomodoro en marcha, incluido el descanso).
- **Bandeja**: «● Sesión activa · modo» en el menú y el tooltip, ícono con el color del modo en marcha y opción «Detener música».
- Logo de la app en el encabezado de las ventanas.
- **Aviso visual de música sin internet**: banner en el Panel cuando la radio elegida no puede sonar, con «Usar ruido marrón» y «Reintentar»; vuelve sola al reconectar.

## 3.15.0
- **La extensión (3.6.0) distingue la fuente**: el popup, las opciones y los avisos dicen «Conectado a la app de escritorio» o «al dispositivo físico» según corresponda (ya no afirma siempre que es el reloj físico). Con la app como fuente no muestra el aviso de «detenida desde los botones del dispositivo».
- **Trofeos sincronizados** entre la app y la extensión: las piezas se unen en ambos sentidos (`GET/POST /trofeos` del puente local, sin repetir ids; cada ~30 s). Con la app como fuente las piezas llegan por esta vía, así no se duplican. El POST exige una cabecera propia y valida cada pieza.

## 3.14.0
- **Puerto del puente configurable** (por defecto 8765): en la app, *Ajustes → Avanzado* (se aplica al instante; si el puerto está ocupado conserva el anterior); en la extensión (3.5.0), *Opciones → Avanzado*. Ambos deben coincidir.
- **Inicio automático** con el sistema: ahora tiene su propia tarjeta «Inicio» arriba en *Ajustes → General*.
- El interruptor del puente con la extensión se movió a *Avanzado*.

## 3.13.0
- **Sincronización con la extensión del navegador**: la app sirve su estado en `127.0.0.1:8765/estado` (solo lectura, solo desde este equipo, sin CORS y validando el Host). Si la extensión no encuentra el ESP-01S, consulta la app: al iniciar una sesión en la app se activan el bloqueo de sitios y la música del navegador. Extensión 3.4.0.
- Interruptor «Permitir que la extensión del navegador siga esta app» en Ajustes (activado por defecto).

## 3.12.0
- **Instalación como aplicación normal**: programa independiente para Windows (instalador `.exe`) y Linux (`.tar.gz` + `instalar.sh`) sin instalar Python ni dependencias; se compilan con PyInstaller (`desktop/focus_relay.spec`, `desktop/packaging/`) y con el workflow `Release` de GitHub.
- Instaladores de un clic desde el código fuente: `Instalar_Windows.bat` e `instalar_linux.sh` (instalan dependencias, crean el acceso con ícono).
- Interruptor **«Iniciar Focus Relay con el sistema»** en Ajustes; el inicio automático funciona también en el programa empaquetado.
- En el binario de Linux, los programas del sistema (notify-send, xdg-open) se lanzan con el entorno original.

## 3.11.1
- El diagnóstico (`--diagnose`) ahora comprueba `pystray` (sin él no hay ícono) e indica cómo instalarlo; pistas específicas para XFCE.

## 3.11.0
- **Adaptación a tu uso** (local, con reglas simples y explicables; no cambia nada hasta tener 10 sesiones de enfoque):
  duración sugerida según lo que sueles completar, mejores horas para las sesiones sugeridas del calendario,
  ajuste de la meta diaria (bajarla, subirla o crearla), duración típica por tarea al iniciarla desde Tareas,
  aviso si te saltas los descansos y aviso de cansancio cuando hoy ya pasaste tu punto habitual.
- Nueva tarjeta **«Para ti»** en Ayuda con lo aprendido y consejos personalizados (cada uno dice las cifras en que se basa),
  con botón para aplicar la meta sugerida.
- Interruptor «Adaptar sugerencias a mi uso» en Ajustes (activado por defecto).

## Desktop 3.10.3
- **Tema Turquesa claro:** el encabezado usa un degradado verde azulado más profundo con letras blancas (contraste mínimo 4,8:1).

## Desktop 3.10.2
- **Minimizar al iniciar cualquier sesión (opcional):** nueva casilla en Ajustes › General, desactivada por defecto e independiente de la de tareas. Al pulsar Iniciar o +5 min la app se minimiza y llega una notificación con el modo y la duración (p. ej. «Sesión iniciada: Temporizador · 25 min»). Si la sesión no llega a arrancar, no se minimiza.

## Desktop 3.10.1
- **Nombre de cada premio al pasar el mouse:** las piezas de colección (en el Panel y en la pestaña de Premios) muestran su nombre —Zorro, Cohete, Guitarra…— en un globito. Los 30 nombres están traducidos a los 11 idiomas.

## Desktop 3.10.0
- **Reloj del Panel sin pixelado:** el anillo se dibuja con Pillow a 4× de resolución y se reduce (bordes suaves); sin Pillow vuelve al dibujo anterior.
- **Modo estricto más firme:** con un Temporizador o Pomodoro en marcha (incluido el descanso) no se puede cambiar el número de confirmaciones ni desactivar el modo (los controles se deshabilitan). Para desactivarlo fuera de una sesión hay que escribir un código aleatorio distinto cada vez (p. ej. `K7QM-4TXD`; no se puede pegar, Enter acepta y Esc cancela).
- **Minimizar al iniciar una tarea:** nueva opción en Ajustes › General (desactivada por defecto). Al pulsar ▶ en una tarea la app se minimiza y llega una notificación con la tarea y su duración.
- **Enter y Esc en los tiempos:** en los campos de duración de Ajustes, Enter aplica el cambio y Esc lo cancela (vuelve al valor guardado); el editor del reloj del Panel también recibe el foco de forma más fiable.
- **Tema Rosa claro:** el encabezado usa un degradado frambuesa con letras blancas (contraste mínimo 4,6:1).

## Desktop 3.9.3
- **Notificaciones en Linux:** `pystray` no sabe mostrar notificaciones en Linux (solo en Windows y macOS), por eso no aparecía ninguna. Ahora se usa el servicio de notificaciones del escritorio (`notify-send` o, si falta, `gdbus`), que en Linux Mint ya vienen instalados. El ícono de la bandeja queda como último recurso.
- **Ícono de bandeja:** si el escritorio no tiene el soporte AppIndicator activo (applet «System Tray» / «XApp Status Applet» desactivado), se salta ese método y se prueba el siguiente en vez de dejar un ícono invisible.
- **Diagnóstico:** `python3 main.py --diagnose` muestra qué falta (paquetes, servicio de notificaciones, soporte de bandeja), envía una notificación de prueba y sugiere el comando de instalación.
- Un fallo al mostrar un aviso ya no puede detener el hilo que controla el bloqueo.

## Desktop 3.9.2
- **Estadísticas más tranquilas:** la vista por defecto muestra solo lo esencial: período, 3 cifras (tiempo enfocado, sesiones y días activos), el gráfico y una línea con la racha y los logros. Las otras 5 cifras (completadas, promedio, sesión más larga, mejor día y tareas) y el desglose por modo y etiqueta quedan tras «Más detalles». La cuadrícula de logros salió de esta pestaña (sigue completa en Logros, a un clic).

## Desktop 3.9.1
- **El trofeo junto al confeti:** al terminar una sesión, la tarjeta de felicitación muestra la pieza ganada (en su mosaico de color) y los logros que esa sesión desbloqueó. Si la pieza tarda un instante en calcularse, el confeti la espera hasta 2 s; si no hubo trofeo, sale la tarjeta de siempre.

## Desktop 3.9.0
- **Tema «Rosa»:** paleta rosada suave con apariencia clara y oscura (también disponible en la extensión). Se elige en Ajustes › Apariencia.
- **Modo estricto:** en Ajustes › General se activa y se elige de 1 a 100 confirmaciones. Con la sesión en marcha, terminarla antes de tiempo (o cambiar de modo) pide confirmar esa cantidad de veces seguidas; cerrar o cancelar en cualquier paso mantiene la sesión. Sustituye al aviso simple, no ofrece «no volver a preguntar» y aflojarlo durante una sesión exige las mismas confirmaciones. Protege el Temporizador y el trabajo del Pomodoro (no los descansos ni el cronómetro).
- **Interfaz más minimalista:** los textos explicativos de Ajustes, Música, Premios, Historial y Tareas automáticas pasaron al botón «i» de cada tarjeta (plegados por defecto); se quitó el párrafo introductorio de Ajustes y la pestaña Ayuda muestra solo los títulos hasta que los tocas.

## Desktop 3.8.0
- **Sonido suave de aviso:** al terminar un Temporizador, un bloque de trabajo o un descanso del Pomodoro suena una campanilla breve y agradable (sintetizada en tu computador, sin archivos de audio). Cada situación tiene su melodía: arpegio ascendente al terminar, notas que bajan al empezar el descanso y dos notas luminosas al volver a trabajar. Se activa, se ajusta su volumen y se prueba en Ajustes › Música; funciona también con el dispositivo ESP-01S.
- **Imágenes para compartir:** ya no se puede editar el texto; cada imagen usa una frase al azar de una lista predefinida (ahora 10 frases por idioma).
- **Nueva pestaña «Ayuda»:** 7 ideas para sacarle el máximo provecho a la app y 8 consejos para estudiar y trabajar, en los 11 idiomas.

## Desktop 3.7.0
- **Reloj más exacto (modo «Solo en la app»):** el número se redibuja justo al cambiar cada segundo en vez de cada 250 ms, así que ya no se «queda» unas milésimas de más y luego se adelanta. Con dispositivo, el ESP-01S se consulta por red y puede haber ~0,3 s de variación inherente.
- **El descanso del Pomodoro se edita en el propio reloj** (chip «☕ Descanso N min ✎» bajo el anillo), igual que el tiempo de trabajo.
- **Trofeos reparados:** en modo app las piezas se calculan desde el historial (una por sesión terminada: Temporizador, fase de trabajo del Pomodoro o cronómetro de 15 min o más), sin pérdidas ni duplicados. Aviso en pantalla al ganar una pieza o desbloquear un logro.
- **Pestaña Logros rediseñada:** resumen y cuatro secciones limpias —Rachas, Tiempo de enfoque, Tareas completadas y Largo de sesiones— con líneas de metas. Toca una meta alcanzada para compartirla. La colección de piezas queda debajo.
- Los trofeos aparecen en el Panel (últimas piezas y próximo logro). La configuración de música pasó a Ajustes › Música.

## Desktop 3.6.0
- **6 idiomas nuevos:** alemán, italiano, neerlandés, ruso, japonés y coreano (ahora 11 en total). Los textos nuevos viven en `desktop/locales/<código>.json`; si falta una clave se muestra en inglés. La pantalla OLED del dispositivo solo tiene fuentes para es/en/fr/pt/zh y en los demás idiomas muestra inglés.
- Fechas y meses por idioma (genitivo en ruso, formato año-mes-día en ja/ko/zh), fuentes específicas de japonés y coreano en las imágenes para compartir.
- El selector de idioma es ahora una lista desplegable. El OLED del ESP-01S solo tiene fuentes de es/en/fr/pt/zh: con los idiomas nuevos muestra inglés.
- Prueba automática que exige que cada idioma tenga todas las claves y los mismos `{marcadores}`.

## Desktop 3.5.1
- **Seguridad:** las direcciones del ESP-01S solo aceptan `http`/`https` (se rechazan `file://` y otros esquemas).
- **Bloqueo de apps:** nunca cierra la propia app, sus procesos padre ni procesos críticos del sistema aunque se agreguen a la lista.
- **Una sola instancia:** una segunda copia avisa y se cierra (antes dos copias escribían los mismos archivos).
- **Datos:** `config.json`/`data.json` con tipos equivocados (editados a mano o dañados) se corrigen al cargar en vez de romper la app.
- **Autoinicio:** en Linux usa el mismo Python/venv de la instalación; en Windows ya no corrompe rutas con tildes.
- Importar un `.ics` es atómico; limpieza de código muerto y de avisos de análisis estático.
- Avisos legales de terceros actualizados a los temas que realmente se distribuyen.

## Desktop 3.5.0
- Ajustes en subpestañas, respaldo/restauración (.zip), metas diaria/semanal, aviso previo, sesiones iniciadas desde una tarea,
  versión de esquema de configuración y pruebas automáticas.

## Desktop 3.4.0
- Agenda (próximos 14 días), frase motivacional destacada, cambio de modo inmediato, tamaño de texto ajustable.

## Anteriores
- Modo «Solo en la app», tareas y estadísticas, imágenes para compartir, temas consolidados, confeti, tutorial,
  «Acerca de» y declaración de privacidad.
