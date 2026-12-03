import io
import json
import threading
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from unittest.mock import patch

from raspberry.adaptador import Adaptador
from raspberry.emisor import Emisor, Rechazo, Transporte
from comun.protocolo import validar
from windows.receptor import abrir
from raspberry import puente


AHORA = datetime.now(timezone.utc)
UID = "01-23-45-67"


class Preparacion(unittest.TestCase):
    def test_conversion(self):
        a = Adaptador({UID: "perfil-demo"})
        for n, (tipo, bruto, esperado) in enumerate([
            ("PRESENCIA_DETECTADA", "130 cm", 130), ("RADAR_DISTANCIA", "92 cm", 92),
            ("RADAR_SIN_DATOS", "sin tramas", None), ("RADAR_ERROR_UART", "detalle privado", None),
            ("PRESENCIA_PERDIDA", "ausencia", None), ("RADAR_SIN_PRESENCIA", "ausencia", None),
            ("RFID_PRESENTADO", UID, "perfil-demo"), ("GIRO_HORARIO", "", None),
            ("GIRO_ANTIHORARIO", "", None), ("PULSACION", "", None),
            ("JOYSTICK_DIRECCION", "CENTRO", "CENTRO"), ("JOYSTICK_PULSACION", "", None)
        ], 1):
            e = a.convertir((AHORA, tipo, bruto))
            validar(e)
            self.assertEqual((e["secuencia"], e["valor"], e["instante"]),
                             (n, esperado, AHORA.isoformat()))
            self.assertNotIn(UID, json.dumps(e))
        self.assertIsNone(a.convertir((AHORA, "RFID_PRESENTADO", "otro")))
        self.assertIsNone(a.convertir((AHORA, "JOYSTICK_CALIBRADO", "X=...")))
        with self.assertRaises(ValueError):
            a.convertir((AHORA, "RADAR_DISTANCIA", "sin datos"))

    def test_cola_no_bloquea(self):
        ocupado, liberar = threading.Event(), threading.Event()
        def lento(cuerpo):
            ocupado.set()
            liberar.wait(2)
            return "aceptado"
        with Emisor(lento, capacidad=1) as e:
            e.ofrecer({"n": 1})
            self.assertTrue(ocupado.wait(1))
            self.assertTrue(e.ofrecer({"n": 2}))
            self.assertFalse(e.ofrecer({"n": 3}))
            liberar.set()
        self.assertEqual((e.descartados, e.resultados["aceptado"]), (1, 2))
        self.assertFalse(e.hilo.is_alive())

    def test_caida_y_rechazo(self):
        intentos = []
        def fallar(cuerpo):
            intentos.append(cuerpo)
            if json.loads(cuerpo)["n"] == 1:
                raise TimeoutError()
            raise Rechazo()
        with Emisor(fallar) as e:
            e.ofrecer({"n": 1})
            e.ofrecer({"n": 2})
        self.assertEqual(len(intentos), 4)
        self.assertEqual(len(set(intentos[:3])), 1)
        self.assertEqual(e.resultados, {"sin_confirmar": 1, "rechazado": 1})

    def test_destino_invalido(self):
        for url in ["", "ftp://host", "http://a:b@host", "http://host/v1", "http://host:xxxxx"]:
            with self.assertRaises(ValueError):
                Transporte(url)

    def test_puente_completo_loopback_y_acuse_perdido(self):
        lineas = []
        with abrir(0, lineas.append) as servidor:
            hilo = threading.Thread(target=servidor.serve_forever, kwargs={"poll_interval": 0.01})
            hilo.start()
            def simular(distancias, observar):
                for tipo, valor in [("RADAR_DISTANCIA", "12 cm"), ("GIRO_HORARIO", ""),
                                    ("RFID_PRESENTADO", UID), ("JOYSTICK_DIRECCION", "ABAJO")]:
                    observar((AHORA, tipo, valor))
            original = Transporte.__call__
            intentos = []
            def enviar(t, cuerpo):
                resultado = original(t, cuerpo)
                intentos.append(cuerpo)
                if len(intentos) == 1:
                    raise ConnectionResetError("acuse perdido")
                return resultado
            salida = io.StringIO()
            try:
                with (patch.object(puente, "ejecutar", simular),
                      patch("raspberry.puente.Path.read_text", return_value=json.dumps({UID: "perfil-demo"})),
                      patch.object(Transporte, "__call__", enviar), redirect_stdout(salida)):
                    host, puerto = servidor.server_address
                    puente.main(f"http://{host}:{puerto}", "simulado", True)
            finally:
                servidor.shutdown()
                hilo.join()
        self.assertEqual(len(lineas), 4)
        self.assertEqual(len(intentos), 5)
        self.assertEqual(intentos[0], intentos[1])
        self.assertNotIn(UID, str(lineas) + str(intentos))
        self.assertIn("'duplicado': 1", salida.getvalue())
        self.assertIn("hilo activo: False", salida.getvalue())
