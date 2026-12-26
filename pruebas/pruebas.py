#!/usr/bin/env python3
"""
pruebas.py — Pruebas del visualizador musical (ESP32 + 5641AS).

Cada prueba verifica una parte del sistema. Algunas necesitan el ESP32
conectado y que mires el display; otras son 100 % de software.

    python pruebas.py --todas
    python pruebas.py --serial
    python pruebas.py --digitos
    python pruebas.py --recorrido
    python pruebas.py --subida
    python pruebas.py --rafaga
    python pruebas.py --deteccion cancion.wav
    python pruebas.py --sincronizacion cancion.wav
    python pruebas.py --simulado          (sin archivo ni hardware)
"""

from __future__ import annotations

import argparse
import os
import sys
import time

# Permitir importar los módulos de ../python
RAIZ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(RAIZ, "..", "python"))

import numpy as np  # noqa: E402

import config  # noqa: E402
from audio_analyzer import BassDetector  # noqa: E402
from esp32_serial import Esp32Serial, autodetectar_puerto, listar_puertos  # noqa: E402

OK = "✔"
NO = "✗"


def _conectar(port: str | None) -> Esp32Serial | None:
    esp = Esp32Serial(port, baud=config.SERIAL_BAUD)
    if not esp.conectar():
        print(f"{NO} No se pudo abrir el puerto serie.")
        print("   Puertos disponibles:")
        for dev, desc in listar_puertos():
            print(f"     {dev:28} {desc}")
        return None
    print(f"{OK} ESP32 conectado en {esp.port}")
    return esp


# ===========================================================================
#  1. Los cuatro dígitos
# ===========================================================================
def test_digitos(esp: Esp32Serial) -> bool:
    print("\n── PRUEBA 1: los cuatro dígitos ─────────────────────────────")
    print("   Se encenderá SOLO un dígito a la vez, con todos los segmentos.")
    print("   Observa el display: debe iluminarse el dígito 1, luego el 2, el 3 y el 4.")
    for n in range(4):
        esp._enviar(f"T{n}")
        print(f"   → dígito {n + 1} encendido (espera 1.2 s)")
        time.sleep(1.2)
    esp._enviar("X")
    resp = input("   ¿Se encendieron los 4 dígitos en orden? [s/n]: ").strip().lower()
    ok = resp.startswith("s")
    print(f"   {OK if ok else NO} Prueba de dígitos: {'PASA' if ok else 'FALLA'}")
    return ok


# ===========================================================================
#  2. Recorrido normal
# ===========================================================================
def test_recorrido(esp: Esp32Serial) -> bool:
    print("\n── PRUEBA 2: recorrido normal ───────────────────────────────")
    print("   El segmento D debe avanzar de izquierda a derecha y repetir.")
    esp._enviar("R")
    esp.set_velocidad(150)
    print("   Mirando el display durante 8 segundos…")
    time.sleep(8)
    resp = input("   ¿El recorrido avanza 1→2→3→4 y vuelve a empezar? [s/n]: ").strip().lower()
    ok = resp.startswith("s")
    print(f"   {OK if ok else NO} Recorrido: {'PASA' if ok else 'FALLA'}")
    return ok


# ===========================================================================
#  3. Animación D -> D+G -> D+G+A
# ===========================================================================
def test_subida(esp: Esp32Serial) -> bool:
    print("\n── PRUEBA 3: animación de bajo (barra que sube por los dígitos) ──")
    print("   Se enviarán 4 golpes de bajo, uno cada 1.5 s.")
    print("   Debe verse una barra CRECIENDO de izquierda a derecha:")
    print("     DIG1 = D  →  DIG1+DIG2 = D / D+G  →  DIG1..DIG3 = D / D+G / D+G+A")
    print("   y el DIG4 permanece apagado.")
    esp._enviar("R")
    esp.set_velocidad(400)      # recorrido lento para verlo bien
    time.sleep(0.5)
    for _ in range(4):
        esp.enviar_bajo()
        print("   → bajo enviado")
        time.sleep(1.5)
    esp.set_velocidad(config.PASO_MS)
    resp = input("   ¿La barra creció de izquierda a derecha (D → D+G → D+G+A)? [s/n]: ").strip().lower()
    ok = resp.startswith("s")
    print(f"   {OK if ok else NO} Subida: {'PASA' if ok else 'FALLA'}")
    return ok


