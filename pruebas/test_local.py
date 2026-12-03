import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from unittest.mock import patch
from uuid import uuid4

from comun.protocolo import crear, validar
from windows.receptor import abrir
from windows.simulador import ESCENA, enviar


class Local(unittest.TestCase):
    def setUp(self):
        self.log = []
        self.servidor = abrir(0, self.log.append)
        self.puerto = self.servidor.server_port
        hilo = threading.Thread(target=self.servidor.serve_forever, kwargs={"poll_interval": 0.01})
        hilo.start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(hilo.join)
        self.addCleanup(self.servidor.shutdown)
        self.e = crear(str(uuid4()), 1, "rfid", "RFID_PRESENTADO", "perfil-demo")

    def pedir(self, metodo, ruta, cuerpo=None, mime="application/json"):
        c = HTTPConnection("127.0.0.1", self.puerto, timeout=3)
        try:
            c.request(metodo, ruta, cuerpo, {"Content-Type": mime})
            r = c.getresponse()
            return r.status, json.loads(r.read())["estado"]
        finally:
            c.close()

    def test_salud(self):
        self.assertEqual(self.pedir("GET", "/v1/salud"), (200, "listo"))
        self.assertEqual(self.pedir("GET", "/otra")[0], 404)

    def test_escena(self):
        for n, (o, t, v) in enumerate(ESCENA, 1):
            self.assertEqual(enviar(crear(self.e["sesion"], n, o, t, v), self.puerto), "aceptado")
        self.assertEqual(len(self.log), len(ESCENA))
        self.assertNotIn("perfil-demo", "".join(self.log))

    def test_duplicado_y_conflicto(self):
        with ThreadPoolExecutor(4) as grupo:
            respuestas = list(grupo.map(lambda _: enviar(self.e, self.puerto), range(4)))
        self.assertCountEqual(respuestas, ["aceptado"] + ["duplicado"] * 3)
        cuerpo = json.dumps(dict(self.e, secuencia=2))
        self.assertEqual(self.pedir("POST", "/v1/eventos", cuerpo)[0], 409)
        self.assertEqual(len(self.log), 1)

    def test_entrada_invalida(self):
        for cambio in [dict(version=True), dict(secuencia=0), dict(valor="01-23-45-67"),
                       dict(instante="2026-02-31T10:00:00Z"), dict(id="abc"), dict(origen=[]),
                       dict(tipo="GIRO_HORARIO"), dict(extra=1), dict(valor={})]:
            with self.subTest(cambio=cambio):
                with self.assertRaises(ValueError):
                    validar(dict(self.e, **cambio))
        for cuerpo in [b"{", b"\xff", b'{"id":1,"id":2}', b"[]", b"{}"]:
            self.assertEqual(self.pedir("POST", "/v1/eventos", cuerpo)[0], 400)
        self.assertEqual(self.pedir("POST", "/v1/eventos", b"x", "text/plain")[0], 415)
        self.assertEqual(self.pedir("POST", "/v1/eventos", b"x"*8193)[0], 413)
        self.assertFalse(self.log)

    def test_confirmacion_perdida(self):
        original = HTTPConnection.getresponse
        intentos = []

        def leer(conexion):
            r = original(conexion)
            intentos.append(r.status)
            if len(intentos) == 1:
                r.read()
                raise ConnectionResetError("confirmación perdida")
            return r

        with patch.object(HTTPConnection, "getresponse", leer):
            self.assertEqual(enviar(self.e, self.puerto, pausa=0), "duplicado")
        self.assertEqual(intentos, [201, 200])
        self.assertEqual(len(self.log), 1)

    def test_desconexion_persistente(self):
        with patch.object(HTTPConnection, "request", side_effect=ConnectionRefusedError) as envio:
            with self.assertRaises(ConnectionError):
                enviar(self.e, self.puerto, pausa=0)
            self.assertEqual(envio.call_count, 3)
