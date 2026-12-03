"""Recepción de informes HLK-LD2410C y estado consultable desde otros hilos."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from threading import Lock
from time import monotonic


CABECERA = bytes.fromhex("F4 F3 F2 F1")
FINAL = bytes.fromhex("F8 F7 F6 F5")
CADUCIDAD = 2.0  # segundos desde la última trama válida, medidos con reloj monotónico


class Decodificador:
    """Reconstruye los informes básico y de ingeniería en un flujo de bytes."""

    def __init__(self):
        self.buffer = bytearray()

    def alimentar(self, fragmento):
        self.buffer.extend(fragmento)
        buscar = 0
        pendiente = None
        while True:
            inicio = self.buffer.find(CABECERA, buscar)
            if inicio < 0:
                # Guardar la trama incompleta o, como máximo, un prefijo de cabecera.
                conservar_desde = pendiente if pendiente is not None else max(0, len(self.buffer) - 3)
                del self.buffer[:conservar_desde]
                return
            buscar = inicio + 1
            if len(self.buffer) < inicio + 6:
                if pendiente is None:
                    pendiente = inicio
                continue
            longitud = int.from_bytes(self.buffer[inicio + 4:inicio + 6], "little")
            if not 13 <= longitud <= 512:
                continue
            fin = inicio + 6 + longitud + 4
            if fin > len(self.buffer):
                if pendiente is None:
                    pendiente = inicio
                # Una longitud corrupta puede ocultar otra cabecera ya completa.
                continue
            datos = self.buffer[inicio + 6:fin - 4]
            if (self.buffer[fin - 4:fin] != FINAL or datos[0] not in (1, 2)
                    or datos[1] != 0xAA or datos[-2:] != b"\x55\x00"
                    or datos[2] not in (0, 1, 2, 3)):
                continue
            presente = datos[2] != 0
            distancia = int.from_bytes(datos[9:11], "little") if presente else None
            del self.buffer[:fin]
            pendiente = None
            buscar = 0
            yield presente, distancia


@dataclass(frozen=True)
class Muestra:
    presente: bool
    distancia_cm: int | None
    recibida: datetime


@dataclass(frozen=True)
class EstadoRadar:
    estado: str = "ESPERANDO"
    ultima_trama: Muestra | None = None

    @property
    def distancia_cm(self):
        """Distancia vigente. La muestra histórica conserva su propia fecha."""
        if self.estado == "PRESENTE":
            return self.ultima_trama.distancia_cm
        return None


class LectorRadar:
    def __init__(self, puerto):
        self.puerto = puerto
        self._lock = Lock()
        self._estado = EstadoRadar()

    def consultar(self):
        """Devuelve una instantánea inmutable del estado y de la última trama."""
        with self._lock:
            return self._estado

    def _actualizar(self, estado, muestra=None):
        with self._lock:
            previo = self._estado
            self._estado = EstadoRadar(estado, muestra or previo.ultima_trama)
            return previo.estado

    def recibir(self, detener, publicar, mostrar_distancias=False):
        """Único escritor del estado. Una avería serie deja operativos RFID y encoder."""
        decodificador = Decodificador()
        ultima_valida = monotonic()
        ultimo_fragmento = ultima_valida
        proximo_detalle = ultima_valida
        distancia_impresa = None
        while not detener.is_set():
            try:
                fragmento = self.puerto.read(256)
            except OSError as error:  # incluye serial.SerialException
                if not detener.is_set():
                    self._actualizar("ERROR_UART")
                    publicar("RADAR_ERROR_UART", f"{type(error).__name__}: {error}")
                return
            if detener.is_set():
                return
            ahora = monotonic()
            if ahora - ultima_valida >= CADUCIDAD and self.consultar().estado != "SIN_DATOS":
                self._actualizar("SIN_DATOS")
                publicar("RADAR_SIN_DATOS", "sin tramas válidas recientes")
            if fragmento:
                if ahora - ultimo_fragmento >= CADUCIDAD:
                    decodificador.buffer.clear()
                ultimo_fragmento = ahora
            for presente, distancia in decodificador.alimentar(fragmento):
                ultima_valida = ahora
                muestra = Muestra(presente, distancia, datetime.now().astimezone())
                estado = "PRESENTE" if presente else "AUSENTE"
                anterior = self._actualizar(estado, muestra)
                if anterior != estado:
                    if presente:
                        publicar("PRESENCIA_DETECTADA", f"{distancia} cm")
                    elif anterior == "PRESENTE":
                        publicar("PRESENCIA_PERDIDA", "ausencia confirmada por el radar")
                    else:
                        publicar("RADAR_SIN_PRESENCIA", "ausencia confirmada por el radar")
                    distancia_impresa = distancia
                    proximo_detalle = ahora + 1
                elif (mostrar_distancias and presente and ahora >= proximo_detalle
                      and distancia != distancia_impresa):
                    publicar("RADAR_DISTANCIA", f"{distancia} cm")
                    distancia_impresa = distancia
                    proximo_detalle = ahora + 1


@contextmanager
def abrir_radar():
    import serial

    with serial.Serial("/dev/serial0", 256000, bytesize=serial.EIGHTBITS,
                      parity=serial.PARITY_NONE, stopbits=serial.STOPBITS_ONE,
                      timeout=0.2) as puerto:
        yield LectorRadar(puerto)
