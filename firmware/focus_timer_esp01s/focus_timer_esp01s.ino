// ============================================================================
// Temporizador / Cronómetro / Pomodoro para ESP-01S (ESP8266) y ESP32 (C3, S3, clásico)
//
// LIBRERÍAS NECESARIAS (Gestor de Librerías del Arduino IDE):
//   - "Adafruit GFX Library"
//   - "Adafruit SSD1306"
//   - "WiFiManager" de tzapu   <-- de terceros, hay que instalarla
//   (EEPROM, WiFi, servidor web, LittleFS y Wire ya vienen con el core ESP8266 o ESP32)
//
// CONFIGURACIÓN DEL IDE:
//   Tools > Flash Size: elige una opción CON sistema de archivos, ej.
//   "1M (FS:64KB OTA:~470KB)".
//
// NOTA AL ACTUALIZAR DESDE UNA VERSIÓN ANTERIOR:
//   Esta vez NO cambió el formato de la EEPROM, así que tu configuración
//   guardada (tiempo, modo, brillo, ajustes del pomodoro) se conserva al
//   actualizar. El formulario de WiFiManager solo pide SSID/clave.
//
// REESTRUCTURACIÓN (v3): la página web ya NO vive en el ESP-01S. Todo lo que
//   mostraba (reloj en vivo, calendario, historial, etiquetas, frases, ajustes,
//   idiomas, colores) está en la app "Focus Relay Desktop". El ESP solo expone
//   una API JSON mínima (/estado, /control, /datos, /config, ...) y el portal
//   Wi-Fi de WiFiManager (red "configTemporizador").
//
// NOTA - MIGRACIÓN DE TM1637 A OLED SSD1306 (128x64, I2C):
//   El display de 4 dígitos se reemplazó por un OLED de 0,96" SSD1306. Como
//   el OLED usa I2C, ahora comparte el mismo bus que ya usaba el PCF8574
//   (GPIO0/GPIO2), en vez de ocupar GPIO1/GPIO3 (TX/RX) como el TM1637.
//   Eso deja el puerto serie LIBRE de nuevo (útil para depurar con
//   Serial.print). El brillo (0-7, se sigue configurando igual desde la
//   página web) ahora controla el contraste del OLED en vez del brillo del
//   TM1637. La IP ya no se muestra octeto por octeto parpadeando: al haber
//   espacio de sobra, se escribe completa en la pantalla.
// ============================================================================

#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <EEPROM.h>
#include <WiFiManager.h>
#include <LittleFS.h>
#include <Wire.h>

// ================== Placas soportadas ==================
// ESP8266 (ESP-01S, ESP-01, NodeMCU, Wemos D1 mini...) y la familia ESP32
// (ESP32-C3 SuperMini, ESP32-S3, ESP32 clásico). Todo lo que difiere entre
// ambos núcleos está aquí, en un solo lugar; el resto del programa es común.
#if defined(ESP8266)
  #include <ESP8266WiFi.h>
  #include <ESP8266WebServer.h>
  #include <ESP8266mDNS.h>
  typedef ESP8266WebServer ServidorWeb;
  #define FR_PLACA "esp8266"
  #define FR_MDNS_ACTUALIZAR()  MDNS.update()
  #define FR_RADIO_DORMIR()     WiFi.forceSleepBegin()
  #define FR_RADIO_DESPERTAR()  WiFi.forceSleepWake()
#elif defined(ARDUINO_ARCH_ESP32)
  #include <WiFi.h>
  #include <WebServer.h>
  #include <ESPmDNS.h>
  typedef WebServer ServidorWeb;
  #define FR_PLACA "esp32"
  #define FR_MDNS_ACTUALIZAR()  ((void)0)  // en ESP32 mDNS corre en su propia tarea
  #define FR_RADIO_DORMIR()     ((void)0)  // WiFi.mode(WIFI_OFF) ya apaga la radio
  #define FR_RADIO_DESPERTAR()  ((void)0)
#else
  #error "Placa no soportada: usa un ESP8266 o un ESP32 (ver firmware/README.md)"
#endif

// Versión del firmware (se muestra por Serial al arrancar y la devuelve GET /config).
#define FR_FW_VERSION "4.3.0"

// ================= ESP-01S (ESP8266): pines disponibles =================
// Solo hay 4 GPIO utilizables: GPIO0, GPIO2, GPIO1 (TX) y GPIO3 (RX).
// GPIO0/GPIO2 -> bus I2C (SDA/SCL), compartido por DOS dispositivos: el
// expansor PCF8574 (botones y buzzer) y ahora también el display OLED
// SSD1306. GPIO1/GPIO3 (TX/RX) quedan LIBRES (ya no los usa ningún display),
// así que el puerto serie vuelve a estar disponible para depurar. El WiFi no
// necesita pines adicionales.
//
// ================= PCF8574 (dirección I2C 0x20, A0/A1/A2 a GND) =========
// P0 -> Botón REDUCIR tiempo (corta: -5 min | mantenida: baja rápido)
// P3 -> Buzzer (vía transistor NPN si la carga supera ~20-25mA)
// P4 -> Botón STOP/START (corta: Iniciar/Detener | larga: rotar de Modo)
// P5 -> Botón AUMENTAR tiempo (corta: +5 min | mantenida: sube rápido)
// P1, P2, P6, P7 -> sin uso por ahora, quedan en alto (entrada con pull-up)
//
// REDUCIR + AUMENTAR juntos (dentro de ~200ms uno del otro) 2-6s: modo
// configuración WiFi. Juntos +6s: borra WiFi guardado.
// Ciclo de modos (STOP largo): Temporizador -> Cronometro -> Pomodoro -> Temporizador...
//
// IMPORTANTE (arranque): GPIO0 en LOW al energizar el módulo fuerza modo de
// flasheo. Al estar ahora dedicado al bus I2C (no a un botón directo), esto
// ya no depende de que sueltes un botón a tiempo, pero evitá que el propio
// PCF8574 tire ese pin a masa durante el arranque (line no debe quedar en
// corto ni con el I2C "trabado" en ese instante).
//
// IMPORTANTE (alimentación): el WiFi consume mucha más corriente que el
// resto del circuito. Con 2 pilas AA, el modo configuración WiFi puede durar
// poco o fallar si las pilas ya están algo descargadas. El WiFi permanece
// APAGADO todo el tiempo salvo cuando activas el gesto de configuración.

// Pines del bus I2C según la placa. En el ESP-01S solo GPIO0/GPIO2 están
// libres. En ESP32 se usan los pines I2C por defecto del core (p. ej. ESP32-C3
// SuperMini: SDA=GPIO8, SCL=GPIO9). Si tu PCB usa otros, compila con
// -DFR_PIN_SDA=<n> -DFR_PIN_SCL=<n> (en el IDE: platform.local.txt o build_flags).
#if defined(FR_PIN_SDA) && defined(FR_PIN_SCL)
const int PIN_SDA = FR_PIN_SDA;
const int PIN_SCL = FR_PIN_SCL;
#elif defined(ESP8266)
const int PIN_SDA = 0; // GPIO0 -> SDA (bus compartido: PCF8574 + OLED)
const int PIN_SCL = 2; // GPIO2 -> SCL (bus compartido: PCF8574 + OLED)
#else
const int PIN_SDA = SDA; // pines I2C por defecto de la variante ESP32 elegida
const int PIN_SCL = SCL;
#endif

const uint8_t PCF8574_ADDR = 0x20; // A0, A1, A2 a GND

// ================== Display OLED SSD1306 (128x64, I2C) ==================
// Dirección típica 0x3C para los módulos GM009605 de 0,96" (si el tuyo no
// aparece, correr un I2C scanner para confirmarla; la otra posibilidad
// común es 0x3D).
#define OLED_ADDR      0x3C
#define SCREEN_WIDTH   128
#define SCREEN_HEIGHT  64
#define OLED_RESET     -1 // Este módulo no tiene pin de reset propio
Adafruit_SSD1306 oled(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);

// Bits del PCF8574 (ver mapeo de pines más arriba)
const uint8_t BIT_BOTON_REDUCIR  = 0; // P0
const uint8_t BIT_BUZZER         = 3; // P3
const uint8_t BIT_BOTON_STOP     = 4; // P4
const uint8_t BIT_BOTON_AUMENTAR = 5; // P5

// Estado que se mantiene escrito en el PCF8574: bits de botones siempre en 1
// (quasi-bidireccional: así el propio botón puede tirarlos a 0 al presionar),
// bit del buzzer se prende/apaga según corresponda, el resto queda en 1.
uint8_t estadoSalidaPCF = 0xF7; // P3 LOW: buzzer apagado al arrancar

// ================== PCF8574: acceso de bajo nivel ==================
// escribirPCF8574: escribe el byte completo y lo recuerda en estadoSalidaPCF,
// ya que el PCF8574 no tiene forma de leer "lo que él mismo tiene escrito":
// hay que llevar la cuenta en el software para no pisar otros bits (por
// ejemplo, prender el buzzer sin sacar el pull-up de los botones).
void escribirPCF8574(uint8_t valor) {
  Wire.beginTransmission(PCF8574_ADDR);
  Wire.write(valor);
  Wire.endTransmission();
  estadoSalidaPCF = valor;
}

// leerPCF8574: lee el byte completo de entrada. Si falla la lectura I2C,
// devuelve 0xFF (todo "no presionado") para no interpretar un error de bus
// como si se hubiera pulsado algo.
uint8_t leerPCF8574() {
  Wire.requestFrom((int)PCF8574_ADDR, 1);
  if (Wire.available()) {
    return Wire.read();
  }
  return 0xFF;
}

// leerBoton: true si el botón de ese bit está presionado (activo en bajo).
bool leerBoton(uint8_t bit) {
  return (leerPCF8574() & (1 << bit)) == 0;
}

// buzzerEncendido / buzzerApagado: si tu buzzer suena al revés (se activa en
// LOW en vez de HIGH a través del transistor), intercambiá los cuerpos de
// estas dos funciones (la que hoy prende, que pase a apagar, y viceversa).
void buzzerEncendido() {
  escribirPCF8574(estadoSalidaPCF | (1 << BIT_BUZZER));
}
void buzzerApagado() {
  escribirPCF8574(estadoSalidaPCF & ~(1 << BIT_BUZZER));
}

// pitido: beep bloqueante de duración fija, para feedback simple.
void pitido(int duracionMs) {
  buzzerEncendido();
  delay(duracionMs);
  buzzerApagado();
}

// pitidos: n beeps cortos separados por una pausa, para patrones de alerta.
void pitidos(int cantidad, int duracionMs, int pausaMs) {
  for (int i = 0; i < cantidad; i++) {
    pitido(duracionMs);
    if (i < cantidad - 1) {
      delay(pausaMs);
    }
  }
}

