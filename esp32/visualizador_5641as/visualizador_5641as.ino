/*
 * ============================================================================
 *  VISUALIZADOR MUSICAL  ·  ESP32 + 74HC595 + display 5641AS (4 dígitos)
 * ============================================================================
 *
 *  ¡ESTA VERSIÓN YA COINCIDE CON TU CABLEADO!
 *     · Segmentos  -> 74HC595 (registro de desplazamiento, 3 pines)
 *     · Dígitos    -> 4 transistores NPN (el GPIO en HIGH enciende)
 *
 *  ── HARDWARE ──────────────────────────────────────────────────────────────
 *   74HC595 · 12 (ST_CP / latch) -> GPIO 19
 *   74HC595 · 11 (SH_CP / clock) -> GPIO 21
 *   74HC595 · 14 (DS    / data)  -> GPIO 18
 *   74HC595 · 16 VCC -> 3V3    · 10 MR -> 3V3    · 8 GND -> GND    · 13 OE -> GND
 *
 *   Q0 -> display 11 (a)     Q4 -> display 1  (e)
 *   Q1 -> display 7  (b)     Q5 -> display 10 (f)
 *   Q2 -> display 4  (c)     Q6 -> display 5  (g)
 *   Q3 -> display 2  (d)     Q7 -> display 3  (dp)
 *   (cada segmento con su resistencia de 330 Ω)
 *
 *   Dígitos (con transistor NPN, base por 4,7 kΩ, emisor a GND):
 *     Base Q1 -> GPIO 13  -> display 12 (DIG1)
 *     Base Q2 -> GPIO 12  -> display  9 (DIG2)
 *     Base Q3 -> GPIO 14  -> display  8 (DIG3)
 *     Base Q4 -> GPIO 27  -> display  6 (DIG4)
 *
 *  ── ANIMACIÓN ─────────────────────────────────────────────────────────────
 *   NORMAL (recorrido de izquierda a derecha):
 *       Dígito 1 -> segmento D ... Dígito 4 -> segmento D ... (vuelve al 1)
 *   DE BAJO (barra de ecualizador que SUBE de izquierda a derecha, ACUMULATIVA):
 *       Etapa 1: DIG1 = D
 *       Etapa 2: DIG1 = D   ·  DIG2 = D + G
 *       Etapa 3: DIG1 = D   ·  DIG2 = D + G  ·  DIG3 = D + G + A
 *       Etapa 4: DIG1 = D   ·  DIG2 = D + G  ·  DIG3 = D + G + A  ·  DIG4 = D + G + A
 *       (cada etapa AÑADE un dígito y los anteriores se quedan encendidos;
 *        al terminar, sigue el recorrido normal)
 *
 *  ── PROTOCOLO SERIE (115200, un comando por línea acabado en '\n') ────────
 *       B           golpe de bajo
 *       S<ms>       velocidad del recorrido normal
 *       A<ms>       velocidad de la barra de bajos (ms por etapa)
 *       R           reset
 *       T<n>        test: enciende SOLO el dígito n (0..3) con a-g
 *       X           salir del test
 *       ?           estado -> "OK <digito> <ms> <test>"
 * ============================================================================
 */

// ---------------------------------------------------------------------------
//  PINES
// ---------------------------------------------------------------------------
// --- 74HC595 (segmentos) ---
const uint8_t PIN_DS   = 18;   // datos  (DS / pin 14)
const uint8_t PIN_SHCP = 21;   // reloj  (SH_CP / pin 11)
const uint8_t PIN_STCP = 19;   // latch  (ST_CP / pin 12)

// --- Dígitos (bases de los transistores NPN; HIGH = encender) ---
const uint8_t DIG_PIN[4] = {13, 12, 14, 27};   // DIG1, DIG2, DIG3, DIG4

// ── Bits del 74HC595 (Q0..Q7) ──
#define B_A   0x01   // Q0 -> display 11
#define B_B   0x02   // Q1 -> display  7
#define B_C   0x04   // Q2 -> display  4
#define B_D   0x08   // Q3 -> display  2
#define B_E   0x10   // Q4 -> display  1
#define B_F   0x20   // Q5 -> display 10
#define B_G   0x40   // Q6 -> display  5
#define B_DP  0x80   // Q7 -> display  3

