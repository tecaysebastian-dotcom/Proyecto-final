"""Adquisición por SPI0 e identificación de una presentación por tarjeta."""

from contextlib import contextmanager
from hashlib import sha256
from importlib.metadata import version
from inspect import getmodule, getsource, signature


RST_BCM = 25
# SHA-256 del texto de pirc522/rfid.py en el wheel oficial 2.3.0 (saltos LF).
HUELLA_CONTROLADOR = "edab99a8542a3a72082c8d271edda58bb8ddbd6bf80324c7edee220b1eb34853"


def verificar_controlador():
    """Verifica el código local antes de configurar pines o abrir SPI."""
    import RPi.GPIO as gpio
    from pirc522 import RFID

    parametros = signature(RFID)
    parametros.bind(bus=0, device=0, speed=1_000_000, pin_rst=0,
                    pin_irq=None, pin_mode=gpio.BCM)
    modulo = getmodule(RFID)
    fuente = getsource(modulo).replace("\r\n", "\n")
    huella = sha256(fuente.encode("utf-8")).hexdigest()
    if (version("pi-rc522") != "2.3.0" or huella != HUELLA_CONTROLADOR
            or parametros.parameters["pin_mode"].default != gpio.BOARD):
        raise RuntimeError(
            f"Controlador RFID distinto del revisado. Revisar {modulo.__file__} "
            f"antes de usar BCM25 (firma {parametros}, SHA-256 {huella})."
        )
    return RFID, gpio


class LectorRFID:
    """Entrega un UID nuevo y rearma tras cuatro sondeos consecutivos sin UID."""

    def __init__(self, dispositivo):
        self.dispositivo = dispositivo
        self.uid_presente = None
        self.ausencias = 0

    def leer_presentacion(self):
        datos = self.dispositivo.read_id()
        if datos is None:
            self.ausencias += 1
            if self.ausencias >= 4:
                self.uid_presente = None
            return None

        self.ausencias = 0
        uid = bytes(datos).hex("-").upper()
        if uid == self.uid_presente:
            return None
        self.uid_presente = uid
        return uid


@contextmanager
def abrir_rfid():
    clase, gpio = verificar_controlador()
    if gpio.getmode() not in (None, gpio.BCM):
        raise RuntimeError("RPi.GPIO ya está en modo BOARD en este proceso.")

    # El constructor abre SPI y puede fallar durante su configuración.
    # Conservamos la instancia parcial para poder cerrar su descriptor.
    dispositivo = clase.__new__(clase)
    gpio.setmode(gpio.BCM)
    gpio.setup(RST_BCM, gpio.OUT, initial=gpio.HIGH)
    try:
        # En 2.3.0, pin_rst=0 omite la gestión de RST por la biblioteca.
        # El módulo mantiene BCM25 alto como en la prueba individual.
        clase.__init__(dispositivo, bus=0, device=0, speed=1_000_000,
                       pin_rst=0, pin_irq=None, pin_mode=gpio.BCM)
        yield LectorRFID(dispositivo)
    finally:
        try:
            gpio.cleanup(RST_BCM)
        finally:
            spi = getattr(dispositivo, "spi", None)
            if spi is not None:
                spi.close()
