# 🎵 Visualizador musical — ESP32 + display 5641AS

Reproduce una canción en el Mac, **detecta los golpes de bajo** en tiempo real
y hace **animaciones luminosas** en un display de 4 dígitos 5641AS controlado
por un ESP32 por USB.

```
 Mac (Python)                              ESP32                 Display
 ┌───────────────┐   USB Serial   ┌──────────────────┐   12 pines   ┌────────┐
 │ canción .mp3  │  ───────────►  │  animación       │ ───────────► │ 5641AS │
 │ FFT → bajos   │   "B\n"        │  multiplexado    │              │ 4 díg. │
 └───────────────┘   115200 baud  └──────────────────┘              └────────┘
```

## Estructura

```
visualizador_musical/
├── python/
│   ├── main.py              programa principal (consola + interfaz gráfica)
│   ├── audio_analyzer.py    detección de bajos por FFT
│   ├── audio_player.py      reproducción no bloqueante
│   ├── esp32_serial.py      comunicación USB serie
│   └── config.py            configuración
├── esp32/
│   └── visualizador_5641as/
│       └── visualizador_5641as.ino   firmware
├── hardware/
│   ├── conexiones.md        pinout + conexiones + cálculos
│   ├── lista_componentes.md componentes necesarios
│   └── diagrama_electrico.html      diagrama eléctrico
├── pruebas/
│   └── pruebas.py           pruebas de cada parte
├── requirements.txt
└── README.md
```

---

## 1. Instalación en macOS

### 1.1 Herramientas base

```bash
# Homebrew (si no lo tienes)
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# Python
brew install python

# Interfaz gráfica (opcional)
brew install python-tk
```

### 1.2 Arduino IDE + core ESP32

1. Descarga **Arduino IDE 2.x**: https://www.arduino.cc/en/software
2. Ábrelo → **Arduino IDE → Settings** → en *Additional boards manager URLs*
   añade:
   ```
   https://espressif.github.io/arduino-esp32/package_esp32_index.json
   ```
3. **Tools → Board → Boards Manager** → busca `esp32` → instala
   *esp32 by Espressif Systems*.

### 1.3 Dependencias de Python

```bash
cd visualizador_musical
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

---

## 2. Montaje del hardware

Sigue **[`hardware/conexiones.md`](hardware/conexiones.md)**.

Resumen del montaje real (verificado funcionando):

**Segmentos → por un 74HC595** (el ESP32 solo usa 3 pines):

| 74HC595 | GPIO ESP32 |
|---|---|
| DS (datos, pin 14) | **18** |
| SH_CP (reloj, pin 11) | **21** |
| ST_CP (latch, pin 12) | **19** |
| VCC → 3V3 · MR → 3V3 · OE → GND · GND → GND | — |

Salidas `Q0…Q7` → display `a, b, c, d, e, f, g, dp` (cada una con **330 Ω**).

**Dígitos → por transistores NPN**:

| Dígito | Display pin | Resistencia base | GPIO ESP32 |
|---|---|---|---|
| DIG1 | 12 | 4,7 kΩ | **13** |
| DIG2 | 9 | 4,7 kΩ | **12** |
| DIG3 | 8 | 4,7 kΩ | **14** |
| DIG4 | 6 | 4,7 kΩ | **27** |

- Los **4 emisores al GND** del ESP32.
- ⚠️ Las bases de **4,7 kΩ** funcionan pero pueden quedar **tenues** → mejor **1 kΩ** o **2,2 kΩ**.

> ⚠️ El 5641AS es de **cátodo común**. Los comunes **no** van directos a GND:
> van al **colector** del transistor.

---

## 3. Cargar el firmware

1. Conecta el ESP32 al Mac por USB.
2. Abre `esp32/visualizador_5641as/visualizador_5641as.ino` en Arduino IDE.
3. **Tools → Board → ESP32 Dev Module**.
4. **Tools → Port →** el puerto del ESP32 (p. ej. `/dev/cu.usbserial-0001`).
5. Pulsa **Upload (→)**.

Al terminar, en el Monitor Serie (115200) verás:

```
READY visualizador 5641AS
```

> Si el upload falla con `Connecting........`, mantén pulsado el botón **BOOT**
> del ESP32 hasta que empiece a escribir.

---

## 4. Usar el visualizador

```bash
source .venv/bin/activate

# Ver los puertos serie disponibles
python python/main.py --lista-puertos

# Reproducir una canción (autodetecta el ESP32)
python python/main.py ~/Music/cancion.wav

# Con interfaz gráfica
python python/main.py ~/Music/cancion.wav --gui

# Ajustar sensibilidad, recorrido y escalera
python python/main.py cancion.wav --sensibilidad 1.4 --velocidad 120 --escalera 25

