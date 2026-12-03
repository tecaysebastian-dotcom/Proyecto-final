"""Traduce la tupla del coordinador 2.2C al contrato publicado v1."""
import re
from uuid import uuid4

from comun.protocolo import TIPOS, validar

ORIGEN = {tipo: origen for origen, tipos in TIPOS.items() for tipo in tipos}


class Adaptador:
    """Una instancia por sesión, llamada desde el consumidor del coordinador."""

    def __init__(self, perfiles):
        self.perfiles = dict(perfiles)
        for uid, alias in self.perfiles.items():
            if (not re.fullmatch(r"(?:[0-9A-F]{2}-){3}(?:[0-9A-F]{2}-){0,3}[0-9A-F]{2}", uid)
                    or len(uid.split("-")) not in (4, 7)
                    or not isinstance(alias, str) or not re.fullmatch(r"perfil-[a-z]{1,24}", alias)):
                raise ValueError("Entrada inválida en el mapa local de perfiles")
        self.sesion = str(uuid4())
        self.secuencia = 0

    def convertir(self, entrada):
        instante, tipo, valor = entrada
        origen = ORIGEN.get(tipo)
        if origen is None:
            return None
        if origen == "rfid":
            valor = self.perfiles.get(valor)
            if valor is None:
                return None
        elif tipo in ("RADAR_DISTANCIA", "PRESENCIA_DETECTADA"):
            medida = re.fullmatch(r"([0-9]{1,5}) cm", valor)
            if not medida:
                raise ValueError("Medida inválida")
            valor = int(medida[1])
        elif tipo != "JOYSTICK_DIRECCION":
            valor = None
        evento = dict(version=1, id=str(uuid4()), sesion=self.sesion, origen=origen,
                      tipo=tipo, valor=valor, instante=instante.isoformat(),
                      secuencia=self.secuencia + 1)
        validar(evento)
        self.secuencia += 1
        return evento
