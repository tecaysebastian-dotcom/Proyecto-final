"""Decisiones de reproducción compartidas por los controles de ensayo y la Pi."""
from dataclasses import dataclass
from time import monotonic

from comun.protocolo import validar
from windows.procesamiento import Registro


class Entrada(Registro):
    """El receptor encola una sola vez cada evento nuevo para el hilo de Qt."""

    def __init__(self, emitir):
        super().__init__(lambda _: None)
        self.emitir = emitir

    def recibir(self, evento):
        validar(evento)
        resultado = super().recibir(evento)
        if resultado == "aceptado":
            self.emitir(evento)
        return resultado


@dataclass(frozen=True)
class Orden:
    """La orden expresa lo solicitado. El estado de reproducción lo informa el motor."""

    texto: str
    tocar: bool | None = None
    volumen: int | None = None
    salto: int = 0
    perfil: str | None = None


class Controlador:
    ESPERA = 3.0
    MARGEN = 50

    def __init__(self, reloj=monotonic):
        self._reloj = reloj
        self.limite = 150
        self._medida = None
        self._pendiente = None
        self._pausa_radar = None

    @property
    def retorno(self):
        return self.limite - self.MARGEN

    @property
    def espera_regreso(self):
        return self._pausa_radar is not None

    def configurar_distancia(self, limite):
        if not 60 <= limite <= 600:
            raise ValueError("El límite de pausa debe estar entre 60 y 600 cm")
        self.limite = limite
        self._pendiente = None
        if self._medida is not None:
            sesion, cm = self._medida
            if cm > limite:
                self._pendiente = (sesion, self._reloj() + self.ESPERA)

    def cancelar_reanudacion(self):
        """Cancelar las automatizaciones pendientes al intervenir o cambiar de pista."""
        self._pausa_radar = None
        self._pendiente = None
        self._medida = None

    def segundos_restantes(self):
        if self._pendiente is None:
            return None
        return max(0.0, self._pendiente[1] - self._reloj())

    def actualizar(self, *, activo, pausar, reanudar):
        """La Pi solo envía cambios de distancia. El reloj avanza aunque no cambie."""
        if not pausar:
            self.cancelar_reanudacion()
        if not activo:
            self._pendiente = None
            self._medida = None
        if self.segundos_restantes() != 0:
            return None
        sesion, _ = self._pendiente
        self._pendiente = None
        self._medida = None
        self._pausa_radar = sesion if reanudar else None
        return Orden("Pausa por distancia", tocar=False)

    def decidir(self, evento, *, activo, volumen, pausar=True, reanudar=False):
        validar(evento)
        tipo, valor = evento["tipo"], evento["valor"]
        sesion = evento["sesion"]
        if not pausar or (self._medida and self._medida[0] != sesion):
            self.cancelar_reanudacion()
        if sesion != self._pausa_radar or not reanudar:
            self._pausa_radar = None

        if tipo == "RFID_PRESENTADO":
            self.cancelar_reanudacion()
            return Orden(valor, perfil=valor)
        if tipo in ("PULSACION", "JOYSTICK_PULSACION"):
            self.cancelar_reanudacion()
            return Orden("Pulsación", tocar=not activo)
        if tipo in ("GIRO_HORARIO", "GIRO_ANTIHORARIO", "JOYSTICK_DIRECCION"):
            if valor == "CENTRO":
                return Orden("Centro")
            if valor in ("IZQUIERDA", "DERECHA"):
                self.cancelar_reanudacion()
                return Orden(valor.capitalize(), salto=1 if valor == "DERECHA" else -1)
            delta = 5 if tipo == "GIRO_HORARIO" or valor == "ARRIBA" else -5
            destino = max(0, min(100, volumen + delta))
            texto = valor.capitalize() if valor else f"{destino - volumen:+d} %"
            return Orden(texto, volumen=destino)

        if tipo in ("RADAR_SIN_DATOS", "RADAR_ERROR_UART"):
            self.cancelar_reanudacion()
            return Orden("Sin datos" if tipo == "RADAR_SIN_DATOS" else "Error UART")
        if tipo in ("PRESENCIA_PERDIDA", "RADAR_SIN_PRESENCIA"):
            self._pendiente = None
            self._medida = None
            if activo and pausar:
                self._pausa_radar = sesion if reanudar else None
                return Orden("Sin presencia", tocar=False)
            return Orden("Sin presencia")
        self._medida = (sesion, valor) if activo and pausar else None
        if valor > self.limite and activo and pausar:
            if self._pendiente is None:
                self._pendiente = (sesion, self._reloj() + self.ESPERA)
        else:
            self._pendiente = None
        if valor <= self.retorno and self._pausa_radar == sesion and not activo:
            self.cancelar_reanudacion()
            return Orden(f"{valor} cm", tocar=True)
        return Orden(f"{valor} cm")
