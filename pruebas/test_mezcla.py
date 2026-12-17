"""Señales sintéticas para verificar los cálculos sin archivos personales."""
from pathlib import Path
import unittest

import numpy as np
from windows.automix import AutoMix
from windows.mezcla import SR, Pulso, borde, entrada_musical, planificar, pulso, titulo_limpio
from windows.motor_musical import AdaptadorReproductor


class Mezcla(unittest.TestCase):
    def test_entrada_sostenida(self):
        audio = np.full((10 * SR, 2), .25, np.float32)
        self.assertEqual(entrada_musical(audio, 0), 0)
        audio[:3*SR] = .015
        self.assertTrue(2.4 <= entrada_musical(audio, 0) <= 3)

    def test_cola_debil(self):
        from windows.mezcla import margen_final
        datos = np.full((12*SR, 2), .2, np.float32)
        datos[-4*SR:] = .03
        self.assertEqual(margen_final(datos), 3.75)
        datos[-SR:] = .2
        self.assertEqual(margen_final(datos), 0)

    def test_margenes(self):
        pista = np.zeros((SR * 7, 2), np.float32)
        pista[SR:4*SR] = .4
        self.assertAlmostEqual(borde(pista), .92, places=2)
        self.assertAlmostEqual(borde(pista, True), 2.92, places=2)

    def test_audio_plano_y_breve(self):
        for datos in [np.zeros((SR * 4, 2)), np.ones((10, 2))]:
            self.assertIsNone(pulso(datos, 0, 4))
            self.assertEqual(borde(datos), 0)

    def test_ataques(self):
        datos = np.zeros((SR * 10, 2), np.float32)
        for i in range(SR // 4, len(datos), SR // 2):
            datos[i:i+500] = 1
        estimado = pulso(datos, 0, 10)
        self.assertAlmostEqual(estimado.periodo, .5, delta=.01)
        self.assertAlmostEqual(estimado.referencia, .25, delta=.03)

    def test_alinear_en_el_centro(self):
        a, b = Pulso(.5, .2), Pulso(.5, .35)
        plan = planificar(30, .1, a, b, None, 19, 40)
        self.assertTrue(plan.alineado)
        self.assertEqual(plan.segundos, 4)
        self.assertLessEqual(plan.inicio + plan.segundos, 30)
        self.assertAlmostEqual((plan.inicio + b.referencia - plan.entrada - a.referencia) / .5, 52)

    def test_duraciones(self):
        a = Pulso(.5, 0)
        self.assertEqual(planificar(30, 0, a, a, 6, 1, 30).segundos, 6)
        self.assertEqual(planificar(30, 0, a, Pulso(.65, 0), None, 1, 30).segundos, 1.2)
        self.assertEqual(planificar(30, 0, a, None, None, 1, 30).segundos, 3)
        self.assertEqual(planificar(30, 0, a, a, None, 29, 30).segundos, 1)
        self.assertEqual(planificar(30, 0, a, a, None, 1, 2).segundos, 1)

    def test_solo_importadas(self):
        auto = AutoMix(None, ordenar_por_bpm=False)
        demo, a, b = map(Path, ["demo", "a", "b"])
        auto.establecer_pistas([demo, a, b], [a, b])
        self.assertEqual(auto.elegir_siguiente(a), b)
        self.assertEqual(auto.elegir_siguiente(b), a)
        auto.establecer_pistas([demo, a], [a])
        self.assertEqual(auto.elegir_siguiente(a), demo)

    def test_nombres(self):
        self.assertEqual(titulo_limpio("Artista - Tema ( Video Oficial ).mp3"), "Artista - Tema")
        self.assertEqual(titulo_limpio("Tema (Remix) [Visualizer].mp3"), "Tema (Remix)")
        self.assertEqual(titulo_limpio("Artista (((ousi))) - L a k e n o s h i (Visualizer).mp3"),
                         "Artista - La Ke Noshi")
        self.assertEqual(titulo_limpio("Órbita.wav"), "Órbita")

    def test_cue_de_entrada(self):
        ad = AdaptadorReproductor(salida_audio=False)
        self.addCleanup(ad.cerrar)
        datos = np.ones((3 * SR, 2), np.float32)
        ad.motor.load_track("a", "A", datos)
        ad.tocar(True)
        ad.cargar_con_crossfade("b", .5, datos, entrada=1)
        self.assertEqual(ad.estado(), (True, 1000, 3000))
        ad.tocar(False)
        ad.motor.mix_frames(SR)
        self.assertEqual(ad.estado(), (False, 1000, 3000))
