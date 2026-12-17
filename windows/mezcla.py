"""Análisis de los extremos y planificación de la transición, sin modificar archivos."""
from dataclasses import dataclass
from pathlib import Path
import re
import numpy as np

from windows.motor_musical import SAMPLE_RATE as SR, decodificar_pista


def titulo_limpio(ruta):
    original = Path(ruta).stem
    texto = re.sub(
        r"(?i)[\[(]\s*(?:(?:official|oficial)\s+)?(?:music\s+)?"
        r"(?:video|vídeo|visualizer|audio|lyric video)(?:\s+(?:oficial|official))?\s*[\])]", " ", original)
    texto = re.sub(r"(?i)\(\(\(ousi\)\)\)|\bR\.H\.L\.M\s*2\b", " ", texto)
    texto = re.sub(r"(?i)\bL a k e n o s h i\b", "La Ke Noshi", texto)
    texto = re.sub(r"(?i)^Anuel AA & Haze AMANECE$", "Anuel AA & Haze - Amanece", texto)
    texto = re.sub(r"[\U0001F300-\U0001FAFF\ufe0f]", "", texto)
    return " ".join(texto.split()).strip(" -") or original


@dataclass(frozen=True)
class Pulso:
    periodo: float
    referencia: float


@dataclass(frozen=True)
class Plan:
    inicio: float   # instante en la pista saliente
    entrada: float  # posición en la nueva pista
    segundos: float
    alineado: bool


