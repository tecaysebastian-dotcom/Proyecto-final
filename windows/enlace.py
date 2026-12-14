"""Control del proceso SSH desde el bucle de eventos de Qt."""
from base64 import b64encode
from ipaddress import IPv4Address
from pathlib import Path


PUERTOS = range(18766, 18776)


def argumentos(destino, conocido, puerto=PUERTOS[0]):
    if type(puerto) is not int or puerto not in PUERTOS:
        raise ValueError("Puerto de túnel inválido")
    codigo = b64encode(Path(__file__).with_name("sesion_pi.py").read_bytes()).decode()
    return ["-T", "-i", str(Path.home() / ".ssh/id_ed25519"),
            "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
            "-o", "StrictHostKeyChecking=yes", "-o", "HostKeyAlgorithms=ssh-ed25519",
            "-o", f"HostKeyAlias={IPv4Address(conocido)}", "-o", "ConnectTimeout=6",
            "-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=5",
            "-o", "ServerAliveCountMax=2", "-R", f"127.0.0.1:{puerto}:127.0.0.1:8765",
            f"raspi@{IPv4Address(destino)}",
            f"python3 -B -c 'import base64,sys;exec(base64.b64decode(sys.argv[2]))' {puerto} {codigo}"]


def diagnostico(codigo, error):
    error = error.lower()
    if "host key verification" in error or "identification has changed" in error:
        return "Identidad SSH sin verificar", False
    if "permission denied" in error:
        return "Revisa la clave SSH", False
    if "remote port forwarding failed" in error:
        return "SSH rechazó el reenvío", True
    return {
        40: ("Falta el puente, entorno o mapa RFID", False),
        41: ("Sensores ocupados", True),
        42: ("Receptor sin respuesta", True),
        43: ("El puente se detuvo. Revisa los sensores", False),
        255: ("Sin enlace SSH. Revisa WiFi e IP", True),
    }.get(codigo, ("Error al iniciar en la Pi", False))


class Enlace:
    def __init__(self, qt, ventana, destino, conocido):
        self.ui = ventana
        self.destino, self.conocido = destino, conocido
        self.puerto = PUERTOS[0]
        self.fallos_puerto = 0
        self.ssh = qt.QProcess(ventana)
        self.timer = qt.QTimer(ventana)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.iniciar)
        self.ssh.readyReadStandardOutput.connect(self.leer)
        self.ssh.finished.connect(self.fin)
        self.ssh.errorOccurred.connect(self.error)
        self.cerrado = False
        self.iniciar()

    def iniciar(self):
        if self.cerrado:
            return
        self.ui.conexion.setText(f"Conectando con la Pi · {self.puerto}")
        self.ssh.start("ssh.exe", argumentos(self.destino, self.conocido, self.puerto))

    def leer(self):
        while self.ssh.canReadLine():
            if bytes(self.ssh.readLine()).strip() == b"TUNEL_OK":
                self.fallos_puerto = 0
                if self.ui.ultimo is None:
                    self.ui.conexion.setText(f"Túnel activo {self.puerto} · Esperando sensores")

    def error(self, tipo):
        if tipo == self.ssh.ProcessError.FailedToStart:
            self.ui.conexion.setText("No se pudo abrir ssh.exe")

    def fin(self, codigo, estado):
        if self.cerrado:
            return
        self.ui.ultimo = None
        self.ui.controlador.cancelar_reanudacion()
        error = bytes(self.ssh.readAllStandardError()).decode(errors="replace")
        if codigo == 255 and "remote port forwarding failed" in error.lower():
            anterior = self.puerto
            self.puerto = PUERTOS[(PUERTOS.index(anterior) + 1) % len(PUERTOS)]
            self.fallos_puerto += 1
            if self.fallos_puerto < len(PUERTOS):
                self.ui.conexion.setText(f"Falló {anterior} · Probando {self.puerto}")
                self.timer.start(350)
            else:
                self.fallos_puerto = 0
                self.ui.conexion.setText("Sin puertos disponibles · Reintento en 30 s")
                self.timer.start(30000)
            return
        self.fallos_puerto = 0
        texto, repetir = diagnostico(codigo, error)
        self.ui.conexion.setText(texto + (" · Reintento en 8 s" if repetir else ""))
        if repetir:
            self.timer.start(8000)

    def cerrar(self):
        self.cerrado = True
        self.timer.stop()
        if self.ssh.state() == self.ssh.ProcessState.NotRunning:
            return
        self.ssh.closeWriteChannel()
        if not self.ssh.waitForFinished(8500):
            self.ssh.kill()
            self.ssh.waitForFinished(1000)
