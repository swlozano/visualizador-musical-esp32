"""
main.py — Visualizador musical ESP32 + 5641AS.

Uso rápido
----------
    python main.py cancion.mp3                 # reproduce y anima
    python main.py cancion.wav --gui           # con interfaz gráfica
    python main.py --lista-puertos             # ver puertos serie
    python main.py cancion.mp3 --sin-esp32     # solo detección (pruebas)

La reproducción ocurre en un hilo de sounddevice; el análisis y el envío
al ESP32 se hacen en el bucle principal, sin bloquear nunca el audio.
"""

from __future__ import annotations

import argparse
import os
import sys
import time

import config
from audio_analyzer import BassDetector
from audio_player import AudioPlayer
from esp32_serial import Esp32Serial, autodetectar_puerto, listar_puertos


# ===========================================================================
#  MOTOR  (une reproductor + analizador + serie)
# ===========================================================================
class Motor:
    def __init__(self, ruta: str, puerto: str | None = None,
                 sensibilidad: float = config.SENSIBILIDAD,
                 velocidad: int = config.PASO_MS,
                 escalera: int = config.ESCALERA_MS,
                 usar_esp32: bool = True) -> None:
        self._velocidad = int(velocidad)
        self._escalera = int(escalera)
        self.player = AudioPlayer(ruta, blocksize=config.BLOCK_SIZE)
        self.detector = BassDetector(
            self.player.sr,
            fmin=config.BASS_FMIN,
            fmax=config.BASS_FMAX,
            fft_size=config.FFT_SIZE,
            sensibilidad=sensibilidad,
            min_gap_ms=config.MIN_GAP_MS,
            historial_ms=config.HISTORIAL_MS,
            umbral_silencio=config.UMBRAL_SILENCIO,
        )

        self.esp: Esp32Serial | None = None
        if usar_esp32:
            self.esp = Esp32Serial(puerto, baud=config.SERIAL_BAUD)

        self.bajos = 0
        self.ultimo_bajo_t = 0.0
        self.ultimo_ratio = 0.0

    # ----------------------------------------------------------------------
    def conectar_esp32(self) -> bool:
        if self.esp is None:
            return False
        if self.esp.conectar():
            self.esp.set_velocidad(self.velocidad)
            self.esp.set_escalera(self.escalera)
            return True
        return False

    @property
    def velocidad(self) -> int:
        return self._velocidad

    @velocidad.setter
    def velocidad(self, ms: int) -> None:
        self._velocidad = int(ms)
        if self.esp and self.esp.conectado:
            self.esp.set_velocidad(self._velocidad)

    @property
    def escalera(self) -> int:
        return self._escalera

    @escalera.setter
    def escalera(self, ms: int) -> None:
        self._escalera = int(ms)
        if self.esp and self.esp.conectado:
            self.esp.set_escalera(self._escalera)

    # ----------------------------------------------------------------------
    def iniciar(self) -> None:
        self.detector.reset()
        self.bajos = 0
        self.player.play()

    def paso(self) -> None:
        """Procesa todo el audio pendiente. No bloquea."""
        n = 0
        while True:
            bloque = self.player.get_block(timeout=0)
            if bloque is None:
                break
            if self.detector.process(bloque):
                self.bajos += 1
                self.ultimo_bajo_t = time.time()
                self.ultimo_ratio = self.detector.last_ratio
                if self.esp and self.esp.conectado:
                    self.esp.enviar_bajo()
                if config.VERBOSE:
                    print(f"  ♪ bajo #{self.bajos}  (x{self.detector.last_ratio:.1f})")
            n += 1
            if n > 64:            # no acaparar el bucle
                break

    def terminar(self) -> None:
        self.player.close()
        if self.esp:
            self.esp.close()

    @property
    def terminado(self) -> bool:
        return self.player.is_finished


