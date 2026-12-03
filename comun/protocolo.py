"""Contrato MotionDJ v1. Sin transporte ni dependencias de hardware."""
import re
from datetime import datetime, timezone
from uuid import UUID, uuid4

TIPOS = {
    "radar": {"PRESENCIA_DETECTADA", "PRESENCIA_PERDIDA", "RADAR_SIN_PRESENCIA",
              "RADAR_DISTANCIA", "RADAR_SIN_DATOS", "RADAR_ERROR_UART"},
    "rfid": {"RFID_PRESENTADO"},
    "encoder": {"GIRO_HORARIO", "GIRO_ANTIHORARIO", "PULSACION"},
    "joystick": {"JOYSTICK_DIRECCION", "JOYSTICK_PULSACION"},
}
DIRECCIONES = {"CENTRO", "ARRIBA", "ABAJO", "IZQUIERDA", "DERECHA"}
CAMPOS = {"version", "id", "sesion", "origen", "tipo", "valor", "instante", "secuencia"}


def validar(e):
    if not isinstance(e, dict) or set(e) != CAMPOS:
        raise ValueError("Campos de evento incorrectos")
    if type(e["version"]) is not int or e["version"] != 1:
        raise ValueError("Versión no admitida")
    for campo in ("id", "sesion"):
        v = e[campo]
        if not isinstance(v, str) or str(UUID(v)) != v:
            raise ValueError("UUID inválido")
    if type(e["secuencia"]) is not int or not 1 <= e["secuencia"] <= 2**53 - 1:
        raise ValueError("Secuencia inválida")
    fecha = e["instante"]
    if not isinstance(fecha, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", fecha
    ):
        raise ValueError("Fecha sin formato válido o zona horaria")
    datetime.fromisoformat(fecha.replace("Z", "+00:00"))
    origen, tipo, valor = e["origen"], e["tipo"], e["valor"]
    if not isinstance(origen, str) or not isinstance(tipo, str) or tipo not in TIPOS.get(origen, ()):
        raise ValueError("Origen o tipo desconocido")
    if tipo in ("PRESENCIA_DETECTADA", "RADAR_DISTANCIA"):
        valido = type(valor) is int and 0 <= valor <= 65535
    elif tipo == "RFID_PRESENTADO":
        valido = isinstance(valor, str) and re.fullmatch(r"perfil-[a-z]{1,24}", valor)
    elif tipo == "JOYSTICK_DIRECCION":
        valido = isinstance(valor, str) and valor in DIRECCIONES
    else:
        valido = valor is None
    if not valido:
        raise ValueError("Valor incompatible con el evento")


def crear(sesion, secuencia, origen, tipo, valor=None):
    evento = dict(version=1, id=str(uuid4()), sesion=sesion, secuencia=secuencia,
                  origen=origen, tipo=tipo, valor=valor,
                  instante=datetime.now(timezone.utc).isoformat(timespec="milliseconds"))
    validar(evento)
    return evento
