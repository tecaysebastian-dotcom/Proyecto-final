"""Pruebas del motor en memoria. No requieren parlantes ni acceso a la red."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

import numpy as np
from windows.motor_musical import AdaptadorReproductor, DeckState, MotorMusical, SAMPLE_RATE
from windows.musica import ejemplos


class PruebasMotor(unittest.TestCase):
    def setUp(self):
        self.fin = Mock()
        self.adaptador = AdaptadorReproductor(fin=self.fin, salida_audio=False)
        self.addCleanup(self.adaptador.cerrar)
        self.m = self.adaptador.motor
        self.unos = np.ones((SAMPLE_RATE * 2, 2), dtype=np.float32)
        self.m.load_track("a.wav", "A", self.unos)
        self.adaptador.tocar(True)

    def test_volumen_y_saturacion(self):
        self.adaptador.volumen(0)
        self.assertFalse(self.m.mix_frames(128).any())
        self.adaptador.volumen(100)
        np.testing.assert_allclose(self.m.mix_frames(128), 0.8)
        self.m.load_track("b.wav", "B", self.unos)
        self.m.play("B")
        self.m.set_crossfader(0)
        np.testing.assert_allclose(self.m.mix_frames(128), 1)

    def test_picos_en_fundido(self):
        self.adaptador.volumen(100)
        self.adaptador.cargar_con_crossfade("b.wav", 1, self.unos)
        bloque = self.m.mix_frames(SAMPLE_RATE)
        self.assertLess(float(bloque.max()), 1)
        self.assertGreater(float(bloque.max()), .96)
        np.testing.assert_allclose(bloque[:, 0], bloque[:, 1])

    def test_curva_y_fin_unico(self):
        aviso = Mock()
        self.m.subscribe("crossfade_finished", aviso)
        self.adaptador.cargar_con_crossfade("b.wav", 1, self.unos * 0)
        bloque = self.m.mix_frames(SAMPLE_RATE)
        self.assertGreater(bloque[0, 0], 0.79)
        self.assertAlmostEqual(bloque[SAMPLE_RATE // 2 - 1, 0], 0.8 / np.sqrt(2), places=5)
        self.assertAlmostEqual(bloque[-1, 0], 0, places=5)
        self.assertEqual(self.m.get_state("A"), DeckState.PAUSED)
        self.m.mix_frames(40)
        aviso.assert_called_once_with("B")

    def test_pausa_congela_ambos_decks(self):
        self.adaptador.cargar_con_crossfade("b.wav", 1, self.unos)
        self.m.mix_frames(800)
        self.adaptador.tocar(False)
        antes = self.m.get_engine_snapshot()
        self.assertFalse(self.m.mix_frames(1024).any())
        self.assertEqual(antes, self.m.get_engine_snapshot())
        self.adaptador.tocar(True)
        self.assertTrue(self.m.mix_frames(800).any())
        for deck in ("A", "B"):
            self.assertEqual(self.m.get_state(deck), DeckState.PLAYING)

    def test_buscar_durante_fade(self):
        self.adaptador.cargar_con_crossfade("b.wav", 1, self.unos)
        self.adaptador.mover(500)
        self.assertEqual(self.m.get_state("A"), DeckState.STOPPED)
        self.assertEqual(self.m.crossfader, 1)
        self.assertEqual(self.adaptador.estado(), (True, 500, 2000))

    def test_fin_unico_solo_del_activo(self):
        self.adaptador.mover(1990)
        self.adaptador.cargar_con_crossfade("b.wav", 0.3, self.unos)
        self.m.mix_frames(1024)
        self.adaptador.comprobar_fin()
        self.fin.assert_not_called()
        self.m.mix_frames(SAMPLE_RATE * 2)
        self.adaptador.comprobar_fin()
        self.adaptador.comprobar_fin()
        self.fin.assert_called_once_with()

    def test_carga_invalida_conserva_actual(self):
        with self.assertRaises(FileNotFoundError):
            self.adaptador.cargar(Path("no-existe.wav"))
        self.assertEqual(self.adaptador.estado(), (True, 0, 2000))

    def test_nombres_con_acentos(self):
        with TemporaryDirectory() as tmp:
            for ruta in ejemplos(tmp):
                self.adaptador.cargar(ruta)
                self.assertGreater(self.adaptador.estado()[2], 1000)
                self.assertEqual(self.m.deck_a.track.path, ruta)

    def test_fin_inmediato_del_fundido(self):
        self.adaptador.cargar_con_crossfade("b.wav", 0, self.unos)
        self.assertEqual(self.m.crossfader, 1)
        self.assertEqual(self.m.get_state("A"), DeckState.PAUSED)
        self.assertEqual(self.m.get_state("B"), DeckState.PLAYING)
