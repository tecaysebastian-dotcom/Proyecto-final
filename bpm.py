# -*- coding: utf-8 -*-
"""Detección ligera de BPM usando solo NumPy (sin dependencias pesadas)."""

from pathlib import Path
import numpy as np


def estimar_bpm_desde_muestras(
    muestras: np.ndarray,
    sample_rate: int = 44100,
    bpm_min: float = 65.0,
    bpm_max: float = 180.0,
) -> float:
    """
    Estima el BPM de una señal de audio (mono o estéreo) usando envolvente de
    energía (onset strength) y autocorrelación.
    """
    datos = np.asarray(muestras, dtype=np.float32)
    if datos.ndim == 2:
        datos = datos.mean(axis=1)  # Convertir estéreo a mono
    if len(datos) < sample_rate * 2:
        raise ValueError("Se necesitan al menos 2 segundos de audio para estimar el BPM.")

    # Analizar en bloques de 10 ms (100 bloques por segundo)
    hop = max(1, int(round(sample_rate * 0.01)))
    hop_rate = sample_rate / hop
    n_bloques = len(datos) // hop
    bloques = datos[: n_bloques * hop].reshape(n_bloques, hop)

    # Energía RMS por bloque y curva de ataques (subidas de energía = golpes/beats)
    energia = np.sqrt(np.mean(bloques**2, axis=1))
    ataques = np.maximum(0.0, np.diff(energia, prepend=energia[0]))
    if np.max(ataques) < 1e-6:
        return 0.0

    ataques = ataques - np.mean(ataques)

    # Autocorrelación para encontrar el período dominante entre golpes
    autocorr = np.correlate(ataques, ataques, mode="full")[len(ataques) - 1 :]

    lag_min = max(1, int(round(60.0 * hop_rate / bpm_max)))
    lag_max = min(len(autocorr) - 1, int(round(60.0 * hop_rate / bpm_min)))
    if lag_max <= lag_min:
        return 0.0

    ventana = autocorr[lag_min : lag_max + 1]
    mejor_lag = lag_min + int(np.argmax(ventana))
    bpm = 60.0 * hop_rate / mejor_lag
    return round(float(bpm), 1)


def estimar_bpm_archivo(ruta: str | Path, max_segundos: int = 60) -> float:
    """Decodifica hasta `max_segundos` de un archivo MP3/WAV y calcula su BPM."""
    import miniaudio

    archivo = Path(ruta)
    if not archivo.is_file():
        raise FileNotFoundError(f"No existe el archivo: {archivo}")

    sample_rate = 22050
    decodificado = miniaudio.decode_file(
        str(archivo),
        output_format=miniaudio.SampleFormat.FLOAT32,
        nchannels=1,
        sample_rate=sample_rate,
    )
    muestras = np.array(decodificado.samples, dtype=np.float32)
    limite = sample_rate * max_segundos
    return estimar_bpm_desde_muestras(muestras[:limite], sample_rate=sample_rate)


def compatibilidad_bpm(bpm_a: float, bpm_b: float) -> float:
    """
    Devuelve un puntaje de 0.0 a 1.0 indicando qué tan bien calzan dos canciones
    para mezclar (considera también doble/mitad de tempo).
    """
    if bpm_a <= 0 or bpm_b <= 0:
        return 0.0
    diferencias = [
        abs(bpm_a - bpm_b),
        abs(bpm_a - bpm_b * 2.0),
        abs(bpm_a * 2.0 - bpm_b),
    ]
    menor_diff = min(diferencias)
    # 0 BPM de diferencia -> 1.0 | 30+ BPM de diferencia -> 0.0
    return round(max(0.0, 1.0 - menor_diff / 30.0), 3)