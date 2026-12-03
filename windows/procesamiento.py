"""Procesamiento local y deduplicación acotada al proceso receptor."""
from collections import OrderedDict
from threading import Lock


class Registro:
    def __init__(self, mostrar=print, capacidad=4096):
        self.recientes = OrderedDict()
        self.lock = Lock()
        self.mostrar = mostrar
        self.capacidad = capacidad

    def recibir(self, evento):
        with self.lock:
            anterior = self.recientes.get(evento["id"])
            if anterior is not None:
                return "duplicado" if anterior == evento else "conflicto"
            valor = evento["valor"]
            if evento["origen"] == "rfid":
                valor = "(perfil reconocido)"
            elif evento["tipo"] in ("PRESENCIA_DETECTADA", "RADAR_DISTANCIA"):
                valor = f"{valor} cm"
            self.mostrar(f"{evento['instante']}  #{evento['secuencia']:04}  "
                         f"{evento['origen']:8} {evento['tipo']}  "
                         f"{valor if valor is not None else ''}".rstrip())
            self.recientes[evento["id"]] = evento
            if len(self.recientes) > self.capacidad:
                self.recientes.popitem(last=False)
            return "aceptado"