# Probar solo la detección (sin ESP32)
python python/main.py cancion.wav --sin-esp32
```

### Interfaz gráfica

- **Abrir canción** — elige el archivo.
- **▶ / ⏸** — reproducir / pausar.
- **⏹ Stop** — detener.
- **ESP32** — conectar / desconectar.
- **Sensibilidad** — umbral de detección de bajos.
- **Velocidad (ms)** — velocidad del recorrido de los dígitos.
- El **círculo** se pone verde con cada golpe de bajo.

---

## 5. Cómo funciona

### 5.1 Animación normal (recorrido continuo)

El display enciende el segmento **D** en el dígito 1, luego en el 2, el 3 y el
4, y vuelve al 1. Es un recorrido continuo de izquierda a derecha.

### 5.2 Animación de bajo (barra que sube)

Cuando llega un golpe de bajo, el **dígito activo** ejecuta una barra que sube:

```
Nivel 1:  D
Nivel 2:  D + G
Nivel 3:  D + G + A
```

Es rápida (55 ms por nivel) y al terminar el recorrido continúa desde el
siguiente dígito. Si llegan varios golpes seguidos, se **encolan** y se
ejecutan sin bloquear el firmware.

### 5.3 Detección de bajos (Python)

1. El audio se reproduce con `sounddevice` en un **hilo aparte** (nunca se corta).
2. Cada bloque se copia a una **cola** para analizarlo en el bucle principal.
3. Se calcula la **FFT** y la energía en la banda **40–150 Hz**.
4. Se compara con una **media móvil** (umbral adaptativo) y se exige un
   **tiempo refractario** (90 ms) → evita falsas detecciones.

### 5.4 Protocolo serie

| Enviado al ESP32 | Significado |
|---|---|
| `B\n` | golpe de bajo |
| `S<ms>\n` | velocidad del recorrido |
| `R\n` | reset |
| `?\n` | pedir estado |

| Respuesta del ESP32 | Significado |
|---|---|
| `READY ...` | arranque |
| `OK S <ms>` | velocidad aplicada |
| `OK R` | reset hecho |
| `OK <digito> <ms>` | estado |

---

## 6. Latencia y sincronización

La latencia total es:

```
latencia = buffer de audio + análisis FFT + escritura serie + multiplexado
```

| Etapa | Latencia típica | Cómo reducirla |
|---|---|---|
| Buffer de audio (`sounddevice`) | 20–60 ms | baja `BLOCK_SIZE` (512) |
| Análisis FFT | 1–5 ms | `FFT_SIZE` menor, numpy |
| Escritura serie | < 1 ms | `flush()` inmediato (ya hecho) |
| Multiplexado del display | 0–2.5 ms | ya es pequeño |

**Cómo medirla:** con `--sin-esp32` verás el instante del golpe por consola;
con el ESP32 conectado, la diferencia entre el `print` y el cambio en el
display es la latencia real.

**Para reducirla:**
- Baja `BLOCK_SIZE` a 512 en `config.py`.
- Baja `FFT_SIZE` a 1024.
- Usa `--velocidad` bajo (el recorrido responde antes).

---

## 7. Pruebas

```bash
source .venv/bin/activate
python pruebas/pruebas.py --todas          # todas las pruebas
python pruebas/pruebas.py --digitos        # 1. los 4 dígitos
python pruebas/pruebas.py --recorrido      # 2. recorrido normal
python pruebas/pruebas.py --subida         # 3. D -> D+G -> D+G+A
python pruebas/pruebas.py --serial         # 4. comunicación USB
python pruebas/pruebas.py --deteccion cancion.wav   # 5. detección de bajos
python pruebas/pruebas.py --rafaga         # 7. varios golpes seguidos
```

Ver **[`pruebas/README.md`](pruebas/README.md)** para el detalle de cada prueba.

---

## 8. Problemas frecuentes

| Síntoma | Causa / solución |
|---|---|
| No aparece el puerto serie | Instala el driver CP210x o CH34x; usa otro cable USB |
| El upload falla | Mantén **BOOT** al subir |
| El display parpadea o tiene "fantasmas" | Revisa los comunes (transistores) y el condensador de 100 µF |
| Un dígito no enciende | Transistor o su resistencia de base mal conectada |
| Un segmento no enciende | Su resistencia de 150 Ω o el cable |
| Se detectan demasiados bajos | Sube `--sensibilidad` (2.0–3.0) |
| No detecta bajos | Baja `--sensibilidad` (1.1–1.3) |
| La GUI no abre | `brew install python-tk` |
| No lee el MP3 | Conviértelo a WAV (ver `requirements.txt`) |

---

## 9. Verificación final

Antes de dar por bueno el montaje, comprueba que:

- [ ] El ESP32 responde `READY` en el Monitor Serie a 115200.
- [ ] `python python/main.py --lista-puertos` detecta el puerto.
- [ ] `python pruebas/pruebas.py --todas` pasa sin errores.
- [ ] El recorrido normal se ve de izquierda a derecha.
- [ ] Al reproducir una canción con bajo, la barra sube.
- [ ] El protocolo coincide: Python envía `B\n` y el firmware lo reconoce.

---

## Licencia

Uso libre para fines educativos.
