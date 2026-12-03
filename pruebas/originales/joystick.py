
import time

import board
from gpiozero import Button
from adafruit_ads1x15.ads1115 import ADS1115
from adafruit_ads1x15.analog_in import AnalogIn

# Configuración
ADS_ADDRESS = 0x48
BUTTON_GPIO = 20
DEAD_ZONE = 0.7  # Voltios alrededor del centro, ajustable

try:
    i2c = board.I2C()
    ads = ADS1115(i2c, address=ADS_ADDRESS)

    eje_x = AnalogIn(ads, 0)
    eje_y = AnalogIn(ads, 1)

    boton = Button(BUTTON_GPIO, pull_up=True, bounce_time=0.05)

except Exception as error:
    print("Error inicializando el hardware:")
    print(error)
    print("Revisa que el ADS1115 aparezca en la dirección 0x48.")
    raise SystemExit(1)

print("JOYSTICK KY-023 + ADS1115")
print("Deja el joystick centrado durante la calibración...")

time.sleep(1)

centro_x = sum(eje_x.voltage for _ in range(10)) / 10
centro_y = sum(eje_y.voltage for _ in range(10)) / 10

print(f"Centro X: {centro_x:.3f} V")
print(f"Centro Y: {centro_y:.3f} V")
print("Mueve el joystick. Ctrl+C para terminar.\n")


def detectar_direccion(x, y):
    diferencia_x = x - centro_x
    diferencia_y = y - centro_y

    if abs(diferencia_x) < DEAD_ZONE and abs(diferencia_y) < DEAD_ZONE:
        return "CENTRO"

    if abs(diferencia_x) >= abs(diferencia_y):
        return "DERECHA" if diferencia_x > 0 else "IZQUIERDA"

    return "ARRIBA" if diferencia_y > 0 else "ABAJO"


try:
    while True:
        x = eje_x.voltage
        y = eje_y.voltage

        direccion = detectar_direccion(x, y)
        pulsado = boton.is_pressed

        print(
            f"X: {x:.3f} V | "
            f"Y: {y:.3f} V | "
            f"Direccion: {direccion:10} | "
            f"Boton: {'PRESIONADO' if pulsado else 'LIBRE'}",
            flush=True,
        )

        time.sleep(0.2)

except KeyboardInterrupt:
    print("\nPrueba finalizada.")

finally:
    boton.close()
