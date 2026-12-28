"""
esp32_serial.py — Comunicación serie con el ESP32 (visualizador musical).

Protocolo (idéntico al del firmware `visualizador_5641as.ino`):

    Enviado al ESP32            Significado
    --------------------------  --------------------------------------------
    "B\\n"                       golpe de bajo -> animación ascendente
    "S<ms>\\n"                   velocidad del recorrido (ms por paso)
    "R\\n"                       reset
    "?\\n"                       pedir estado

    Respuesta del ESP32
    --------------------------  --------------------------------------------
    "READY ...\\n"               al arrancar
    "OK S <ms>\\n"               tras S<ms>
    "OK R\\n"                    tras R
    "OK <digito> <ms>\\n"        tras ?
    "ERR\\n"                     comando desconocido

La escritura se hace con flush inmediato para mantener la latencia baja.
"""

from __future__ import annotations

import time

import serial
from serial.tools import list_ports

# Palabras que suelen aparecer en los chips USB-serie de las placas ESP32
_CLAVES = ("usbserial", "usbmodem", "cp210", "ch340", "ch910", "ftdi", "silicon labs")


def autodetectar_puerto() -> str | None:
    """Devuelve el primer puerto que parece un ESP32, o None."""
    candidatos: list[str] = []
    for p in list_ports.comports():
        texto = f"{p.device} {p.description or ''}".lower()
        if any(k in texto for k in _CLAVES):
            candidatos.append(p.device)
    return candidatos[0] if candidatos else None


def listar_puertos() -> list[tuple[str, str]]:
    """Lista (dispositivo, descripción) de todos los puertos serie."""
    return [(p.device, p.description or "") for p in list_ports.comports()]


class Esp32Serial:
    """Conexión serie con el ESP32, con reconexión automática."""

    def __init__(self, port: str | None = None, baud: int = 115200,
                 timeout: float = 0.05) -> None:
        self.port = port or autodetectar_puerto()
        self.baud = baud
        self.timeout = timeout
        self._ser: serial.Serial | None = None
        self.contador_bajos = 0

    # ------------------------------------------------------------- conexión
    def conectar(self) -> bool:
        """Abre el puerto. Devuelve True si lo consiguió."""
        if self._ser is not None and self._ser.is_open:
            return True
        if not self.port:
            self.port = autodetectar_puerto()
        if not self.port:
            return False
        try:
            self._ser = serial.Serial(
                self.port, self.baud, timeout=self.timeout, write_timeout=0.2
            )
            # El ESP32 se reinicia al abrir el puerto: esperamos a que arranque
            time.sleep(1.8)
            self._drenar()
            return True
        except (serial.SerialException, OSError):
            self._ser = None
            return False

    def desconectar(self) -> None:
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None

    @property
    def conectado(self) -> bool:
        return self._ser is not None and self._ser.is_open

    # ------------------------------------------------------------ comandos
    def _enviar(self, linea: str) -> bool:
        if not self.conectado:
            return False
        try:
            self._ser.write((linea + "\n").encode("ascii"))
            self._ser.flush()          # envía YA (latencia mínima)
            return True
        except (serial.SerialException, OSError):
            self.desconectar()
            return False

    def enviar_bajo(self) -> bool:
        """Avisa al ESP32 de un golpe de bajo."""
        ok = self._enviar("B")
        if ok:
            self.contador_bajos += 1
        return ok

    def set_velocidad(self, ms: int) -> bool:
        """Ajusta la velocidad del recorrido (ms por paso)."""
        return self._enviar(f"S{int(ms)}")

    def set_escalera(self, ms: int) -> bool:
        """Ajusta la velocidad de la escalera de bajos (ms por etapa).

        El firmware reparte las 4 etapas como {ms, ms, ms, ms*3/2}.
        """
        return self._enviar(f"A{int(ms)}")

    def reset(self) -> bool:
        return self._enviar("R")

    def pedir_estado(self) -> str | None:
        if not self._enviar("?"):
            return None
        return self.leer_linea()

    # --------------------------------------------------------------- lectura
    def _drenar(self) -> None:
        if not self.conectado:
            return
        try:
            self._ser.reset_input_buffer()
        except Exception:
            pass

    def leer_linea(self, timeout: float = 0.3) -> str | None:
        """Lee una línea de respuesta del ESP32 (o None)."""
        if not self.conectado:
            return None
        t0 = time.time()
        acumulado = b""
        while time.time() - t0 < timeout:
            try:
                n = self._ser.in_waiting
                if n:
                    acumulado += self._ser.read(n)
                    if b"\n" in acumulado:
                        return acumulado.decode("ascii", "replace").strip()
                else:
                    time.sleep(0.01)
            except (serial.SerialException, OSError):
                self.desconectar()
                return None
        return acumulado.decode("ascii", "replace").strip() or None

    def close(self) -> None:
        self.desconectar()
