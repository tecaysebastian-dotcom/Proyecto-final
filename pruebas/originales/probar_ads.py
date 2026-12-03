
import time
import board
import busio
import adafruit_ads1x15.ads1115 as ADS
from adafruit_ads1x15.analog_in import AnalogIn

# Inicializar comunicación I2C
i2c = busio.I2C(board.SCL, board.SDA)

# Crear instancia del ADS1115
ads = ADS.ADS1115(i2c, address=0x48)

# Configurar los cuatro canales analógicos
canales = [
    AnalogIn(ads, 0),
    AnalogIn(ads, 1),
    AnalogIn(ads, 2),
    AnalogIn(ads, 3),
]

print("CyberGuard - Prueba del ADS1115")
print("Presiona Ctrl+C para finalizar.\n")

try:
    while True:
        for i, canal in enumerate(canales):
            print(
                f"A{i}: {canal.voltage:.3f} V",
                end=" | "
            )

        print()
        time.sleep(1)

except KeyboardInterrupt:
    print("\nPrueba finalizada.")