// ================== Parámetros ajustables ==================
const int BRILLO_POR_DEFECTO = 1;
const int INCREMENTO    = 300;  // Segundos que suma/resta una pulsación CORTA de AUMENTAR/REDUCIR (5 min)
const int TIEMPO_MAXIMO = 5999; // Límite del display en formato MM:SS (99 min 59 s)
const int DEBOUNCE_MS   = 250;

const unsigned long UMBRAL_LARGA_MS = 500;
const unsigned long VENTANA_COMBO_MS = 200;

const unsigned long INTERVALO_REPETICION_INICIAL_MS = 350;
const unsigned long INTERVALO_REPETICION_MINIMO_MS  = 60;
const unsigned long ACELERACION_MS = 25;
const int PASO_REPETICION = 10;

const unsigned long UMBRAL_WIFI_MS       = 2000;
const unsigned long UMBRAL_RESET_WIFI_MS = 6000;

// Valores por defecto del Pomodoro (se pueden cambiar por WiFi)
const int POM_TRABAJO_MIN_DEFECTO          = 25;
const int POM_DESCANSO_CORTO_MIN_DEFECTO   = 5;
const int POM_DESCANSO_LARGO_MIN_DEFECTO   = 15;
const int POM_CICLOS_ANTES_LARGO_DEFECTO   = 4;

// Estadísticas
const char* ARCHIVO_LOG = "/log.csv";
const char* ARCHIVO_ACTIVIDADES = "/actividades.csv";
const char* ARCHIVO_FRASES = "/frases.csv";
const int MIN_DURACION_REGISTRO = 5;
const char* NOMBRE_RED_CONFIG = "configTemporizador"; // red Wi-Fi que crea el ESP para configurarle tu Wi-Fi
const unsigned long TIMEOUT_SERVIDOR_MS = 180000;

// ================== Persistencia en EEPROM ==================
const uint32_t FIRMA_EEPROM = 0x54494D33; // "TIM3": subió al agregar configuración de pomodoro
const int EEPROM_TAMANO = 48;

struct EstadoGuardado {
  uint32_t firma;
  int tiempoTemporizador;
  int modo;
  int brillo;
  int pomTrabajoSeg;
  int pomDescansoCortoSeg;
  int pomDescansoLargoSeg;
  int pomCiclosAntesLargo;
  uint8_t idiomaOLED;
  uint8_t autoWiFi;
  uint8_t autoWiFiMagic;
};
static_assert(sizeof(EstadoGuardado) <= EEPROM_TAMANO, "EEPROM_TAMANO demasiado pequeno");

// ================== Estado del programa ==================
enum Modo { TEMPORIZADOR, CRONOMETRO, POMODORO };
Modo modoActual = TEMPORIZADOR;

enum Evento {
  EVENTO_NINGUNO,
  EVENTO_STOP_CORTA,
  EVENTO_STOP_LARGA,
  EVENTO_REDUCIR_CORTA,
  EVENTO_REDUCIR_LARGA,
  EVENTO_AUMENTAR_CORTA,
  EVENTO_AUMENTAR_LARGA,
  EVENTO_COMBO_WIFI,
  EVENTO_COMBO_RESET_WIFI
};

int tiempoTemporizador = 1800;
int brilloActual = BRILLO_POR_DEFECTO;

int pomTrabajoSeg        = POM_TRABAJO_MIN_DEFECTO * 60;
int pomDescansoCortoSeg  = POM_DESCANSO_CORTO_MIN_DEFECTO * 60;
int pomDescansoLargoSeg  = POM_DESCANSO_LARGO_MIN_DEFECTO * 60;
int pomCiclosAntesLargo  = POM_CICLOS_ANTES_LARGO_DEFECTO;

// Idioma persistente del texto mostrado en el OLED. Se guarda en EEPROM
// y se recupera automaticamente despues de reinicios o cortes de energia.
// 0=espanol, 1=english, 2=francais, 3=portugues, 4=chino transliterado.
uint8_t idiomaOLED = 0;
bool autoWiFiHabilitado = false;
const uint8_t AUTO_WIFI_MAGIC = 0xA5;
const unsigned long TIMEOUT_AUTO_WIFI_MS = 10000;
const unsigned long INTERVALO_RECONEXION_WIFI_MS = 10000;
unsigned long ultimoIntentoReconexionWiFi = 0;

ServidorWeb servidor(80);
unsigned long ultimaPeticionMillis = 0;
bool wifiEnSegundoPlano = false;
bool paginaEstadisticasAbierta = false;
unsigned long paginaAbiertaMillis = 0;
unsigned long wifiDesconectadoDesde = 0;
const unsigned long GRACIA_CARGA_PAGINA_MS = 2500;
const unsigned long GRACIA_DESCONEXION_WIFI_MS = 3000;
bool ejecucionActiva = false;
bool cambioModoRemoto = false;
bool toggleEjecucionRemoto = false;
int ajusteTiempoRemotoSeg = 0;
int inicioRapidoSeg = 0;
String actividadPendiente = ""; // Etiqueta de la sesion de inicio remoto en curso (se limpia al terminar)
char fasePomodoroActual = '-'; // W=trabajo, D=descanso, -=sin fase
uint32_t cancelacionFisicaId = 0;
uint32_t idArranque = 0;
uint32_t sesionesTrabajoCompletadas = 0;

// ================== Prototipos declarados a mano ==================
// Se declaran aquí explícitamente (los manejadores HTTP y funciones de Wi-Fi)
// para evitar errores de "was not declared in this scope" al llamarlas antes
// de su definición.
void iniciarServidorEstadisticas(bool esperarPagina = true);
void marcarCliente();
void manejarRaiz();
void manejarDatos();
void manejarBorrar();
void manejarSincronizarHora();
void manejarEtiquetar();
void manejarObtenerActividades();
void manejarObtenerFrases();
void manejarObtenerConfig();
void manejarGuardarConfig();
void manejarGuardarIdioma();
void manejarObtenerEstadoEnVivo();
void manejarCambiarModoRemoto();
void manejarControlRemoto();
void manejarAjustarTiempoRemoto();
void manejarInicioRapido();
const char* textoOLED(uint8_t texto);
void actualizarEtiquetaModo();
int tiempoInicialParaModoActual();
void cargarEstado();
uint32_t idUnicoDelChip();
void recuperarLogInterrumpido();
bool rechazarPeticionDeNavegador();
void guardarEstado();
unsigned long horaAproximadaActual();
void registrarSesion(int duracionSegundos, char modo, bool completada);
void backfillearFechasFaltantes(unsigned long epoca);
void etiquetarSesion(int indice, String actividad);
void establecerContraste(uint8_t valor);
void aplicarBrillo(int nivel);
void mostrarTiempo(int segundos);
void indicarModoWiFi();
void avisarCambioFase();
void avisarCambioModo();
void avisarFinalNotorio();
Evento revisarBotones();
void continuarDescensoAcelerado(int &variable, int minimoPermitido);
void mostrarMensajeConectandoWiFi();
void mostrarIP(IPAddress ip);
void mostrarPortalConfig();
void mostrarDireccionIP();
void alAbrirsePortalWiFi(WiFiManager *wm);
void entrarModoConfiguracionWiFi(bool forzarReset);
void atenderWiFiEnSegundoPlano();
void dibujarIconoWiFi();
void apagarWiFiEnSegundoPlano();
void intentarConexionAutomaticaInicio();
String escaparJSON(const String &texto);
void escribirPCF8574(uint8_t valor);
uint8_t leerPCF8574();
bool leerBoton(uint8_t bit);
void buzzerEncendido();
void buzzerApagado();
void pitido(int duracionMs);
void pitidos(int cantidad, int duracionMs, int pausaMs);
void continuarAscensoAcelerado(int &variable, int maximoPermitido);
bool esperarUnSegundoOCancelar();
int esperarSegundoPomodoro();
void modoTemporizadorLoop();
void modoCronometroLoop();
bool ejecutarFasePomodoro(int duracionSegundos, char tipoFase, bool esTrabajo);
void modoPomodoroLoop();

void setup() {
  Serial.begin(115200);
  Serial.println();
  Serial.println(F("Iniciando temporizador ESP-01S..."));
  Serial.println(F("Focus Relay firmware " FR_FW_VERSION " (" FR_PLACA ")"));
  idArranque = idUnicoDelChip() ^ micros() ^ ESP.getCycleCount();

  Wire.begin(PIN_SDA, PIN_SCL);
  Wire.setClock(100000);
  escribirPCF8574(estadoSalidaPCF);

  EEPROM.begin(EEPROM_TAMANO);
  cargarEstado();

  if (!oled.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR)) {
    Serial.println(F("ERROR: no se pudo inicializar el OLED SSD1306"));
  } else {
    oled.clearDisplay();
    oled.display();
    aplicarBrillo(brilloActual);
  }

#if defined(ESP8266)
  bool sistemaArchivosListo = LittleFS.begin();      // formatea solo si no hay FS
#else
  bool sistemaArchivosListo = LittleFS.begin(true);  // true: formatea la 1.a vez (flash nueva)
#endif
  if (!sistemaArchivosListo) {
    Serial.println(F("ERROR: no se pudo montar LittleFS"));
  } else {
    recuperarLogInterrumpido();
  }

  WiFi.mode(WIFI_OFF);
  FR_RADIO_DORMIR();
  delay(1);
  actualizarEtiquetaModo();
  mostrarTiempo(tiempoInicialParaModoActual());

  if (autoWiFiHabilitado) {
    intentarConexionAutomaticaInicio();
  }
}

// idUnicoDelChip: identificador estable por placa (ESP8266: chip id; ESP32: MAC de fábrica).
uint32_t idUnicoDelChip() {
#if defined(ESP8266)
  return ESP.getChipId();
#else
  return (uint32_t)ESP.getEfuseMac();
#endif
}

int tiempoInicialParaModoActual() {
  if (modoActual == TEMPORIZADOR) return tiempoTemporizador;
  if (modoActual == POMODORO) return pomTrabajoSeg;
  return 0; // Cronómetro
}

// ================== Persistencia de configuración ==================
void cargarEstado() {
  EstadoGuardado datos;
  EEPROM.get(0, datos);
  if (datos.firma == FIRMA_EEPROM) {
    tiempoTemporizador = constrain(datos.tiempoTemporizador, 0, TIEMPO_MAXIMO);
    modoActual = (Modo) constrain(datos.modo, 0, 2);
    brilloActual = constrain(datos.brillo, 0, 7);
    pomTrabajoSeg = constrain(datos.pomTrabajoSeg, 60, TIEMPO_MAXIMO);
    pomDescansoCortoSeg = constrain(datos.pomDescansoCortoSeg, 60, TIEMPO_MAXIMO);
    pomDescansoLargoSeg = constrain(datos.pomDescansoLargoSeg, 60, TIEMPO_MAXIMO);
    pomCiclosAntesLargo = constrain(datos.pomCiclosAntesLargo, 1, 10);
    idiomaOLED = (datos.idiomaOLED <= 4) ? datos.idiomaOLED : 0;
    autoWiFiHabilitado = (datos.autoWiFiMagic == AUTO_WIFI_MAGIC) ? (datos.autoWiFi == 1) : false;
  }
}

