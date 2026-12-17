# -*- coding: utf-8 -*-
"""Motor musical independiente de la interfaz (Bloque 3: Callbacks + Adaptador GUI)."""

from dataclasses import dataclass
from enum import Enum
import math
from pathlib import Path
from threading import RLock
from typing import Callable
import numpy as np


SAMPLE_RATE = 44100  # Frecuencia estándar (44.1 kHz)
CHANNELS = 2         # Estéreo (izquierda y derecha)


def decodificar_pista(ruta):
    """Abrir nombres Unicode con Python. FFmpeg cubre AAC/M4A y otros formatos."""
    import miniaudio
    from windows.analisis import decodificar

    ruta = Path(ruta)
    if not ruta.is_file():
        raise FileNotFoundError(ruta)
    try:
        audio = miniaudio.decode(ruta.read_bytes(), output_format=miniaudio.SampleFormat.FLOAT32,
                                 nchannels=CHANNELS, sample_rate=SAMPLE_RATE)
        datos = np.frombuffer(audio.samples, dtype=np.float32)
    except miniaudio.DecodeError:
        datos = decodificar(ruta, None, SAMPLE_RATE, CHANNELS).astype(np.float32) / 32768
    if not datos.size:
        raise ValueError("La pista está vacía.")
    return datos.reshape(-1, CHANNELS)


class DeckState(str, Enum):
    EMPTY = "EMPTY"
    STOPPED = "STOPPED"
    PLAYING = "PLAYING"
    PAUSED = "PAUSED"


@dataclass(frozen=True)
class TrackInfo:
    path: Path
    title: str
    duration_sec: float
    sample_rate: int = SAMPLE_RATE
    channels: int = CHANNELS


class Deck:
    """Representa un reproductor independiente (Deck A o Deck B)."""

    def __init__(self, deck_id: str):
        self.deck_id = deck_id
        self._lock = RLock()
        self._samples: np.ndarray | None = None  # Forma: (num_frames, 2) float32
        self._track: TrackInfo | None = None
        self._state = DeckState.EMPTY
        self._cursor = 0
        self._volume = 0.8

    def load(self, file_path: str | Path, samples: np.ndarray | None = None) -> TrackInfo:
        ruta = Path(file_path)
        if samples is None:
            datos = decodificar_pista(ruta)
        else:
            datos = np.asarray(samples, dtype=np.float32).reshape(-1, CHANNELS)

        duracion = len(datos) / SAMPLE_RATE
        info = TrackInfo(path=ruta, title=ruta.stem, duration_sec=duracion)

        with self._lock:
            self._samples = datos
            self._track = info
            self._cursor = 0
            self._state = DeckState.STOPPED
        return info

    def play(self) -> None:
        with self._lock:
            if self._samples is None:
                raise RuntimeError(f"Deck {self.deck_id} no tiene ninguna pista cargada.")
            if self._cursor >= len(self._samples):
                self._cursor = 0
            self._state = DeckState.PLAYING

    def pause(self) -> None:
        with self._lock:
            if self._state == DeckState.PLAYING:
                self._state = DeckState.PAUSED

    def stop(self) -> None:
        with self._lock:
            if self._samples is not None:
                self._state = DeckState.STOPPED
                self._cursor = 0

    def seek(self, position_sec: float) -> None:
        with self._lock:
            if self._samples is None:
                return
            frame = int(max(0.0, position_sec) * SAMPLE_RATE)
            self._cursor = min(frame, len(self._samples))

    def set_volume(self, volume: float) -> None:
        with self._lock:
            self._volume = float(np.clip(volume, 0.0, 1.0))

    def get_position(self) -> float:
        with self._lock:
            return self._cursor / SAMPLE_RATE

    def get_duration(self) -> float:
        with self._lock:
            return self._track.duration_sec if self._track else 0.0

    @property
    def track(self) -> TrackInfo | None:
        with self._lock:
            return self._track

    @property
    def state(self) -> DeckState:
        with self._lock:
            return self._state

    @property
    def volume(self) -> float:
        with self._lock:
            return self._volume

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "deck_id": self.deck_id,
                "state": self._state.value,
                "title": self._track.title if self._track else None,
                "path": str(self._track.path) if self._track else None,
                "position_sec": self._cursor / SAMPLE_RATE,
                "duration_sec": self._track.duration_sec if self._track else 0.0,
                "volume": self._volume,
            }

    def _read_frames_con_fin(self, num_frames: int) -> tuple[np.ndarray, bool]:
        """Devuelve (bloque_audio, llego_al_final)."""
        with self._lock:
            if self._state != DeckState.PLAYING or self._samples is None:
                return np.zeros((num_frames, CHANNELS), dtype=np.float32), False

            inicio = self._cursor
            fin = min(inicio + num_frames, len(self._samples))
            bloque = self._samples[inicio:fin] * self._volume
            self._cursor = fin

            termino = False
            if self._cursor >= len(self._samples):
                self._state = DeckState.STOPPED
                self._cursor = 0
                termino = True

            if len(bloque) < num_frames:
                relleno = np.zeros((num_frames - len(bloque), CHANNELS), dtype=np.float32)
                bloque = np.vstack((bloque, relleno))
            return bloque, termino

    def read_frames(self, num_frames: int) -> np.ndarray:
        bloque, _ = self._read_frames_con_fin(num_frames)
        return bloque


