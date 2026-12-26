# Pruebas del visualizador musical

```bash
cd visualizador_musical
source .venv/bin/activate

python pruebas/pruebas.py --lista-puertos      # ver puertos
python pruebas/pruebas.py --simulado           # 5b: detección (sin hardware)
python pruebas/pruebas.py --todas              # todas (pide mirar el display)
```

## Qué verifica cada prueba

| # | Prueba | Opción | ¿Necesita ESP32? | Qué comprueba |
|:-:|:-------|:-------|:----------------:|:--------------|
| 1 | **Los 4 dígitos** | `--digitos` | Sí | Que cada dígito enciende por separado (comando `T<n>`) |
| 2 | **Recorrido normal** | `--recorrido` | Sí | Que el segmento D avanza 1→2→3→4 y repite |
| 3 | **Animación de subida** | `--subida` | Sí | Que al recibir `B` se ve D → D+G → D+G+A |
| 4 | **Comunicación USB** | `--serial` | Sí | Que `?`, `S<ms>` y `R` responden correctamente |
| 5 | **Detección de bajos** | `--deteccion <archivo>` | No | Que la FFT detecta golpes en una canción real |
| 5b | **Detección simulada** | `--simulado` | No | Detección sobre una señal generada con bajos conocidos |
| 6 | **Sincronización** | `--sincronizacion <archivo>` | Sí | Que el display reacciona a los golpes de la canción |
| 7 | **Ráfaga de golpes** | `--rafaga` | Sí | Que 12 golpes seguidos no bloquean el firmware |

## Pruebas sin hardware

```bash
python pruebas/pruebas.py --simulado
python pruebas/pruebas.py --deteccion ~/Music/cancion.wav
```

La prueba `--simulado` genera una señal con golpes de bajo cada 0.5 s y
comprueba que el detector encuentra al menos el 60 % de ellos. Sirve para
validar el DSP sin placa ni archivo.

La prueba `--deteccion` mide además **cuánto tarda** el análisis respecto a la
duración del audio (debe ser bastante menor que el tiempo real).

## Pruebas con hardware

Necesitas el ESP32 conectado y el display montado. Algunas piden confirmación
visual ("¿se encendieron los 4 dígitos? [s/n]").

## Ajuste si alguna falla

| Prueba que falla | Qué mirar |
|:-----------------|:----------|
| 1 · dígitos | Transistor o resistencia de base del dígito que no enciende |
| 2 · recorrido | Conexión del segmento **D** (pin 2 del display → GPIO 19) |
| 3 · subida | Conexión de **G** (pin 5 → GPIO 16) y **A** (pin 11 → GPIO 23) |
| 4 · serie | Puerto equivocado, otro programa usando el puerto, o cable |
| 5 · detección | Sube/baja `--sensibilidad`; revisa la banda 40–150 Hz |
| 7 · ráfaga | Que el firmware no use `delay()` (usa `millis()`) |
