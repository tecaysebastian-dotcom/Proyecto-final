# -*- coding: utf-8 -*-
"""MotionDJ. Ejecutar desde la raíz con python -m windows.interfaz."""

import argparse
import math
import sys
from threading import Event
from queue import PriorityQueue
from itertools import count
from windows import biblioteca, analisis
from windows.audio import Ensayo
from windows.bpm import estimar_bpm_archivo
from windows.motor_musical import AdaptadorReproductor, SAMPLE_RATE
from windows.mezcla import titulo_limpio, planificar, preparar
from concurrent.futures import ThreadPoolExecutor
import time
from pathlib import Path
from threading import Thread
from uuid import uuid4

from importlib.util import find_spec

if find_spec("PyQt6") is None:
    if sys.platform != "darwin":
        raise SystemExit("Instala PyQt6 con python -m pip install -r requirements-gui.txt")
    from PySide6 import QtWidgets as W, QtCore as C, QtGui as G
    from PySide6.QtCore import Signal
    from windows.audio_mac import AudioMac as Audio

    MOTOR = "PySide6 · macOS"
else:
    from PyQt6 import QtWidgets as W, QtCore as C, QtGui as G
    from PyQt6.QtCore import pyqtSignal as Signal
    from windows.audio import Audio as AudioClasico
    Audio = AdaptadorReproductor

    MOTOR = "PyQt6"

from comun.protocolo import crear
from windows.musica import ejemplos
from windows.controlador import Controlador, Entrada
from windows.receptor import abrir
from windows.simulador import ESCENA

CSS = """
QWidget { color: #f6f5ff; font-family: 'Segoe UI', 'Helvetica Neue', sans-serif; font-size:14px; }
QWidget#fondo { background:#101017; }
QFrame#panel { background:#1b1b27; border-radius:16px; }
QLabel#titulo { font-size:26px; font-weight:700; }
QLabel#sub { color:#aaaabd; font-size:13px; }
QLabel#marca { color:#c4abff; font-size:13px; font-weight:700; }
QPushButton { background:#29293a; border:1px solid #38384b; border-radius:10px; padding:10px 15px; font-weight:600; }
QPushButton:hover { background:#45405f; }
QPushButton:pressed { background:#585176; }
QPushButton#principal { background:#c1a4ff; color:#211730; border:0; }
QPushButton#principal:hover { background:#dfceff; }
QPushButton:checked { color:#74ebcf; border-color:#74ebcf; }
QLineEdit,QListWidget,QPlainTextEdit { background:#181822; border:1px solid #303042; border-radius:10px; padding:9px; }
QListWidget::item { padding:11px; border-radius:7px; }
QListWidget::item:selected { background:#393051; color:#e6d8ff; }
QSlider::groove:horizontal { height:5px; background:#39394b; border-radius:2px; }
QSlider::sub-page:horizontal { background:#c1a4ff; border-radius:2px; }
QSlider::handle:horizontal { background:white; width:13px; margin:-4px 0; border-radius:6px; }
QSlider { min-height:21px; }
QComboBox { background:#29293a; color:#f9f8ff; border:1px solid #44405c; border-radius:8px; padding:8px; }
QComboBox QAbstractItemView { background:#242134; color:white; selection-background-color:#51456f; }
QCheckBox::indicator { width:17px; height:17px; border-radius:5px; border:1px solid #797491; background:#242330; }
QCheckBox::indicator:checked { background:#75e8c9; border:3px solid #37314c; width:13px; height:13px; }
QLabel#verde { color:#75e8c9; font-weight:600; font-size:13px; }
QPushButton#mini { padding:7px 10px; }
QPlainTextEdit { font-family: Menlo,Consolas,monospace; font-size:12px; }
"""


def label(text, style=""):
    w = W.QLabel(text)
    w.setTextFormat(C.Qt.TextFormat.PlainText)
    w.setObjectName(style)
    return w


def boton(text, accion, estilo=""):
    b = W.QPushButton(text)
    b.clicked.connect(lambda checked=False: accion())
    b.setObjectName(estilo)
    return b


def fila(padre, *items):
    layout = W.QHBoxLayout()
    layout.setSpacing(10)
    for item in items:
        if item is None:
            layout.addStretch()
        elif isinstance(item, W.QLayout):
            layout.addLayout(item)
        else:
            layout.addWidget(item)
    padre.addLayout(layout)
    return layout


def caja(w, margen=24):
    l = W.QVBoxLayout(w)
    l.setContentsMargins(margen, margen, margen, margen)
    l.setSpacing(15)
    return l


def panel():
    w = W.QFrame()
    w.setObjectName("panel")
    return w


def ventana(nombre, ancho, alto):
    w = W.QWidget()
    w.setObjectName("fondo")
    w.setWindowTitle("MotionDJ  /  " + nombre)
    w.resize(ancho, alto)
    return w


def mostrar(w):
    w.show()
    w.raise_()
    w.activateWindow()


