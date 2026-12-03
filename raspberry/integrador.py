"""MotionDJ AI · RFID, encoder, radar y joystick · Bloque 2.2C."""

import argparse
import signal
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from queue import Empty, SimpleQueue
from threading import Event

from raspberry.lector_encoder import abrir_encoder
from raspberry.lector_joystick import abrir_joystick, dependencias
from raspberry.lector_radar import abrir_radar
from raspberry.lector_rfid import abrir_rfid


INTERVALO_RFID = 0.2


def mostrar(evento):
    instante, tipo, valor = evento
    print(f"{instante.isoformat(timespec='milliseconds')} {tipo} {valor}".rstrip(),
          flush=True)


def sondear_rfid(lector, detener, publicar):
    while not detener.is_set():
        uid = lector.leer_presentacion()
        if uid is not None:
            publicar("RFID_PRESENTADO", uid)
        detener.wait(INTERVALO_RFID)


def ejecutar(mostrar_distancias=False, observar=None):
    eventos = SimpleQueue()
    detener = Event()
    cierre_solicitado = False

    def solicitar_cierre(signum, frame):
        nonlocal cierre_solicitado
        cierre_solicitado = True

    def publicar(tipo, valor=""):
        eventos.put((datetime.now().astimezone(), tipo, valor))

    def consumir(evento):
        if observar is not None:
            observar(evento)
            if evento[1] == "RFID_PRESENTADO":
                evento = (evento[0], evento[1], "(tarjeta)")
        mostrar(evento)

    # Ctrl+C solicita salir incluso durante la apertura, sin interrumpir una
    # adquisición o una liberación a medio camino.
    anterior = signal.signal(signal.SIGINT, solicitar_cierre)
    try:
        with (abrir_rfid() as lector, abrir_encoder(publicar) as fabrica, abrir_radar() as radar,
              abrir_joystick(publicar, fabrica) as joystick):
            with ThreadPoolExecutor(max_workers=3, thread_name_prefix="motiondj") as grupo:
                tareas = {}
                try:
                    if cierre_solicitado:
                        return
                    tareas["RFID"] = grupo.submit(sondear_rfid, lector, detener, publicar)
                    tareas["radar"] = grupo.submit(radar.recibir, detener, publicar,
                                                   mostrar_distancias)
                    tareas["joystick"] = grupo.submit(joystick.recibir, detener, publicar)
                    print("Listo | RFID BCM25, SPI0.0 | KY-040 BCM17/27/22, lgpio | "
                          "Radar /dev/serial0 | Joystick ADS1115 0x48, SW BCM20 | Ctrl+C", flush=True)
                    while not cierre_solicitado:
                        if any(tarea.done() and tarea.exception() for tarea in tareas.values()):
                            break
                        try:
                            consumir(eventos.get(timeout=0.1))
                        except Empty:
                            continue
                finally:
                    detener.set()
            for nombre, tarea in tareas.items():
                try:
                    tarea.result()
                except Exception as error:
                    raise RuntimeError(f"Fallo en el hilo {nombre}: {error}") from error
    finally:
        signal.signal(signal.SIGINT, anterior)
        # Los productores ya cerraron. Entregar también los eventos en tránsito.
        while True:
            try:
                evento = eventos.get_nowait()
            except Empty:
                break
            consumir(evento)


def main(mostrar_distancias=False):
    try:
        ejecutar(mostrar_distancias)
    except Exception as error:
        print(f"Error de integración ({type(error).__name__}): {error}", file=sys.stderr)
        return 1
    print("Cierre completo.", flush=True)
    return 0


if __name__ == "__main__":
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("--distancias", action="store_true",
                            help="mostrar cambios de distancia a lo sumo una vez por segundo")
    argumentos.add_argument("--verificar-joystick", action="store_true",
                            help="comprobar importaciones del joystick sin iniciar el integrador")
    opciones = argumentos.parse_args()
    if opciones.verificar_joystick:
        try:
            dependencias()
        except Exception as error:
            sys.exit(f"Error al cargar dependencias del joystick: {error}")
        print("Dependencias del joystick disponibles en", sys.executable)
    else:
        sys.exit(main(opciones.distancias))
