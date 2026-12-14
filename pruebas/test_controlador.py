"""Pruebas del controlador y del recorrido HTTP, sin Qt ni hardware."""
from threading import Thread
import unittest
from uuid import uuid4

from comun.protocolo import crear
from windows.controlador import Controlador, Entrada
from windows.receptor import abrir
from windows.simulador import ESCENA, enviar


class ControlLocal(unittest.TestCase):
    def setUp(self):
        self.t = 0.0
        self.c = Controlador(lambda: self.t)
        self.sesion = str(uuid4())
        self.n = 0

    def paso(self, tipo, valor=None, *, origen="radar", activo=False,
             volumen=35, pausar=True, reanudar=True):
        self.n += 1
        e = crear(self.sesion, self.n, origen, tipo, valor)
        return self.c.decidir(e, activo=activo, volumen=volumen,
                              pausar=pausar, reanudar=reanudar)

    def test_reanuda_una_vez_solo_si_pauso_el_radar(self):
        self.assertIsNone(self.paso("PRESENCIA_DETECTADA", 90).tocar)
        self.assertIs(self.paso("PRESENCIA_PERDIDA", activo=True).tocar, False)
        self.assertIsNone(self.paso("RADAR_DISTANCIA", 120).tocar)
        self.assertIs(self.paso("PRESENCIA_DETECTADA", 80).tocar, True)
        self.assertIsNone(self.paso("PRESENCIA_DETECTADA", 80).tocar)

    def test_pausa_manual_prevalece(self):
        for origen, tipo in (("encoder", "PULSACION"), ("joystick", "JOYSTICK_PULSACION")):
            self.assertIs(self.paso(tipo, origen=origen, activo=True).tocar, False)
            self.assertIsNone(self.paso("PRESENCIA_PERDIDA").tocar)
            self.assertIsNone(self.paso("PRESENCIA_DETECTADA", 45).tocar)

    def tick(self, t, reanudar=True):
        self.t = t
        return self.c.actualizar(activo=True, pausar=True, reanudar=reanudar)

    def test_tres_segundos_continuos_y_umbrales_inclusivos(self):
        self.paso("RADAR_DISTANCIA", 150, activo=True)
        self.assertIsNone(self.tick(5))
        self.paso("PRESENCIA_DETECTADA", 151, activo=True)
        self.assertIsNone(self.tick(6))
        self.paso("RADAR_DISTANCIA", 250, activo=True)
        self.paso("GIRO_HORARIO", origen="encoder", activo=True)
        self.assertIsNone(self.tick(7.999))
        self.assertIs(self.tick(8).tocar, False)
        self.assertIsNone(self.tick(9))
        for distancia in (200, 150, 101):
            self.assertIsNone(self.paso("RADAR_DISTANCIA", distancia).tocar)
        self.assertIs(self.paso("RADAR_DISTANCIA", 100).tocar, True)
        self.assertIsNone(self.paso("RADAR_DISTANCIA", 90).tocar)

    def test_cancelacion_distancia(self):
        for tipo, valor in [("RADAR_DISTANCIA", 150), ("RADAR_DISTANCIA", 50),
                            ("RADAR_SIN_DATOS", None), ("RADAR_ERROR_UART", None)]:
            self.paso("RADAR_DISTANCIA", 151, activo=True)
            self.t += 2
            self.paso(tipo, valor, activo=True)
            self.assertIsNone(self.tick(self.t + 2))
        self.paso("RADAR_DISTANCIA", 160, activo=True)
        self.c.cancelar_reanudacion()
        self.assertIsNone(self.tick(self.t + 4))

    def test_ajuste_y_pausa_sin_reanudacion(self):
        self.c.configurar_distancia(200)
        self.assertEqual(self.c.retorno, 150)
        self.paso("RADAR_DISTANCIA", 200, activo=True)
        self.assertIsNone(self.tick(4))
        self.paso("RADAR_DISTANCIA", 201, activo=True, reanudar=False)
        self.assertIs(self.tick(7, reanudar=False).tocar, False)
        self.assertIsNone(self.paso("RADAR_DISTANCIA", 90).tocar)

    def test_cero_dentro_de_zona(self):
        self.paso("RADAR_DISTANCIA", 200, activo=True)
        self.assertIs(self.tick(3).tocar, False)
        self.assertIs(self.paso("RADAR_DISTANCIA", 0).tocar, True)

    def test_opciones_de_presencia(self):
        self.assertIsNone(self.paso("RADAR_SIN_PRESENCIA", activo=True, pausar=False).tocar)
        self.assertIs(self.paso("PRESENCIA_PERDIDA", activo=True, reanudar=False).tocar, False)
        self.assertIsNone(self.paso("PRESENCIA_DETECTADA", 80).tocar)

    def test_interrupcion_cancela_reanudacion(self):
        for fallo in ("RADAR_SIN_DATOS", "RADAR_ERROR_UART"):
            self.assertIsNone(self.paso(fallo, activo=True).tocar)
            self.paso("PRESENCIA_PERDIDA", activo=True)
            self.assertIsNone(self.paso(fallo).tocar)
            self.assertIsNone(self.paso("PRESENCIA_DETECTADA", 93).tocar)
        self.paso("PRESENCIA_PERDIDA", activo=True)
        self.sesion = str(uuid4())
        self.assertIsNone(self.paso("PRESENCIA_DETECTADA", 93).tocar)

    def test_cambio_de_pista_o_perfil_cancela_reanudacion(self):
        self.paso("PRESENCIA_PERDIDA", activo=True)
        orden = self.paso("RFID_PRESENTADO", "perfil-demo", origen="rfid")
        self.assertEqual(orden.perfil, "perfil-demo")
        self.assertIsNone(self.paso("PRESENCIA_DETECTADA", 90).tocar)
        for direccion, salto in (("DERECHA", 1), ("IZQUIERDA", -1)):
            self.paso("PRESENCIA_PERDIDA", activo=True)
            orden = self.paso("JOYSTICK_DIRECCION", direccion, origen="joystick")
            self.assertEqual(orden.salto, salto)
            self.assertIsNone(self.paso("PRESENCIA_DETECTADA", 90).tocar)

    def test_volumen_y_centro(self):
        for tipo, inicial, final in (("GIRO_HORARIO", 98, 100), ("GIRO_ANTIHORARIO", 2, 0)):
            self.assertEqual(self.paso(tipo, origen="encoder", volumen=inicial).volumen, final)
        for direccion, valor in (("ARRIBA", 40), ("ABAJO", 30), ("CENTRO", None)):
            orden = self.paso("JOYSTICK_DIRECCION", direccion, origen="joystick")
            self.assertEqual((orden.volumen, orden.salto, orden.tocar), (valor, 0, None))

    def test_http_reenvio_real_de_pulsacion_y_conflicto(self):
        recibidos = []
        with abrir(0) as servidor:
            servidor.registro = Entrada(recibidos.append)
            hilo = Thread(target=servidor.serve_forever, args=(0.01,))
            hilo.start()
            try:
                for n, datos in enumerate(ESCENA, 1):
                    evento = crear(self.sesion, n, *datos)
                    self.assertEqual(enviar(evento, servidor.server_port), "aceptado")
                    if evento["tipo"] == "PULSACION":
                        self.assertEqual(enviar(evento, servidor.server_port), "duplicado")
                        with self.assertRaisesRegex(ValueError, "409"):
                            enviar(dict(evento, tipo="GIRO_HORARIO"), servidor.server_port)
            finally:
                servidor.shutdown()
                hilo.join()
        self.assertEqual(len(recibidos), 16)
        activo, volumen, pista = False, 35, 0
        cambios = []
        for e in recibidos:
            orden = self.c.decidir(e, activo=activo, volumen=volumen)
            if orden.tocar is not None:
                activo = orden.tocar
                cambios.append(activo)
            if orden.volumen is not None:
                volumen = orden.volumen
            pista += orden.salto
        self.assertEqual((cambios, volumen, pista), ([True, False], 35, 0))
