"""Ensayos con voltajes, bus y GPIO simulados."""
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from raspberry.lector_joystick import LectorJoystick, abrir_joystick, direccion


class Joystick(unittest.TestCase):
    def reproducir(self, muestras):
        lector = LectorJoystick(None, None)
        indice = 0
        eventos = []

        def leer():
            nonlocal indice
            par = muestras[indice]
            indice += 1
            if isinstance(par, Exception):
                raise par
            return par

        detener = SimpleNamespace(wait=lambda segundos: indice >= len(muestras))
        with patch.object(lector, "leer", leer):
            lector.recibir(detener, lambda *e: eventos.append(e))
        return eventos

    def test_direcciones_una_vez_y_error(self):
        centro = (1.65, 1.65)
        pares = [centro] * 10 + [(2.8, 1.65)] * 5 + [OSError("I2C")] * 2
        for par in [(0.3, 1.65), (1.65, 2.9), (1.65, 0.3), centro]:
            pares.extend([par] * 3)
        eventos = self.reproducir(pares)
        self.assertEqual([v for k, v in eventos if k == "JOYSTICK_DIRECCION"],
                         ["CENTRO", "DERECHA", "IZQUIERDA", "ARRIBA", "ABAJO", "CENTRO"])
        self.assertEqual(sum(k == "JOYSTICK_ERROR_LECTURA" for k, v in eventos), 1)

    def test_histeresis(self):
        self.assertEqual(direccion(0.69, 0, "CENTRO"), "CENTRO")
        self.assertEqual(direccion(0.60, 0, "DERECHA"), "DERECHA")
        self.assertEqual(direccion(0.81, 0.85, "DERECHA"), "DERECHA")

    def test_calibracion_invalida(self):
        for datos, error in [([(3.2, 1.6)] * 11, ValueError),
                             ([(1.4, 1.6), (1.9, 1.6)] * 6, ValueError),
                             ([OSError("I2C")], OSError)]:
            with self.assertRaises(error):
                self.reproducir(datos)

    def test_una_instancia_boton_por_evento_y_cierre_parcial(self):
        i2c, adc, canal, button = [MagicMock() for _ in range(4)]
        fabrica = object()
        eventos = []
        with patch("raspberry.lector_joystick.dependencias", return_value=(
                SimpleNamespace(SCL=3, SDA=2), i2c, adc, canal, button, object)):
            with abrir_joystick(eventos.append, fabrica):
                button.return_value.__enter__.return_value.when_pressed()
            self.assertEqual(eventos, ["JOYSTICK_PULSACION"])
            button.assert_called_once_with("GPIO20", pull_up=True, bounce_time=0.02,
                                           pin_factory=fabrica)
            button.return_value.__exit__.assert_called_once()
            adc.assert_called_once_with(i2c.return_value, address=0x48)
            self.assertEqual([c.args[1] for c in canal.call_args_list], [0, 1])
            i2c.return_value.deinit.assert_called_once()
            adc.side_effect = OSError("0x48")
            with self.assertRaises(OSError):
                with abrir_joystick(eventos.append, fabrica):
                    self.fail()
            self.assertEqual(i2c.return_value.deinit.call_count, 2)
