"""Eventos del KY-040 mediante una fábrica lgpio de uso exclusivo."""

from contextlib import ExitStack, contextmanager


@contextmanager
def abrir_encoder(publicar):
    """Publica un evento por paso o pulsación; cierra también el arranque parcial."""
    from gpiozero import Button, RotaryEncoder
    from gpiozero.pins.lgpio import LGPIOFactory

    with ExitStack() as recursos:
        fabrica = LGPIOFactory()
        recursos.callback(fabrica.close)
        encoder = recursos.enter_context(
            RotaryEncoder(a="GPIO17", b="GPIO27", max_steps=0, pin_factory=fabrica)
        )
        boton = recursos.enter_context(
            Button("GPIO22", pull_up=True, bounce_time=0.05, pin_factory=fabrica)
        )
        encoder.when_rotated_clockwise = lambda: publicar("GIRO_HORARIO")
        encoder.when_rotated_counter_clockwise = lambda: publicar("GIRO_ANTIHORARIO")
        boton.when_pressed = lambda: publicar("PULSACION")
        yield fabrica
