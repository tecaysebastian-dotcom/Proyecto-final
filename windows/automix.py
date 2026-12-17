# -*- coding: utf-8 -*-
"""Controlador de AutoMix desacoplado de PyQt6 (Bloque 5)."""

from pathlib import Path
from threading import Event, RLock, Thread
from typing import Callable

from windows.bpm import compatibilidad_bpm, estimar_bpm_archivo
from windows.motor_musical import DeckState, MotorMusical


class AutoMix:
    """
    Monitorea el deck activo de MotorMusical y realiza transiciones automáticas
    con crossfade hacia la siguiente pista antes de que termine la actual.
    """

    def __init__(
        self,
        motor: MotorMusical,
        pistas: list[str | Path] | None = None,
        umbral_sec: float = 6.0,
        duracion_fade: float = 4.0,
        ordenar_por_bpm: bool = True,
        intervalo_sec: float = 0.25,
        on_transition: Callable[[str, Path], None] | None = None,
    ):
        self.motor = motor
        self._lock = RLock()
        self._pistas: list[Path] = [Path(p) for p in (pistas or [])]
        self._bpms: dict[Path, float] = {}
        self._historial: list[Path] = []

        self.umbral_sec = max(0.5, float(umbral_sec))
        self.duracion_fade = max(0.2, float(duracion_fade))
        self.ordenar_por_bpm = ordenar_por_bpm
        self.intervalo_sec = max(0.05, float(intervalo_sec))
        self.on_transition = on_transition

        self.deck_activo = "A"
        self._transicion_disparada = False
        self._detener = Event()
        self._hilo: Thread | None = None

    def establecer_pistas(self, pistas: list[str | Path], importadas=()) -> None:
        with self._lock:
            propias = list(dict.fromkeys(Path(p) for p in importadas))
            self._pistas = propias if len(propias) >= 2 else [Path(p) for p in pistas]

    def registrar_bpm(self, ruta: str | Path, bpm: float) -> None:
        """Permite inyectar o cachear el BPM de una pista sin recalcularlo."""
        with self._lock:
            self._bpms[Path(ruta)] = float(bpm)

    def obtener_bpm(self, ruta: Path) -> float:
        with self._lock:
            if ruta in self._bpms:
                return self._bpms[ruta]
        try:
            bpm = estimar_bpm_archivo(ruta)
        except Exception:
            bpm = 0.0
        with self._lock:
            self._bpms[ruta] = bpm
        return bpm

    def elegir_siguiente(self, actual: Path | None) -> Path | None:
        """Elige la siguiente pista no repetida, priorizando compatibilidad de BPM."""
        with self._lock:
            if not self._pistas:
                return None
            candidatas = [p for p in self._pistas if p != actual]
            if not candidatas:
                return self._pistas[0]

            # Evitar repetir pistas ya tocadas hasta recorrer toda la lista
            no_tocadas = [p for p in candidatas if p not in self._historial]
            pool = no_tocadas if no_tocadas else candidatas
            if not no_tocadas:
                self._historial.clear()

        if not self.ordenar_por_bpm or actual is None:
            return pool[0]

        bpm_actual = self.obtener_bpm(actual)
        if bpm_actual <= 0:
            return pool[0]

        return max(pool, key=lambda p: compatibilidad_bpm(bpm_actual, self.obtener_bpm(p)))

    def tick(self) -> bool:
        """
        Evalúa si corresponde iniciar una transición automática ahora.
        Devuelve True si disparó un crossfade en este tick.
        """
        snap = self.motor.get_engine_snapshot()
        if snap["fade_activo"]:
            return False

        deck_info = snap["decks"][self.deck_activo]
        if deck_info["state"] != DeckState.PLAYING.value:
            self._transicion_disparada = False
            return False

        duracion = deck_info["duration_sec"]
        posicion = deck_info["position_sec"]
        restante = duracion - posicion

        if duracion <= 0 or restante > self.umbral_sec:
            self._transicion_disparada = False
            return False

        if self._transicion_disparada:
            return False

        actual = Path(deck_info["path"]) if deck_info["path"] else None
        siguiente_pista = self.elegir_siguiente(actual)
        if siguiente_pista is None:
            return False

        self.transicion(siguiente_pista, min(self.duracion_fade, restante))
        return True

    def reiniciar(self):
        self._historial.clear()
        self._transicion_disparada = False

    def transicion(self, siguiente_pista, duracion, datos=None, entrada=0.0):
        actual = self.motor._get_deck(self.deck_activo).track
        actual = actual.path if actual else None
        siguiente_deck = "B" if self.deck_activo == "A" else "A"
        info = self.motor.load_track(siguiente_pista, deck_id=siguiente_deck, samples=datos)
        if entrada:
            self.motor.seek(entrada, siguiente_deck)
        self.motor.play(siguiente_deck)
        self.motor.trigger_crossfade(siguiente_deck, min(duracion, info.duration_sec / 2),
                                     pause_outgoing=True)

        with self._lock:
            if actual is not None and actual not in self._historial:
                self._historial.append(actual)
            self._historial.append(siguiente_pista)

        self.deck_activo = siguiente_deck
        self._transicion_disparada = True

        if self.on_transition:
            try:
                self.on_transition(siguiente_deck, siguiente_pista)
            except Exception:
                pass
        return True

    def iniciar(self) -> None:
        """Arranca el monitoreo automático en segundo plano."""
        if self._hilo and self._hilo.is_alive():
            return
        self._detener.clear()
        self._hilo = Thread(target=self._bucle, name="motiondj-automix", daemon=True)
        self._hilo.start()

    def _bucle(self) -> None:
        while not self._detener.wait(self.intervalo_sec):
            self.tick()

    def detener(self) -> None:
        self._detener.set()
        if self._hilo and self._hilo.is_alive():
            self._hilo.join(1.0)
        self._hilo = None