// ---------------------------------------------------------------------------
//  CONFIGURACIÓN
// ---------------------------------------------------------------------------
uint16_t pasoMs     = 150;     // velocidad del recorrido normal (ms por dígito)
const uint16_t REFRESH_US = 2500;  // tiempo por dígito en el multiplexado

// ── Duración de cada etapa de la barra de bajos (ms)  ◄── AJUSTA AQUÍ ──
//   Etapa 1: D1 = d
//   Etapa 2: D1 = d       D2 = d+g
//   Etapa 3: D1 = d       D2 = d+g     D3 = d+g+a
//   Etapa 4: D1 = d       D2 = d+g     D3 = d+g+a     D4 = d+g+a
uint16_t msEtapa[4] = { 45, 45, 45, 70 };   // se puede cambiar con el comando A<ms>
const uint8_t NUM_ETAPAS = 4;

// ---------------------------------------------------------------------------
//  MÁQUINA DE ESTADOS
// ---------------------------------------------------------------------------
enum EstadoAnim : uint8_t { EST_NORMAL = 0, EST_BAJO };
EstadoAnim estado = EST_NORMAL;
uint8_t    etapa  = 0;

uint8_t  digitoActivo    = 0;
uint8_t  bajosPendientes = 0;

// --- Modo test ---
bool    modoTest   = false;
uint8_t digitoTest = 0;

unsigned long tPaso = 0, tEtapa = 0, tRefresh = 0;
uint8_t digitoRefresh = 0;

// --- Buffer serie ---
char    buf[32];
uint8_t bufLen = 0;

// ---------------------------------------------------------------------------
//  SALIDA DE SEGMENTOS (74HC595)
// ---------------------------------------------------------------------------
// Envía la máscara al registro y la fija con el latch
void escribirSegmentos(uint8_t mascara) {
  shiftOut(PIN_DS, PIN_SHCP, MSBFIRST, mascara);
  digitalWrite(PIN_STCP, HIGH);
  digitalWrite(PIN_STCP, LOW);
}

// ---------------------------------------------------------------------------
//  PATRONES
// ---------------------------------------------------------------------------
// Recorrido normal: solo el segmento D en el dígito activo
uint8_t mascaraNormal(uint8_t i) {
  return (i == digitoActivo) ? B_D : 0;
}

// Barra de bajos: cada dígito tiene su altura, y crece hasta la etapa actual.
// Con las 4 etapas, el resultado final es una escalera que se mantiene:
//     i=0 (DIG1): d
//     i=1 (DIG2): d+g
//     i=2 (DIG3): d+g+a
//     i=3 (DIG4): d+g+a   (igual que DIG3)
uint8_t mascaraBajo(uint8_t i) {
  if (i > etapa) return 0;                 // los dígitos a la derecha aún no
  uint8_t m = B_D;
  if (i >= 1) m |= B_G;
  if (i >= 2) m |= B_A;
  return m;
}

uint8_t mascaraSegmentos(uint8_t i) {
  if (modoTest) return (i == digitoTest) ? (B_A | B_B | B_C | B_D | B_E | B_F | B_G) : 0;
  return (estado == EST_BAJO) ? mascaraBajo(i) : mascaraNormal(i);
}

// ---------------------------------------------------------------------------
//  MULTIPLEXADO
// ---------------------------------------------------------------------------
void apagarDigitos() {
  for (uint8_t k = 0; k < 4; k++) digitalWrite(DIG_PIN[k], LOW);   // transistor OFF
}

// Enciende un solo dígito con sus segmentos (no bloquea)
void mostrarDigito(uint8_t i) {
  apagarDigitos();                    // 1) apaga todos (evita "fantasmas")
  escribirSegmentos(mascaraSegmentos(i));  // 2) segmentos al 74HC595
  digitalWrite(DIG_PIN[i], HIGH);     // 3) activa el dígito (transistor ON)
}

// ---------------------------------------------------------------------------
//  MÁQUINA DE ESTADOS
// ---------------------------------------------------------------------------
void iniciarBarra(unsigned long ahora) {
  estado = EST_BAJO;
  etapa  = 0;
  tEtapa = ahora;
}

void dispararBajo() {
  if (estado == EST_BAJO) {
    if (bajosPendientes < 255) bajosPendientes++;
  } else {
    iniciarBarra(millis());
  }
}

