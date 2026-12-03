"""Ensayos simulados de radar e integración."""

import io
import signal
import sys
import threading
import unittest
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from raspberry import integrador
from raspberry import lector_radar
from raspberry.lector_radar import Decodificador, LectorRadar
from raspberry.lector_rfid import LectorRFID


def trama(estado=1, cm=180, tipo=2):
    datos = (bytes([tipo, 0xAA, estado]) + bytes.fromhex("32 00 0A 40 00 14")
             + cm.to_bytes(2, "little"))
    if tipo == 1:
        datos += bytes(22)  # sección adicional del informe de ingeniería
    datos += b"\x55\x00"
    return (bytes.fromhex("F4 F3 F2 F1") + len(datos).to_bytes(2, "little")
            + datos + bytes.fromhex("F8 F7 F6 F5"))


class Tramas(unittest.TestCase):
    def test_todos_los_cortes(self):
        raw = trama(cm=513)
        for corte in range(len(raw) + 1):
            dec = Decodificador()
            datos = list(dec.alimentar(raw[:corte])) + list(dec.alimentar(raw[corte:]))
            self.assertEqual(datos, [(True, 513)])

    def test_estados_y_tramas_concatenadas(self):
        raw = trama(0, 999) + trama(1, 90) + trama(2, 80, 1) + trama(3, 70)
        self.assertEqual(list(Decodificador().alimentar(raw)),
                         [(False, None), (True, 90), (True, 80), (True, 70)])

    def test_descarta_corruptas_y_recupera_tras_longitud_falsa(self):
        raw = trama()
        for indice in (4, 6, 7, 8, -6, -1):
            invalida = bytearray(raw)
            invalida[indice] = 255
            with self.subTest(indice=indice):
                dec = Decodificador()
                self.assertEqual(list(dec.alimentar(b"ruido" + invalida + trama(cm=45))),
                                 [(True, 45)])
        dec = Decodificador()
        for _ in range(200):
            self.assertEqual(list(dec.alimentar(raw[:4] + b"\x00\x02" + b"?" * 30)), [])
            self.assertLessEqual(len(dec.buffer), 521)


def reproducir(lecturas, detalles=False):
    """Sustituye puerto y reloj; cada lectura indica el instante transcurrido."""
    detener = threading.Event()
    preparadas = iter(lecturas)
    ahora = 0.0
    eventos = []

    def read(cantidad):
        nonlocal ahora
        siguiente = next(preparadas, None)
        if siguiente is None:
            detener.set()
            return b""
        ahora, datos = siguiente
        if isinstance(datos, Exception):
            raise datos
        return datos

    radar = LectorRadar(SimpleNamespace(read=read))
    def publicar(tipo, valor):
        eventos.append((tipo, radar.consultar()))

    with patch.object(lector_radar, "monotonic", lambda: ahora):
        radar.recibir(detener, publicar, detalles)
    return eventos, radar.consultar()


class Estados(unittest.TestCase):
    def test_distancia_actual_y_marca_temporal_sin_repetir(self):
        eventos, estado = reproducir([(0.1, trama()), (0.3, trama()), (0.4, trama(2, 99))])
        self.assertEqual([e for e, _ in eventos], ["PRESENCIA_DETECTADA"])
        self.assertEqual(estado.distancia_cm, 99)
        self.assertIsNotNone(estado.ultima_trama.recibida.tzinfo)

    def test_silencio_al_arranque_y_ausencia_confirmada(self):
        eventos, _ = reproducir([(0.2, b""), (2, b""), (3, b"ruido"), (4, trama(0))])
        self.assertEqual([e for e, _ in eventos], ["RADAR_SIN_DATOS", "RADAR_SIN_PRESENCIA"])
        self.assertIsNone(eventos[0][1].ultima_trama)
        self.assertIsNone(eventos[-1][1].distancia_cm)

    def test_caducidad_no_es_perdida_y_recupera(self):
        eventos, _ = reproducir([(0.1, trama()), (0.3, b""), (2.2, trama(8)),
                                 (2.5, b""), (3.0, trama()), (3.1, trama(0)), (3.2, trama(0))])
        self.assertEqual([e for e, _ in eventos], ["PRESENCIA_DETECTADA", "RADAR_SIN_DATOS",
                                                  "PRESENCIA_DETECTADA", "PRESENCIA_PERDIDA"])
        caduca = eventos[1][1]
        self.assertIsNone(caduca.distancia_cm)
        self.assertEqual(caduca.ultima_trama, eventos[0][1].ultima_trama)

    def test_distancias_limitadas_e_informe_de_error_unico(self):
        eventos, estado = reproducir([(0, trama()), (0.1, trama(cm=30)), (1.2, trama(cm=32)),
                                      (2.4, trama(cm=32)), (2.5, OSError("puerto perdido"))], True)
        self.assertEqual([e for e, _ in eventos],
                         ["PRESENCIA_DETECTADA", "RADAR_DISTANCIA", "RADAR_ERROR_UART"])
        self.assertEqual(estado.estado, "ERROR_UART")
        self.assertIsNone(estado.distancia_cm)
        self.assertEqual(estado.ultima_trama.distancia_cm, 32)

    def test_configuracion_y_cierre_uart(self):
        serial = MagicMock(EIGHTBITS=8, PARITY_NONE="N", STOPBITS_ONE=1)
        with patch.dict(sys.modules, serial=serial):
            with lector_radar.abrir_radar() as radar:
                self.assertIsInstance(radar, LectorRadar)
        serial.Serial.assert_called_once_with("/dev/serial0", 256000, bytesize=8,
                                               parity="N", stopbits=1, timeout=0.2)
        serial.Serial.return_value.__exit__.assert_called_once()


