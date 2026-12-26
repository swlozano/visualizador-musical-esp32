"""
audio_player.py — Reproducción de audio no bloqueante con análisis en paralelo.

Usa:
  * soundfile  -> lee el archivo (WAV, FLAC, OGG; y MP3 si libsndfile lo soporta)
  * sounddevice -> reproduce en streaming por la tarjeta de sonido

El callback de sounddevice hace dos cosas:
  1. entrega las muestras a la salida de audio,
  2. publica el mismo bloque (mezclado a mono) en una cola para que el
     analizador lo procese en OTRO hilo, sin bloquear el audio.

Así la reproducción nunca se corta aunque la FFT tarde.
"""

from __future__ import annotations

import queue
import threading

import numpy as np
import sounddevice as sd
import soundfile as sf


class AudioPlayer:
    """Reproductor de un archivo de audio con salida de bloques mono."""

    def __init__(self, path: str, blocksize: int = 1024, queue_max: int = 256) -> None:
        self.path = path
        # always_2d=True -> siempre (frames, canales)
        self.data, self.sr = sf.read(path, dtype="float32", always_2d=True)
        self.channels = int(self.data.shape[1])
        self.total_frames = int(self.data.shape[0])
        self.duration = self.total_frames / self.sr

        self.blocksize = int(blocksize)
        self._queue: "queue.Queue[np.ndarray]" = queue.Queue(maxsize=queue_max)

        self._pos = 0
        self._paused = False
        self._lock = threading.Lock()
        self._stream: sd.OutputStream | None = None
        self._finished = threading.Event()

    # ------------------------------------------------------------------ audio
    def _callback(self, outdata, frames, time_info, status):  # noqa: ANN001
        detener = False
        with self._lock:
            if self._paused:
                outdata.fill(0.0)
                return

            restante = self.total_frames - self._pos
            if restante <= 0:
                outdata.fill(0.0)
                detener = True
                n = 0
            else:
                n = min(frames, restante)
                trozo = self.data[self._pos : self._pos + n]
                outdata[:n] = trozo
                if n < frames:
                    outdata[n:].fill(0.0)
                    detener = True
                self._pos += n
                # Mezcla a mono para el análisis (copia, fuera del búfer de audio)
                mono = trozo.mean(axis=1).astype(np.float32, copy=True)

        if n > 0:
            self._publicar(mono)

        if detener:
            raise sd.CallbackStop()

    def _publicar(self, bloque: np.ndarray) -> None:
        """Publica un bloque mono en la cola, descartando lo viejo si está llena."""
        try:
            self._queue.put_nowait(bloque)
        except queue.Full:
            try:
                self._queue.get_nowait()          # tira el más antiguo
                self._queue.put_nowait(bloque)
            except queue.Empty:
                pass

    # ---------------------------------------------------------------- control
    def play(self) -> None:
        if self._stream is not None:
            return
        self._finished.clear()
        self._stream = sd.OutputStream(
            samplerate=self.sr,
            channels=self.channels,
            blocksize=self.blocksize,
            dtype="float32",
            callback=self._callback,
            finished_callback=self._on_finished,
        )
        self._stream.start()

    def _on_finished(self) -> None:
        self._finished.set()

    def pause(self) -> None:
        with self._lock:
            self._paused = True

    def resume(self) -> None:
        with self._lock:
            self._paused = False

    def toggle_pause(self) -> None:
        with self._lock:
            self._paused = not self._paused

    def stop(self) -> None:
        stream = self._stream
        self._stream = None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass
        with self._lock:
            self._pos = 0
            self._paused = False
        self._drenar()

    def _drenar(self) -> None:
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break

    # ------------------------------------------------------------------ estado
    @property
    def is_paused(self) -> bool:
        return self._paused

    @property
    def is_finished(self) -> bool:
        return self._finished.is_set()

    @property
    def position(self) -> float:
        with self._lock:
            return self._pos / self.sr

    def get_block(self, timeout: float = 0.1) -> np.ndarray | None:
        """Devuelve el siguiente bloque mono para analizar, o None si no hay."""
        try:
            return self._queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def close(self) -> None:
        self.stop()
