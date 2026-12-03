"""Entrada opcional para el futuro despliegue autorizado en la Pi."""
import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

from raspberry.adaptador import Adaptador
from raspberry.emisor import Emisor, Transporte
from raspberry.integrador import ejecutar


def main(url, archivo, distancias):
    perfiles = json.loads(Path(archivo).read_text(encoding="utf-8-sig")) if archivo else {}
    if not isinstance(perfiles, dict):
        raise ValueError("El mapa de perfiles debe ser un objeto JSON")
    adaptador = Adaptador(perfiles)
    locales = Counter()
    with Emisor(Transporte(url)) as emisor:
        def observar(entrada):
            try:
                evento = adaptador.convertir(entrada)
            except (ValueError, TypeError):
                locales["invalidos"] += 1
                return
            if evento is None:
                locales["omitidos"] += 1
            else:
                emisor.ofrecer(evento)
        try:
            ejecutar(distancias, observar)
        finally:
            print("Eventos locales:", dict(locales))
    print("HTTP:", dict(emisor.resultados), "cola llena:", emisor.descartados,
          "pendientes:", emisor.pendientes, "hilo activo:", emisor.hilo.is_alive())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--receptor", default=os.getenv("MOTIONDJ_RECEPTOR"))
    p.add_argument("--perfiles", help="archivo JSON privado de UID a alias")
    p.add_argument("--distancias", action="store_true")
    args = p.parse_args()
    if not args.receptor:
        p.error("Indica --receptor o MOTIONDJ_RECEPTOR")
    try:
        main(args.receptor, args.perfiles, args.distancias)
    except Exception as error:
        sys.exit(f"Error del puente: {error}")
