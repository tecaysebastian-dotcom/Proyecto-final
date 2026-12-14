# -*- coding: utf-8 -*-
"""Pruebas automatizadas del Bloque 5: AutoMix (sin parlantes)."""

import tempfile
import unittest
from pathlib import Path

from windows.automix import AutoMix
from windows.motor_musical import DeckState, MotorMusical, SAMPLE_RATE
from windows.musica import ejemplos


class TestAutoMix(unittest.TestCase):
    def test_elige_pista_mas_compatible_en_bpm(self):
        motor = MotorMusical(salida_audio=False)
        try:
            a, b, c = Path("a.wav"), Path("b.wav"), Path("c.wav")
            auto = AutoMix(motor, pistas=[a, b, c], ordenar_por_bpm=True)
            auto.registrar_bpm(a, 120.0)
            auto.registrar_bpm(b, 155.0)  # Lejos de 120
            auto.registrar_bpm(c, 122.0)  # Muy cerca de 120

            elegida = auto.elegir_siguiente(a)
            self.assertEqual(elegida, c)
        finally:
            motor.shutdown()

    def test_dispara_crossfade_al_llegar_al_umbral(self):
        transiciones = []
        with tempfile.TemporaryDirectory() as tmp:
            pistas = ejemplos(tmp)  # Órbita (120), Neón (96), Eclipse (105)
            motor = MotorMusical(salida_audio=False)
            try:
                auto = AutoMix(
                    motor,
                    pistas=pistas,
                    umbral_sec=4.0,
                    duracion_fade=2.0,
                    ordenar_por_bpm=True,
                    on_transition=lambda deck, ruta: transiciones.append((deck, ruta.stem)),
                )
                # Pre-cargar BPMs conocidos para test instantáneo
                auto.registrar_bpm(pistas[0], 120.0)
                auto.registrar_bpm(pistas[1], 96.0)
                auto.registrar_bpm(pistas[2], 105.0)

                info = motor.load_track(pistas[0], deck_id="A")
                motor.play("A")

                # Todavía falta mucho -> no debe disparar transición
                self.assertFalse(auto.tick())
                self.assertEqual(auto.deck_activo, "A")

                # Adelantar hasta que queden 3 segundos (debajo del umbral de 4s)
                motor.seek(info.duration_sec - 3.0, deck_id="A")
                self.assertTrue(auto.tick())

                # Debe haber pasado al Deck B con Eclipse (105 BPM es más cercano a 120 que 96)
                self.assertEqual(auto.deck_activo, "B")
                self.assertEqual(transiciones, [("B", "Eclipse")])
                self.assertEqual(motor.get_state("B"), DeckState.PLAYING)

                # Simular 2 segundos de mezcla -> termina el fade y Deck A queda pausado
                motor.mix_frames(SAMPLE_RATE * 2)
                self.assertEqual(motor.get_state("A"), DeckState.PAUSED)
                self.assertEqual(motor.get_state("B"), DeckState.PLAYING)
                self.assertAlmostEqual(motor.crossfader, 1.0, places=2)
            finally:
                motor.shutdown()


if __name__ == "__main__":
    unittest.main()