import base64
import shlex
import signal
import unittest
from unittest.mock import Mock, patch

from windows import enlace, sesion_pi


class Conexion(unittest.TestCase):
    def test_cambio_de_red(self):
        args = enlace.argumentos("192.0.2.8", "192.0.2.1")
        self.assertIn("HostKeyAlias=192.0.2.1", args)
        self.assertIn("StrictHostKeyChecking=yes", args)
        self.assertIn("raspi@192.0.2.8", args)
        self.assertIn("127.0.0.1:18766:127.0.0.1:8765", args)
        cmd = shlex.split(args[-1])
        self.assertEqual(cmd[:3], ["python3", "-B", "-c"])
        compile(base64.b64decode(cmd[-1]), "supervisor", "exec")

    def test_puertos_coinciden(self):
        for puerto in enlace.PUERTOS:
            args = enlace.argumentos("192.0.2.1", "192.0.2.1", puerto)
            cmd = shlex.split(args[-1])
            self.assertEqual(cmd[-2], str(puerto))
            self.assertIn(f"127.0.0.1:{puerto}:127.0.0.1:8765", args)
            with patch("sys.argv", ["-c", *cmd[4:]]):
                contexto = {"__name__": "prueba"}
                exec(cmd[3], contexto)
                self.assertIn("supervisar", contexto)

    def test_destino_invalido(self):
        with self.assertRaises(ValueError):
            enlace.argumentos("otra red", "192.0.2.1")

    def test_reintentos(self):
        for error in ("Host key verification failed", "Permission denied"):
            self.assertFalse(enlace.diagnostico(255, error)[1])
        for error in ("remote port forwarding failed", "Connection timed out"):
            self.assertTrue(enlace.diagnostico(255, error)[1])

    def test_cierre_ssh(self):
        puente = Mock()
        puente.poll.return_value = None
        with patch.object(sesion_pi.select, "select", return_value=([1], [], [])):
            self.assertEqual(sesion_pi.supervisar(puente, "http://127.0.0.1:18767"), 0)
        puente.send_signal.assert_called_once_with(signal.SIGINT)

    def test_caida_receptor(self):
        puente = Mock()
        puente.poll.return_value = None
        with patch.object(sesion_pi.select, "select", return_value=([], [], [])), \
                patch.object(sesion_pi, "salud", return_value=False) as salud:
            self.assertEqual(sesion_pi.supervisar(puente, "http://127.0.0.1:18768"), 42)
            salud.assert_called_once_with("http://127.0.0.1:18768")
        puente.wait.assert_called_once()