# ===========================================================================
#  4. Comunicación USB
# ===========================================================================
def test_serial(esp: Esp32Serial) -> bool:
    print("\n── PRUEBA 4: comunicación USB ───────────────────────────────")
    ok = True

    print("   • enviando '?' y esperando respuesta…")
    resp = esp.pedir_estado()
    if resp and resp.startswith("OK"):
        print(f"     {OK} respuesta: '{resp}'")
    else:
        print(f"     {NO} sin respuesta válida (recibido: {resp!r})")
        ok = False

    print("   • enviando 'S300' (velocidad)…")
    esp._enviar("S300")
    time.sleep(0.2)
    resp = esp.leer_linea()
    if resp and "OK S 300" in resp:
        print(f"     {OK} respuesta: '{resp}'")
    else:
        print(f"     {NO} respuesta inesperada: {resp!r}")
        ok = False

    print("   • enviando 'R' (reset)…")
    esp._enviar("R")
    time.sleep(0.2)
    resp = esp.leer_linea()
    if resp and "OK R" in resp:
        print(f"     {OK} respuesta: '{resp}'")
    else:
        print(f"     {NO} respuesta inesperada: {resp!r}")
        ok = False

    esp.set_velocidad(config.PASO_MS)
    print(f"   {OK if ok else NO} Comunicación serie: {'PASA' if ok else 'FALLA'}")
    return ok


# ===========================================================================
#  5. Detección de bajos (offline)
# ===========================================================================
def test_deteccion(ruta: str) -> bool:
    print("\n── PRUEBA 5: detección de bajos (offline) ───────────────────")
    if not os.path.isfile(ruta):
        print(f"   {NO} No existe el archivo: {ruta}")
        return False

    import soundfile as sf
    data, sr = sf.read(ruta, dtype="float32", always_2d=True)
    mono = data.mean(axis=1)

    det = BassDetector(sr, fmin=config.BASS_FMIN, fmax=config.BASS_FMAX,
                       fft_size=config.FFT_SIZE, sensibilidad=config.SENSIBILIDAD,
                       min_gap_ms=config.MIN_GAP_MS, historial_ms=config.HISTORIAL_MS)

    print(f"   Analizando {os.path.basename(ruta)} ({len(mono)/sr:.1f} s, {sr} Hz)…")
    t0 = time.time()
    golpes = 0
    instantes: list[float] = []
    bloque = config.BLOCK_SIZE
    for i in range(0, len(mono) - bloque, bloque):
        if det.process(mono[i:i + bloque]):
            golpes += 1
            instantes.append(i / sr)
    dt = time.time() - t0
    bpm = (60.0 / (np.median(np.diff(instantes)) if len(instantes) > 2 else 0.5))

    print(f"   {OK} {golpes} golpes detectados en {dt:.1f} s de análisis "
          f"({len(mono)/sr:.1f} s de audio → {dt/(len(mono)/sr)*100:.0f} % del tiempo real)")
    if instantes:
        print(f"   primeros instantes: {', '.join(f'{t:.2f}s' for t in instantes[:8])}")
        print(f"   intervalo medio ≈ {bpm:.0f} golpes/min")
    ok = golpes > 0
    print(f"   {OK if ok else NO} Detección: {'PASA' if ok else 'FALLA (prueba con --sensibilidad menor)'}")
    return ok


# ===========================================================================
#  5b. Detección simulada (sin archivo)
# ===========================================================================
def test_simulado() -> bool:
    print("\n── PRUEBA 5b: detección simulada ─────────────────────────────")
    sr = 44100
    dur = 6.0
    n = int(sr * dur)
    t = np.arange(n) / sr
    x = 0.02 * np.random.randn(n).astype(np.float32)          # ruido de fondo
    x += 0.15 * np.sin(2 * np.pi * 440 * t)                    # melodía (agudo)
    # golpes de bajo (60 Hz) cada 0.5 s
    esperados = 0
    for k in range(int(dur / 0.5)):
        ini = int(k * 0.5 * sr)
        fin = min(n, ini + int(0.12 * sr))
        env = np.hanning(fin - ini)
        x[ini:fin] += (0.9 * env * np.sin(2 * np.pi * 60 * (t[ini:fin]))).astype(np.float32)
        esperados += 1

    det = BassDetector(sr, fmin=config.BASS_FMIN, fmax=config.BASS_FMAX,
                       fft_size=config.FFT_SIZE, sensibilidad=config.SENSIBILIDAD)
    golpes = 0
    for i in range(0, n - config.BLOCK_SIZE, config.BLOCK_SIZE):
        if det.process(x[i:i + config.BLOCK_SIZE]):
            golpes += 1

    print(f"   golpes esperados ≈ {esperados}   ·   detectados: {golpes}")
    ok = golpes >= esperados * 0.6
    print(f"   {OK if ok else NO} Detección simulada: {'PASA' if ok else 'FALLA'}")
    return ok


