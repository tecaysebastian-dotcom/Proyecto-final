# -*- coding: utf-8 -*-
"""Pruebas automatizadas del detector de BPM (sin parlantes)."""

import tempfile
import unittest
import numpy as np

from windows.bpm import (
    compatibilidad_bpm,
    estimar_bpm_archivo,
    estimar_bpm_desde_muestras,
)
from windows.musica import ejemplos


class TestBPM(unittest.TestCase):
    def test_pulso_sintetico_exacto(self):
        sr = 22050
        duracion = 8
        bpm_objetivo = 128.0
        audio = np.zeros(sr * duracion, dtype=np.float32)
        paso = int(round(60.0 * sr / bpm_objetivo))
        for i in range(0, len(audio) - 200, paso):
            audio[i : i + 200] = 0.9

        estimado = estimar_bpm_desde_muestras(audio, sample_rate=sr)
        self.assertAlmostEqual(estimado, bpm_objetivo, delta=2.0)

    def test_pistas_demo_del_proyecto(self):
        # Órbita = 120 BPM, Neón = 96 BPM, Eclipse = 105 BPM (windows/musica.py)
        esperados = {"Órbita": 120.0, "Neón": 96.0, "Eclipse": 105.0}
        with tempfile.TemporaryDirectory() as tmp:
            for ruta in ejemplos(tmp):
                bpm = estimar_bpm_archivo(ruta)
                objetivo = esperados[ruta.stem]
                self.assertAlmostEqual(
                    bpm,
                    objetivo,
                    delta=3.0,
                    msg=f"BPM inesperado en {ruta.stem}: {bpm} vs {objetivo}",
                )

    def test_compatibilidad_bpm(self):
        self.assertEqual(compatibilidad_bpm(120.0, 120.0), 1.0)
        self.assertEqual(compatibilidad_bpm(120.0, 60.0), 1.0)  # Doble/mitad
        self.assertGreater(compatibilidad_bpm(120.0, 124.0), 0.8)
        self.assertEqual(compatibilidad_bpm(120.0, 160.0), 0.0)


if __name__ == "__main__":
    unittest.main()