# ===========================================================================
#  MODO CONSOLA
# ===========================================================================
def run_cli(motor: Motor) -> int:
    print(f"▶  Reproduciendo: {os.path.basename(motor.player.path)}")
    print(f"   Duración: {motor.player.duration:.1f} s   ({motor.player.sr} Hz)")
    if motor.esp:
        if motor.esp.conectado:
            print(f"   ESP32: conectado en {motor.esp.port}")
        else:
            print("   ESP32: ⚠ no conectado (solo se mostrará la detección)")
    print("   Ctrl+C para salir.\n")

    motor.iniciar()
    try:
        while not motor.terminado:
            motor.paso()
            time.sleep(0.002)
    except KeyboardInterrupt:
        print("\n⏹  Detenido por el usuario.")
    finally:
        motor.terminar()

    print(f"\n✔  Fin. Bajos detectados: {motor.bajos}")
    return 0


# ===========================================================================
#  MODO GRÁFICO (Tkinter)
# ===========================================================================
def run_gui(motor_inicial: Motor | None) -> int:
    import tkinter as tk
    from tkinter import filedialog, messagebox

    root = tk.Tk()
    root.title("Visualizador musical · ESP32 + 5641AS")
    root.geometry("520x420")
    root.configure(bg="#0f172a")

    estado = {"motor": motor_inicial}

    # --- cabecera -----------------------------------------------------------
    tk.Label(root, text="🎵 Visualizador musical", bg="#0f172a", fg="#e2e8f0",
             font=("Helvetica", 18, "bold")).pack(pady=(14, 2))
    lbl_cancion = tk.Label(root, text="(ninguna canción)", bg="#0f172a",
                           fg="#94a3b8", font=("Helvetica", 11))
    lbl_cancion.pack()

    lbl_estado = tk.Label(root, text="ESP32: desconectado", bg="#0f172a",
                          fg="#f87171", font=("Helvetica", 11, "bold"))
    lbl_estado.pack(pady=(6, 10))

    # --- indicador de bajo --------------------------------------------------
    canvas = tk.Canvas(root, width=120, height=120, bg="#0f172a",
                       highlightthickness=0)
    canvas.pack()
    circulo = canvas.create_oval(20, 20, 100, 100, fill="#1e293b",
                                 outline="#334155", width=3)

    # --- controles ----------------------------------------------------------
    frame = tk.Frame(root, bg="#0f172a")
    frame.pack(pady=10)

    def elegir():
        ruta = filedialog.askopenfilename(
            title="Elegir canción",
            filetypes=[("Audio", "*.mp3 *.wav *.flac *.ogg"), ("Todos", "*.*")],
        )
        if not ruta:
            return
        _cargar(ruta)

    def _cargar(ruta: str):
        m = estado.get("motor")
        if m:
            m.terminar()
        try:
            estado["motor"] = Motor(
                ruta,
                puerto=puerto.get(),
                sensibilidad=var_sens.get(),
                velocidad=int(var_vel.get()),
                usar_esp32=True,
            )
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Error", f"No se pudo abrir el audio:\n{e}")
            return
        lbl_cancion.config(text=os.path.basename(ruta))
        estado["motor"].conectar_esp32()
        _refrescar_estado()
        estado["motor"].iniciar()

    def play_pause():
        m = estado.get("motor")
        if not m:
            elegir()
            return
        if m.terminado:
            m.player.stop()
            m.iniciar()
        else:
            m.player.toggle_pause()

    def stop():
        m = estado.get("motor")
        if m:
            m.player.stop()
            m.detector.reset()

    def conectar():
        m = estado.get("motor")
        if not m:
            return
        if m.esp and m.esp.conectado:
            m.esp.desconectar()
        else:
            m.conectar_esp32()
        _refrescar_estado()

    def _refrescar_estado():
        m = estado.get("motor")
        if m and m.esp and m.esp.conectado:
            lbl_estado.config(text=f"ESP32: conectado en {m.esp.port}", fg="#4ade80")
        else:
            lbl_estado.config(text="ESP32: desconectado", fg="#f87171")

    tk.Button(frame, text="Abrir canción", width=13, command=elegir).grid(row=0, column=0, padx=4, pady=4)
    tk.Button(frame, text="▶ / ⏸", width=8, command=play_pause).grid(row=0, column=1, padx=4)
    tk.Button(frame, text="⏹ Stop", width=8, command=stop).grid(row=0, column=2, padx=4)
    tk.Button(frame, text="ESP32", width=8, command=conectar).grid(row=0, column=3, padx=4)

    puerto = tk.StringVar(value=(motor_inicial.esp.port if motor_inicial and motor_inicial.esp else "") or "")
    var_sens = tk.DoubleVar(value=config.SENSIBILIDAD)
    var_vel = tk.IntVar(value=config.PASO_MS)

    def sliders():
        m = estado.get("motor")
        if m:
            m.detector.sens = var_sens.get()
            m.velocidad = int(var_vel.get())

    f2 = tk.Frame(root, bg="#0f172a")
    f2.pack(pady=6)
    tk.Label(f2, text="Sensibilidad", bg="#0f172a", fg="#cbd5e1").grid(row=0, column=0, sticky="w")
    tk.Scale(f2, from_=1.05, to=4.0, resolution=0.05, orient="horizontal",
             variable=var_sens, length=220, bg="#0f172a", fg="#cbd5e1",
             highlightthickness=0, command=lambda _=None: sliders()).grid(row=0, column=1)
    tk.Label(f2, text="Velocidad (ms)", bg="#0f172a", fg="#cbd5e1").grid(row=1, column=0, sticky="w")
    tk.Scale(f2, from_=config.PASO_MS_MIN, to=config.PASO_MS_MAX, orient="horizontal",
             variable=var_vel, length=220, bg="#0f172a", fg="#cbd5e1",
             highlightthickness=0, command=lambda _=None: sliders()).grid(row=1, column=1)

    # --- bucle de la interfaz ----------------------------------------------
    def tick():
        m = estado.get("motor")
        if m:
            m.paso()
            # parpadeo del indicador si hubo un bajo reciente
            reciente = (time.time() - m.ultimo_bajo_t) < 0.12
            canvas.itemconfig(circulo, fill="#4ade80" if reciente else "#1e293b",
                              outline="#22c55e" if reciente else "#334155")
            if m.terminado:
                _refrescar_estado()
        root.after(15, tick)

    if motor_inicial:
        _refrescar_estado()
        motor_inicial.iniciar()
    tick()

    try:
        root.mainloop()
    finally:
        m = estado.get("motor")
        if m:
            m.terminar()
    return 0


