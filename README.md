# MotionDJ AI

Proyecto universitario de Taller TIC II. La Raspberry Pi 3 captura entradas de cuatro dispositivos y produce eventos. El notebook Windows recibe eventos HTTP/JSON y los muestra en la terminal. La reproducción musical, PyQt6 y las recomendaciones pertenecen a etapas futuras.

| Carpeta | Responsabilidad |
|---|---|
| `raspberry/` | Lectores, coordinador concurrente, adaptador de eventos y emisor HTTP con cola acotada |
| `windows/` | Receptor en localhost, deduplicación en memoria y simulador de sensores |
| `comun/` | Tipos y validación del contrato JSON v1 |
| `pruebas/` | Suite automatizada con hardware simulado |
| `pruebas/originales/` | Cinco programas individuales para ejecución manual en la Pi |
| `docs/` | Ejemplos JSON con perfiles ficticios |

Ejecutar los comandos desde la raíz del repositorio. Para el notebook y las pruebas basta Python y su biblioteca estándar. Referencias del proyecto: Python 3.13 en la Pi y 3.14 en Windows.

## Demostración en Windows

En la primera ventana PowerShell:

```powershell
py -3 -m windows.receptor
```

En otra ventana, también desde la raíz:

```powershell
Invoke-RestMethod http://127.0.0.1:8765/v1/salud
py -3 -m windows.simulador --duplicado
py -3 -B -m unittest discover -s pruebas -v
```

El resultado esperado de la demo es 16 eventos únicos y un reenvío reconocido como duplicado. Ctrl+C cierra el receptor. Si el lanzador de Windows se llama `python`, usarlo en lugar de `py -3`.

## Hardware y ejecución en la Raspberry

| Dispositivo | Configuración verificada en los programas |
|---|---|
| RC522 | SPI0.0, CE0/MISO/MOSI/SCLK en BCM8/9/10/11, RST BCM25 (físico 22), IRQ desactivada |
| KY-040 | CLK/DT/SW en BCM17/27/22, controlador lgpio |
| HLK-LD2410C | TX → BCM15, físico 10, UART /dev/serial0 a 256000 baudios, 8N1 |
| KY-023 y ADS1115 | Alimentación 3,3 V, I²C 0x48, SDA/SCL BCM2/3, X/Y en A0/A1, SW BCM20 |

Activar el entorno virtual probado en la Pi. Referencias reportadas: pi-rc522 2.3.0, RPi.GPIO 0.7.1, spidev 3.8, gpiozero 2.0.1.post3, adafruit-lgpio 0.2.2.0 y pyserial 3.5. El joystick requiere también Adafruit-Blinka y adafruit-circuitpython-ads1x15. Falta capturar las versiones exactas de estas últimas en el entorno conjunto.

```sh
python -m pip check
python -m raspberry.integrador --verificar-joystick
python -m raspberry.integrador --distancias
```

Mantener la palanca centrada hasta completar la calibración. Ejecutar un solo propietario de los sensores a la vez. Para usar el puente durante una prueba autorizada, cerrar primero el integrador y mantener el receptor Windows activo. Desde el notebook iniciar el túnel con un destino SSH previamente verificado:

```powershell
ssh -N -o ExitOnForwardFailure=yes -R 127.0.0.1:18765:127.0.0.1:8765 USUARIO@HOST_PI
```

En la Pi comprobar que 18765 escucha únicamente en loopback y consultar salud. Usar un mapa de perfiles privado fuera del repositorio. Sin mapa se omiten las tarjetas desconocidas.

```sh
ss -ltn 'sport = :18765'
curl --fail --max-time 3 http://127.0.0.1:18765/v1/salud
python -m raspberry.puente --receptor http://127.0.0.1:18765 --perfiles "$HOME/perfiles-motiondj.json" --distancias
```

El adaptador convierte el UID a un alias local y preserva la hora de captura. El emisor reintenta hasta tres veces con el mismo ID. Al terminar, revisar los contadores de aceptados, envíos sin confirmar y pendientes. La cola es volátil. Consultar `ESTADO_PROYECTO.md` antes de interpretar estos resultados como aprobación de un bloque.
