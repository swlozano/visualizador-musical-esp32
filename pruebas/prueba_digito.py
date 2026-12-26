#!/usr/bin/env python3
"""
prueba_digito.py — Diagnóstico de UN dígito del display 5641AS.

Enciende un solo dígito (con todos los segmentos a-g) y lo mantiene fijo
para que puedas medir con el multímetro.

    python pruebas/prueba_digito.py 2              # enciende DIG2, 30 s
    python pruebas/prueba_digito.py 2 --segundos 60
    python pruebas/prueba_digito.py 3 --puerto /dev/cu.usbserial-0001
"""

from __future__ import annotations

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "python"))

from esp32_serial import Esp32Serial  # noqa: E402

# Datos de cada dígito: GPIO del ESP32, transistor y pin del display
INFO = {
    1: ("GPIO 13", "Q1", "pin 12"),
    2: ("GPIO 14", "Q2", "pin 9"),
    3: ("GPIO 27", "Q3", "pin 8"),
    4: ("GPIO 26", "Q4", "pin 6"),
}


def main() -> int:
    ap = argparse.ArgumentParser(description="Enciende un dígito para diagnosticar")
    ap.add_argument("digito", type=int, choices=[1, 2, 3, 4], help="dígito 1..4")
    ap.add_argument("--segundos", type=int, default=30, help="cuánto mantenerlo (s)")
    ap.add_argument("--puerto", help="puerto serie (por defecto: autodetectar)")
    a = ap.parse_args()

    gpio, trans, pin = INFO[a.digito]

    esp = Esp32Serial(a.puerto)
    if not esp.conectar():
        print("✗ No se pudo conectar al ESP32.")
        return 2

    n = a.digito - 1                     # el firmware usa 0..3
    esp._enviar(f"T{n}")                 # modo test: solo este dígito, a-g

    print(f"""
┌──────────────────────────────────────────────────────────────┐
│  DÍGITO {a.digito}  encendido con TODOS los segmentos          │
│  Se mantendrá así {a.segundos:>3} segundos.                        │
└──────────────────────────────────────────────────────────────┘

  MIRA EL DISPLAY: se debe ver el dígito {a.digito} como un "8"
  (menos el punto decimal). Los demás dígitos deben estar apagados.

  SI NO ENCIENDE, mide con el multímetro:

    1) {gpio}  (ESP32)                →  debe dar  ~3.3 V
    2) Base de {trans}  (tras el 1 kΩ) →  debe dar  ~0.7 V
    3) Colector de {trans} = {pin} del display
                                      →  debe caer a  ~0.2 V
    4) Emisor de {trans} → GND         →  0 V

  Si (1) da 3.3 V pero (3) NO baja a ~0.2 V:
      → el transistor {trans} está mal, invertido, o sin la resistencia de base.

  PRUEBA DEL CABLE: puentea {pin} del display directo a GND.
      → si el dígito {a.digito} enciende, el display está bien y el
        culpable es el transistor.
""")

    try:
        for s in range(a.segundos, 0, -1):
            if s % 5 == 0:
                print(f"  … quedan {s} s")
            time.sleep(1)
    except KeyboardInterrupt:
        pass

    esp._enviar("X")
    esp._enviar("R")
    esp.close()
    print("\n  Listo. Vuelto al modo normal.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