# ===========================================================================
#  ARGUMENTOS
# ===========================================================================
def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Visualizador musical ESP32 + 5641AS")
    p.add_argument("cancion", nargs="?", help="archivo de audio (mp3/wav/flac/ogg)")
    p.add_argument("--puerto", help="puerto serie (por defecto: autodetectar)")
    p.add_argument("--sensibilidad", type=float, default=config.SENSIBILIDAD,
                   help="umbral de detección (mayor = menos sensible)")
    p.add_argument("--velocidad", type=int, default=config.PASO_MS,
                   help="ms por paso del recorrido de dígitos (menor = más rápido)")
    p.add_argument("--escalera", type=int, default=config.ESCALERA_MS,
                   help="ms por etapa de la escalera de bajos (menor = más rápida)")
    p.add_argument("--gui", action="store_true", help="abrir interfaz gráfica")
    p.add_argument("--sin-esp32", action="store_true", help="no usar el ESP32")
    p.add_argument("--lista-puertos", action="store_true", help="listar puertos serie")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)

    if args.lista_puertos:
        print("Puertos serie disponibles:")
        for dev, desc in listar_puertos():
            print(f"  {dev:30} {desc}")
        auto = autodetectar_puerto()
        print(f"\nAutodetectado: {auto or '(ninguno)'}")
        return 0

    motor = None
    if args.cancion:
        if not os.path.isfile(args.cancion):
            print(f"✗ No existe el archivo: {args.cancion}")
            return 1
        motor = Motor(
            args.cancion,
            puerto=args.puerto,
            sensibilidad=args.sensibilidad,
            velocidad=args.velocidad,
            escalera=args.escalera,
            usar_esp32=not args.sin_esp32,
        )
        motor.conectar_esp32()
    elif not args.gui:
        print("Uso: python main.py <cancion> [--gui] [--lista-puertos]")
        return 1

    if args.gui:
        try:
            return run_gui(motor)
        except ImportError as e:
            print(f"⚠  No se pudo abrir la interfaz gráfica ({e}).")
            print("   En macOS instálala con:  brew install python-tk")
            if motor is None:
                return 1
            print("   Continuando en modo consola...\n")
    return run_cli(motor)


if __name__ == "__main__":
    sys.exit(main())