class Integracion(unittest.TestCase):
    def sesion(self, fallo=None, silencio=False):
        cierres, eventos = [], []
        cancelado = threading.Event()
        radar_leyendo = threading.Event()
        salida = io.StringIO()
        errores = io.StringIO()
        uid = [0x01, 0x23, 0x45, 0x67]
        publicar = None
        sondeos = 0

        joystick_activo = threading.Event()

        @contextmanager
        def abrir_joystick(callback, fabrica):
            def recibir(detener, publicar):
                publicar("JOYSTICK_DIRECCION", "CENTRO")
                joystick_activo.set()
                detener.wait(2)
            yield SimpleNamespace(recibir=recibir)

        def leer_uid():
            nonlocal sondeos
            if not radar_leyendo.wait(1):
                raise AssertionError("El radar no llegó a iniciar")
            if not joystick_activo.wait(1):
                raise AssertionError("El joystick no inició simultáneamente")
            sondeos += 1
            if sondeos > 100:
                raise AssertionError("El ensayo no recibió los eventos esperados a tiempo")
            if sondeos == 2:
                for tipo in ("GIRO_HORARIO", "GIRO_ANTIHORARIO", "PULSACION"):
                    publicar(tipo)
            return uid

        @contextmanager
        def abrir_rfid():
            try:
                yield LectorRFID(SimpleNamespace(read_id=leer_uid))
            finally:
                cierres.append("RFID")

        @contextmanager
        def abrir_encoder(callback):
            nonlocal publicar
            publicar = callback
            try:
                yield
            finally:
                cierres.append("encoder")

        def read(cantidad):
            radar_leyendo.set()
            if fallo:
                raise fallo
            if silencio:
                cancelado.wait(0.2)
                return b""
            cancelado.wait(0.005)
            return trama()

        @contextmanager
        def abrir_radar():
            try:
                yield LectorRadar(SimpleNamespace(read=read))
            finally:
                cierres.append("UART")

        def mostrar(evento):
            eventos.append(evento[1])
            esperado = "RADAR_ERROR_UART" if fallo else "PRESENCIA_DETECTADA"
            if "PULSACION" in eventos and (silencio or esperado in eventos):
                signal.raise_signal(signal.SIGINT)
                cancelado.set()

        with (patch.object(integrador, "abrir_rfid", abrir_rfid),
              patch.object(integrador, "abrir_encoder", abrir_encoder),
              patch.object(integrador, "abrir_radar", abrir_radar),
              patch.object(integrador, "abrir_joystick", abrir_joystick),
              patch.object(integrador, "mostrar", mostrar),
              patch.object(integrador, "INTERVALO_RFID", 0.01),
              redirect_stdout(salida), redirect_stderr(errores)):
            resultado = integrador.main()
        self.assertEqual(cierres, ["UART", "encoder", "RFID"])
        self.assertFalse(any(h.name.startswith("motiondj") for h in threading.enumerate()))
        if resultado == 0:
            self.assertEqual(eventos.count("JOYSTICK_DIRECCION"), 1)
        return resultado, [e for e in eventos if e != "JOYSTICK_DIRECCION"], errores.getvalue()

    def test_coexistencia_sigint_y_reinicio(self):
        for _ in range(2):
            resultado, eventos, _ = self.sesion()
            self.assertEqual(resultado, 0)
            self.assertCountEqual(eventos, ["PRESENCIA_DETECTADA", "RFID_PRESENTADO",
                                            "GIRO_HORARIO", "GIRO_ANTIHORARIO", "PULSACION"])

    def test_error_uart_permite_seguir_con_rfid_y_encoder(self):
        resultado, eventos, _ = self.sesion(OSError("conexión perdida"))
        self.assertEqual(resultado, 0)
        self.assertCountEqual(eventos, ["RADAR_ERROR_UART", "RFID_PRESENTADO",
                                        "GIRO_HORARIO", "GIRO_ANTIHORARIO", "PULSACION"])

    def test_uart_en_espera_no_bloquea_los_controles_ni_el_cierre(self):
        resultado, eventos, _ = self.sesion(silencio=True)
        self.assertEqual(resultado, 0)
        self.assertCountEqual(eventos, ["RFID_PRESENTADO", "GIRO_HORARIO",
                                        "GIRO_ANTIHORARIO", "PULSACION"])

    def test_fallo_al_abrir_uart_libera_los_recursos_previos(self):
        cierres = []

        @contextmanager
        def recurso(nombre):
            try:
                yield None
            finally:
                cierres.append(nombre)

        with (patch.object(integrador, "abrir_rfid", lambda: recurso("RFID")),
              patch.object(integrador, "abrir_encoder", lambda publicar: recurso("encoder")),
              patch.object(integrador, "abrir_radar", side_effect=OSError("UART ocupada")),
              redirect_stderr(io.StringIO())):
            self.assertEqual(integrador.main(), 1)
        self.assertEqual(cierres, ["encoder", "RFID"])
        self.assertFalse(any(h.name.startswith("motiondj") for h in threading.enumerate()))

    def test_error_inesperado_del_hilo_se_propaga_despues_del_cierre(self):
        resultado, _, error = self.sesion(ValueError("lectura inesperada"))
        self.assertEqual(resultado, 1)
        self.assertIn("hilo radar: lectura inesperada", error)


if __name__ == "__main__":
    unittest.main()
