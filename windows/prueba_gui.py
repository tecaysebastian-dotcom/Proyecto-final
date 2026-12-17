# -*- coding: utf-8 -*-
"""Pruebas locales con audio silenciado. Ejecutar con python -m windows.prueba_gui."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import unittest
import tempfile
from unittest.mock import patch
from windows import interfaz as gui


class Motor:
    def __init__(self, *args):
        self.activo = False

    def cargar(self, ruta):
        assert ruta.is_file()
        self.activo = False

    def tocar(self, valor):
        self.activo = valor

    def estado(self):
        return self.activo, 0, 32000

    def volumen(self, n):
        self.vol = n


class Ensayo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = gui.W.QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(gui.CSS)
        cls.tmp = tempfile.TemporaryDirectory()
        with patch.object(gui, "Audio", Motor):
            cls.ui = gui.Principal(None, cls.tmp.name)
        cls.ui.show()

    @classmethod
    def tearDownClass(cls):
        cls.ui.close()
        cls.tmp.cleanup()

    def test_sesion_ssh_simulada(self):
        import sys
        from windows.enlace import Enlace
        proceso = ["-u", "-c", "import sys; print('TUNEL_OK'); sys.stdin.read()"]
        with patch("windows.enlace.argumentos", return_value=proceso), \
                patch.object(gui.C.QProcess, "start", autospec=False) as inicio:
            enlace = Enlace(gui.C, self.ui, "", "")
            inicio.assert_called_once_with("ssh.exe", proceso)
        self.ui.ultimo = None
        enlace.ssh.start(sys.executable, proceso)
        try:
            self.assertTrue(enlace.ssh.waitForReadyRead(4000))
            self.assertIn("Túnel activo", self.ui.conexion.text())
        finally:
            enlace.cerrar()
        self.assertFalse(enlace.timer.isActive())
        self.assertEqual(enlace.ssh.exitCode(), 0)

    def test_conflictos_y_cierre(self):
        from windows.enlace import Enlace, PUERTOS
        fallo = b"Error: remote port forwarding failed for listen port 18766"
        with patch.object(gui.C.QProcess, "start") as inicio, \
                patch.object(gui.C.QProcess, "readAllStandardError", return_value=fallo):
            e = Enlace(gui.C, self.ui, "192.0.2.1", "192.0.2.1")
            try:
                for puerto in PUERTOS:
                    self.assertIn(f"127.0.0.1:{puerto}:127.0.0.1:8765", inicio.call_args.args[-1])
                    e.fin(255, None)
                    self.assertTrue(e.timer.isActive())
                    if puerto != PUERTOS[-1]:
                        self.assertEqual(e.timer.interval(), 350)
                        e.timer.stop()
                        e.iniciar()
                self.assertEqual(e.timer.interval(), 30000)
                self.assertEqual(e.puerto, PUERTOS[0])
            finally:
                e.cerrar()
            e.iniciar()
            self.assertEqual(inicio.call_count, len(PUERTOS))
            self.assertFalse(e.timer.isActive())

    def test_reconexion_tras_corte(self):
        from windows.enlace import Enlace
        with patch.object(gui.C.QProcess, "start"), \
                patch.object(gui.C.QProcess, "readAllStandardError") as error:
            e = Enlace(gui.C, self.ui, "192.0.2.1", "192.0.2.1")
            try:
                error.return_value = b"Connection timed out"
                e.fin(255, None)
                self.assertEqual(e.timer.interval(), 8000)
                self.assertEqual(e.puerto, 18766)
                e.timer.stop()
                error.return_value = b"Permission denied (publickey)"
                e.fin(255, None)
                self.assertFalse(e.timer.isActive())
            finally:
                e.cerrar()

    def test_escena(self):
        u = self.ui
        u.limpiar()
        u.volumen.setValue(35)
        u.cargar(0, False)
        for i in range(16):
            u.simular(i)
            if i == 6:
                self.assertTrue(u.audio.activo)
            if i == 10:
                self.assertEqual(u.indice, 2)
        self.assertEqual(u.total, 16)
        self.assertEqual(u.indice, 0)
        self.assertEqual(u.audio.vol, 35)
        self.assertEqual(u.perfil, "perfil-sebastian")
        self.assertFalse(u.audio.activo)

    def test_http_en_memoria(self):
        from windows.receptor import Peticion
        from types import SimpleNamespace
        from io import BytesIO
        import json

        u = self.ui
        u.limpiar()
        servidor = SimpleNamespace(registro=gui.Entrada(u.recibido.emit))

        def post(e):
            cuerpo = json.dumps(e).encode()
            flujo = BytesIO(
                b"POST /v1/eventos HTTP/1.0\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n"
                % len(cuerpo)
                + cuerpo
            )
            salida = bytearray()
            cliente = SimpleNamespace(
                settimeout=lambda x: None, makefile=lambda *args: flujo, sendall=salida.extend
            )
            Peticion(cliente, ("127.0.0.1", 1234), servidor)
            return int(salida.split()[1])

        for i, entrada in enumerate(gui.ESCENA, 1):
            e = gui.crear(u.sesion, i, *entrada)
            self.assertEqual(post(e), 201)
        self.assertEqual(post(e), 200)
        self.assertEqual(post({}), 400)
        self.app.processEvents()
        self.assertEqual(u.total, 16)

    def test_radar(self):
        u = self.ui
        u.audio.tocar(True)
        u.simular(15)
        self.assertTrue(u.audio.activo)
        u.simular(14)
        self.assertFalse(u.audio.activo)

    def test_umbrales_ajustables(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(gui, "Audio", Motor):
            u = gui.Principal(None, tmp)
            try:
                reloj = [0.0]
                u.controlador = gui.Controlador(lambda: reloj[0])
                u.alternar()
                u.distancia.setValue(180)
                u.limite_radar.setValue(200)
                reloj[0] = 4
                u.actualizar()
                self.assertTrue(u.audio.activo)
                u.limite_radar.setValue(170)
                reloj[0] = 7
                u.actualizar()
                self.assertFalse(u.audio.activo)
                u.distancia.setValue(125)
                self.assertFalse(u.audio.activo)
                u.distancia.setValue(120)
                self.assertTrue(u.audio.activo)
                u.alternar()
                u.distancia.setValue(80)
                self.assertFalse(u.audio.activo)
            finally:
                u.close()

    def test_reenvio(self):
        u = self.ui
        u.volumen.setValue(35)
        entrada = gui.Entrada(u.recibido.emit)
        ev = gui.crear(u.sesion, 100, "encoder", "GIRO_HORARIO")
        self.assertEqual(entrada.recibir(ev), "aceptado")
        self.assertEqual(entrada.recibir(ev), "duplicado")
        self.assertEqual(entrada.recibir(dict(ev, tipo="PULSACION")), "conflicto")
        self.app.processEvents()
        self.assertEqual(u.volumen.value(), 40)

    def test_solo_cuatro_perfiles_con_biblioteca_antigua(self):
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp, patch.object(gui, "Audio", Motor):
            carpeta = Path(tmp)
            gui.biblioteca.guardar(carpeta, [], "perfil-sol", {"perfil-sol": set()}, {})
            u = gui.Principal(None, tmp)
            try:
                nombres = ["Invitado", "Sebastián", "Javi", "Wenako"]
                self.assertEqual(u.perfil, "Invitado")
                self.assertEqual([u.tarjetas.itemText(i) for i in range(u.tarjetas.count())],
                                 nombres[1:])
                u.cambiar_perfil("perfil-wanako")
                u.cambiar_perfil("perfil-demo")
                u.red(gui.crear(u.sesion, 1, "rfid", "RFID_PRESENTADO", "perfil-sol"))
                self.assertEqual(u.usuario.currentText(), "Wenako")
                self.assertEqual([u.usuario.itemText(i) for i in range(u.usuario.count())],
                                 nombres)
            finally:
                u.close()
            self.assertIn("perfil-sol", gui.biblioteca.leer(carpeta)["perfiles"])

    def test_perfiles_rfid_http_y_reinicio(self):
        from windows.simulador import enviar
        perfiles = [("perfil-sebastian", "Sebastián"), ("perfil-javi", "Javi"),
                    ("perfil-wanako", "Wenako")]
        with tempfile.TemporaryDirectory() as tmp, patch.object(gui, "Audio", Motor):
            u = gui.Principal(0, tmp)
            try:
                u.timer.stop()
                for i, (alias, nombre) in enumerate(perfiles):
                    evento = gui.crear(u.sesion, i + 1, "rfid", "RFID_PRESENTADO", alias)
                    self.assertEqual(enviar(evento, u.servidor.server_port), "aceptado")
                    self.assertEqual(enviar(evento, u.servidor.server_port), "duplicado")
                    self.app.processEvents()
                    self.assertEqual(u.total, i + 1)
                    self.assertEqual(u.usuario.currentText(), nombre)
                    self.assertEqual(u.avatar.text(), nombre[0])
                    self.assertEqual(u.valores["rfid"].text(), nombre)
                    self.assertFalse(u.favoritos[alias])
                    self.assertFalse(u.recomendadas)
                    u.actualizar()
                    self.assertNotIn(alias, u.historial)
                    u.cargar(i, True)
                    u.marcar()
                    with patch.object(u.audio, "estado", return_value=(True, 500, 32000)):
                        u.actualizar()
                        u.actualizar()
                    self.assertEqual(u.historial[alias], {u.pistas[i]: 1})
                u.simular(14)
                u.virtual("radar", "PRESENCIA_DETECTADA", 45)
                with patch.object(u.audio, "estado", return_value=(True, 850, 32000)):
                    u.actualizar()
                self.assertEqual(u.historial[u.perfil], {u.pistas[2]: 1})
            finally:
                u.close()
            v = gui.Principal(None, tmp)
            try:
                v.recientes.setChecked(True)
                for i, (alias, nombre) in enumerate(perfiles):
                    v.usuario.setCurrentIndex(v.usuario.findData(alias))
                    self.assertEqual(v.perfil, alias)
                    self.assertEqual(v.favoritos[alias], {v.pistas[i]})
                    self.assertEqual(v.historial[alias], {v.pistas[i]: 1})
                    self.assertEqual(v.lista.count(), 1)
                    self.assertIn(v.pistas[i].stem, v.lista.item(0).text())
                v.cambiar_perfil("Invitado")
                self.assertEqual(v.lista.count(), 0)
                self.assertFalse(v.favoritos["Invitado"])
            finally:
                v.close()

    def test_perfil_virtual_y_sugerencias(self):
        import numpy as np

        with tempfile.TemporaryDirectory() as tmp, patch.object(gui, "Audio", Motor):
            u = gui.Principal(None, tmp)
            try:
                a, b, c = u.pistas
                u.vectores = {a: np.array([1., 0.]), b: np.array([0., 1.]), c: np.array([.8, .6])}
                u.virtual("rfid", "RFID_PRESENTADO", "perfil-sebastian")
                u.marcar()
                self.assertEqual(next(iter(u.recomendadas)), c)
                u.virtual("rfid", "RFID_PRESENTADO", "perfil-javi")
                self.assertFalse(u.recomendadas)
                u.cargar(2, False)
                u.marcar()
                self.assertEqual(next(iter(u.recomendadas)), a)
                u.virtual("rfid", "RFID_PRESENTADO", "perfil-sebastian")
                self.assertEqual(next(iter(u.recomendadas)), c)
            finally:
                u.close()

    def test_ventanas(self):
        u = self.ui
        gui.mostrar(u.biblio)
        gui.mostrar(u.monitor)
        u.busca.setText("eclipse")
        self.assertEqual(u.lista.count(), 1)
        u.elegir(u.lista.item(0))
        self.assertEqual(u.indice, 2)
        u.busca.clear()
        u.marcar()
        u.solo.setChecked(True)
        self.assertEqual(u.lista.count(), 1)
        u.aplicar(gui.crear(u.sesion, 101, "rfid", "RFID_PRESENTADO", "perfil-wanako"), "DEMO")
        self.assertEqual(u.lista.count(), 0)
        u.solo.setChecked(False)
        self.assertEqual(u.lista.count(), 3)
        u.actualizar()

    def test_controles_virtuales(self):
        u = self.ui
        u.volumen.setValue(35)
        u.dial.setValue(11)
        self.assertEqual(u.volumen.value(), 55)
        u.distancia.setValue(224)
        self.assertEqual(u.radar.text(), "224 cm")
        u.virtual("rfid", "RFID_PRESENTADO", "perfil-javi")
        self.assertEqual(u.usuario.currentText(), "Javi")
        u.simular(11)
        self.assertEqual(u.indice, 1)
        u.simular(10)
        self.assertEqual(u.indice, 0)

    def test_fft(self):
        import numpy as np

        a = gui.analisis
        x = (24000 * np.sin(2 * np.pi * 1000 * np.arange(a.HZ) / a.HZ)).astype(np.int16)
        with patch.object(a, "decodificar", return_value=x):
            v, b, d = a.analizar(gui.Path("tono.wav"))
        self.assertEqual(d, 1000)
        k = int(v.argmax())
        self.assertLessEqual(a.BORDES[k], 64)
        self.assertGreater(a.BORDES[k + 1], 64)
        self.assertGreater(b[0, k], 200)

    def test_similitud(self):
        import numpy as np

        v = {"a": np.array([1.0, 0]), "b": np.array([0.0, 1]), "c": np.array([0.8, 0.6])}
        r = gui.analisis.sugerir(list(v), {"a"}, v)
        self.assertEqual([p for p, _ in r], ["c", "b"])
        self.assertEqual(gui.analisis.sugerir(list(v), set(), v), [])

    def test_persistencia_y_ensayo(self):
        import shutil
        import time

        with tempfile.TemporaryDirectory() as tmp:
            u = gui.Principal(None, tmp, True)
            try:
                track = gui.Path(tmp) / "copia.wav"
                shutil.copyfile(u.pistas[1], track)
                with patch.object(
                    gui.W.QFileDialog, "getOpenFileNames", return_value=([str(track)], "")
                ):
                    u.importar()
                u.cambiar_perfil("perfil-javi")
                u.marcar()
                u.cambiar_perfil("Invitado")
                self.assertFalse(u.fav.isChecked())
                u.cambiar_perfil("perfil-javi")
                u.alternar()
                limite = time.monotonic() + 5
                while time.monotonic() < limite and (not u.recomendadas or len(u.vectores) < 4):
                    self.app.processEvents()
                    time.sleep(0.01)
                u.actualizar()
                self.assertTrue(u.audio.estado()[0])
                self.assertGreater(u.audio.estado()[1], 0)
                self.assertGreater(len(u.grafico.niveles), 0)
                self.assertNotIn(track, u.recomendadas)
                self.assertEqual(next(iter(u.recomendadas)), u.pistas[1])
                u.para_mi.setChecked(True)
                self.assertEqual(u.lista.count(), 3)
                u.solo.setChecked(True)
                self.assertEqual(u.lista.count(), 1)
                self.assertFalse(u.para_mi.isChecked())
            finally:
                u.close()
            v = gui.Principal(None, tmp, True)
            try:
                self.assertEqual(v.perfil, "perfil-javi")
                self.assertIn(track, v.pistas)
                self.assertIn(track, v.favoritos[v.perfil])
                v.cargar(3, False)
                v.quitar()
                self.assertNotIn(track, v.pistas)
                self.assertTrue(track.exists())
            finally:
                v.close()


@unittest.skipUnless(gui.MOTOR == "PyQt6", "Requiere el motor Qt Multimedia")
class IntegracionWindows(unittest.TestCase):
    def test_fin_de_pista_sin_automix(self):
        import time
        app = gui.W.QApplication.instance() or gui.W.QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            u = gui.Principal(None, tmp)
            try:
                self.assertIsNotNone(u.dj, u.aviso.text())
                self.assertFalse(u.automix.isChecked())
                u.volumen.setValue(0)
                u.alternar()
                u.audio.mover(31800)
                limite = time.monotonic() + 4
                while u.indice == 0 and time.monotonic() < limite:
                    app.processEvents()
                    time.sleep(.01)
                self.assertEqual(u.indice, 1)
                self.assertTrue(u.audio.estado()[0])
                self.assertEqual(u.audio.deck_activo, "A")
            finally:
                u.close()
                app.processEvents()

    def test_mezcla_y_radar_por_http(self):
        import time
        from windows.simulador import enviar

        app = gui.W.QApplication.instance() or gui.W.QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            u = gui.Principal(0, tmp)
            try:
                self.assertIsNotNone(u.dj, u.aviso.text())
                u.volumen.setValue(0)
                u.show()

                def esperar(condicion):
                    limite = time.monotonic() + 7
                    while not condicion():
                        app.processEvents()
                        if time.monotonic() > limite:
                            self.fail(f"{u.estado_dj.text()} / {u.aviso.text()}")
                        time.sleep(0.01)

                def evento(n, origen, tipo, valor=None):
                    e = gui.crear(u.sesion, n, origen, tipo, valor)
                    self.assertEqual(enviar(e, u.servidor.server_port), "aceptado")
                    esperar(lambda: u.total == n)

                esperar(lambda: len(u.bpms) == 3)
                self.assertTrue(u.controles_dj.isVisible())
                evento(1, "rfid", "RFID_PRESENTADO", "perfil-sebastian")
                u.marcar()
                u.automix.setChecked(True)
                u.alternar()
                esperar(lambda: u.audio.estado()[1] > 100)
                u.audio.mover(29600)
                esperar(lambda: u.audio.deck_activo == "B")
                self.assertEqual(u.indice, 2)
                self.assertEqual(u.titulo.toolTip(), "Eclipse")
                esperar(lambda: u.registrada)
                evento(2, "radar", "PRESENCIA_PERDIDA")
                motor = u.audio.motor
                self.assertTrue(motor.get_engine_snapshot()["fade_activo"])
                pausa = motor.get_engine_snapshot()
                time.sleep(.12)
                self.assertEqual(pausa, motor.get_engine_snapshot())
                evento(3, "radar", "PRESENCIA_DETECTADA", 75)
                esperar(lambda: not motor.get_engine_snapshot()["fade_activo"])
                esperar(u.mezclar.isEnabled)
                u.automix.setChecked(False)
                u.duracion_fade.setCurrentIndex(0)
                u.mezclar.click()
                esperar(lambda: u.audio.deck_activo == "A")
                self.assertEqual(u.indice, 1)
                evento(4, "encoder", "PULSACION")
                evento(5, "radar", "PRESENCIA_DETECTADA", 70)
                self.assertFalse(u.audio.estado()[0])
                evento(6, "joystick", "JOYSTICK_DIRECCION", "DERECHA")
                self.assertFalse(motor.get_engine_snapshot()["fade_activo"])
                self.assertEqual(u.indice, 2)
                evento(7, "rfid", "RFID_PRESENTADO", "perfil-javi")
                self.assertFalse(u.favoritos["perfil-javi"])
                self.assertIn(u.pistas[0], u.favoritos["perfil-sebastian"])
                self.assertEqual(u.historial["perfil-sebastian"][u.pistas[2]], 1)
            finally:
                u.close()
                app.processEvents()

    def test_receptor_audio_y_cierre(self):
        import subprocess
        import time
        import imageio_ffmpeg
        from windows.simulador import enviar

        app = gui.W.QApplication.instance() or gui.W.QApplication([])
        with tempfile.TemporaryDirectory() as tmp:
            u = gui.Principal(0, tmp, clasico=True)
            self.addCleanup(app.processEvents)

            def esperar(condicion):
                limite = time.monotonic() + 6
                while not condicion():
                    app.processEvents()
                    if time.monotonic() > limite:
                        self.fail(f"Sin respuesta del motor: {u.aviso.text()}")
                    time.sleep(0.01)

            def radar(n, tipo, valor=None):
                e = gui.crear(u.sesion, n, "radar", tipo, valor)
                puerto = u.servidor.server_port
                self.assertEqual(enviar(e, puerto), "aceptado")
                self.assertEqual(enviar(e, puerto), "duplicado")
                esperar(lambda: u.total == n)

            try:
                u.audio.out.setMuted(True)
                self.assertIsNotNone(u.servidor)
                u.reanudar.setChecked(True)
                u.alternar()
                esperar(lambda: u.audio.estado()[1] > 150)
                radar(1, "PRESENCIA_PERDIDA")
                esperar(lambda: not u.audio.estado()[0])
                radar(2, "PRESENCIA_DETECTADA", 80)
                esperar(lambda: u.audio.estado()[0])
                u.alternar()
                esperar(lambda: not u.audio.estado()[0])
                radar(3, "PRESENCIA_PERDIDA")
                radar(4, "PRESENCIA_DETECTADA", 70)
                self.assertFalse(u.audio.estado()[0])
                mp3 = gui.Path(tmp) / "prueba.mp3"
                subprocess.run(
                    [imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-i",
                     str(u.pistas[0]), "-t", "4", str(mp3)],
                    timeout=15, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                u.pistas.append(mp3)
                u.cargar(len(u.pistas) - 1, True)
                esperar(lambda: u.audio.estado()[0] and u.audio.estado()[1] > 150)
            finally:
                u.close()
                app.processEvents()
            mp3.unlink()  # Windows debe liberar la pista al cerrar el reproductor.


if __name__ == "__main__":
    unittest.main(verbosity=2)
