
import serial

PUERTO = "/dev/serial0"
BAUDIOS = 256000

CABECERA = bytes.fromhex("F4 F3 F2 F1")
FINAL = bytes.fromhex("F8 F7 F6 F5")

ESTADOS = {
    0: "SIN PRESENCIA",
    1: "PERSONA EN MOVIMIENTO",
    2: "PERSONA QUIETA",
    3: "MOVIMIENTO Y PRESENCIA ESTATICA",
}


def procesar_trama(datos):
    # Información básica del protocolo LD2410C.
    if len(datos) < 13:
        return

    if datos[0] not in (1, 2) or datos[1] != 0xAA:
        return

    if datos[-2:] != b"\x55\x00":
        return

    estado = datos[2]

    distancia_movimiento = int.from_bytes(
        datos[3:5], "little"
    )

    energia_movimiento = datos[5]

    distancia_estatica = int.from_bytes(
        datos[6:8], "little"
    )

    energia_estatica = datos[8]

    distancia_deteccion = int.from_bytes(
        datos[9:11], "little"
    )

    print("\n------------------------------")
    print("MotionDJ AI - RADAR LD2410C")
    print("------------------------------")

    print("Estado:", ESTADOS.get(estado, "DESCONOCIDO"))
    print("Distancia:", distancia_deteccion, "cm")
    print("Movimiento:", distancia_movimiento, "cm")
    print("Energia movimiento:", energia_movimiento)
    print("Estatica:", distancia_estatica, "cm")
    print("Energia estatica:", energia_estatica)


def ejecutar():
    print("=== PRUEBA RADAR LD2410C ===")
    print("Puerto:", PUERTO)
    print("Baudios:", BAUDIOS)
    print("Acercate y alejate del radar.")
    print("Ctrl+C para terminar.\n")

    buffer = bytearray()

    with serial.Serial(
        PUERTO,
        BAUDIOS,
        timeout=0.2,
    ) as radar:

        while True:
            fragmento = radar.read(256)

            if fragmento:
                buffer.extend(fragmento)

            while True:
                inicio = buffer.find(CABECERA)

                if inicio == -1:
                    # Conservar posibles bytes iniciales
                    # de una cabecera incompleta.
                    if len(buffer) > 3:
                        del buffer[:-3]
                    break

                if inicio > 0:
                    del buffer[:inicio]

                if len(buffer) < 6:
                    break

                longitud = int.from_bytes(
                    buffer[4:6], "little"
                )

                # Evitar longitudes incorrectas.
                if longitud < 13 or longitud > 512:
                    del buffer[0]
                    continue

                total = 4 + 2 + longitud + 4

                if len(buffer) < total:
                    break

                trama = bytes(buffer[:total])

                if trama[-4:] == FINAL:
                    procesar_trama(trama[6:-4])
                    del buffer[:total]
                else:
                    del buffer[0]

            # Evitar crecimiento indefinido.
            if len(buffer) > 4096:
                buffer.clear()


if __name__ == "__main__":
    try:
        ejecutar()
    except KeyboardInterrupt:
        print("\nPrueba finalizada.")
    except serial.SerialException as error:
        print("\nERROR DE COMUNICACION UART:")
        print(error)
        print("Verifica el puerto, permisos y conexiones.")
