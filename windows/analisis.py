# -*- coding: utf-8 -*-
"""FFT local y búsqueda de vecinos por similitud espectral."""

import shutil
import subprocess
import wave
from pathlib import Path
import numpy as np

HZ, N, PASO = 16000, 1024, 640
BORDES = np.unique(np.rint(np.geomspace(2, N // 2, 65)).astype(int))
VENTANA = np.hanning(N)


def decodificar(ruta, segundos, hz=HZ, canales=1):
    # Las pistas de ensayo no dependen de ningún códec externo.
    if ruta.suffix.lower() == ".wav" and hz == HZ and canales == 1 and segundos is not None:
        try:
            with wave.open(str(ruta), "rb") as w:
                if (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, HZ):
                    return np.frombuffer(w.readframes(HZ * segundos), dtype="<i2")
        except (wave.Error, EOFError):
            pass
    try:
        from imageio_ffmpeg import get_ffmpeg_exe

        ff = get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        ff = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    args = [
        ff,
        "-nostdin",
        "-loglevel",
        "error",
        "-protocol_whitelist",
        "file,pipe",
        "-i",
        str(Path(ruta).resolve()),
        "-vn",
        *(["-t", str(segundos)] if segundos is not None else []),
        "-ac",
        str(canales),
        "-ar",
        str(hz),
        "-f",
        "s16le",
        "pipe:1",
    ]
    salida = subprocess.run(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=45,
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return np.frombuffer(salida.stdout, dtype="<i2")


def analizar(ruta, completa=True):
    muestras = decodificar(ruta, 1800 if completa else 60)
    if len(muestras) == 0:
        raise ValueError("Pista vacía")
    duracion = round(len(muestras) * 1000 / HZ)
    bloques = np.lib.stride_tricks.sliding_window_view(np.pad(muestras, (0, N)), N)[::PASO]
    bandas = []
    for inicio in range(0, len(bloques), 256):
        ventana = bloques[inicio : inicio + 256] * VENTANA
        fft = np.abs(np.fft.rfft(ventana, axis=1)) / (32768 * N / 4)
        bandas.append(np.maximum.reduceat(fft, BORDES, axis=1)[:, :-1])
    potencia = np.concatenate(bandas)
    # El mismo minuto de referencia tanto para la pista activa como para las demás.
    media = np.sqrt(np.mean(potencia[:1500] ** 2, axis=0))
    vector = media / max(np.linalg.norm(media), 1e-10)
    db = 20 * np.log10(np.maximum(potencia, 1e-6))
    barras = np.clip((db + 72) * 255 / 72, 0, 255).astype(np.uint8)
    return vector, barras, duracion


def sugerir(pistas, favoritos, vectores):
    base = [vectores[p] for p in favoritos if p in vectores and np.any(vectores[p])]
    if not base:
        return []
    centro = np.mean(base, axis=0)
    centro /= max(np.linalg.norm(centro), 1e-10)
    opciones = [
        (p, float(vectores[p] @ centro))
        for p in pistas
        if p not in favoritos and p in vectores and np.any(vectores[p])
    ]
    return sorted(opciones, key=lambda x: -x[1])