void guardarEstado() {
  EstadoGuardado datos;
  datos.firma = FIRMA_EEPROM;
  datos.tiempoTemporizador = tiempoTemporizador;
  datos.modo = modoActual;
  datos.brillo = brilloActual;
  datos.pomTrabajoSeg = pomTrabajoSeg;
  datos.pomDescansoCortoSeg = pomDescansoCortoSeg;
  datos.pomDescansoLargoSeg = pomDescansoLargoSeg;
  datos.pomCiclosAntesLargo = pomCiclosAntesLargo;
  datos.idiomaOLED = idiomaOLED;
  datos.autoWiFi = autoWiFiHabilitado ? 1 : 0;
  datos.autoWiFiMagic = AUTO_WIFI_MAGIC;
  EEPROM.put(0, datos);
  EEPROM.commit();
}

// ================== Reloj de software (sincronizado desde el navegador) ==================
// El ESP01 no tiene RTC ni batería de respaldo: este "reloj" es solo un
// desfase entre millis() y la hora que el navegador comparte al conectarse.
// Se resetea cada vez que el ESP se reinicia o pierde energía, y vuelve a
// sincronizarse en la próxima visita a la página.
bool relojEstaSincronizado = false;
unsigned long epocaBase = 0;           // Segundos Unix recibidos en la última sincronización
unsigned long millisEnSincronizacion = 0;

unsigned long horaAproximadaActual() {
  // Se "avanza" la base en cada consulta (conservando el resto en milisegundos):
  // así la hora sigue siendo correcta aunque millis() dé la vuelta (cada ~49,7
  // días), siempre que se consulte al menos una vez en ese lapso; registrar una
  // sesión lo hace. Con la resta directa, tras la vuelta la hora retrocedía.
  unsigned long segundos = (millis() - millisEnSincronizacion) / 1000UL;
  epocaBase += segundos;
  millisEnSincronizacion += segundos * 1000UL;
  return epocaBase;
}

// ================== Estadísticas (LittleFS) ==================
// modo: 'T' Temporizador, 'C' Cronometro, 'W' Pomodoro-trabajo, 'D' Pomodoro-descanso
// Formato de cada línea: duracion,modo[,epoch] -- el epoch solo se agrega si
// el reloj ya fue sincronizado alguna vez desde el encendido; si no, la línea
// queda sin fecha y se "rellena" en la próxima sincronización (ver
// backfillearFechasFaltantes).
void registrarSesion(int duracionSegundos, char modo, bool completada) {
  if (duracionSegundos < MIN_DURACION_REGISTRO) return;
  File f = LittleFS.open(ARCHIVO_LOG, "a");
  if (!f) return;
  unsigned long fecha = relojEstaSincronizado ? horaAproximadaActual() : 0;
  // Solo las sesiones de Temporizador iniciadas remotamente llevan etiqueta (el resto queda vacia).
  String actividad = (modo == 'T') ? actividadPendiente : String("");
  f.printf("%d,%c,%lu,%s,~%d\n", duracionSegundos, modo, fecha, actividad.c_str(), completada ? 1 : 0);
  f.close();
}

// ---- Reescritura segura del historial ----
// LittleFS no permite editar líneas en el sitio, así que backfill y etiquetado
// copian el historial a un temporal y lo promueven con rename. Reglas:
//  - nunca se toca el original hasta que el temporal quedó COMPLETO en flash
//    (con la flash llena o un corte de energía a medias el historial no se pierde);
//  - rename reemplaza el destino de forma atómica en LittleFS: no hay ningún
//    instante en que no exista /log.csv;
//  - si arrancamos y quedó un temporal huérfano, recuperarLogInterrumpido() lo resuelve.
const char* ARCHIVO_LOG_TMP = "/log_tmp.csv";

// espacioLibreFS: bytes libres en LittleFS.
size_t espacioLibreFS() {
#if defined(ESP8266)
  FSInfo info;
  if (!LittleFS.info(info)) return 0;
  return info.totalBytes - info.usedBytes;
#else
  return LittleFS.totalBytes() - LittleFS.usedBytes();
#endif
}

// recuperarLogInterrumpido: se llama una vez al arrancar.
void recuperarLogInterrumpido() {
  if (!LittleFS.exists(ARCHIVO_LOG_TMP)) return;
  if (!LittleFS.exists(ARCHIVO_LOG)) {
    LittleFS.rename(ARCHIVO_LOG_TMP, ARCHIVO_LOG); // se cortó justo antes del rename
  } else {
    LittleFS.remove(ARCHIVO_LOG_TMP);              // temporal incompleto: el original manda
  }
}

// abrirReescrituraLog: abre el original y crea el temporal. false = no se pudo
// (sin historial, o sin espacio para una copia completa): no se cambia nada.
bool abrirReescrituraLog(File &original, File &temporal) {
  original = LittleFS.open(ARCHIVO_LOG, "r");
  if (!original) return false;
  if (espacioLibreFS() < (size_t)original.size() + 4096) {
    original.close();
    return false;
  }
  temporal = LittleFS.open(ARCHIVO_LOG_TMP, "w");
  if (!temporal) {
    original.close();
    return false;
  }
  return true;
}

// escribirLineaLog: true solo si TODA la línea quedó escrita (println agrega
// "\r\n"). Suma en "total" los bytes escritos para verificarlos al cerrar.
bool escribirLineaLog(File &destino, const String &linea, size_t &total) {
  size_t n = destino.println(linea);
  total += n;
  return n == linea.length() + 2;
}

// cerrarReescrituraLog: promueve el temporal solo si todo se escribió bien.
// "esperado" son los bytes que se escribieron: se comparan con el tamaño real
// del archivo ya cerrado, porque con la flash llena close() puede fallar sin avisar.
void cerrarReescrituraLog(File &original, File &temporal, bool exito, size_t esperado) {
  original.close();
  temporal.close();
  if (exito) {
    File verificacion = LittleFS.open(ARCHIVO_LOG_TMP, "r");
    exito = verificacion && verificacion.size() == esperado;
    if (verificacion) verificacion.close();
  }
  if (!exito) {
    LittleFS.remove(ARCHIVO_LOG_TMP);
    return;
  }
  if (!LittleFS.rename(ARCHIVO_LOG_TMP, ARCHIVO_LOG)) {
    // Algún sistema de archivos no reemplaza el destino: se borra y se reintenta.
    LittleFS.remove(ARCHIVO_LOG);
    LittleFS.rename(ARCHIVO_LOG_TMP, ARCHIVO_LOG);
  }
}

// backfillearFechasFaltantes: unsigned long -> void
// Recorre el historial y le agrega la fecha recién sincronizada a cualquier
// línea que todavía no tenga una (sesiones registradas antes de la primera
// sincronización desde el encendido).
void backfillearFechasFaltantes(unsigned long epoca) {
  File original, temporal;
  if (!abrirReescrituraLog(original, temporal)) return;

  bool exito = true;
  size_t escritos = 0;
  while (exito && original.available()) {
    String linea = original.readStringUntil('\n');
    linea.trim();
    if (linea.length() == 0) continue;
    int c1 = linea.indexOf(',');
    int c2 = (c1 >= 0) ? linea.indexOf(',', c1 + 1) : -1;
    int c3 = (c2 >= 0) ? linea.indexOf(',', c2 + 1) : -1;
    if (c1 >= 0) {
      String duracion = linea.substring(0, c1);
      String modo = (c2 >= 0) ? linea.substring(c1 + 1, c2) : linea.substring(c1 + 1);
      String epochCampo = (c2 >= 0) ? ((c3 >= 0) ? linea.substring(c2 + 1, c3) : linea.substring(c2 + 1)) : "";
      String actividad = (c3 >= 0) ? linea.substring(c3 + 1) : "";
      if (epochCampo.length() == 0 || epochCampo.toInt() <= 0) epochCampo = String(epoca);
      linea = duracion + "," + modo + "," + epochCampo;
      if (actividad.length() > 0) linea += "," + actividad;
    }
    exito = escribirLineaLog(temporal, linea, escritos);
  }
  cerrarReescrituraLog(original, temporal, exito, escritos);
}

// etiquetarSesion: int, String -> void
// Asigna (o reemplaza) la etiqueta de actividad de la sesión en la posición
// "indice" (0-indexado, contando solo líneas no vacías, en el mismo orden
// que las devuelve /datos). El formato de línea pasa a ser
// duracion,modo,epoch,actividad -- si la línea ya tenía una etiqueta previa,
// se descarta y se reemplaza por la nueva.
void etiquetarSesion(int indice, String actividad) {
  actividad.replace(",", " "); actividad.replace("\"", "'");
  actividad.replace("\r", " "); actividad.replace("\n", " "); actividad.trim();
  File original, temporal;
  if (!abrirReescrituraLog(original, temporal)) return;

  bool exito = true;
  size_t escritos = 0;
  int i = 0;
  while (exito && original.available()) {
    String linea = original.readStringUntil('\n');
    linea.trim();
    if (!linea.length()) continue;
    if (i == indice) {
      String marcador = "";
      int u = linea.lastIndexOf(',');
      if (u >= 0 && linea.substring(u + 1).startsWith("~")) {
        marcador = linea.substring(u + 1);
        linea = linea.substring(0, u);
      }
      int c1 = linea.indexOf(',');
      int c2 = (c1 >= 0) ? linea.indexOf(',', c1 + 1) : -1;
      int c3 = (c2 >= 0) ? linea.indexOf(',', c2 + 1) : -1;
      if (c1 >= 0) {
        String d = linea.substring(0, c1);
        String m = (c2 >= 0) ? linea.substring(c1 + 1, c2) : linea.substring(c1 + 1);
        String e = (c2 >= 0) ? ((c3 >= 0) ? linea.substring(c2 + 1, c3) : linea.substring(c2 + 1)) : "";
        if (e.toInt() <= 0) e = "";
        linea = d + "," + m + "," + e + "," + actividad;
        if (marcador.length()) linea += "," + marcador;
      }
    }
    exito = escribirLineaLog(temporal, linea, escritos);
    i++;
  }
  cerrarReescrituraLog(original, temporal, exito, escritos);
}


int ultimoValorMostrado = 0;   // Ultimo valor dibujado
String etiquetaActual = "";      // Etiqueta localizada sobre el tiempo

// ================== Textos localizados del OLED ==================
enum TextoOLED {
  TXT_TEMPORIZADOR,
  TXT_CRONOMETRO,
  TXT_POMODORO,
  TXT_TRABAJO,
  TXT_DESCANSO
};