def borde(audio, final=False):
    """Ignorar hasta 12 s de margen casi mudo. Conservar 80 ms de ataque."""
    n = SR // 50
    zona = audio[-12 * SR:] if final else audio[:12 * SR]
    if len(zona) < n:
        return 0.0
    if final:
        zona = zona[::-1]
    bloques = zona[:len(zona) // n * n].reshape(-1, n * 2)
    rms = np.sqrt(np.mean(bloques ** 2, axis=1))
    umbral = np.clip(np.percentile(rms, 90) * 0.06, 0.002, 0.014)
    fuertes = np.flatnonzero(rms >= umbral)
    if not len(fuertes):
        return 0.0
    margen = fuertes[0] / 50
    return float(margen - 0.08) if margen >= 0.28 else 0.0


def margen_final(audio):
    """Anticipar el cruce si la cola cae más de 12 dB durante al menos 1 s."""
    margen = borde(audio, True)
    n = SR // 4
    cantidad = min(80, len(audio) // n)
    if cantidad < 32:
        return margen
    bloques = audio[-cantidad*n:].reshape(cantidad, -1)
    rms = np.sqrt(np.mean(bloques**2, axis=1))
    referencia = np.percentile(rms, 90)
    if referencia < .015:
        return margen
    presentes = np.flatnonzero(rms >= referencia * .25)
    cola = (cantidad - 1 - int(presentes[-1])) / 4
    return max(margen, min(12., cola - .25)) if cola >= 1 else margen


def pulso(audio, desde, hasta):
    """Rejilla local estimada por autocorrelación de ataques con paso de 5 ms."""
    a = max(0, int(desde * SR))
    zona = audio[a:int(hasta * SR)]
    paso = 220
    if len(zona) < 3 * SR:
        return None
    bloques = zona[:len(zona) // paso * paso].reshape(-1, paso * 2)
    energia = np.sqrt(np.mean(bloques ** 2, axis=1))
    ataques = np.maximum(0, np.diff(energia, prepend=0))
    ritmo = _rejilla(ataques, a, paso)
    if ritmo or energia.max() < 1e-5:
        return ritmo
    # Cuando la voz oculta los golpes en el nivel global, buscar ataques de
    # graves por debajo de 175 Hz. Solo se calcula en la precarga.
    mono = zona.mean(axis=1)
    ventanas = np.lib.stride_tricks.sliding_window_view(mono, 1024)[::paso]
    espectro = np.fft.rfft(ventanas * np.hanning(1024).astype(np.float32), axis=1)
    bajos = np.abs(espectro[:, 1:5])
    flujo = np.maximum(0, np.diff(bajos, axis=0)).sum(axis=1)
    return _rejilla(flujo, a + 512 + paso // 2, paso, .22)


def _rejilla(ataques, a, paso, umbral=.12):
    if ataques.max() < 1e-5:
        return None
    x = ataques - ataques.mean()
    ac = np.correlate(x, x, mode="full")[len(x)-1:]
    lo, hi = round(60 * SR / paso / 180), round(60 * SR / paso / 65)
    lag = lo + int(np.argmax(ac[lo:hi+1]))
    if ac[0] <= 0 or ac[lag] < umbral * ac[0]:
        return None
    fases = np.bincount(np.arange(len(x)) % lag, weights=ataques)
    fase = int(np.argmax(fases + .5 * (np.roll(fases, 1) + np.roll(fases, -1))))
    return Pulso(lag * paso / SR, (a + fase * paso) / SR)


def entrada_musical(audio, margen):
    """Acercar el fundido a una entrada sostenida cuando la introducción es muy débil."""
    n = SR // 10
    zona = audio[round(margen * SR):round(margen * SR) + 12 * SR]
    if len(zona) < 8 * SR:
        return margen
    bloques = zona[:len(zona)//n*n].reshape(-1, n*2)
    niveles = np.sqrt(np.mean(bloques**2, axis=1))
    referencia = np.percentile(niveles, 85)
    if referencia < .03 or np.percentile(niveles[:10], 80) >= .32 * referencia:
        return margen
    # Tres ventanas de 100 ms. Conservar 300 ms antes del ataque.
    sostenido = np.convolve((niveles >= .38 * referencia).astype(int), [1, 1, 1], "valid")
    candidatos = np.flatnonzero(sostenido[:41] == 3)
    if len(candidatos) and candidatos[0] >= 10:
        return margen + float(candidatos[0]) / 10 - .3
    return margen


def preparar(saliente, destino, posicion=None, inteligente=True):
    """Trabajo fuera de Qt. Una mezcla manual analiza la zona que suena ahora."""
    datos = decodificar_pista(destino)
    fin = len(saliente) / SR - min(margen_final(saliente), len(saliente) / SR / 2)
    entrada = min(borde(datos), len(datos) / SR / 2)
    if inteligente:
        entrada = entrada_musical(datos, entrada)
    zona = fin if posicion is None else min(fin, posicion + 4)
    salida = pulso(saliente, zona - 12, zona)
    llegada = pulso(datos, entrada, entrada + 12)
    return datos, fin, entrada, salida, llegada


def planificar(fin, entrada, salida, llegada, duracion, posicion, disponible, manual=False):
    """Alinear la fase hacia el centro del fundido sin alterar tono ni velocidad."""
    periodo = salida.periodo if salida else None
    alinear = bool(salida and llegada)
    if alinear:
        otro = min((llegada.periodo * factor for factor in (.5, 1, 2)),
                   key=lambda p: abs(p - periodo))
        diferencia = abs(otro / periodo - 1)
    else:
        diferencia = 1
    if duracion is None:
        if not alinear:
            duracion = 3.0
        else:
            pulsos = 8 if diferencia < .025 else 4 if diferencia < .09 else 2
            duracion = min(6.0, max(1.2, periodo * pulsos))
    duracion = min(duracion, max(0, fin - posicion), disponible / 2, fin / 2)
    inicio = posicion if manual else max(posicion, fin - duracion)
    if alinear and duracion > .5:
        # El golpe de entrada más cercano al centro coincide con un golpe de salida.
        centro = duracion / 2
        ref = llegada.referencia - entrada
        golpe = ref + round((centro - ref) / llegada.periodo) * llegada.periodo
        adelanto = (inicio + golpe - salida.referencia) % periodo
        if inicio - adelanto >= posicion:
            inicio -= adelanto
        elif manual and inicio + periodo - adelanto + duracion <= fin:
            inicio += periodo - adelanto
        else:
            alinear = False
    else:
        alinear = False
    return Plan(inicio, entrada, duracion, alinear)
