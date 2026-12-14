# -*- coding: utf-8 -*-
"""Dos motores con la misma interfaz de control."""

from pathlib import Path


class Audio:
    def __init__(self, padre, error, fin):
        from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput

        self.player = QMediaPlayer(padre)
        self.out = QAudioOutput(padre)
        self.player.setAudioOutput(self.out)
        self.player.errorOccurred.connect(lambda *args: error(self.player.errorString()))
        self.player.mediaStatusChanged.connect(
            lambda estado: fin() if estado == QMediaPlayer.MediaStatus.EndOfMedia else None
        )

    def cargar(self, ruta):
        from PyQt6.QtCore import QUrl

        self.player.stop()
        self.player.setSource(QUrl.fromLocalFile(str(Path(ruta).resolve())))

    def volumen(self, valor):
        self.out.setVolume(valor / 100)

    def mover(self, ms):
        self.player.setPosition(ms)

    def estado(self):
        return self.player.isPlaying(), self.player.position(), self.player.duration()

    def tocar(self, activar):
        if activar:
            self.player.play()
        else:
            self.player.pause()

    def cerrar(self):
        # En Windows, pausar conserva el archivo abierto incluso tras cerrar la ventana.
        from PyQt6.QtCore import QUrl

        self.player.stop()
        self.player.setSource(QUrl())


class Ensayo:
    """Transporte sin salida de sonido, para ensayar sin dispositivo de audio."""

    def __init__(self, padre, error, fin):
        from time import monotonic

        self.reloj = monotonic
        self.fin = fin
        self.activo = False
        self.pos = self.duracion = 0

    def cargar(self, ruta):
        self.activo = False
        self.pos = self.duracion = 0

    def estado(self):
        if self.activo:
            self.pos = int((self.reloj() - self.inicio) * 1000)
            if self.duracion and self.pos >= self.duracion:
                self.activo = False
                self.pos = self.duracion
                self.fin()
        return self.activo, self.pos, self.duracion

    def mover(self, ms):
        self.pos = ms
        self.inicio = self.reloj() - ms / 1000

    def volumen(self, valor):
        self.vol = valor

    def tocar(self, activar):
        if activar and not self.activo:
            self.mover(self.pos)
        elif not activar and self.activo:
            self.pos = int((self.reloj() - self.inicio) * 1000)
        self.activo = activar
