"""Secuencia de demostración local, sin GPIO."""
import argparse
import json
import time
from http.client import HTTPConnection, HTTPException
from uuid import uuid4

from comun.protocolo import crear


ESCENA = [
    ("radar", "RADAR_SIN_PRESENCIA", None), ("radar", "PRESENCIA_DETECTADA", 145),
    ("radar", "RADAR_DISTANCIA", 93), ("rfid", "RFID_PRESENTADO", "perfil-sebastian"),
    ("encoder", "GIRO_HORARIO", None), ("encoder", "GIRO_ANTIHORARIO", None),
    ("encoder", "PULSACION", None),
    *(("joystick", "JOYSTICK_DIRECCION", d) for d in
      ("CENTRO", "ARRIBA", "ABAJO", "IZQUIERDA", "DERECHA", "CENTRO")),
    ("joystick", "JOYSTICK_PULSACION", None), ("radar", "PRESENCIA_PERDIDA", None),
    ("radar", "RADAR_SIN_DATOS", None),
]


def enviar(evento, puerto, pausa=0.25):
    cuerpo = json.dumps(evento).encode()
    for intento in range(3):
        conexion = HTTPConnection("127.0.0.1", puerto, timeout=2)
        try:
            conexion.request("POST", "/v1/eventos", cuerpo, {"Content-Type": "application/json"})
            respuesta = conexion.getresponse()
            datos = respuesta.read()
            if respuesta.status in (200, 201):
                return json.loads(datos)["estado"]
            if respuesta.status < 500 and respuesta.status != 408:
                raise ValueError(f"Evento rechazado (HTTP {respuesta.status})")
            raise OSError(f"HTTP {respuesta.status}")
        except (OSError, HTTPException) as error:
            if intento == 2:
                raise ConnectionError("Sin confirmación tras tres intentos. Revisa el receptor.") from error
        finally:
            conexion.close()
        time.sleep(pausa * 2**intento)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--puerto", type=int, default=8765)
    parser.add_argument("--duplicado", action="store_true", help="reenviar el último evento")
    opciones = parser.parse_args()
    sesion = str(uuid4())
    try:
        for numero, (origen, tipo, valor) in enumerate(ESCENA, 1):
            evento = crear(sesion, numero, origen, tipo, valor)
            print(numero, tipo, enviar(evento, opciones.puerto))
        if opciones.duplicado:
            print("Reenvío:", enviar(evento, opciones.puerto))
    except (ValueError, ConnectionError) as error:
        raise SystemExit(str(error))