# ===========================================================================
#  7. Ráfaga de golpes
# ===========================================================================
def test_rafaga(esp: Esp32Serial) -> bool:
    print("\n── PRUEBA 7: varios golpes seguidos ──────────────────────────")
    print("   Se enviarán 12 golpes de bajo lo más rápido posible.")
    print("   El display NO debe bloquearse ni quedarse colgado.")
    esp._enviar("R")
    time.sleep(0.3)
    for _ in range(12):
        esp.enviar_bajo()
        time.sleep(0.03)          # 30 ms entre golpes
    time.sleep(3)
    resp = esp.pedir_estado()
    ok = bool(resp and resp.startswith("OK"))
    print(f"   respuesta tras la ráfaga: {resp!r}")
    resp_u = input("   ¿El display siguió funcionando (no se colgó)? [s/n]: ").strip().lower()
    ok = ok and resp_u.startswith("s")
    print(f"   {OK if ok else NO} Ráfaga: {'PASA' if ok else 'FALLA'}")
    return ok


# ===========================================================================
#  6. Sincronización
# ===========================================================================
def test_sincronizacion(ruta: str, esp: Esp32Serial) -> bool:
    print("\n── PRUEBA 6: sincronización con la canción ───────────────────")
    if not os.path.isfile(ruta):
        print(f"   {NO} No existe el archivo: {ruta}")
        return False

    from audio_player import AudioPlayer
    player = AudioPlayer(ruta, blocksize=config.BLOCK_SIZE)
    det = BassDetector(player.sr, fmin=config.BASS_FMIN, fmax=config.BASS_FMAX,
                       fft_size=config.FFT_SIZE, sensibilidad=config.SENSIBILIDAD)
    print(f"   Reproduciendo {os.path.basename(ruta)}… mira el display.")
    esp._enviar("R")
    player.play()
    golpes = 0
    try:
        while not player.is_finished:
            b = player.get_block(timeout=0)
            if b is None:
                time.sleep(0.002)
                continue
            if det.process(b):
                golpes += 1
                esp.enviar_bajo()
    finally:
        player.close()
    print(f"   {golpes} golpes enviados al ESP32.")
    resp = input("   ¿El display reaccionó a los golpes de la canción? [s/n]: ").strip().lower()
    ok = resp.startswith("s")
    print(f"   {OK if ok else NO} Sincronización: {'PASA' if ok else 'FALLA'}")
    return ok


# ===========================================================================
#  MAIN
# ===========================================================================
def parse_args():
    p = argparse.ArgumentParser(description="Pruebas del visualizador musical")
    p.add_argument("--puerto", help="puerto serie (por defecto: autodetectar)")
    p.add_argument("--todas", action="store_true")
    p.add_argument("--serial", action="store_true")
    p.add_argument("--digitos", action="store_true")
    p.add_argument("--recorrido", action="store_true")
    p.add_argument("--subida", action="store_true")
    p.add_argument("--rafaga", action="store_true")
    p.add_argument("--simulado", action="store_true")
    p.add_argument("--deteccion", metavar="ARCHIVO")
    p.add_argument("--sincronizacion", metavar="ARCHIVO")
    p.add_argument("--lista-puertos", action="store_true")
    return p.parse_args()


def main() -> int:
    a = parse_args()

    if a.lista_puertos:
        for dev, desc in listar_puertos():
            print(f"  {dev:28} {desc}")
        print(f"\nAutodetectado: {autodetectar_puerto() or '(ninguno)'}")
        return 0

    resultados: list[tuple[str, bool]] = []

    # --- pruebas sin hardware ---
    if a.simulado or a.todas:
        resultados.append(("Detección simulada", test_simulado()))
    if a.deteccion:
        resultados.append(("Detección offline", test_deteccion(a.deteccion)))

    # --- pruebas con hardware ---
    necesita_hw = a.todas or a.serial or a.digitos or a.recorrido or a.subida or a.rafaga
    if necesita_hw:
        esp = _conectar(a.puerto)
        if esp is None:
            print(f"\n{NO} Las pruebas de hardware no se pueden ejecutar sin el ESP32.")
            return 2
        try:
            if a.serial or a.todas:
                resultados.append(("Comunicación USB", test_serial(esp)))
            if a.digitos or a.todas:
                resultados.append(("Los 4 dígitos", test_digitos(esp)))
            if a.recorrido or a.todas:
                resultados.append(("Recorrido normal", test_recorrido(esp)))
            if a.subida or a.todas:
                resultados.append(("Animación de subida", test_subida(esp)))
            if a.rafaga or a.todas:
                resultados.append(("Ráfaga de golpes", test_rafaga(esp)))
            if a.sincronizacion:
                resultados.append(("Sincronización", test_sincronizacion(a.sincronizacion, esp)))
        finally:
            esp.close()

    # --- resumen ---
    if not resultados:
        print("Nada que probar. Usa --todas o alguna opción concreta (--help).")
        return 1

    print("\n══ RESUMEN ═══════════════════════════════════════════════════")
    for nombre, ok in resultados:
        print(f"  {OK if ok else NO}  {nombre}")
    total = len(resultados)
    pasan = sum(1 for _, ok in resultados if ok)
    print(f"\n  {pasan}/{total} pruebas pasaron.")
    return 0 if pasan == total else 1


if __name__ == "__main__":
    sys.exit(main())
