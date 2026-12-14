# -*- coding: utf-8 -*-
"""Pistas de ensayo sintetizadas localmente. No se necesita internet."""

import math
import wave
import sys
from array import array
from pathlib import Path


def ejemplos(carpeta):
    hz = 16000
    rutas = []
    for nombre, bpm, base in [("Órbita", 120, 110), ("Neón", 96, 130.81), ("Eclipse", 105, 98)]:
        ruta = Path(carpeta) / (nombre + ".wav")
        rutas.append(ruta)
        if ruta.exists():
            continue
        beat = round(60 * hz / bpm)
        audio = array("h")
        for i in range(beat * 16):
            n, j = divmod(i, beat)
            t = j / hz
            f = base * 2 ** ((0, -4, -7, -2)[n // 4] / 12)
            u = t % (beat / (2 * hz))
            nota = (2, 3, 4, 4.7568, 3, 2, 4, 3)[(2 * n + 2 * j // beat) % 8]
            s = (
                0.25 * math.sin(math.tau * f * t) * math.exp(-3 * t)
                + 0.21 * math.sin(math.tau * f * nota * u) * math.exp(-10 * u)
                + 0.34
                * math.sin(math.tau * (52 * t + 2 * (1 - math.exp(-35 * t))))
                * math.exp(-15 * t)
            )
            audio.append(int(31000 * s * min(1, u * 500, (beat / 2 / hz - u) * 200)))
        if sys.byteorder != "little":
            audio.byteswap()
        with wave.open(str(ruta), "wb") as wav:
            wav.setparams((1, 2, hz, 0, "NONE", ""))
            wav.writeframes(audio.tobytes() * 4)
    return rutas
