# -*- coding: utf-8 -*-
"""Biblioteca compartida, favoritos e historial por alias local."""

import json
import os
import tempfile
from pathlib import Path


# Claves del contrato v1. Los identificadores físicos se quedan en la Pi.
PERFILES = {
    "Invitado": ("Invitado", "#bac3d5"),
    "perfil-sebastian": ("Sebastián", "#ff727d"),
    "perfil-javi": ("Javi", "#c098ff"),
    "perfil-wanako": ("Wenako", "#70b4ff"),
}


def identidad(alias):
    return PERFILES.get(alias, (alias, "#bac3d5"))


def leer(carpeta):
    archivo = carpeta / "biblioteca.json"
    if not archivo.exists():
        return {}
    datos = json.loads(archivo.read_text(encoding="utf-8"))
    if not isinstance(datos, dict) or datos.get("version") != 1:
        raise ValueError("Versión de biblioteca no compatible")
    if not isinstance(datos.get("perfil"), str) or not isinstance(datos.get("perfiles"), dict):
        raise ValueError("Faltan perfiles")
    for lista in [datos.get("archivos"), *datos["perfiles"].values()]:
        if not isinstance(lista, list) or not all(isinstance(s, str) for s in lista):
            raise ValueError("Lista de archivos inválida")
    historial = datos.get("historial", {})
    if not isinstance(historial, dict) or any(
        not isinstance(conteos, dict)
        or any(type(n) is not int or n < 1 for n in conteos.values())
        for conteos in historial.values()
    ):
        raise ValueError("Historial inválido")
    return datos


def guardar(carpeta, pistas, perfil, favoritos, historial, reserva=None):
    datos = dict(
        version=1,
        archivos=list(map(str, pistas)),
        perfil=perfil,
        perfiles={k: sorted(map(str, v)) for k, v in favoritos.items()},
        historial={k: {str(p): n for p, n in v.items()} for k, v in historial.items()},
    )
    if reserva:
        datos.update({k: reserva[k] for k in ("listas", "activas", "fichas") if k in reserva})
    with tempfile.NamedTemporaryFile("w", dir=carpeta, encoding="utf-8", delete=False) as tmp:
        json.dump(datos, tmp, ensure_ascii=False, indent=2)
    try:
        os.replace(tmp.name, carpeta / "biblioteca.json")
    finally:
        Path(tmp.name).unlink(missing_ok=True)