class MotorMusical:
    """Fachada principal del motor con dos decks, crossfade y eventos."""

    EVENTOS_VALIDOS = ("state_changed", "track_ended", "crossfade_finished", "error")

    def __init__(self, salida_audio: bool = True):
        self.deck_a = Deck("A")
        self.deck_b = Deck("B")
        self._decks = {"A": self.deck_a, "B": self.deck_b}

        self._mix_lock = RLock()
        self._master_volume = 1.0
        self._crossfader = -1.0  # -1.0 = 100% A, 0.0 = centro, +1.0 = 100% B

        # Estado del crossfade automático
        self._fade_activo = False
        self._fade_origen = -1.0
        self._fade_destino = 1.0
        self._fade_frames_totales = 0
        self._fade_frames_actuales = 0
        self._fade_pausar_saliente = True
        self._fade_deck_saliente = "A"
        self._fade_deck_destino = "B"

        # Suscriptores de eventos (desacoplados de PyQt6)
        self._cb_lock = RLock()
        self._suscriptores: dict[str, list[Callable]] = {e: [] for e in self.EVENTOS_VALIDOS}

        self._device = None
        self._salida_audio = salida_audio
        if self._salida_audio:
            self._iniciar_salida()

    # --- Sistema de Eventos ---
    def subscribe(self, event_name: str, callback: Callable) -> None:
        if event_name not in self._suscriptores:
            raise ValueError(f"Evento desconocido: '{event_name}'. Válidos: {self.EVENTOS_VALIDOS}")
        with self._cb_lock:
            if callback not in self._suscriptores[event_name]:
                self._suscriptores[event_name].append(callback)

    def unsubscribe(self, event_name: str, callback: Callable) -> None:
        if event_name not in self._suscriptores:
            return
        with self._cb_lock:
            if callback in self._suscriptores[event_name]:
                self._suscriptores[event_name].remove(callback)

    def _emitir(self, event_name: str, *args) -> None:
        with self._cb_lock:
            callbacks = list(self._suscriptores.get(event_name, ()))
        for cb in callbacks:
            try:
                cb(*args)
            except Exception:
                # Un error en la interfaz jamás debe botar el hilo de audio
                pass

    def _get_deck(self, deck_id: str) -> Deck:
        clave = deck_id.upper()
        if clave not in self._decks:
            raise ValueError(f"Deck inválido: '{deck_id}'. Usa 'A' o 'B'.")
        return self._decks[clave]

    def _iniciar_salida(self) -> None:
        import miniaudio

        self._device = miniaudio.PlaybackDevice(
            output_format=miniaudio.SampleFormat.FLOAT32,
            nchannels=CHANNELS,
            sample_rate=SAMPLE_RATE,
        )
        generador = self._flujo_audio()
        next(generador)
        try:
            self._device.start(generador)
        except Exception:
            self._device.close()
            self._device = None
            raise

    def _flujo_audio(self):
        frames_pedidos = yield b""
        while True:
            bloque = self.mix_frames(frames_pedidos)
            frames_pedidos = yield bloque.tobytes()

    @staticmethod
    def _ganancias_crossfade(valor: float) -> tuple[float, float]:
        """Curva equal-power: evita caída de volumen en el centro (valor=0.0)."""
        x = (float(np.clip(valor, -1.0, 1.0)) + 1.0) / 2.0
        return math.cos(x * math.pi / 2.0), math.sin(x * math.pi / 2.0)

    def mix_frames(self, num_frames: int) -> np.ndarray:
        """Mezcla Deck A y Deck B aplicando crossfader y volumen maestro."""

        pausar_deck = None
        fade_terminado_hacia = None

        with self._mix_lock:
            avanza = self._fade_activo and self._decks[self._fade_deck_destino].state == DeckState.PLAYING
            bloque_a, fin_a = self.deck_a._read_frames_con_fin(num_frames)
            bloque_b, fin_b = self.deck_b._read_frames_con_fin(num_frames)
            if avanza:
                inicio = self._fade_frames_actuales
                self._fade_frames_actuales += num_frames
                progreso = min(1.0, self._fade_frames_actuales / max(1, self._fade_frames_totales))
                self._crossfader = self._fade_origen + (self._fade_destino - self._fade_origen) * progreso
                if progreso >= 1.0:
                    self._fade_activo = False
                    self._crossfader = self._fade_destino
                    fade_terminado_hacia = self._fade_deck_destino
                    if self._fade_pausar_saliente:
                        saliente = self._decks[self._fade_deck_saliente]
                        if saliente.state == DeckState.PLAYING:
                            pausar_deck = saliente.deck_id
                            saliente.pause()
                # Una ganancia por muestra evita escalones audibles entre bloques.
                paso = (inicio + np.arange(1, num_frames + 1, dtype=np.float32))[:, None]
                fraccion = np.minimum(paso / max(1, self._fade_frames_totales), 1)
                angulo = (1 + self._fade_origen + fraccion * (self._fade_destino - self._fade_origen)) * (math.pi / 4)
                ganancia_a, ganancia_b = np.cos(angulo), np.sin(angulo)
            else:
                ganancia_a, ganancia_b = self._ganancias_crossfade(self._crossfader)
            master = self._master_volume

        # Notificaciones siempre fuera del lock de mezcla
        if pausar_deck is not None:
            self._emitir("state_changed", pausar_deck, DeckState.PAUSED)

        if fade_terminado_hacia is not None:
            self._emitir("crossfade_finished", fade_terminado_hacia)

        if fin_a:
            self._emitir("state_changed", "A", DeckState.STOPPED)
            self._emitir("track_ended", "A")
        if fin_b:
            self._emitir("state_changed", "B", DeckState.STOPPED)
            self._emitir("track_ended", "B")

        mezcla = (bloque_a * ganancia_a + bloque_b * ganancia_b) * master
        if avanza:
            # Rodilla suave en los picos del solapamiento. Mantener el balance estéreo.
            pico = np.maximum(np.abs(mezcla[:, 0]), np.abs(mezcla[:, 1]))
            altos = pico > .94
            if altos.any():
                nivel = pico[altos]
                limitado = .94 + .059 * np.tanh((nivel - .94) / .059)
                mezcla[altos] *= (limitado / nivel)[:, None]
        return np.clip(mezcla, -1.0, 1.0).astype(np.float32)

    # --- Control por Deck ---
    def load_track(self, file_path: str | Path, deck_id: str = "A", samples: np.ndarray | None = None) -> TrackInfo:
        deck = self._get_deck(deck_id)
        try:
            info = deck.load(file_path, samples=samples)
        except Exception as exc:
            self._emitir("error", str(exc))
            raise
        self._emitir("state_changed", deck.deck_id, deck.state)
        return info

    def play(self, deck_id: str = "A") -> None:
        deck = self._get_deck(deck_id)
        deck.play()
        self._emitir("state_changed", deck.deck_id, deck.state)

    def pause(self, deck_id: str = "A") -> None:
        deck = self._get_deck(deck_id)
        deck.pause()
        self._emitir("state_changed", deck.deck_id, deck.state)

    def stop(self, deck_id: str = "A") -> None:
        deck = self._get_deck(deck_id)
        deck.stop()
        self._emitir("state_changed", deck.deck_id, deck.state)

    def seek(self, position_sec: float, deck_id: str = "A") -> None:
        self._get_deck(deck_id).seek(position_sec)

    def set_volume(self, volume: float, deck_id: str = "A") -> None:
        self._get_deck(deck_id).set_volume(volume)

    def get_position(self, deck_id: str = "A") -> float:
        return self._get_deck(deck_id).get_position()

    def get_duration(self, deck_id: str = "A") -> float:
        return self._get_deck(deck_id).get_duration()

    def get_state(self, deck_id: str = "A") -> DeckState:
        return self._get_deck(deck_id).state

    def get_engine_snapshot(self) -> dict:
        with self._mix_lock:
            crossfader = self._crossfader
            master = self._master_volume
            fade_activo = self._fade_activo
        return {
            "master_volume": master,
            "crossfader": crossfader,
            "fade_activo": fade_activo,
            "decks": {
                "A": self.deck_a.snapshot(),
                "B": self.deck_b.snapshot(),
            },
        }

    # --- Control de Mezcla ---
    def set_master_volume(self, volume: float) -> None:
        with self._mix_lock:
            self._master_volume = float(np.clip(volume, 0.0, 1.0))

    def set_crossfader(self, value: float) -> None:
        with self._mix_lock:
            self._fade_activo = False
            self._crossfader = float(np.clip(value, -1.0, 1.0))

    @property
    def crossfader(self) -> float:
        with self._mix_lock:
            return self._crossfader

    def trigger_crossfade(
        self,
        target_deck: str,
        duration_sec: float = 3.0,
        pause_outgoing: bool = True,
    ) -> None:
        destino = target_deck.upper()
        if destino not in self._decks:
            raise ValueError(f"Deck destino inválido: '{target_deck}'. Usa 'A' o 'B'.")

        saliente = "B" if destino == "A" else "A"
        valor_destino = -1.0 if destino == "A" else 1.0

        with self._mix_lock:
            if duration_sec <= 0:
                self._fade_activo = False
                self._crossfader = valor_destino
                pausar = pause_outgoing
            else:
                self._fade_origen = self._crossfader
                self._fade_destino = valor_destino
                self._fade_frames_totales = int(duration_sec * SAMPLE_RATE)
                self._fade_frames_actuales = 0
                self._fade_pausar_saliente = pause_outgoing
                self._fade_deck_saliente = saliente
                self._fade_deck_destino = destino
                self._fade_activo = True
                return

        if pausar:
            self._decks[saliente].pause()
            self._emitir("state_changed", saliente, DeckState.PAUSED)
        self._emitir("crossfade_finished", destino)

    def shutdown(self) -> None:
        self.deck_a.stop()
        self.deck_b.stop()
        if self._device is not None:
            self._device.close()
            self._device = None