const char* textoOLED(uint8_t texto) {
  // La fuente integrada de Adafruit GFX no incluye caracteres chinos ni todos
  // los caracteres acentuados; se usan versiones ASCII para maxima compatibilidad.
  static const char* const textos[5][5] = {
    { "TEMPORIZADOR", "CRONOMETRO", "POMODORO", "TRABAJO", "DESCANSO" },
    { "TIMER",        "STOPWATCH",  "POMODORO", "WORK",    "BREAK"    },
    { "MINUTEUR",     "CHRONOMETRE", "POMODORO", "TRAVAIL", "PAUSE" },
    { "TEMPORIZADOR", "CRONOMETRO", "POMODORO", "TRABALHO", "PAUSA" },
    { "JISHIQI",      "MIAOBIAO",   "FANQIEZHONG", "GONGZUO", "XIUXI" }
  };
  if (idiomaOLED > 4) idiomaOLED = 0;
  if (texto > TXT_DESCANSO) texto = TXT_TEMPORIZADOR;
  return textos[idiomaOLED][texto];
}

void actualizarEtiquetaModo() {
  switch (modoActual) {
    case TEMPORIZADOR: etiquetaActual = textoOLED(TXT_TEMPORIZADOR); break;
    case CRONOMETRO:   etiquetaActual = textoOLED(TXT_CRONOMETRO); break;
    case POMODORO:     etiquetaActual = textoOLED(TXT_POMODORO); break;
  }
}

// ================== Utilidades de display (OLED SSD1306) ==================

// establecerContraste: envía directo por I2C el comando SSD1306 de contraste
// (0x81), en vez de depender de un método específico de la librería Adafruit
// (varía entre versiones). Es el equivalente al "brillo" que tenía el TM1637.
void establecerContraste(uint8_t valor) {
  Wire.beginTransmission(OLED_ADDR);
  Wire.write(0x00); // Byte de control: los siguientes bytes son comandos
  Wire.write(0x81); // SSD1306_SETCONTRAST
  Wire.write(valor);
  Wire.endTransmission();
}

// aplicarBrillo: mapea la escala 0-7 que ya usa toda la app (EEPROM, página
// web) al rango de contraste real del OLED (0-255), con un piso para que en
// brillo 0 la pantalla siga siendo legible en vez de apagarse.
void aplicarBrillo(int nivel) {
  brilloActual = constrain(nivel, 0, 7);
  uint8_t contraste = map(brilloActual, 0, 7, 15, 255);
  establecerContraste(contraste);
}

// Indicador compacto de conexion WiFi en la esquina superior derecha.
void dibujarIconoWiFi() {
  if (!wifiEnSegundoPlano || WiFi.status() != WL_CONNECTED) return;
  const int x = SCREEN_WIDTH - 10, y = 2;
  oled.drawPixel(x + 4, y + 6, SSD1306_WHITE);
  oled.drawLine(x + 2, y + 4, x + 4, y + 2, SSD1306_WHITE);
  oled.drawLine(x + 4, y + 2, x + 6, y + 4, SSD1306_WHITE);
  oled.drawLine(x, y + 2, x + 4, y, SSD1306_WHITE);
  oled.drawLine(x + 4, y, x + 8, y + 2, SSD1306_WHITE);
}

// Intenta usar las credenciales ya guardadas sin abrir el portal cautivo.
// Si la red no esta disponible, abandona el intento y el temporizador sigue normal.
void intentarConexionAutomaticaInicio() {
  mostrarMensajeConectandoWiFi();
  FR_RADIO_DESPERTAR();
  WiFi.mode(WIFI_STA);
  WiFi.persistent(true);
  WiFi.setAutoReconnect(true);
  WiFi.begin();

  unsigned long inicio = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - inicio < TIMEOUT_AUTO_WIFI_MS) {
    delay(25);
    yield();
  }

  if (WiFi.status() == WL_CONNECTED) {
    MDNS.begin("temporizador");
    paginaEstadisticasAbierta = false;
    wifiDesconectadoDesde = 0;
    wifiEnSegundoPlano = true;
    iniciarServidorEstadisticas(false);
  } else {
    WiFi.setAutoReconnect(false);
    WiFi.mode(WIFI_OFF);
    FR_RADIO_DORMIR();
    delay(1);
  }

  actualizarEtiquetaModo();
  mostrarTiempo(tiempoInicialParaModoActual());
}

void apagarWiFiEnSegundoPlano() {
  if (!wifiEnSegundoPlano) return;
  wifiEnSegundoPlano = false;
  paginaEstadisticasAbierta = false;
  wifiDesconectadoDesde = 0;
  servidor.stop();
  MDNS.end();
  WiFi.disconnect(false);
  WiFi.mode(WIFI_OFF);
  FR_RADIO_DORMIR();
  delay(1);
  actualizarEtiquetaModo();
  mostrarTiempo(ultimoValorMostrado);
}

void atenderWiFiEnSegundoPlano() {
  if (!wifiEnSegundoPlano) return;
  if (WiFi.status() == WL_CONNECTED) {
    wifiDesconectadoDesde = 0;
    servidor.handleClient();
    FR_MDNS_ACTUALIZAR();
  } else {
    if (wifiDesconectadoDesde == 0) wifiDesconectadoDesde = millis();

    if (autoWiFiHabilitado) {
      if (millis() - ultimoIntentoReconexionWiFi >= INTERVALO_RECONEXION_WIFI_MS) {
        ultimoIntentoReconexionWiFi = millis();
        WiFi.reconnect();
      }
    } else if (millis() - wifiDesconectadoDesde >= GRACIA_DESCONEXION_WIFI_MS) {
      apagarWiFiEnSegundoPlano();
    }
  }
}

// mostrarTiempo: dibuja MM:SS grande y centrado, con la etiqueta de modo/fase
// (si hay una) chica arriba. Se llama en cada actualización, así que redibuja
// toda la pantalla cada vez (clearDisplay + display).
void mostrarTiempo(int segundos) {
  ultimoValorMostrado = segundos;

  int minutos = (segundos / 60) % 100; // hasta 99 minutos, igual que antes
  int secs = segundos % 60;
  char buf[8]; // "MM:SS" + NUL (holgura para que el compilador no advierta de truncado)
  snprintf(buf, sizeof(buf), "%02d:%02d", minutos, secs);

  oled.clearDisplay();

  if (etiquetaActual.length() > 0) {
    oled.setTextSize(1);
    oled.setTextColor(SSD1306_WHITE);
    int16_t x1, y1;
    uint16_t w, h;
    oled.getTextBounds(etiquetaActual, 0, 0, &x1, &y1, &w, &h);
    oled.setCursor((SCREEN_WIDTH - w) / 2, 4);
    oled.print(etiquetaActual);
  }

  oled.setTextSize(4); // Cada carácter: 24x32px con la fuente por defecto
  oled.setTextColor(SSD1306_WHITE);
  oled.setCursor((SCREEN_WIDTH - 120) / 2, 24); // "MM:SS" = 5 caracteres * 24px = 120px
  oled.print(buf);
  dibujarIconoWiFi();

  oled.display();
}

// indicarModoWiFi: parpadea toda la pantalla para avisar que se activó el
// gesto de configuración WiFi (equivalente al parpadeo de puntos del TM1637).
void indicarModoWiFi() {
  for (int i = 0; i < 4; i++) {
    oled.clearDisplay();
    oled.display();
    delay(150);
    mostrarTiempo(ultimoValorMostrado);
    delay(150);
  }
}

// avisarCambioFase: void -> void
// Parpadeo breve al cambiar de fase en el Pomodoro (trabajo <-> descanso).
void avisarCambioFase() {
  pitido(80);
  for (int i = 0; i < 3; i++) {
    oled.clearDisplay();
    oled.display();
    delay(120);
    mostrarTiempo(ultimoValorMostrado);
    delay(120);
  }
}

// avisarCambioModo: conserva solamente la confirmacion sonora.
// La pantalla ya no parpadea al rotar entre los modos.
void avisarCambioModo() {
  pitidos(2, 60, 60);
}

// avisarFinalNotorio: void -> void
// Alerta fuerte al terminar una sesión completa (Temporizador llega a 00:00,
// o una fase del Pomodoro termina de forma natural, no por salto manual):
// sube el contraste al máximo temporalmente y parpadea varias veces, para
// que sea imposible no darse cuenta. Aquí sí queremos mostrar 00:00 explícito
// (la cuenta realmente llegó a cero), a diferencia de los avisos de arriba.
void avisarFinalNotorio() {
  int brilloOriginal = brilloActual;
  establecerContraste(255);
  for (int i = 0; i < 5; i++) {
    oled.clearDisplay();
    oled.display();
    buzzerEncendido();
    delay(250);
    mostrarTiempo(0);
    buzzerApagado();
    delay(250);
  }
  aplicarBrillo(brilloOriginal);
}

