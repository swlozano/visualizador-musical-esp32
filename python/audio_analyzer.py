"""
audio_analyzer.py — Detección de golpes de bajo mediante análisis espectral (FFT).

Método
------
1. Se enventanan los bloques de audio con una ventana de Hann.
2. Se calcula la FFT y se mide la energía en la banda de graves (40–150 Hz).
3. Se compara con una media móvil de la propia energía (umbral adaptativo),
   de modo que el detector se adapta al nivel de la canción.
4. Cuando la energía supera  media_movil × sensibilidad  y ha pasado el tiempo
   mínimo desde el último golpe, se declara un golpe de bajo.

Este enfoque (umbral adaptativo + tiempo refractario) es robusto frente a
canciones con volúmenes muy distintos y evita las falsas detecciones.
"""

from __future__ import annotations

import numpy as np


class BassDetector:
    """Detector de golpes de bajo en tiempo real."""

    def __init__(
        self,
        samplerate: int,
        fmin: float = 40.0,
        fmax: float = 150.0,
        fft_size: int = 2048,
        sensibilidad: float = 1.6,
        min_gap_ms: float = 90.0,
        historial_ms: float = 800.0,
        umbral_silencio: float = 0.004,
    ) -> None:
        self.sr = float(samplerate)
        self.fmin = float(fmin)
        self.fmax = float(fmax)
        self.n = int(fft_size)
        self.sens = float(sensibilidad)
        self.min_gap = float(min_gap_ms) / 1000.0
        self.hist_secs = float(historial_ms) / 1000.0
        self.umbral_silencio = float(umbral_silencio)

        # Ventana y salto (75 % de solapamiento)
        self.window = np.hanning(self.n).astype(np.float32)
        self.hop = max(1, self.n // 4)

        # Bins que caen dentro de la banda de graves
        freqs = np.fft.rfftfreq(self.n, 1.0 / self.sr)
        self.band = (freqs >= self.fmin) & (freqs <= self.fmax)
        if not np.any(self.band):
            raise ValueError(
                f"La banda {self.fmin}-{self.fmax} Hz está vacía. "
                f"Sube FFT_SIZE o revisa la frecuencia de muestreo."
            )

        # Estado interno
        self._buf = np.zeros(0, dtype=np.float32)
        self._hist: list[float] = []
        self._max_hist = max(8, int(self.hist_secs * self.sr / self.hop))
        self._t = 0.0                 # tiempo procesado (s)
        self._last_hit = -1e9         # instante del último golpe (s)

        # Valores para la interfaz gráfica
        self.last_ratio = 0.0         # energía / media móvil del último frame
        self.last_energy = 0.0        # energía absoluta del último frame

    # ----------------------------------------------------------------------
    def process(self, block: np.ndarray) -> bool:
        """Procesa un bloque de audio (mono, float32). Devuelve True si hubo golpe."""
        hit = False
        block = np.asarray(block, dtype=np.float32).reshape(-1)

        self._buf = np.concatenate((self._buf, block))
        while len(self._buf) >= self.n:
            frame = self._buf[: self.n]
            self._buf = self._buf[self.hop :]
            if self._procesar_frame(frame):
                hit = True
        return hit

    # ----------------------------------------------------------------------
    def _procesar_frame(self, frame: np.ndarray) -> bool:
        self._t += self.hop / self.sr

        x = frame * self.window
        spec = np.abs(np.fft.rfft(x))
        # Energía media por bin dentro de la banda de graves
        energy = float(np.sum(spec[self.band] ** 2) / self.band.sum())
        self.last_energy = energy

        # Media móvil ANTES de añadir el frame actual (para no diluir el golpe)
        baseline = float(np.mean(self._hist)) if len(self._hist) >= 4 else 0.0
        self._hist.append(energy)
        if len(self._hist) > self._max_hist:
            self._hist.pop(0)

        # Compuerta de silencio
        if energy < self.umbral_silencio or baseline <= 0.0:
            self.last_ratio = 0.0
            return False

        ratio = energy / baseline
        self.last_ratio = ratio

        # ¿Golpe?  energía muy por encima de la media y respetando el refractario
        if ratio >= self.sens and (self._t - self._last_hit) >= self.min_gap:
            self._last_hit = self._t
            return True
        return False

    # ----------------------------------------------------------------------
    def reset(self) -> None:
        """Reinicia el detector (al empezar una canción nueva)."""
        self._buf = np.zeros(0, dtype=np.float32)
        self._hist.clear()
        self._t = 0.0
        self._last_hit = -1e9
        self.last_ratio = 0.0
        self.last_energy = 0.0