class AdaptadorReproductor:
    """Una sola pista visible. El hilo de Qt dirige los dos decks y el fin de pista."""

    def __init__(self, padre=None, error=None, fin=None, salida_audio=True):
        from windows.automix import AutoMix
        self.motor = MotorMusical(salida_audio=salida_audio)
        self.automatico = AutoMix(self.motor)
        self._on_fin = fin
        self._tocando = False

    @property
    def deck_activo(self):
        return self.automatico.deck_activo

    @property
    def otro(self):
        return "B" if self.deck_activo == "A" else "A"

    def _solo_activo(self):
        self.motor.set_crossfader(-1 if self.deck_activo == "A" else 1)
        self.motor.stop(self.otro)

    def cargar(self, ruta):
        datos = decodificar_pista(ruta)
        with self.motor._mix_lock:
            self._solo_activo()
            self.motor.load_track(ruta, self.deck_activo, datos)
            self.automatico.reiniciar()
            self._tocando = False

    def muestras_activas(self):
        # Las cargas sustituyen el arreglo. El trabajador conserva una vista de solo lectura.
        with self.motor._mix_lock:
            datos = self.motor._get_deck(self.deck_activo)._samples.view()
            datos.flags.writeable = False
            return datos

    def cargar_con_crossfade(self, ruta, duracion_sec=3.0, datos=None, entrada=0.0):
        if datos is None:
            datos = decodificar_pista(ruta)
        with self.motor._mix_lock:
            self._solo_activo()
            self.automatico.transicion(Path(ruta), duracion_sec, datos, entrada)
            self._tocando = True
        return self.deck_activo

    def volumen(self, valor):
        self.motor.set_master_volume(valor / 100)

    def mover(self, ms):
        with self.motor._mix_lock:
            self._solo_activo()
            self.motor.seek(ms / 1000, self.deck_activo)

    def estado(self):
        d = self.motor._get_deck(self.deck_activo).snapshot()
        return (d["state"] == DeckState.PLAYING.value,
                int(d["position_sec"] * 1000), int(d["duration_sec"] * 1000))

    def comprobar_fin(self):
        # El callback de audio nunca invoca widgets ni temporizadores Qt.
        if self._tocando and self.motor.get_state(self.deck_activo) == DeckState.STOPPED:
            self._tocando = False
            if self._on_fin:
                self._on_fin()

    def tocar(self, activar):
        with self.motor._mix_lock:
            if activar:
                self.motor.play(self.deck_activo)
                if self.motor._fade_activo and self.motor.get_state(self.otro) == DeckState.PAUSED:
                    self.motor.play(self.otro)
            else:
                self.motor.pause(self.deck_activo)
                self.motor.pause(self.otro)
            self._tocando = activar

    def cerrar(self):
        self.automatico.detener()
        self.motor.shutdown()
