# -*- coding: utf-8 -*-
"""Alternativa de ensayo para macOS con PySide6 sin módulo multimedia."""

from ctypes import (
    CDLL,
    CFUNCTYPE,
    c_void_p as P,
    c_char_p as S,
    c_double as D,
    c_float as F,
    c_bool as B,
)
from os import fsencode

av = CDLL("/System/Library/Frameworks/AVFoundation.framework/AVFoundation")
objc = CDLL("/usr/lib/libobjc.A.dylib")
objc.objc_getClass.argtypes = [S]
objc.objc_getClass.restype = P
objc.sel_registerName.argtypes = [S]
objc.sel_registerName.restype = P


def msg(obj, selector, result=None, *args):
    types = [k for k, v in args]
    fn = CFUNCTYPE(result, P, P, *types)(("objc_msgSend", objc))
    return fn(obj, objc.sel_registerName(selector.encode()), *(v for k, v in args))


class AudioMac:
    def __init__(self, padre, error, fin):
        self.p = None
        self.error, self.fin = error, fin
        self.activo = False
        self.vol = 0.35

    def cargar(self, ruta):
        self.activo = False
        if self.p:
            msg(self.p, "stop")
            msg(self.p, "release")
        nombre = msg(
            objc.objc_getClass(b"NSString"), "stringWithUTF8String:", P, (S, fsencode(ruta))
        )
        url = msg(objc.objc_getClass(b"NSURL"), "fileURLWithPath:", P, (P, nombre))
        a = msg(objc.objc_getClass(b"AVAudioPlayer"), "alloc", P)
        self.p = msg(a, "initWithContentsOfURL:error:", P, (P, url), (P, None))
        if not self.p:
            self.error("No se pudo abrir la pista")
        else:
            msg(self.p, "setVolume:", None, (F, self.vol))

    def volumen(self, valor):
        self.vol = valor / 100
        if self.p:
            msg(self.p, "setVolume:", None, (F, self.vol))

    def mover(self, ms):
        if self.p:
            msg(self.p, "setCurrentTime:", None, (D, ms / 1000))

    def estado(self):
        if not self.p:
            return False, 0, 0
        activo = msg(self.p, "isPlaying", B)
        if self.activo and not activo:
            self.activo = False
            self.fin()
        return (
            activo,
            int(1000 * msg(self.p, "currentTime", D)),
            int(1000 * msg(self.p, "duration", D)),
        )

    def tocar(self, activar):
        if self.p:
            self.activo = activar
            if activar:
                if not msg(self.p, "play", B):
                    self.activo = False
                    self.error("No se pudo iniciar el audio del Mac")
            else:
                msg(self.p, "pause")