// ================== Lectura unificada de botones ==================
// STOP nunca participa del gesto combinado: se resuelve aparte y de
// inmediato, para que Iniciar/Detener se sienta instantáneo y no quede
// sujeto a la ventana de tolerancia del combo (que solo aplica entre
// REDUCIR y AUMENTAR).
Evento revisarBotones() {
  uint8_t datos = leerPCF8574();
  bool reducirInicial  = !(datos & (1 << BIT_BOTON_REDUCIR));
  bool aumentarInicial = !(datos & (1 << BIT_BOTON_AUMENTAR));
  bool stopInicial     = !(datos & (1 << BIT_BOTON_STOP));

  if (!reducirInicial && !aumentarInicial && !stopInicial) {
    return EVENTO_NINGUNO;
  }

  delay(20); // Anti-rebote de flanco de bajada
  datos = leerPCF8574();
  reducirInicial  = !(datos & (1 << BIT_BOTON_REDUCIR));
  aumentarInicial = !(datos & (1 << BIT_BOTON_AUMENTAR));
  stopInicial     = !(datos & (1 << BIT_BOTON_STOP));
  if (!reducirInicial && !aumentarInicial && !stopInicial) {
    return EVENTO_NINGUNO; // Fue ruido: ya se soltó todo
  }

  unsigned long inicio = millis();

  // ---- Botón STOP: corta o larga, sin gesto combinado posible ----
  if (stopInicial) {
    while (leerBoton(BIT_BOTON_STOP)) {
      if (millis() - inicio >= UMBRAL_LARGA_MS) {
        while (leerBoton(BIT_BOTON_STOP)) {
          delay(10);
        }
        delay(DEBOUNCE_MS);
        return EVENTO_STOP_LARGA;
      }
      delay(10);
    }
    return EVENTO_STOP_CORTA;
  }

  // ---- REDUCIR / AUMENTAR: puede ser gesto combinado (WiFi) ----
  bool huboCombo = false;

  // Fase 1: seguir ambos botones hasta que ocurra alguna de estas tres cosas:
  //  a) se presionan los dos a la vez -> confirma gesto combinado
  //  b) se sueltan los dos sin que el otro se sumara -> fue una pulsación
  //     RÁPIDA de un solo botón
  //  c) se agota la ventana de tolerancia sin que pase (a) -> sigue como
  //     pulsación individual del botón que seguía presionado
  while (true) {
    bool r = leerBoton(BIT_BOTON_REDUCIR);
    bool a = leerBoton(BIT_BOTON_AUMENTAR);

    if (r && a) {
      huboCombo = true;
      break;
    }
    if (!r && !a) {
      break; // Toque rápido de un solo botón: se resuelve más abajo
    }
    if (millis() - inicio >= VENTANA_COMBO_MS) {
      break; // Ventana agotada sin que se sumara el otro botón
    }
    delay(5);
  }

  if (huboCombo) {
    // ---- Gesto combinado confirmado ----
    while (leerBoton(BIT_BOTON_REDUCIR) && leerBoton(BIT_BOTON_AUMENTAR)) {
      if (millis() - inicio >= UMBRAL_RESET_WIFI_MS) {
        while (leerBoton(BIT_BOTON_REDUCIR) || leerBoton(BIT_BOTON_AUMENTAR)) {
          delay(10);
        }
        delay(DEBOUNCE_MS);
        return EVENTO_COMBO_RESET_WIFI;
      }
      delay(10);
    }
    unsigned long duracion = millis() - inicio;
    while (leerBoton(BIT_BOTON_REDUCIR) || leerBoton(BIT_BOTON_AUMENTAR)) {
      delay(10);
    }
    delay(DEBOUNCE_MS);
    if (duracion >= UMBRAL_WIFI_MS) {
      return EVENTO_COMBO_WIFI;
    }
    return EVENTO_NINGUNO; // Se soltaron rápido: gesto combinado incompleto
  }

  // ---- No hubo combo: procesar como pulsación individual ----
  // "fueReducir" identifica cuál botón originó el gesto, aunque ya se haya
  // soltado (toque rápido) o siga presionado (posible pulsación larga).
  bool fueReducir = reducirInicial;
  uint8_t bit = fueReducir ? BIT_BOTON_REDUCIR : BIT_BOTON_AUMENTAR;

  while (leerBoton(bit)) {
    if (millis() - inicio >= UMBRAL_LARGA_MS) {
      return fueReducir ? EVENTO_REDUCIR_LARGA : EVENTO_AUMENTAR_LARGA; // No se espera la suelta: el llamador toma el control del avance/descenso
    }
    delay(10);
  }
  // Sin delay(DEBOUNCE_MS) aquí a propósito: la acción de una pulsación corta
  // (-5 min, +5 min) debe sentirse instantánea. El rebote al soltar ya queda
  // filtrado por el debounce de 20ms al inicio de la próxima llamada.
  return fueReducir ? EVENTO_REDUCIR_CORTA : EVENTO_AUMENTAR_CORTA;
}

// continuarDescensoAcelerado: int&, int -> void
// Generalizada para servir tanto al Temporizador (tiempoTemporizador, piso 0)
// como al Pomodoro (pomTrabajoSeg, piso 60s para que no llegue a 0 minutos).
void continuarDescensoAcelerado(int &variable, int minimoPermitido) {
  unsigned long intervaloActual = INTERVALO_REPETICION_INICIAL_MS;
  unsigned long ultimoCambio = millis();
  while (leerBoton(BIT_BOTON_REDUCIR)) {
    atenderWiFiEnSegundoPlano();
    if (millis() - ultimoCambio >= intervaloActual) {
      variable = max(variable - PASO_REPETICION, minimoPermitido);
      mostrarTiempo(variable);
      ultimoCambio = millis();
      if (intervaloActual > INTERVALO_REPETICION_MINIMO_MS) {
        intervaloActual -= ACELERACION_MS;
        if (intervaloActual < INTERVALO_REPETICION_MINIMO_MS) {
          intervaloActual = INTERVALO_REPETICION_MINIMO_MS;
        }
      }
    }
    delay(5);
  }
  delay(DEBOUNCE_MS);
  guardarEstado();
}

// continuarAscensoAcelerado: simétrica a continuarDescensoAcelerado, para el
// botón AUMENTAR mantenido (antes esta función no existía: solo se podía
// bajar rápido, no subir rápido).
void continuarAscensoAcelerado(int &variable, int maximoPermitido) {
  unsigned long intervaloActual = INTERVALO_REPETICION_INICIAL_MS;
  unsigned long ultimoCambio = millis();
  while (leerBoton(BIT_BOTON_AUMENTAR)) {
    atenderWiFiEnSegundoPlano();
    if (millis() - ultimoCambio >= intervaloActual) {
      variable = min(variable + PASO_REPETICION, maximoPermitido);
      mostrarTiempo(variable);
      ultimoCambio = millis();
      if (intervaloActual > INTERVALO_REPETICION_MINIMO_MS) {
        intervaloActual -= ACELERACION_MS;
        if (intervaloActual < INTERVALO_REPETICION_MINIMO_MS) {
          intervaloActual = INTERVALO_REPETICION_MINIMO_MS;
        }
      }
    }
    delay(5);
  }
  delay(DEBOUNCE_MS);
  guardarEstado();
}

// Pantalla previa mientras WiFiManager intenta conectarse o inicia el portal.
void mostrarMensajeConectandoWiFi() {
  oled.clearDisplay();
  oled.setTextColor(SSD1306_WHITE);
  oled.setTextSize(1);
  const char *linea1 = "Conectando a";
  const char *linea2 = "Red...";
  int16_t x1, y1;
  uint16_t w, h;
  oled.getTextBounds(linea1, 0, 0, &x1, &y1, &w, &h);
  oled.setCursor(max(0, (SCREEN_WIDTH - (int)w) / 2), 22);
  oled.print(linea1);
  oled.getTextBounds(linea2, 0, 0, &x1, &y1, &w, &h);
  oled.setCursor(max(0, (SCREEN_WIDTH - (int)w) / 2), 36);
  oled.print(linea2);
  oled.display();
}

// Muestra la IP centrada y la conserva durante todo el modo WiFi.
void mostrarIP(IPAddress ip) {
  oled.clearDisplay();
  oled.setTextColor(SSD1306_WHITE);
  const char *titulo = "IP para la app:";
  int16_t x1, y1;
  uint16_t w, h;
  oled.setTextSize(1);
  oled.getTextBounds(titulo, 0, 0, &x1, &y1, &w, &h);
  oled.setCursor(max(0, (SCREEN_WIDTH - (int)w) / 2), 14);
  oled.print(titulo);

  char buf[16];
  snprintf(buf, sizeof(buf), "%u.%u.%u.%u", ip[0], ip[1], ip[2], ip[3]);
  oled.setTextSize(2);
  oled.getTextBounds(buf, 0, 0, &x1, &y1, &w, &h);
  if (w > SCREEN_WIDTH) {
    oled.setTextSize(1);
    oled.getTextBounds(buf, 0, 0, &x1, &y1, &w, &h);
  }
  oled.setCursor(max(0, (SCREEN_WIDTH - (int)w) / 2), 39 - ((int)h / 2));
  oled.print(buf);
  oled.display();
}

// mostrarDireccionIP: void -> void
// Es el respaldo confiable cuando http://temporizador.local no resuelve en
// el navegador (frecuente en Android: es una limitación de la plataforma,
// no del código, ya que la mayoría de sus navegadores no soportan mDNS/.local).
void mostrarDireccionIP() {
  mostrarIP(WiFi.localIP());
}

// mostrarPortalConfig: void -> void
// Pantalla del modo configTemporizador: el ESP creó su propia red Wi-Fi para que le
// indiques a qué red de tu casa conectarse. Se muestra el nombre de esa red y la
// dirección del portal (normalmente 192.168.4.1; el celular suele abrirlo solo).
// Texto en ASCII porque la fuente integrada del OLED no tiene acentos ni caracteres chinos.
void mostrarPortalConfig() {
  static const char* const lineas[5][3] = {
    { "Conectate a la red:", "y elige tu Wi-Fi en", "192.168.4.1" },
    { "Connect to network:", "then pick your WiFi", "192.168.4.1" },
    { "Connectez-vous a:",   "puis choisissez WiFi", "192.168.4.1" },
    { "Conecte-se a rede:",  "e escolha seu Wi-Fi", "192.168.4.1" },
    { "Lianjie wangluo:",    "xuan ni de WiFi",     "192.168.4.1" }
  };
  if (idiomaOLED > 4) idiomaOLED = 0;
  oled.clearDisplay();
  oled.setTextColor(SSD1306_WHITE);
  oled.setTextSize(1);
  int16_t x1, y1;
  uint16_t w, h;
  auto centrado = [&](const char *txt, int y, bool negrita) {
    oled.getTextBounds(txt, 0, 0, &x1, &y1, &w, &h);
    int x = max(0, (SCREEN_WIDTH - (int)w) / 2);
    oled.setCursor(x, y);
    oled.print(txt);
    if (negrita) { oled.setCursor(x + 1, y); oled.print(txt); }
  };
  centrado(lineas[idiomaOLED][0], 2, false);
  oled.drawRect(0, 14, SCREEN_WIDTH, 15, SSD1306_WHITE);
  centrado(NOMBRE_RED_CONFIG, 18, true);          // "configTemporizador"
  centrado(lineas[idiomaOLED][1], 36, false);
  centrado(lineas[idiomaOLED][2], 50, true);
  oled.display();
}

// alAbrirsePortalWiFi: WiFiManager* -> void
// Callback de WiFiManager: se dispara justo cuando arranca el punto de acceso
// "configTemporizador" (primera configuración, o tras forzar el reseteo).
void alAbrirsePortalWiFi(WiFiManager *wm) {
  (void)wm;
  mostrarPortalConfig();
}

// entrarModoConfiguracionWiFi: bool -> void
// WiFiManager ya solo se encarga de la conexión (SSID/clave). El resto de la
// configuración (tiempo del temporizador, brillo, ajustes del pomodoro) se
// edita desde la app de escritorio mientras estás conectado (endpoint /config),
// ya que los parámetros de WiFiManager solo aparecen en el portal cautivo.
void entrarModoConfiguracionWiFi(bool forzarReset) {
  indicarModoWiFi();
  mostrarMensajeConectandoWiFi();
  if (wifiEnSegundoPlano) apagarWiFiEnSegundoPlano();

  WiFi.mode(WIFI_STA);
  FR_RADIO_DESPERTAR();
  delay(50);
  WiFiManager wm;
  wm.setConfigPortalTimeout(180);
  wm.setAPCallback(alAbrirsePortalWiFi);
  if (forzarReset) wm.resetSettings();

  bool conectado = wm.autoConnect(NOMBRE_RED_CONFIG);
  if (!conectado) {
    WiFi.mode(WIFI_OFF);
    FR_RADIO_DORMIR();
    delay(1);
    actualizarEtiquetaModo();
    mostrarTiempo(tiempoInicialParaModoActual());
    return;
  }

  MDNS.begin("temporizador");
  mostrarDireccionIP();
  paginaEstadisticasAbierta = false;
  paginaAbiertaMillis = 0;
  wifiDesconectadoDesde = 0;
  iniciarServidorEstadisticas();

  if (WiFi.status() == WL_CONNECTED && paginaEstadisticasAbierta) {
    WiFi.setAutoReconnect(autoWiFiHabilitado);
    wifiEnSegundoPlano = true;
    actualizarEtiquetaModo();
    mostrarTiempo(tiempoInicialParaModoActual());
  } else {
    servidor.stop();
    MDNS.end();
    WiFi.mode(WIFI_OFF);
    FR_RADIO_DORMIR();
    delay(1);
    actualizarEtiquetaModo();
    mostrarTiempo(tiempoInicialParaModoActual());
  }
}

