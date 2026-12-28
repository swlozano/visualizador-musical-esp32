"""
config.py — Configuración global del visualizador musical.

Todos los valores se pueden sobreescribir desde la línea de comandos
(ver main.py). Este archivo solo define los valores por defecto.
"""

# ---------------------------------------------------------------------------
#  Comunicación serie con el ESP32
# ---------------------------------------------------------------------------
SERIAL_BAUD = 115200          # debe coincidir con Serial.begin() del firmware
SERIAL_PORT = None            # None = autodetectar (busca usbserial/usbmodem)
SERIAL_TIMEOUT = 0.05         # s, lectura no bloqueante

# ---------------------------------------------------------------------------
#  Audio / análisis
# ---------------------------------------------------------------------------
BLOCK_SIZE = 1024             # muestras por bloque de análisis (a 44.1 kHz ≈ 23 ms)
ANALYSIS_RATE = 22050         # frecuencia de muestreo para el análisis (reducción)

# Ventana de la FFT (potencia de 2)
FFT_SIZE = 2048
FFT_HOP = 512                 # solapamiento (75%)

# ---------------------------------------------------------------------------
#  Detección de golpes de bajo
# ---------------------------------------------------------------------------
BASS_FMIN = 40.0              # Hz — inicio de la banda de graves
BASS_FMAX = 150.0             # Hz — fin de la banda de graves

SENSIBILIDAD = 1.6            # umbral = media_movil * sensibilidad (mayor = menos sensible)
MIN_GAP_MS = 90               # tiempo mínimo entre dos golpes (evita dobles)
HISTORIAL_MS = 800            # ventana de la media móvil (ms)

# Compuerta de ruido: si la energía del bloque es menor que esto, no se analiza
UMBRAL_SILENCIO = 0.004

# ---------------------------------------------------------------------------
#  Animación (valores enviados al ESP32)
# ---------------------------------------------------------------------------
PASO_MS = 150                 # velocidad del recorrido de dígitos (ms por paso)
PASO_MS_MIN = 40
PASO_MS_MAX = 800

ESCALERA_MS = 45              # velocidad de la escalera de bajos (ms por etapa)

# ---------------------------------------------------------------------------
#  Varios
# ---------------------------------------------------------------------------
VERBOSE = True                # imprime por consola cada golpe detectado
