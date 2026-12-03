
from gpiozero import RotaryEncoder, Button
from signal import pause

# Pines en numeración BCM
encoder = RotaryEncoder(
    a=17,
    b=27,
    max_steps=0,
    wrap=False
)

boton = Button(
    22,
    pull_up=True,
    bounce_time=0.05
)

print("=== MotionDJ AI - KY-040 ===")
print("Gira el encoder o presiona el botón.")
print("Ctrl+C para salir.\n")


def giro():
    print(f"Posición del encoder: {encoder.steps}")


def pulsacion():
    print("Botón presionado")


encoder.when_rotated = giro
boton.when_pressed = pulsacion

try:
    pause()
except KeyboardInterrupt:
    print("\nPrueba terminada.")
finally:
    encoder.close()
    boton.close()