// ================== Servidor web de estadísticas ==================


String escaparJSON(const String &texto) {
  String salida;
  salida.reserve(texto.length() + 8);
  for (size_t i = 0; i < texto.length(); i++) {
    char c = texto[i];
    switch (c) {
      case '\\': salida += F("\\\\"); break;
      case '\"': salida += F("\\\""); break;
      case '\b': salida += F("\\b"); break;
      case '\f': salida += F("\\f"); break;
      case '\n': salida += F("\\n"); break;
      case '\r': salida += F("\\r"); break;
      case '\t': salida += F("\\t"); break;
      default: if ((uint8_t)c >= 0x20) salida += c; break;
    }
  }
  return salida;
}

// marcarCliente: cualquier petición de la app de escritorio cuenta como "cliente conectado".
// (Antes esto lo hacía la carga de la página web; ahora la web vive en la app de escritorio.)
void marcarCliente() {
  ultimaPeticionMillis = millis();
  if (!paginaEstadisticasAbierta) {
    paginaEstadisticasAbierta = true;
    paginaAbiertaMillis = millis();
  }
}

// rechazarPeticionDeNavegador: protección contra CSRF para las peticiones que
// CAMBIAN algo (todas las POST). Un navegador adjunta siempre la cabecera
// Origin en un POST entre sitios; la app de escritorio y la app Android no la
// envían. Así, una página web cualquiera no puede, desde el navegador del
// usuario, iniciar o detener sesiones, cambiar ajustes ni borrar el historial.
// (Las lecturas GET quedan abiertas: el equipo se usa en una red doméstica.)
bool rechazarPeticionDeNavegador() {
  if (!servidor.hasHeader("Origin")) return false;
  servidor.send(403, "application/json", "{\"error\":\"Origen no permitido\"}");
  return true;
}

// La web se movió a la app de escritorio: la raíz solo orienta a quien abra la IP en un navegador.
void manejarRaiz() {
  marcarCliente();
  servidor.send(200, "text/plain; charset=utf-8",
                "Temporizador ESP-01S\nUsa la app Focus Relay Desktop: ingresa esta IP en Configuracion.\n");
}

// manejarDatos: GET /datos -> JSON con todo el historial.
// Se transmite registro a registro (transferencia "chunked"). Armar el arreglo
// completo en un String agotaba el heap (~40 KB libres en el ESP8266) en cuanto
// el historial pasaba de unos cientos de sesiones: JSON truncado o reinicio.
// El formato de cada registro no cambia.
void manejarDatos() {
  marcarCliente();
  servidor.setContentLength(CONTENT_LENGTH_UNKNOWN);
  servidor.send(200, "application/json", "");
  servidor.sendContent("[");
  File f = LittleFS.open(ARCHIVO_LOG, "r");
  if (f) {
    bool primero = true;
    while (f.available()) {
      String linea = f.readStringUntil('\n');
      linea.trim();
      if (!linea.length()) continue;
      int completa = -1;
      int u = linea.lastIndexOf(',');
      if (u >= 0) {
        String mk = linea.substring(u + 1);
        if (mk == "~1" || mk == "~0") {
          completa = (mk == "~1") ? 1 : 0;
          linea = linea.substring(0, u);
        }
      }
      int c1 = linea.indexOf(',');
      if (c1 < 0) continue;
      int c2 = linea.indexOf(',', c1 + 1);
      int c3 = (c2 >= 0) ? linea.indexOf(',', c2 + 1) : -1;
      String d = linea.substring(0, c1), m, e = "", a = "";
      if (c2 < 0) {
        m = linea.substring(c1 + 1);
      } else if (c3 < 0) {
        m = linea.substring(c1 + 1, c2);
        e = linea.substring(c2 + 1);
      } else {
        m = linea.substring(c1 + 1, c2);
        e = linea.substring(c2 + 1, c3);
        a = linea.substring(c3 + 1);
      }
      unsigned long epoca = strtoul(e.c_str(), nullptr, 10);
      String item = primero ? "" : ",";
      item += "{\"duracion_seg\":" + String(d.toInt()) + ",\"modo\":\"" + escaparJSON(m) + "\"";
      if (epoca > 0) item += ",\"epoch\":" + String(epoca);
      if (a.length()) item += ",\"actividad\":\"" + escaparJSON(a) + "\"";
      item += ",\"completada\":";
      item += (completa < 0) ? "null" : (completa ? "true" : "false");
      item += "}";
      servidor.sendContent(item);
      primero = false;
    }
    f.close();
  }
  servidor.sendContent("]");
  servidor.sendContent("");  // fin de la transferencia chunked
}

void manejarBorrar() {
  if (rechazarPeticionDeNavegador()) return;
  marcarCliente();
  LittleFS.remove(ARCHIVO_LOG);
  servidor.send(200, "text/plain", "Historial borrado");
}

// manejarSincronizarHora: void -> void (POST /hora)
// El navegador manda su hora actual (segundos Unix) apenas se conecta a la
// página. El ESP01 la usa para poner en hora su reloj de software y para
// rellenar con esa fecha cualquier sesión que aún no tuviera una.
void manejarSincronizarHora() {
  if (rechazarPeticionDeNavegador()) return;
  marcarCliente();
  if (servidor.hasArg("epoch")) {
    unsigned long recibido = strtoul(servidor.arg("epoch").c_str(), nullptr, 10);
    if (recibido > 0) {
      epocaBase = recibido;
      millisEnSincronizacion = millis();
      relojEstaSincronizado = true;
      backfillearFechasFaltantes(recibido);
    }
  }
  servidor.send(200, "text/plain", "OK");
}

// manejarEtiquetar: void -> void (POST /etiquetar)
void manejarEtiquetar() {
  if (rechazarPeticionDeNavegador()) return;
  marcarCliente();
  if (servidor.hasArg("indice")) {
    int indice = servidor.arg("indice").toInt();
    String actividad = servidor.hasArg("actividad") ? servidor.arg("actividad") : "";
    etiquetarSesion(indice, actividad);
  }
  servidor.send(200, "text/plain", "OK");
}

// manejarObtenerActividades: void -> void (GET /actividades)
void manejarObtenerActividades() {
  marcarCliente();
  String json = "[";
  File f = LittleFS.open(ARCHIVO_ACTIVIDADES, "r");
  if (f) {
    bool primero = true;
    while (f.available()) {
      String linea = f.readStringUntil('\n');
      linea.trim();
      if (linea.length() == 0) continue;
      if (!primero) json += ",";
      json += "\"" + escaparJSON(linea) + "\"";
      primero = false;
    }
    f.close();
  }
  json += "]";
  servidor.send(200, "application/json", json);
}



// ================== Frases motivacionales personalizadas (LittleFS) ==================
// manejarObtenerFrases: void -> void (GET /frases)
void manejarObtenerFrases() {
  marcarCliente();
  String json = "[";
  File f = LittleFS.open(ARCHIVO_FRASES, "r");
  if (f) {
    bool primero = true;
    while (f.available()) {
      String linea = f.readStringUntil('\n');
      linea.trim();
      if (linea.length() == 0) continue;
      if (!primero) json += ",";
      json += "\"" + escaparJSON(linea) + "\"";
      primero = false;
    }
    f.close();
  }
  json += "]";
  servidor.send(200, "application/json", json);
}



// manejarGuardarIdioma: void -> void (POST /idioma)
// Sincroniza el idioma elegido en la pagina con el texto del OLED.
void manejarGuardarIdioma() {
  if (rechazarPeticionDeNavegador()) return;
  marcarCliente();
  if (!servidor.hasArg("idioma")) {
    servidor.send(400, "text/plain", "Falta idioma");
    return;
  }

  String codigo = servidor.arg("idioma");
  if      (codigo == "es") idiomaOLED = 0;
  else if (codigo == "en") idiomaOLED = 1;
  else if (codigo == "fr") idiomaOLED = 2;
  else if (codigo == "pt") idiomaOLED = 3;
  else if (codigo == "zh") idiomaOLED = 4;
  else {
    servidor.send(400, "text/plain", "Idioma no valido");
    return;
  }

  guardarEstado();
  actualizarEtiquetaModo();
  mostrarTiempo(ultimoValorMostrado);
  servidor.send(200, "text/plain", "OK");
}

// Extiende una cuenta regresiva activa para no cortar un buen estado de concentracion.
void manejarAjustarTiempoRemoto() {
  if (rechazarPeticionDeNavegador()) return;
  marcarCliente();
  if (!ejecucionActiva || modoActual == CRONOMETRO || !servidor.hasArg("segundos")) {
    servidor.send(409, "application/json", "{\"error\":\"No ajustable\"}"); return;
  }
  ajusteTiempoRemotoSeg = constrain(servidor.arg("segundos").toInt(), 60, 900);
  servidor.send(202, "application/json", "{\"aceptado\":true}");
}
// Inicio remoto de una sesion de Temporizador (POST /inicio-rapido).
// Sin parametros arranca la sesion de 5 minutos de siempre (boton "Inicio rapido" de la pagina).
// Parametros opcionales:
//   minutos   (1-99)  duracion de ESTA sesion. No modifica el tiempo guardado del temporizador.
//   actividad (texto) etiqueta con la que queda registrada la sesion (maximo 24 bytes).
void manejarInicioRapido() {
  if (rechazarPeticionDeNavegador()) return;
  marcarCliente();
  if (ejecucionActiva) { servidor.send(409, "application/json", "{\"error\":\"Sesion activa\"}"); return; }

  int minutos = 5;
  if (servidor.hasArg("minutos")) {
    minutos = servidor.arg("minutos").toInt();
    if (minutos < 1 || minutos > 99) {
      servidor.send(400, "application/json", "{\"error\":\"minutos fuera de rango (1-99)\"}");
      return;
    }
  }

  String actividad = servidor.hasArg("actividad") ? servidor.arg("actividad") : "";
  actividad.replace(",", " "); actividad.replace("\"", "'");
  actividad.replace("\r", " "); actividad.replace("\n", " "); actividad.trim();
  if (actividad.length() > 24) {
    int corte = 24;
    while (corte > 0 && (actividad[corte] & 0xC0) == 0x80) corte--; // no partir un caracter UTF-8
    actividad = actividad.substring(0, corte);
    actividad.trim();
  }
  actividadPendiente = actividad;

  inicioRapidoSeg = minutos * 60; modoActual = TEMPORIZADOR; cambioModoRemoto = true; toggleEjecucionRemoto = true;
  actualizarEtiquetaModo(); mostrarTiempo(inicioRapidoSeg);
  servidor.send(202, "application/json", "{\"aceptado\":true,\"minutos\":" + String(minutos) + "}");
}