def reloj(ms):
    return "%d:%02d" % divmod(ms // 1000, 60)


class Portada(W.QWidget):
    """Ilustración paramétrica de la pista. No representa una FFT."""

    indice = 0

    def __init__(self):
        super().__init__()
        self.setFixedSize(280, 280)

    def paintEvent(self, event):
        p = G.QPainter(self)
        p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        grad = G.QLinearGradient(0, 0, 240, 280)
        tonos = [
            ("#281761", "#9455fa", "#ff9dba"),
            ("#12304b", "#088eaa", "#88fccc"),
            ("#46142e", "#df4b64", "#ffbf76"),
        ][self.indice % 3]
        for pos, color in zip((0, 0.65, 1), tonos):
            grad.setColorAt(pos, G.QColor(color))
        p.setPen(C.Qt.PenStyle.NoPen)
        p.setBrush(G.QBrush(grad))
        p.drawRoundedRect(self.rect(), 16, 16)
        p.translate(140, 140)
        p.setBrush(C.Qt.BrushStyle.NoBrush)
        for i in range(67):
            p.setPen(G.QPen(G.QColor(255, 255, 255, 90 + i * 2), 1.05))
            p.rotate(2.7 + self.indice % 3 * 0.6)
            r = 40 + 17 * math.sin(i * 0.08)
            p.drawEllipse(C.QPointF(9, 0), r, 106 - i * 0.38)
        p.end()


class Espectro(W.QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(62)
        self.niveles = []
        self.setToolTip("FFT de la pista · bandas logarítmicas de 31 Hz a 8 kHz")

    def paintEvent(self, event):
        p = G.QPainter(self)
        p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        p.setPen(C.Qt.PenStyle.NoPen)
        grad = G.QLinearGradient(0, 0, self.width(), 0)
        grad.setColorAt(0, G.QColor("#75e8c9"))
        grad.setColorAt(0.56, G.QColor("#bfa6ff"))
        grad.setColorAt(1, G.QColor("#fc9bc9"))
        p.setBrush(G.QBrush(grad))
        ancho = self.width() / (len(analisis.BORDES) - 1)
        for i, valor in enumerate(self.niveles):
            alto = max(2, float(valor) / 255 * (self.height() - 3))
            p.drawRoundedRect(C.QRectF(i * ancho, self.height() - alto, ancho * 0.68, alto), 2, 2)
        p.end()


class Perilla(W.QDial):
    def paintEvent(self, event):
        p = G.QPainter(self)
        p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        p.translate(self.width() / 2, self.height() / 2)
        p.setPen(G.QPen(G.QColor("#39394c"), 5))
        p.drawEllipse(C.QPointF(), 36, 36)
        p.setPen(G.QPen(G.QColor("#bc9bfd"), 5))
        p.drawArc(C.QRectF(-36, -36, 72, 72), 225 * 16, -self.value() * 270 * 16 // 20)
        p.setPen(G.QColor("#f6f5ff"))
        p.drawText(
            C.QRectF(-34, -20, 68, 40), C.Qt.AlignmentFlag.AlignCenter, str(self.value() * 5) + " %"
        )
        p.end()


class Principal(W.QWidget):
    recibido = Signal(dict)
    analizado = Signal(object)
    ritmo = Signal(object, float)

    def __init__(self, puerto=8765, carpeta=None, ensayo=False, clasico=False):
        super().__init__()
        self.setObjectName("fondo")
        self.setWindowTitle("MotionDJ AI  /  Reproductor")
        self.resize(966, 620)
        self.carpeta = (
            Path(carpeta)
            if carpeta
            else Path(
                C.QStandardPaths.writableLocation(
                    C.QStandardPaths.StandardLocation.AppLocalDataLocation
                )
            )
        )
        self.carpeta.mkdir(parents=True, exist_ok=True)
        self.lectura_ok = True
        try:
            datos = biblioteca.leer(self.carpeta)
        except (OSError, ValueError):
            self.lectura_ok = False
            datos = {}
        self.pistas = ejemplos(self.carpeta)
        self.archivos = [Path(a) for a in datos.get("archivos", [])]
        for ruta in self.archivos:
            if ruta.is_file() and ruta not in self.pistas:
                self.pistas.append(ruta)
        self.indice = 0
        # Preservar datos de versiones anteriores sin activarlos en el reproductor.
        self.reserva = {k: datos[k] for k in ("listas", "activas", "fichas") if k in datos}
        self.perfil = datos.get("perfil", "Invitado")
        if self.perfil not in biblioteca.PERFILES:
            self.perfil = "Invitado"
        # Conservamos las preferencias antiguas sin ofrecer esos perfiles en la interfaz.
        self.favoritos = {k: set(map(Path, v)) for k, v in datos.get("perfiles", {}).items()}
        self.historial = {k: {Path(p): n for p, n in v.items()}
                          for k, v in datos.get("historial", {}).items()}
        self.registrada = False
        for nombre in biblioteca.PERFILES:
            self.favoritos.setdefault(nombre, set())
        self.ensayo = ensayo
        self.vectores = {}
        self.matrices = {}
        self.recomendadas = {}
        self.cola = PriorityQueue()
        self.orden = count()
        self.cierre = Event()
        self.analizado.connect(self.resultado, C.Qt.ConnectionType.QueuedConnection)
        self.ultimo = None
        self.servidor = None
        self.sesion = str(uuid4())
        self.contador = 0
        self.total = 0
        self.controlador = Controlador()
        self.crear_principal()
        motor = AudioClasico if clasico and MOTOR == "PyQt6" else Audio
        try:
            self.audio = (Ensayo if ensayo else motor)(self, self.error, self.fin_pista)
        except Exception as exc:
            if motor is not AdaptadorReproductor or ensayo:
                raise
            self.audio = AudioClasico(self, self.error, self.fin_pista)
            self.error(f"Modo clásico sin mezcla. Comprueba el dispositivo de audio. {exc}")
        self.dj = getattr(self.audio, "automatico", None)
        self.controles_dj.setVisible(self.dj is not None)
        self.bpms = {}
        self.precarga = None
        self.plan = None
        self.manual = False
        self.preparador = ThreadPoolExecutor(max_workers=1, thread_name_prefix="precarga") if self.dj else None
        self.crear_biblioteca()
        self.crear_monitor()
        self.ritmo.connect(self.registrar_ritmo, C.Qt.ConnectionType.QueuedConnection)
        self.worker = Thread(target=self.trabajar, daemon=True)
        self.worker.start()
        self.cargar(0, False)
        for ruta in self.pistas[1:]:
            self.pedir(ruta, False)
        if not self.lectura_ok:
            self.error(
                "No se pudo leer biblioteca.json. El guardado se desactivó para proteger el archivo."
            )
        self.volumen.setValue(35)
        self.recibido.connect(self.red, C.Qt.ConnectionType.QueuedConnection)
        if puerto is not None:
            try:
                self.servidor = abrir(puerto)
                self.servidor.registro = Entrada(self.recibido.emit)
                self.hilo = Thread(target=self.servidor.serve_forever, args=(0.15,), daemon=True)
                self.hilo.start()
                self.conexion.setText(f"HTTP {self.servidor.server_port}   ·   Esperando eventos")
            except OSError as exc:
                self.conexion.setText("Sin receptor HTTP  ·  Demo local")
                self.error(
                    f"Puerto {puerto} no disponible. Cierra el receptor separado y reinicia. {exc}"
                )
        self.timer = C.QTimer(self)
        self.timer.timeout.connect(self.actualizar)
        self.timer.start(40)

    def fin_pista(self):
        if self.dj:
            i = self.indice + 1
            if self.automix.isChecked() and len(self.pistas) >= 5:
                # También al adelantar directamente al final sin tiempo para precargar.
                i = 3 + ((self.indice - 2) % (len(self.pistas) - 3)) if self.indice >= 3 else 3
            self.cargar(i, True, automatica=True)
            return
        pista = self.indice

        def continuar():
            if not self.cierre.is_set() and self.indice == pista:
                self.saltar(1, True)

        C.QTimer.singleShot(0, continuar)

    def guardar(self):
        if self.lectura_ok:
            try:
                biblioteca.guardar(self.carpeta, self.archivos, self.perfil, self.favoritos,
                                   self.historial, self.reserva)
            except OSError as e:
                self.error("No se pudieron guardar los cambios. " + str(e))

    def pedir(self, ruta, completa):
        self.cola.put((0 if completa else 1, next(self.orden), ruta))

    def trabajar(self):
        vistos = set()
        ritmos = set()
        while not self.cierre.is_set():
            prioridad, _, ruta = self.cola.get()
            if ruta is None:
                return
            if prioridad and ruta in vistos:
                continue
            try:
                datos = analisis.analizar(ruta, not prioridad)
                vistos.add(ruta)
            except Exception:
                datos = None
            if not self.cierre.is_set():
                self.analizado.emit((ruta, prioridad, datos))
            if self.dj and ruta not in ritmos and not self.cierre.is_set():
                try:
                    bpm = estimar_bpm_archivo(ruta)
                except Exception:
                    bpm = 0.0
                ritmos.add(ruta)
                if not self.cierre.is_set():
                    self.ritmo.emit(ruta, bpm)

    def resultado(self, info):
        ruta, prioridad, datos = info
        if self.cierre.is_set() or ruta not in self.pistas:
            return
        if datos is None:
            if ruta == self.pistas[self.indice] and not prioridad:
                self.etiqueta_fft.setText("Sin análisis · comprueba el formato de audio")
            return
        vec, barras, ms = datos
        self.vectores[ruta] = vec
        if not prioridad:
            if len(self.matrices) >= 4:
                anterior = next((k for k in self.matrices if k != self.pistas[self.indice]), None)
                if anterior is not None:
                    self.matrices.pop(anterior)
            self.matrices[ruta] = (barras, ms)
            if ruta == self.pistas[self.indice]:
                self.enlazar()
        self.recomendar()

    def enlazar(self):
        ruta = self.pistas[self.indice]
        self.grafico.niveles = []
        self.grafico.update()
        if ruta in self.matrices:
            if self.ensayo:
                self.audio.duracion = self.matrices[ruta][1]
            self.etiqueta_fft.setText("FFT    /    31 Hz — 8 kHz")
        else:
            self.etiqueta_fft.setText("Analizando audio…")
            self.pedir(ruta, True)

    def recomendar(self):
        fav = self.favoritos[self.perfil]
        self.recomendadas = dict(analisis.sugerir(self.pistas, fav, self.vectores))
        if not fav:
            texto = "Marca una pista como favorita para descubrir música similar."
        elif self.recomendadas:
            primera = next(iter(self.recomendadas))
            texto = "Por tus favoritos · " + titulo_limpio(primera)
        else:
            texto = "Sin coincidencias aún. Añade más pistas o espera al análisis."
        self.sugerida.setText(
            self.sugerida.fontMetrics().elidedText(texto, C.Qt.TextElideMode.ElideRight, 440)
        )
        self.sugerida.setToolTip(texto)
        self.b_sugerida.setVisible(bool(self.recomendadas))
        if self.para_mi.isChecked():
            self.listar()

    def sugerir_pista(self):
        if self.recomendadas:
            self.cargar(self.pistas.index(next(iter(self.recomendadas))), True)

    def crear_principal(self):
        l = caja(self)
        self.conexion = label("Demo local  ·  HTTP apagado", "sub")
        fila(
            l,
            label("MotionDJ", "titulo"),
            label("AI", "marca"),
            None,
            label("ENSAYO SIN SONIDO", "verde") if self.ensayo else None,
            self.conexion,
            boton("Biblioteca", lambda: mostrar(self.biblio)),
            boton("Sensores", lambda: mostrar(self.monitor)),
        )
        bloque = panel()
        l.addWidget(bloque, 1)
        interior = caja(bloque)
        self.arte = Portada()
        der = W.QVBoxLayout()
        der.setSpacing(12)
        self.titulo = label("", "titulo")
        self.titulo.setWordWrap(True)
        self.info = label("", "sub")
        self.fav = boton("Favorito", self.marcar)
        self.fav.setCheckable(True)
        self.etiqueta_fft = label("Analizando audio…", "marca")
        fila(der, self.etiqueta_fft, None, self.fav)
        der.addStretch()
        der.addWidget(self.titulo)
        der.addWidget(self.info)
        self.grafico = Espectro()
        der.addWidget(self.grafico)
        der.addStretch()
        self.barra = W.QSlider(C.Qt.Orientation.Horizontal)
        self.barra.setAccessibleName("Posición de reproducción")
        self.barra.sliderReleased.connect(lambda: self.buscar_posicion(self.barra.value()))
        self.barra.actionTriggered.connect(
            lambda _: self.buscar_posicion(self.barra.sliderPosition())
            if not self.barra.isSliderDown()
            else None
        )
        self.inicio = label("0:00", "sub")
        self.fin = label("0:00", "sub")
        fila(der, self.inicio, self.barra, self.fin)
        self.play = boton("Reproducir", self.alternar, "principal")
        self.play.setMinimumWidth(125)
        fila(
            der,
            boton("Anterior", lambda: self.saltar(-1)),
            self.play,
            boton("Siguiente", lambda: self.saltar(1)),
        )
        self.volumen = W.QSlider(C.Qt.Orientation.Horizontal)
        self.volumen.setRange(0, 100)
        self.volumen.setAccessibleName("Volumen")
        self.porcentaje = label("35 %", "sub")
        self.volumen.valueChanged.connect(self.vol)
        fila(der, label("Volumen", "sub"), self.volumen, self.porcentaje)
        grupo = fila(interior, self.arte, der)
        grupo.setSpacing(30)
        grupo.setStretch(1, 1)
        self.usuario = W.QComboBox()
        for alias in biblioteca.PERFILES:
            self.usuario.addItem(biblioteca.identidad(alias)[0], alias)
        self.usuario.setMinimumWidth(146)
        self.usuario.currentIndexChanged.connect(lambda _: self.cambiar_perfil(self.usuario.currentData()))
        self.avatar = label("")
        self.avatar.setAlignment(C.Qt.AlignmentFlag.AlignCenter)
        self.avatar.setFixedSize(34, 34)
        self.controles_dj = W.QWidget()
        dj = W.QHBoxLayout(self.controles_dj)
        dj.setContentsMargins(0, 0, 0, 0)
        self.automix = W.QCheckBox("AutoMix")
        self.automix.setToolTip("Mezclar al final de la pista según la proximidad de BPM")
        self.automix.toggled.connect(self.cancelar_precarga)
        self.duracion_fade = W.QComboBox()
        for segundos in (1, 2, 3, 4, 6, 8):
            self.duracion_fade.addItem(f"{segundos} s", segundos)
        self.duracion_fade.insertItem(0, "Inteligente", None)
        self.duracion_fade.setCurrentIndex(0)
        self.duracion_fade.currentIndexChanged.connect(self.cancelar_precarga)
        self.duracion_fade.setToolTip("Inteligente adapta la duración al pulso de ambas pistas")
        self.duracion_fade.setAccessibleName("Duración del crossfade")
        self.mezclar = boton("Mezclar ahora", self.mezcla_manual, "mini")
        self.mezclar.setEnabled(False)
        self.estado_dj = label("Deck A", "verde")
        dj.addWidget(self.estado_dj)
        dj.addStretch()
        dj.addWidget(self.automix)
        dj.addSpacing(16)
        dj.addWidget(label("Crossfade", "sub"))
        dj.addWidget(self.duracion_fade)
        dj.addWidget(self.mezclar)
        l.addWidget(self.controles_dj)
        self.sugerida = label("")
        self.sugerida.setMinimumWidth(0)
        self.b_sugerida = boton("Escuchar", self.sugerir_pista, "mini")
        fila(l, label("PARA TI", "verde"), self.sugerida, None, self.b_sugerida)
        self.radar = label("Sin datos")
        self.auto = W.QCheckBox("Pausar al retirarse")
        self.auto.setChecked(True)
        self.reanudar = W.QCheckBox("Reanudar al volver")
        self.reanudar.setChecked(True)
        self.reanudar.setToolTip("Solo si el radar pausó esta pista en la misma sesión")
        self.auto.toggled.connect(self.reanudar.setEnabled)
        self.auto.toggled.connect(lambda _: self.controlador.cancelar_reanudacion())
        self.reanudar.toggled.connect(lambda _: self.controlador.cancelar_reanudacion())
        fila(
            l,
            self.avatar,
            self.usuario,
            None,
            label("RADAR", "marca"),
            self.radar,
            None,
            self.auto,
            self.reanudar,
        )
        self.aviso = label(
            "Usa Sensores para simular entradas o Biblioteca para abrir tu música.", "sub"
        )
        self.aviso.setWordWrap(True)
        l.addWidget(self.aviso)

    def crear_biblioteca(self):
        self.biblio = ventana("Biblioteca", 705, 520)
        l = caja(self.biblio)
        fila(
            l,
            label("Biblioteca", "titulo"),
            None,
            boton("+ Añadir música", self.importar, "principal"),
        )
        self.busca = W.QLineEdit()
        self.busca.setPlaceholderText("Buscar por nombre de archivo")
        self.busca.textChanged.connect(self.listar)
        l.addWidget(self.busca)
        self.solo = W.QCheckBox("Solo favoritos")
        self.solo.toggled.connect(self.listar)
        self.resumen = label("", "sub")
        self.para_mi = W.QCheckBox("Para ti")
        self.para_mi.toggled.connect(self.listar)
        self.recientes = W.QCheckBox("Historial")
        self.recientes.toggled.connect(self.listar)
        fila(l, self.solo, self.para_mi, self.recientes, None, self.resumen)
        self.estadisticas = label("", "sub")
        l.addWidget(self.estadisticas)
        self.lista = W.QListWidget()
        self.lista.itemActivated.connect(self.elegir)
        l.addWidget(self.lista)
        fila(
            l,
            boton("Quitar de la lista", self.quitar),
            None,
            boton("Reproducir selección", lambda: self.elegir(self.lista.currentItem())),
        )

    def quitar(self):
        item = self.lista.currentItem()
        if item is None:
            return
        i = item.data(C.Qt.ItemDataRole.UserRole)
        if i < 3:
            W.QMessageBox.information(
                self.biblio, "MotionDJ", "Las tres pistas de ensayo siempre están disponibles."
            )
            return
        self.cancelar_precarga()
        ruta = self.pistas.pop(i)
        self.archivos.remove(ruta)
        for favoritos in self.favoritos.values():
            favoritos.discard(ruta)
        for conteos in self.historial.values():
            conteos.pop(ruta, None)
        self.vectores.pop(ruta, None)
        self.matrices.pop(ruta, None)
        if i == self.indice:
            self.cargar(0, False)
        else:
            self.indice -= int(i < self.indice)
            self.detalles()
            self.refrescar()
        self.guardar()

    def crear_monitor(self):
        self.monitor = ventana("Sensores", 946, 625)
        l = caja(self.monitor)
        self.cuenta = label("0 eventos", "sub")
        fila(l, label("Sensores", "titulo"), None, self.cuenta, boton("Limpiar", self.limpiar))
        self.valores = {}
        cards = []
        for clave in ["rfid", "radar", "encoder", "joystick"]:
            w = panel()
            v = caja(w, 14)
            v.addWidget(label(clave.upper(), "marca"))
            self.valores[clave] = label("Sin datos")
            self.valores[clave].setWordWrap(True)
            v.addWidget(self.valores[clave])
            cards.append(w)
        row = fila(l, *cards)
        for i in range(4):
            row.setStretch(i, 1)
        self.limite_radar = W.QSlider(C.Qt.Orientation.Horizontal)
        self.limite_radar.setAccessibleName("Distancia de pausa en centímetros")
        self.limite_radar.setRange(60, 600)
        self.limite_radar.setSingleStep(5)
        self.limite_radar.setValue(self.controlador.limite)
        self.umbrales = label("")
        self.zona = label("", "verde")
        fila(l, label("ZONA DEL RADAR", "marca"), self.limite_radar, self.umbrales,
             boton("Restablecer", lambda: self.limite_radar.setValue(150), "mini"))
        l.addWidget(self.zona)
        self.limite_radar.valueChanged.connect(self.ajustar_zona)
        self.ajustar_zona(self.limite_radar.value())
        self.log = W.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(250)
        l.addWidget(self.log)
        self.demo = C.QTimer(self)
        self.demo.timeout.connect(self.paso)
        self.secuencia = boton("Iniciar secuencia", self.iniciar, "principal")
        fila(l, label("SIMULACIÓN LOCAL", "marca"), None, label(MOTOR, "sub"), self.secuencia)
        bloques = []
        for nombre in ("Tarjetas RFID", "Distancia", "Encoder", "Joystick"):
            w = panel()
            col = caja(w, 13)
            col.setSpacing(8)
            col.addWidget(label(nombre, "marca"))
            bloques.append(w)
        tarjeta, radar, encoder, joy = [w.layout() for w in bloques]
        self.tarjetas = W.QComboBox()
        for alias in biblioteca.PERFILES:
            if alias != "Invitado":
                self.tarjetas.addItem(biblioteca.identidad(alias)[0], alias)
        tarjeta.addWidget(self.tarjetas)
        tarjeta.addWidget(
            boton(
                "Acercar tarjeta",
                lambda: self.virtual("rfid", "RFID_PRESENTADO", self.tarjetas.currentData()),
            )
        )
        tarjeta.addStretch()
        self.distancia = W.QSlider(C.Qt.Orientation.Horizontal)
        self.distancia.setRange(1, 600)
        self.distancia.setValue(145)
        self.cm = label("145 cm", "verde")
        self.distancia.valueChanged.connect(self.distancia_virtual)
        radar.addWidget(self.cm)
        radar.addWidget(self.distancia)
        fila(
            radar,
            boton(
                "Presencia",
                lambda: self.virtual("radar", "PRESENCIA_DETECTADA", self.distancia.value()),
                "mini",
            ),
            boton("Ausencia", lambda: self.simular(14), "mini"),
        )
        radar.addWidget(boton("Sin datos", lambda: self.simular(15), "mini"))
        self.dial = Perilla()
        self.dial.setRange(0, 20)
        self.dial.setFixedSize(88, 88)
        self.dial.setAccessibleName("Giro del encoder")
        self.dial.valueChanged.connect(self.girar)
        fila(encoder, None, self.dial, None)
        fila(
            encoder,
            boton("−", lambda: self.simular(5), "mini"),
            boton("Pulsar", lambda: self.simular(6), "mini"),
            boton("+", lambda: self.simular(4), "mini"),
        )
        pad = W.QGridLayout()
        pad.setSpacing(4)
        for texto, i, r, c in [
            ("↑", 8, 0, 1),
            ("←", 10, 1, 0),
            ("●", 13, 1, 1),
            ("→", 11, 1, 2),
            ("↓", 9, 2, 1),
        ]:
            b = boton(texto, lambda i=i: self.simular(i), "mini")
            b.setToolTip(ESCENA[i][2] or "Reproducir / pausar")
            b.setMinimumWidth(41)
            pad.addWidget(b, r, c)
        joy.addLayout(pad)
        joy.addWidget(boton("Centrar", lambda: self.simular(12), "mini"))
        layout = fila(l, *bloques)
        for i in range(4):
            layout.setStretch(i, 1)
        l.addWidget(
            label(
                "DEMO controla el reproductor local. HTTP identifica mensajes del simulador externo o de la Raspberry.",
                "sub",
            )
        )

    def ajustar_zona(self, limite):
        self.controlador.configurar_distancia(limite)
        self.umbrales.setText(f"Pausa > {limite} cm   ·   Regreso ≤ {self.controlador.retorno} cm")
        self.zona.setText("Mantén la distancia por encima del límite durante 3 s para pausar.")

    def distancia_virtual(self, n):
        self.cm.setText(f"{n} cm")
        self.virtual("radar", "RADAR_DISTANCIA", n)

    def girar(self, n):
        pasos = n - round(self.volumen.value() / 5)
        for _ in range(abs(pasos)):
            self.simular(4 if pasos > 0 else 5)

    def vol(self, n):
        self.audio.volumen(n)
        self.dial.blockSignals(True)
        self.dial.setValue(round(n / 5))
        self.dial.blockSignals(False)
        self.porcentaje.setText(f"{n} %")

    def error(self, mensaje):
        self.controlador.cancelar_reanudacion()
        self.aviso.setText("Aviso · " + mensaje)
        self.aviso.setStyleSheet("color:#ffab95")

    def listar(self):
        filtros = (self.solo, self.para_mi, self.recientes)
        origen = self.sender()
        if origen in filtros and origen.isChecked():
            for filtro in filtros:
                if filtro is not origen:
                    with C.QSignalBlocker(filtro):
                        filtro.setChecked(False)
        self.lista.clear()
        conteos = self.historial.get(self.perfil, {})
        orden = self.recomendadas if self.para_mi.isChecked() else self.pistas
        indices = {ruta: i for i, ruta in enumerate(self.pistas)}
        if self.recientes.isChecked():
            orden = [p for p in reversed(conteos) if p in indices]
        for ruta in orden:
            i = indices[ruta]
            fav = ruta in self.favoritos.get(self.perfil, set())
            if self.solo.isChecked() and not fav:
                continue
            if self.busca.text().casefold() not in (titulo_limpio(ruta) + " " + ruta.stem).casefold():
                continue
            item = W.QListWidgetItem(f"{i + 1:02}    {titulo_limpio(ruta)}   " + ("  ★" if fav else ""))
            if self.para_mi.isChecked():
                item.setText(item.text() + f"  ·  similitud {self.recomendadas[ruta]:.2f}")
            if self.recientes.isChecked():
                item.setText(item.text() + f"  ·  {conteos[ruta]} ×")
            item.setData(C.Qt.ItemDataRole.UserRole, i)
            item.setToolTip(str(ruta))
            self.lista.addItem(item)
            if i == self.indice:
                self.lista.setCurrentItem(item)
        nombre, color = biblioteca.identidad(self.perfil)
        self.resumen.setStyleSheet(f"color:{color}")
        self.resumen.setText(f"{nombre}   ·   {self.lista.count()} pistas")
        self.estadisticas.setText(
            f"{len(self.favoritos[self.perfil])} favoritas    ·    "
            f"{sum(conteos.values())} reproducciones    ·    {len(conteos)} pistas escuchadas"
        )
        if not self.lista.count() and self.para_mi.isChecked():
            self.resumen.setText("Marca favoritos o añade más pistas")
        if not conteos and self.recientes.isChecked():
            self.resumen.setText(f"{nombre} · Sin reproducciones")

    def elegir(self, item):
        if item is not None:
            self.cargar(item.data(C.Qt.ItemDataRole.UserRole), True)

    def importar(self):
        archivos, _ = W.QFileDialog.getOpenFileNames(
            self.biblio, "Abrir música", "", "Audio (*.mp3 *.wav *.flac *.m4a *.aac *.ogg)"
        )
        if archivos:
            for ruta in map(Path, archivos):
                if ruta not in self.pistas:
                    self.pistas.append(ruta)
                    if ruta not in self.archivos:
                        self.archivos.append(ruta)
                    self.pedir(ruta, False)
            self.guardar()
            self.para_mi.setChecked(False)
            self.solo.setChecked(False)
            self.recientes.setChecked(False)
            self.busca.clear()
            self.cargar(self.pistas.index(Path(archivos[0])), False)

    def cambiar_perfil(self, alias):
        if alias not in biblioteca.PERFILES:
            return
        self.cancelar_precarga()
        if self.dj:
            self.dj.reiniciar()
        self.controlador.cancelar_reanudacion()
        self.perfil = alias
        self.favoritos.setdefault(alias, set())
        self.refrescar()
        self.guardar()

    def marcar(self):
        self.favoritos.setdefault(self.perfil, set()).symmetric_difference_update(
            {self.pistas[self.indice]}
        )
        self.refrescar()
        self.guardar()

    def refrescar(self):
        self.fav.setChecked(self.pistas[self.indice] in self.favoritos.get(self.perfil, set()))
        self.fav.setText("★  Favorito" if self.fav.isChecked() else "☆  Favorito")
        nombre, color = biblioteca.identidad(self.perfil)
        self.avatar.setText(nombre[:1].upper())
        self.avatar.setToolTip(nombre)
        self.avatar.setStyleSheet(
            f"background:{color};color:#101017;border-radius:17px;font-size:17px;font-weight:700"
        )
        self.usuario.setStyleSheet(f"QComboBox {{color:{color};border:1px solid {color}}}")
        with C.QSignalBlocker(self.usuario):
            self.usuario.setCurrentIndex(self.usuario.findData(self.perfil))
        self.recomendar()
        self.listar()

    def registrar_ritmo(self, ruta, bpm):
        if not self.cierre.is_set() and ruta in self.pistas:
            self.bpms[ruta] = bpm
            self.dj.registrar_bpm(ruta, bpm)

    def cancelar_precarga(self):
        if self.precarga:
            self.precarga[1].cancel()
            self.precarga = None
        self.plan = None
        self.manual = False

    def buscar_posicion(self, ms):
        self.cancelar_precarga()
        self.audio.mover(ms)

    def mezcla_manual(self):
        if self.audio.estado()[0]:
            self.cancelar_precarga()
            self.manual = True

    def actualizar_dj(self, activo, t, d):
        motor = self.audio.motor
        snap = motor.get_engine_snapshot()
        deck = self.audio.deck_activo
        ruta = self.pistas[self.indice]
        bpm = self.bpms.get(ruta)
        ritmo = f"{bpm:.1f} BPM" if bpm else ("Sin BPM" if bpm == 0 else "Analizando BPM…")
        texto = f"Deck {deck}  ·  {ritmo}"
        if snap["fade_activo"]:
            avance = (1 + snap["crossfader"] * (1 if deck == "B" else -1)) * 50
            texto = f"{self.audio.otro} → {deck}  ·  {avance:.0f} %  ·  {ritmo}"
        self.estado_dj.setText(texto)
        self.estado_dj.setToolTip("")
        self.mezclar.setEnabled(activo and not snap["fade_activo"] and not self.manual)
        if not activo and self.manual:
            self.cancelar_precarga()
        if not activo or snap["fade_activo"] or not (self.automix.isChecked() or self.manual):
            return
        restante = (d - t) / 1000
        if not self.manual and restante > 25:
            return
        if not self.precarga:
            # Los BPM se obtienen en el trabajador de análisis, nunca en un cuadro de Qt.
            self.dj.establecer_pistas(self.pistas, self.pistas[3:])
            for pista in self.pistas:
                if pista not in self.bpms:
                    self.dj.registrar_bpm(pista, 0.0)
            destino = self.dj.elegir_siguiente(ruta)
            if destino is None or destino == ruta:
                self.manual = False
                return
            self.precarga = destino, self.preparador.submit(
                preparar, self.audio.muestras_activas(), destino, t / 1000 if self.manual else None,
                self.duracion_fade.currentData() is None
            )
        destino, tarea = self.precarga
        if not tarea.done():
            return
        try:
            datos, fin, entrada, salida, llegada = tarea.result()
            if self.plan is None:
                self.plan = planificar(fin, entrada, salida, llegada,
                                       self.duracion_fade.currentData(), t / 1000,
                                       len(datos) / SAMPLE_RATE - entrada, self.manual)
            plan = self.plan
            self.estado_dj.setText(f"{texto}  ·  {plan.segundos:.1f} s")
            self.estado_dj.setToolTip(f"Siguiente · {titulo_limpio(destino)}")
            if t / 1000 < plan.inicio:
                return
            self.cancelar_precarga()
            duracion = min(plan.segundos, max(0.0, fin - t / 1000))
            # Compensar el desfase del temporizador de la interfaz (40 ms por ciclo).
            retraso = min(.08, max(0.0, t / 1000 - plan.inicio)) if plan.alineado else 0
            self.audio.cargar_con_crossfade(destino, duracion, datos, plan.entrada + retraso)
        except Exception as exc:
            self.cancelar_precarga()
            self.automix.setChecked(False)
            self.error(f"No se pudo mezclar {destino.name}. {exc}")
            return
        # Conservar una posible cuenta de pausa por distancia durante el cambio.
        self.mostrar_pista(self.pistas.index(destino))

    def cargar(self, i, tocar, automatica=False):
        self.cancelar_precarga()
        if not automatica:
            self.controlador.cancelar_reanudacion()
        i %= len(self.pistas)
        try:
            self.audio.cargar(self.pistas[i])
        except Exception as exc:
            self.automix.setChecked(False)
            self.error(f"No se pudo abrir {self.pistas[i].name}. {exc}")
            if not hasattr(self, "indice"):
                raise
            return
        self.mostrar_pista(i)
        if tocar:
            self.audio.tocar(True)

    def mostrar_pista(self, i):
        self.registrada = False
        self.indice = i
        self.detalles()
        self.refrescar()
        self.enlazar()

    def detalles(self):
        ruta = self.pistas[self.indice]
        self.arte.indice = self.indice
        self.arte.update()
        self.titulo.setText(
            self.titulo.fontMetrics().elidedText(titulo_limpio(ruta), C.Qt.TextElideMode.ElideRight, 360)
        )
        self.titulo.setToolTip(titulo_limpio(ruta))
        origen = "MotionDJ  /  Demo" if self.indice < 3 else "Archivo local"
        self.info.setText(
            f"{origen}     ·     {ruta.suffix[1:].upper()}     ·     {self.indice + 1:02} / {len(self.pistas):02}"
        )

    def saltar(self, delta, activo=None):
        if activo is None:
            activo = self.audio.estado()[0]
        self.cargar(self.indice + delta, activo)

    def alternar(self):
        self.controlador.cancelar_reanudacion()
        self.audio.tocar(not self.audio.estado()[0])

    def actualizar(self):
        if self.dj:
            self.audio.comprobar_fin()
        activo, t, d = self.audio.estado()
        orden = self.controlador.actualizar(
            activo=activo, pausar=self.auto.isChecked(), reanudar=self.reanudar.isChecked()
        )
        if orden is not None:
            self.audio.tocar(orden.tocar)
            activo, t, d = self.audio.estado()
        if self.dj:
            self.actualizar_dj(activo, t, d)
            activo, t, d = self.audio.estado()
        restante = self.controlador.segundos_restantes()
        if restante is not None:
            self.zona.setText(f"Fuera de zona · Pausa en {restante:.1f} s")
        elif not self.auto.isChecked():
            self.zona.setText("Pausa automática desactivada")
        elif activo:
            self.zona.setText("Pausa automática activa · 3 s fuera de zona")
        else:
            self.zona.setText("En pausa · Esperando regreso" if self.controlador.espera_regreso
                              else "Reproducción detenida")
        ruta = self.pistas[self.indice]
        # Solo al confirmar avance. Una pausa y posterior regreso no suman otra escucha.
        if activo and t > 0 and not self.registrada:
            self.registrada = True
            conteos = self.historial.setdefault(self.perfil, {})
            conteos[ruta] = conteos.pop(ruta, 0) + 1
            self.listar()
            self.guardar()
        if ruta in self.matrices:
            barras, ms = self.matrices[ruta]
            self.grafico.niveles = barras[min(t // 40, len(barras) - 1)] if 0 <= t < ms else []
            self.grafico.update()
        self.play.setText("Pausar" if activo else "Reproducir")
        if not self.barra.isSliderDown():
            self.barra.setRange(0, max(1, d))
            self.barra.setValue(t)
        self.inicio.setText(reloj(self.barra.value()))
        self.fin.setText(reloj(d))
        if self.ultimo is not None and self.servidor is not None:
            enlace = getattr(self, "enlace", None)
            via = f"Pi · {enlace.puerto}" if enlace else f"HTTP {self.servidor.server_port}"
            self.conexion.setText(
                f"{via}   ·   Último evento hace {int(time.monotonic() - self.ultimo)} s"
            )

    def limpiar(self):
        self.log.clear()
        self.total = 0
        self.cuenta.setText("0 eventos")

    def iniciar(self):
        if self.demo.isActive():
            self.demo.stop()
            self.secuencia.setText("Iniciar secuencia")
        else:
            self.cursor_demo = 0
            self.secuencia.setText("Detener")
            self.demo.start(700)
            self.paso()

    def paso(self):
        self.simular(self.cursor_demo)
        self.cursor_demo += 1
        if self.cursor_demo == len(ESCENA):
            self.iniciar()

    def simular(self, i):
        self.virtual(*ESCENA[i])

    def virtual(self, origen, tipo, valor=None):
        self.contador += 1
        self.aplicar(crear(self.sesion, self.contador, origen, tipo, valor), "DEMO")

    def red(self, e):
        self.ultimo = time.monotonic()
        self.aplicar(e, "HTTP")

    def aplicar(self, e, via):
        origen, t, v = e["origen"], e["tipo"], e["valor"]
        if t == "RFID_PRESENTADO" and v not in biblioteca.PERFILES:
            return
        orden = self.controlador.decidir(
            e, activo=self.audio.estado()[0], volumen=self.volumen.value(),
            pausar=self.auto.isChecked(), reanudar=self.reanudar.isChecked(),
        )
        if orden.perfil is not None:
            self.cambiar_perfil(orden.perfil)
        if orden.tocar is not None:
            self.audio.tocar(orden.tocar)
        if orden.volumen is not None:
            self.volumen.setValue(orden.volumen)
        if orden.salto:
            self.saltar(orden.salto)
        if origen == "radar":
            self.radar.setText(orden.texto)
        if orden.perfil is not None:
            nombre, color = biblioteca.identidad(orden.perfil)
            self.valores[origen].setStyleSheet(f"color:{color};font-weight:700")
            self.valores[origen].setText(nombre)
            v = nombre
        else:
            self.valores[origen].setText(orden.texto)
        self.total += 1
        self.cuenta.setText(f"{self.total} eventos")
        self.log.appendPlainText(
            f"{time.strftime('%H:%M:%S')}   {via}   #{e['secuencia']:04}   {origen}   {t}   {v if v is not None else ''}"
        )

    def closeEvent(self, event):
        self.timer.stop()
        if hasattr(self, "enlace"):
            self.enlace.cerrar()
        self.demo.stop()
        self.cierre.set()
        self.cancelar_precarga()
        if self.preparador:
            self.preparador.shutdown(wait=False, cancel_futures=True)
        if hasattr(self.audio, "cerrar"):
            self.audio.cerrar()
        else:
            self.audio.tocar(False)
        if self.servidor:
            self.servidor.shutdown()
            self.servidor.server_close()
            self.hilo.join(1)
        self.biblio.close()
        self.monitor.close()
        self.cola.put((-1, next(self.orden), None))
        self.worker.join(0.4)
        event.accept()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--clasico", action="store_true", help="Usar Qt Multimedia sin AutoMix")
    parser.add_argument("--raspi", action="store_true")
    parser.add_argument("--ip", help="IPv4 actual de la Raspberry")
    parser.add_argument("--puerto", type=int, default=8765)
    parser.add_argument("--sin-red", action="store_true")
    parser.add_argument("--ensayo", action="store_true", help="Transporte de ensayo sin sonido")
    args = parser.parse_args()
    app = W.QApplication([])
    app.setApplicationName("MotionDJ")
    app.setStyle("Fusion")
    app.setStyleSheet(CSS)
    ui = Principal(None if args.sin_red else args.puerto, ensayo=args.ensayo, clasico=args.clasico)
    if args.raspi:
        from windows.enlace import Enlace
        if not ui.servidor or ui.servidor.server_port != 8765:
            ui.conexion.setText("Se necesita el puerto 8765 libre")
        else:
            try:
                conocida = Path(".env.motiondj").read_text(encoding="utf-8-sig").strip()
                ui.enlace = Enlace(C, ui, args.ip or conocida, conocida)
            except (ValueError, OSError):
                ui.conexion.setText("Revisa la IP y .env.motiondj")
    ui.show()
    sys.exit(app.exec())