void actualizarAnimacion() {
  unsigned long ahora = millis();

  switch (estado) {
    case EST_NORMAL:
      if (ahora - tPaso >= pasoMs) {
        tPaso = ahora;
        digitoActivo = (digitoActivo + 1) % 4;
        if (bajosPendientes > 0) { bajosPendientes--; iniciarBarra(ahora); }
      }
      break;

    case EST_BAJO:
      if (ahora - tEtapa >= msEtapa[etapa]) {
        tEtapa = ahora;
        if (etapa + 1 < NUM_ETAPAS) {
          etapa++;
        } else {
          estado = EST_NORMAL; etapa = 0;
          digitoActivo = (digitoActivo + 1) % 4;
          tPaso = ahora;
          if (bajosPendientes > 0) { bajosPendientes--; iniciarBarra(ahora); }
        }
      }
      break;
  }
}

// ---------------------------------------------------------------------------
//  SERIE
// ---------------------------------------------------------------------------
void procesarComando(const char *cmd) {
  if (cmd[0] == '\0') return;
  switch (cmd[0]) {
    case 'B': dispararBajo(); break;

    case 'S': {
      long v = atol(cmd + 1);
      if (v >= 20 && v <= 2000) pasoMs = (uint16_t)v;
      Serial.print("OK S "); Serial.println(pasoMs);
      break;
    }

    case 'A': {
      long v = atol(cmd + 1);
      if (v >= 20 && v <= 3000) {
        msEtapa[0] = (uint16_t)v;
        msEtapa[1] = (uint16_t)v;
        msEtapa[2] = (uint16_t)v;
        msEtapa[3] = (uint16_t)(v * 3 / 2);
      }
      Serial.print("OK A ");
      Serial.print(msEtapa[0]); Serial.print(' ');
      Serial.print(msEtapa[1]); Serial.print(' ');
      Serial.print(msEtapa[2]); Serial.print(' ');
      Serial.println(msEtapa[3]);
      break;
    }

    case 'R':
      estado = EST_NORMAL; etapa = 0; digitoActivo = 0;
      bajosPendientes = 0; modoTest = false;
      tPaso = millis();
      Serial.println("OK R");
      break;

    case 'T':
      modoTest = true;
      digitoTest = (uint8_t)constrain(atol(cmd + 1), 0, 3);
      Serial.print("OK T "); Serial.println(digitoTest);
      break;

    case 'X':
      modoTest = false;
      Serial.println("OK X");
      break;

    case '?':
      Serial.print("OK ");
      Serial.print(digitoActivo); Serial.print(' ');
      Serial.print(pasoMs); Serial.print(' ');
      Serial.println(modoTest ? 1 : 0);
      break;

    default: Serial.println("ERR"); break;
  }
}

void leerSerial() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      if (bufLen > 0) { buf[bufLen] = '\0'; procesarComando(buf); bufLen = 0; }
    } else if (bufLen < sizeof(buf) - 1) {
      buf[bufLen++] = c;
    }
  }
}

// ---------------------------------------------------------------------------
//  SETUP / LOOP
// ---------------------------------------------------------------------------
void setup() {
  Serial.begin(115200);

  pinMode(PIN_DS, OUTPUT);
  pinMode(PIN_SHCP, OUTPUT);
  pinMode(PIN_STCP, OUTPUT);
  digitalWrite(PIN_DS, LOW);
  digitalWrite(PIN_SHCP, LOW);
  digitalWrite(PIN_STCP, LOW);
  escribirSegmentos(0);                 // todos los segmentos apagados

  for (uint8_t d = 0; d < 4; d++) {
    pinMode(DIG_PIN[d], OUTPUT);
    digitalWrite(DIG_PIN[d], LOW);      // transistores apagados
  }

  tPaso = tEtapa = tRefresh = millis();
  Serial.println("READY visualizador 5641AS (74HC595)");
}

void loop() {

  //alejo
  leerSerial();
  actualizarAnimacion();

  unsigned long ahora = micros();
  if (ahora - tRefresh >= REFRESH_US) {
    tRefresh = ahora;
    mostrarDigito(digitoRefresh);
    digitoRefresh = (digitoRefresh + 1) % 4;
  }
}
