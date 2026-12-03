
import time
from pirc522 import RFID

print("=== MotionDJ AI - Prueba RFID ===")

lector = None

try:
    lector = RFID(pin_rst=22, pin_irq=None)

    print("Lector inicializado")
    print("Acerca una tarjeta o llavero...\n")

    ultimo_uid = None

    while True:
        error, _ = lector.request()

        if not error:
            error_uid, uid = lector.anticoll()

            if not error_uid:
                uid_texto = "-".join(f"{byte:02X}" for byte in uid)

                if uid_texto != ultimo_uid:
                    print(f"RFID detectado: {uid_texto}")
                    ultimo_uid = uid_texto
        else:
            ultimo_uid = None

        time.sleep(0.2)

except KeyboardInterrupt:
    print("\nPrueba terminada.")

except Exception as error:
    print(f"Error: {error}")

finally:
    if lector is not None:
        lector.cleanup()