// Replica una pulsacion corta del boton fisico START/STOP.
void manejarControlRemoto() {
  if (rechazarPeticionDeNavegador()) return;
  marcarCliente();
  if(!servidor.hasArg("accion") || servidor.arg("accion")!="toggle") {
    servidor.send(400,"application/json","{\"error\":\"Accion invalida\"}");
    return;
  }
  toggleEjecucionRemoto=true;
  servidor.send(202,"application/json","{\"aceptado\":true}");
}

void manejarObtenerEstadoEnVivo() {
  marcarCliente();
  char m=(modoActual==TEMPORIZADOR)?'T':((modoActual==CRONOMETRO)?'C':'P');
  bool bloqueoActivo = (modoActual == POMODORO && fasePomodoroActual == 'W' && ejecucionActiva);
  String j="{\"modo\":\""+String(m)+"\",\"fase\":\""+String(fasePomodoroActual)+"\",\"segundos\":"+String(ultimoValorMostrado)+",\"ejecutando\":"+(ejecucionActiva?"true":"false")+",\"bloqueoActivo\":"+(bloqueoActivo?"true":"false")+",\"cancelacionFisicaId\":"+String(cancelacionFisicaId)+",\"idArranque\":"+String(idArranque)+",\"sesionesTrabajoCompletadas\":"+String(sesionesTrabajoCompletadas)+"}";
  servidor.send(200,"application/json",j);
}
void manejarCambiarModoRemoto() {
  if (rechazarPeticionDeNavegador()) return;
  marcarCliente();
  if(!servidor.hasArg("modo")){servidor.send(400,"application/json","{\"error\":\"Falta modo\"}");return;}
  String m=servidor.arg("modo"); Modo nuevo;
  if(m=="T")nuevo=TEMPORIZADOR; else if(m=="C")nuevo=CRONOMETRO; else if(m=="P")nuevo=POMODORO;
  else{servidor.send(400,"application/json","{\"error\":\"Modo invalido\"}");return;}
  if(nuevo!=modoActual){modoActual=nuevo;toggleEjecucionRemoto=false;cambioModoRemoto=true;ejecucionActiva=false;guardarEstado();actualizarEtiquetaModo();mostrarTiempo(tiempoInicialParaModoActual());}
  manejarObtenerEstadoEnVivo();
}

// manejarObtenerConfig: void -> void (GET /config)
// Devuelve la configuración actual para precargar el formulario de la página.
void manejarObtenerConfig() {
  marcarCliente();
  String json = "{";
  json += "\"minutos\":" + String(tiempoTemporizador / 60) + ",";
  json += "\"brillo\":" + String(brilloActual) + ",";
  json += "\"pomTrabajo\":" + String(pomTrabajoSeg / 60) + ",";
  json += "\"pomDescanso\":" + String(pomDescansoCortoSeg / 60) + ",";
  json += "\"pomDescansoLargo\":" + String(pomDescansoLargoSeg / 60) + ",";
  json += "\"pomCiclos\":" + String(pomCiclosAntesLargo) + ",";
  json += "\"idiomaOLED\":" + String(idiomaOLED) + ",";
  json += "\"autoWiFi\":" + String(autoWiFiHabilitado ? "true" : "false") + ",";
  json += "\"fw\":\"" FR_FW_VERSION "\",";
  json += "\"placa\":\"" FR_PLACA "\"";
  json += "}";
  servidor.send(200, "application/json", json);
}

// manejarGuardarConfig: void -> void (POST /config)
// Aplica y persiste los valores enviados desde el formulario de la página.
// Cualquier campo ausente o inválido se ignora y conserva su valor actual.
void manejarGuardarConfig() {
  if (rechazarPeticionDeNavegador()) return;
  marcarCliente();

  if (servidor.hasArg("minutos")) {
    int m = servidor.arg("minutos").toInt();
    if (m > 0) {
      tiempoTemporizador = constrain(m * 60, 0, TIEMPO_MAXIMO);
    }
  }
  if (servidor.hasArg("brillo")) {
    aplicarBrillo(servidor.arg("brillo").toInt());
  }
  if (servidor.hasArg("pomTrabajo")) {
    int v = servidor.arg("pomTrabajo").toInt();
    if (v > 0) {
      pomTrabajoSeg = constrain(v * 60, 60, TIEMPO_MAXIMO);
    }
  }
  if (servidor.hasArg("pomDescanso")) {
    int v = servidor.arg("pomDescanso").toInt();
    if (v > 0) {
      pomDescansoCortoSeg = constrain(v * 60, 60, TIEMPO_MAXIMO);
    }
  }
  if (servidor.hasArg("pomDescansoLargo")) {
    int v = servidor.arg("pomDescansoLargo").toInt();
    if (v > 0) {
      pomDescansoLargoSeg = constrain(v * 60, 60, TIEMPO_MAXIMO);
    }
  }
  if (servidor.hasArg("pomCiclos")) {
    int v = servidor.arg("pomCiclos").toInt();
    if (v > 0) {
      pomCiclosAntesLargo = constrain(v, 1, 10);
    }
  }
  if (servidor.hasArg("autoWiFi")) {
    autoWiFiHabilitado = servidor.arg("autoWiFi") == "1";
    WiFi.setAutoReconnect(autoWiFiHabilitado);
  }

  guardarEstado();
  servidor.send(200, "text/plain", "OK");
}

void iniciarServidorEstadisticas(bool esperarPagina) {
  static bool rutasRegistradas = false;
  if (!rutasRegistradas) {
  servidor.on("/", manejarRaiz);
  servidor.on("/datos", manejarDatos);
  servidor.on("/borrar", HTTP_POST, manejarBorrar);
  servidor.on("/hora", HTTP_POST, manejarSincronizarHora);
  servidor.on("/etiquetar", HTTP_POST, manejarEtiquetar);
  servidor.on("/actividades", HTTP_GET, manejarObtenerActividades); // legado: solo lectura, para importar a la app
  servidor.on("/frases", HTTP_GET, manejarObtenerFrases);           // legado: solo lectura, para importar a la app
  servidor.on("/config", HTTP_GET, manejarObtenerConfig);
  servidor.on("/config", HTTP_POST, manejarGuardarConfig);
  servidor.on("/idioma", HTTP_POST, manejarGuardarIdioma);
  servidor.on("/estado", HTTP_GET, manejarObtenerEstadoEnVivo);
  servidor.on("/estado", HTTP_POST, manejarCambiarModoRemoto);
  servidor.on("/control", HTTP_POST, manejarControlRemoto);
  servidor.on("/ajustar", HTTP_POST, manejarAjustarTiempoRemoto);
  servidor.on("/inicio-rapido", HTTP_POST, manejarInicioRapido);
  servidor.onNotFound([]() { servidor.send(404, "text/plain; charset=utf-8", "Ruta no encontrada"); });
  static const char* cabecerasRecolectadas[] = { "Origin" };  // para rechazarPeticionDeNavegador()
  // (el tamaño debe ser size_t: con un int, el ESP8266 elige la sobrecarga variádica y no compila)
  servidor.collectHeaders(cabecerasRecolectadas, sizeof(cabecerasRecolectadas) / sizeof(cabecerasRecolectadas[0]));
  rutasRegistradas = true;
  }
  servidor.begin();
  if (!esperarPagina) return;
  ultimaPeticionMillis = millis();
  while (millis() - ultimaPeticionMillis < TIMEOUT_SERVIDOR_MS) {
    servidor.handleClient();
    FR_MDNS_ACTUALIZAR();
    if (paginaEstadisticasAbierta &&
        millis() - paginaAbiertaMillis >= GRACIA_CARGA_PAGINA_MS) return;
    if (leerBoton(BIT_BOTON_REDUCIR) && leerBoton(BIT_BOTON_AUMENTAR)) {
      delay(300);
      if (leerBoton(BIT_BOTON_REDUCIR) && leerBoton(BIT_BOTON_AUMENTAR)) {
        while (leerBoton(BIT_BOTON_REDUCIR) || leerBoton(BIT_BOTON_AUMENTAR)) delay(10);
        delay(DEBOUNCE_MS);
        return;
      }
    }
    delay(1);
  }
}

// ================== Base de tiempo sin deriva ==================
// Cada "segundo" de una sesión se mide contra un plazo ABSOLUTO (millis), no
// con "100 x delay(10)": esa forma ignoraba lo que tardan el refresco del OLED
// (~0,1 s por I2C a 100 kHz), las lecturas I2C de los botones y el servidor
// web, así que la cuenta regresiva corría ~10-15 % lenta (un Pomodoro de 25 min
// duraba cerca de 28). Si algo bloquea el lazo, la cuenta se pone al día sola.
unsigned long proximoTickMs = 0;

// reiniciarTick: llamar al empezar una sesión o una fase.
void reiniciarTick() { proximoTickMs = millis() + 1000UL; }

// tickVencido: ya pasó el plazo del siguiente segundo (comparación con signo:
// correcta aunque millis() dé la vuelta).
bool tickVencido() { return (long)(millis() - proximoTickMs) >= 0; }

// esperarUnSegundoOCancelar: void -> bool
// Usado por Temporizador y Cronometro: solo el botón STOP puede cancelar.
// Devuelve true cuando se cumplió el segundo, false si hubo que cancelar.
bool esperarUnSegundoOCancelar() {
  while (true) {
    atenderWiFiEnSegundoPlano();
    if(cambioModoRemoto){cambioModoRemoto=false;ejecucionActiva=false;return false;}
    if(toggleEjecucionRemoto){toggleEjecucionRemoto=false;ejecucionActiva=false;return false;}
    if (leerBoton(BIT_BOTON_STOP)) {
      while (leerBoton(BIT_BOTON_STOP)) {
        delay(10);
      }
      delay(DEBOUNCE_MS);
      cancelacionFisicaId++;
      return false;
    }
    if (tickVencido()) {
      proximoTickMs += 1000UL;
      return true;
    }
    delay(10);
  }
}

