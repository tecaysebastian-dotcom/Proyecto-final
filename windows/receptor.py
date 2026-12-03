"""Receptor HTTP local del Bloque 3.1A."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from windows.procesamiento import Registro
from comun.protocolo import validar


def campos_unicos(pares):
    objeto = dict(pares)
    if len(objeto) != len(pares):
        raise ValueError("Clave repetida")
    return objeto


class Peticion(BaseHTTPRequestHandler):
    timeout = 3

    def log_message(self, formato, *args):
        pass  # El registro de aplicación contiene solo eventos validados.

    def responder(self, codigo, estado):
        datos = json.dumps({"estado": estado, "version": 1}).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        try:
            self.wfile.write(datos)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        if self.path == "/v1/salud":
            self.responder(200, "listo")
        else:
            self.responder(404, "ruta desconocida")

    def do_POST(self):
        if self.path != "/v1/eventos":
            return self.responder(404, "ruta desconocida")
        if self.headers.get_content_type() != "application/json":
            return self.responder(415, "se requiere application/json")
        if "Transfer-Encoding" in self.headers:
            return self.responder(400, "codificación no admitida")
        longitudes = self.headers.get_all("Content-Length", [])
        if not longitudes:
            return self.responder(411, "falta longitud")
        if len(longitudes) != 1 or not longitudes[0].isascii() or not longitudes[0].isdigit():
            return self.responder(400, "longitud inválida")
        if len(longitudes[0]) > 5 or int(longitudes[0]) > 8192:
            return self.responder(413, "mensaje demasiado grande")
        try:
            cantidad = int(longitudes[0])
            cuerpo = self.rfile.read(cantidad)
            if len(cuerpo) != cantidad:
                raise ValueError("Mensaje incompleto")
            evento = json.loads(cuerpo.decode("utf-8"), object_pairs_hook=campos_unicos)
            validar(evento)
        except TimeoutError:
            return self.responder(408, "tiempo agotado")
        except (ValueError, RecursionError):
            return self.responder(400, "JSON o evento inválido")
        resultado = self.server.registro.recibir(evento)
        self.responder({"aceptado": 201, "duplicado": 200, "conflicto": 409}[resultado], resultado)


def abrir(puerto, mostrar=print):
    servidor = ThreadingHTTPServer(("127.0.0.1", puerto), Peticion)
    servidor.registro = Registro(mostrar)
    return servidor


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--puerto", type=int, default=8765)
    with abrir(parser.parse_args().puerto) as servidor:
        print(f"Receptor listo en http://127.0.0.1:{servidor.server_port} | Ctrl+C", flush=True)
        try:
            servidor.serve_forever()
        except KeyboardInterrupt:
            pass
