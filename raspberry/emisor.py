"""Cola FIFO acotada y un solo trabajador de red."""
import json
from collections import Counter
from http.client import HTTPConnection, HTTPSConnection, HTTPException
from queue import Queue, Empty, Full
from threading import Event, Thread
from urllib.parse import urlsplit


class Rechazo(Exception):
    """Respuesta definitiva del receptor."""


class Transporte:
    def __init__(self, url):
        destino = urlsplit(url)
        if (destino.scheme not in ("http", "https") or not destino.hostname
                or destino.username is not None or destino.password is not None
                or destino.path not in ("", "/") or destino.query or destino.fragment):
            raise ValueError("Se requiere una URL base HTTP(S) sin ruta ni credenciales")
        self.host = destino.hostname
        self.puerto = destino.port
        self.clase = HTTPSConnection if destino.scheme == "https" else HTTPConnection

    def __call__(self, cuerpo):
        conexion = self.clase(self.host, self.puerto, timeout=1)
        try:
            conexion.request("POST", "/v1/eventos", cuerpo, {"Content-Type": "application/json"})
            r = conexion.getresponse()
            if r.status in (408, 429) or 500 <= r.status <= 599:
                raise OSError(f"HTTP {r.status}")
            if r.status not in (200, 201):
                raise Rechazo(f"HTTP {r.status}")
            try:
                acuse = json.loads(r.read(2049))
            except (ValueError, RecursionError) as exc:
                raise OSError("Acuse ilegible") from exc
            esperado = "aceptado" if r.status == 201 else "duplicado"
            if acuse != {"version": 1, "estado": esperado}:
                raise OSError("Acuse incompatible")
            return esperado
        finally:
            conexion.close()


class Emisor:
    """El coordinador es el único productor y propietario del ciclo de vida."""

    def __init__(self, transporte, capacidad=128):
        self.transporte = transporte
        self.cola = Queue(maxsize=capacidad)
        self.cerrando = Event()
        self.cancelar = Event()
        self.resultados = Counter()
        self.descartados = 0
        self.hilo = Thread(target=self._trabajar, name="motiondj-http", daemon=True)

    def ofrecer(self, evento):
        if self.cerrando.is_set():
            return False
        try:
            self.cola.put_nowait(json.dumps(evento, separators=(",", ":")).encode())
            return True
        except Full:
            self.descartados += 1
            return False

    def _trabajar(self):
        while not self.cancelar.is_set():
            try:
                cuerpo = self.cola.get(timeout=0.05)
            except Empty:
                if self.cerrando.is_set() and self.cola.empty():
                    return
                continue
            estado = "sin_confirmar"
            for intento in range(3):
                try:
                    estado = self.transporte(cuerpo)
                    break
                except Rechazo:
                    estado = "rechazado"
                    break
                except (OSError, HTTPException):
                    if intento < 2 and self.cancelar.wait(0.1 * 2**intento):
                        break
            self.resultados[estado] += 1

    def __enter__(self):
        self.hilo.start()
        return self

    def __exit__(self, *exc):
        self.cerrando.set()
        self.hilo.join(3)
        if self.hilo.is_alive():
            self.cancelar.set()
            self.hilo.join(1.2)
        self.pendientes = self.cola.qsize()