// esperarSegundoPomodoro: void -> int
// Usado durante las fases del Pomodoro: STOP cancela TODO el pomodoro,
// AUMENTAR salta a la siguiente fase sin cancelar. Devuelve 0 (pasó el segundo),
// 1 (STOP) o 2 (AUMENTAR).
int esperarSegundoPomodoro() {
  while (true) {
    atenderWiFiEnSegundoPlano();
    if(cambioModoRemoto){cambioModoRemoto=false;ejecucionActiva=false;return 1;}
    if(toggleEjecucionRemoto){toggleEjecucionRemoto=false;ejecucionActiva=false;return 1;}
    if (leerBoton(BIT_BOTON_STOP)) {
      while (leerBoton(BIT_BOTON_STOP)) delay(10);
      delay(DEBOUNCE_MS);
      cancelacionFisicaId++;
      return 1;
    }
    if (leerBoton(BIT_BOTON_AUMENTAR)) {
      while (leerBoton(BIT_BOTON_AUMENTAR)) delay(10);
      delay(DEBOUNCE_MS);
      return 2;
    }
    if (tickVencido()) {
      proximoTickMs += 1000UL;
      return 0;
    }
    delay(10);
  }
}

// ================== Modo Temporizador (cuenta regresiva) ==================
void modoTemporizadorLoop() {
  fasePomodoroActual = '-';
  ejecucionActiva=false;
  etiquetaActual = textoOLED(TXT_TEMPORIZADOR);
  mostrarTiempo(tiempoTemporizador);

  bool iniciar = false;
  while (!iniciar) {
    atenderWiFiEnSegundoPlano();
    if(cambioModoRemoto){cambioModoRemoto=false;if(inicioRapidoSeg>0){toggleEjecucionRemoto=false;iniciar=true;continue;}ejecucionActiva=false;return;}
    if(toggleEjecucionRemoto){toggleEjecucionRemoto=false;iniciar=true;continue;}
    Evento evento = revisarBotones();
    switch (evento) {
      case EVENTO_COMBO_WIFI:
        entrarModoConfiguracionWiFi(false);
        mostrarTiempo(tiempoTemporizador);
        break;
      case EVENTO_COMBO_RESET_WIFI:
        entrarModoConfiguracionWiFi(true);
        mostrarTiempo(tiempoTemporizador);
        break;
      case EVENTO_STOP_LARGA:
        modoActual = CRONOMETRO;
        guardarEstado();
        avisarCambioModo();
        return;
      case EVENTO_STOP_CORTA:
        iniciar = true;
        break;
      case EVENTO_AUMENTAR_CORTA:
        tiempoTemporizador = min(tiempoTemporizador + INCREMENTO, TIEMPO_MAXIMO);
        mostrarTiempo(tiempoTemporizador);
        guardarEstado();
        break;
      case EVENTO_AUMENTAR_LARGA:
        continuarAscensoAcelerado(tiempoTemporizador, TIEMPO_MAXIMO);
        break;
      case EVENTO_REDUCIR_CORTA:
        tiempoTemporizador = max(tiempoTemporizador - INCREMENTO, 0);
        mostrarTiempo(tiempoTemporizador);
        guardarEstado();
        break;
      case EVENTO_REDUCIR_LARGA:
        continuarDescensoAcelerado(tiempoTemporizador, 0);
        break;
      default:
        break;
    }
    delay(1);
  }

  ejecucionActiva=true;
  int tiempoInicial = inicioRapidoSeg > 0 ? inicioRapidoSeg : tiempoTemporizador;
  if (inicioRapidoSeg <= 0) actividadPendiente = ""; // una sesion manual nunca hereda la etiqueta de un inicio remoto
  int restante = tiempoInicial;
  reiniciarTick();
  while (restante > 0) {
    if (!tickVencido()) mostrarTiempo(restante); // atrasados: se omite el dibujo para ponerse al día
    if (!esperarUnSegundoOCancelar()) {
      registrarSesion(tiempoInicial - restante, 'T', false);
      inicioRapidoSeg=0; actividadPendiente=""; ejecucionActiva=false;
      return;
    }
    restante--;
    if (ajusteTiempoRemotoSeg > 0) { restante = min(restante + ajusteTiempoRemotoSeg, TIEMPO_MAXIMO); ajusteTiempoRemotoSeg = 0; }
  }
  mostrarTiempo(0);
  registrarSesion(tiempoInicial, 'T', true);
  inicioRapidoSeg=0; actividadPendiente="";
  avisarFinalNotorio();
}

// ================== Modo Cronómetro (cuenta ascendente) ==================
void modoCronometroLoop() {
  fasePomodoroActual = '-';
  ejecucionActiva=false;
  etiquetaActual = textoOLED(TXT_CRONOMETRO);
  int tiempoTranscurrido = 0;
  mostrarTiempo(tiempoTranscurrido);

  bool iniciar = false;
  while (!iniciar) {
    atenderWiFiEnSegundoPlano();
    if(cambioModoRemoto){cambioModoRemoto=false;ejecucionActiva=false;return;}
    if(toggleEjecucionRemoto){toggleEjecucionRemoto=false;iniciar=true;continue;}
    Evento evento = revisarBotones();
    switch (evento) {
      case EVENTO_COMBO_WIFI:
        entrarModoConfiguracionWiFi(false);
        mostrarTiempo(tiempoTranscurrido);
        break;
      case EVENTO_COMBO_RESET_WIFI:
        entrarModoConfiguracionWiFi(true);
        mostrarTiempo(tiempoTranscurrido);
        break;
      case EVENTO_STOP_LARGA:
        modoActual = POMODORO;
        guardarEstado();
        avisarCambioModo();
        return;
      case EVENTO_STOP_CORTA:
        iniciar = true;
        break;
      default:
        break; // REDUCIR/AUMENTAR no aplican en este modo
    }
    delay(1);
  }

  ejecucionActiva=true;
  reiniciarTick();
  while (tiempoTranscurrido < TIEMPO_MAXIMO) {
    if (!tickVencido()) mostrarTiempo(tiempoTranscurrido);
    if (!esperarUnSegundoOCancelar()) {
      registrarSesion(tiempoTranscurrido, 'C', false);
      ejecucionActiva=false;
      return;
    }
    tiempoTranscurrido++;
  }
  mostrarTiempo(TIEMPO_MAXIMO);
  registrarSesion(TIEMPO_MAXIMO, 'C', true);
  avisarFinalNotorio();
}

// ================== Modo Pomodoro (trabajo / descanso automático) ==================
// ejecutarFasePomodoro: int, char, bool -> bool
// Cuenta regresiva de una fase (trabajo o descanso). Devuelve true si el
// ciclo pomodoro debe continuar (la fase terminó normalmente o se saltó con
// AUMENTAR), o false si se debe cancelar todo (STOP).
bool ejecutarFasePomodoro(int duracionSegundos, char tipoFase, bool esTrabajo) {
  fasePomodoroActual = tipoFase;
  etiquetaActual = textoOLED(esTrabajo ? TXT_TRABAJO : TXT_DESCANSO);
  int inicial = duracionSegundos;
  int restante = duracionSegundos;
  reiniciarTick();
  while (restante > 0) {
    if (!tickVencido()) mostrarTiempo(restante);
    int resultado = esperarSegundoPomodoro();
    if (resultado == 1) { // STOP: cancelar todo
      registrarSesion(inicial - restante, tipoFase, false);
      return false;
    }
    if (resultado == 2) { // AUMENTAR: saltar fase
      registrarSesion(inicial - restante, tipoFase, false);
      avisarCambioFase();
      return true;
    }
    restante--;
    if (ajusteTiempoRemotoSeg > 0) { restante = min(restante + ajusteTiempoRemotoSeg, TIEMPO_MAXIMO); ajusteTiempoRemotoSeg = 0; }
  }
  mostrarTiempo(0);
  registrarSesion(inicial, tipoFase, true);
  if (esTrabajo) sesionesTrabajoCompletadas++;
  avisarFinalNotorio();
  return true;
}

void modoPomodoroLoop() {
  ejecucionActiva=false;
  etiquetaActual = textoOLED(TXT_POMODORO);
  mostrarTiempo(pomTrabajoSeg);

  bool iniciar = false;
  while (!iniciar) {
    atenderWiFiEnSegundoPlano();
    if(cambioModoRemoto){cambioModoRemoto=false;ejecucionActiva=false;return;}
    if(toggleEjecucionRemoto){toggleEjecucionRemoto=false;iniciar=true;continue;}
    Evento evento = revisarBotones();
    switch (evento) {
      case EVENTO_COMBO_WIFI:
        entrarModoConfiguracionWiFi(false);
        mostrarTiempo(pomTrabajoSeg);
        break;
      case EVENTO_COMBO_RESET_WIFI:
        entrarModoConfiguracionWiFi(true);
        mostrarTiempo(pomTrabajoSeg);
        break;
      case EVENTO_STOP_LARGA:
        modoActual = TEMPORIZADOR; // Cierra el ciclo de los 3 modos
        guardarEstado();
        avisarCambioModo();
        return;
      case EVENTO_STOP_CORTA:
        iniciar = true;
        break;
      case EVENTO_AUMENTAR_CORTA:
        pomTrabajoSeg = min(pomTrabajoSeg + INCREMENTO, TIEMPO_MAXIMO);
        mostrarTiempo(pomTrabajoSeg);
        guardarEstado();
        break;
      case EVENTO_AUMENTAR_LARGA:
        continuarAscensoAcelerado(pomTrabajoSeg, TIEMPO_MAXIMO);
        break;
      case EVENTO_REDUCIR_CORTA:
        pomTrabajoSeg = max(pomTrabajoSeg - INCREMENTO, 60); // Piso de 1 minuto: no tiene sentido un pomodoro de 0
        mostrarTiempo(pomTrabajoSeg);
        guardarEstado();
        break;
      case EVENTO_REDUCIR_LARGA:
        continuarDescensoAcelerado(pomTrabajoSeg, 60); // Piso de 1 minuto: no tiene sentido un pomodoro de 0
        break;
      default:
        break;
    }
    delay(1);
  }

  ejecucionActiva=true;
  int trabajosCompletados = 0;
  while (true) { // Se repite indefinidamente hasta cancelar con el botón STOP
    if (!ejecutarFasePomodoro(pomTrabajoSeg, 'W', true)) {
      ejecucionActiva=false;
      return;
    }
    trabajosCompletados++;

    bool descansoLargo = (trabajosCompletados % pomCiclosAntesLargo == 0);
    int duracionDescanso = descansoLargo ? pomDescansoLargoSeg : pomDescansoCortoSeg;
    if (!ejecutarFasePomodoro(duracionDescanso, 'D', false)) {
      ejecucionActiva=false;
      return;
    }
  }
}

void loop() {
  switch (modoActual) {
    case TEMPORIZADOR:
      modoTemporizadorLoop();
      break;
    case CRONOMETRO:
      modoCronometroLoop();
      break;
    case POMODORO:
      modoPomodoroLoop();
      break;
  }
}
