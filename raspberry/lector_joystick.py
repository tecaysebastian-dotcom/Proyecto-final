"""Joystick KY-023, con un solo propietario del bus y del ADS1115."""

from contextlib import ExitStack, contextmanager
from math import isfinite
from statistics import median


def dependencias():
    import board
    import busio
    from adafruit_ads1x15.ads1115 import ADS1115
    from adafruit_ads1x15.analog_in import AnalogIn
    from gpiozero import Button
    from gpiozero.pins.lgpio import LGPIOFactory
    import lgpio  # comprueba también la extensión nativa

    return board, busio.I2C, ADS1115, AnalogIn, Button, LGPIOFactory


def direccion(x, y, anterior):
    """Desplazamientos respecto del centro, en voltios."""
    componentes = {"DERECHA": x, "IZQUIERDA": -x, "ARRIBA": y, "ABAJO": -y}
    dominante = max(componentes, key=componentes.get)
    amplitud = componentes[dominante]
    if anterior != "CENTRO" and componentes[anterior] >= 0.5:
        if amplitud < 0.7 or amplitud - componentes[anterior] < 0.12:
            return anterior
    return dominante if amplitud >= 0.7 else "CENTRO"


class LectorJoystick:
    def __init__(self, eje_x, eje_y):
        self.eje_x = eje_x
        self.eje_y = eje_y

    def leer(self):
        x, y = self.eje_x.voltage, self.eje_y.voltage
        if not all(isfinite(v) and -0.05 <= v <= 3.45 for v in (x, y)):
            raise ValueError("Voltaje del joystick fuera del rango del montaje a 3,3 V")
        return x, y

    def recibir(self, detener, publicar):
        publicar("JOYSTICK_CALIBRANDO", "Deja la palanca centrada y sin tocar")
        if detener.wait(1.0):
            return
        muestras = []
        for _ in range(10):
            muestras.append(self.leer())
            if detener.wait(0.05):
                return
        centros = []
        for eje in zip(*muestras):
            centro = median(eje)
            if max(eje) - min(eje) > 0.2 or not 0.7 < centro < 2.6:
                raise ValueError("Calibración inestable o sin margen para ambos sentidos. "
                                 "Suelta la palanca y vuelve a iniciar.")
            centros.append(centro)
        publicar("JOYSTICK_CALIBRADO", f"X={centros[0]:.3f} V Y={centros[1]:.3f} V")
        actual = candidato = "CENTRO"
        publicar("JOYSTICK_DIRECCION", actual)
        en_error = False
        while not detener.wait(0.05):
            try:
                x, y = self.leer()
            except (OSError, ValueError) as error:
                if not en_error:
                    publicar("JOYSTICK_ERROR_LECTURA", str(error))
                en_error = True
                candidato = actual
                continue
            if en_error:
                publicar("JOYSTICK_LECTURA_RECUPERADA", "")
                en_error = False
            nueva = direccion(x - centros[0], y - centros[1], actual)
            if nueva == candidato and nueva != actual:
                actual = nueva
                publicar("JOYSTICK_DIRECCION", actual)
            candidato = nueva


@contextmanager
def abrir_joystick(publicar, fabrica):
    board, i2c, ads1115, analog_in, button, _ = dependencias()
    with ExitStack() as recursos:
        bus = i2c(board.SCL, board.SDA)
        recursos.callback(bus.deinit)
        adc = ads1115(bus, address=0x48)
        lector = LectorJoystick(analog_in(adc, 0), analog_in(adc, 1))
        boton = recursos.enter_context(
            button("GPIO20", pull_up=True, bounce_time=0.02, pin_factory=fabrica)
        )
        boton.when_pressed = lambda: publicar("JOYSTICK_PULSACION")
        yield lector
