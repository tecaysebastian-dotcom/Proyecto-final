# MotionDJ AI

[Informe, presentación y demostración](entrega/README.md)

Proyecto universitario de Taller TIC II. La Raspberry Pi 3 captura eventos de cuatro dispositivos. El notebook Windows puede recibirlos en la terminal o en el reproductor PyQt6. Esta rama integra los módulos de Javi con el controlador de Windows. La entrega original de Javi se conserva en el historial de Git (8e53331).

## Reproductor en Windows

El reproductor utiliza archivos locales. Los sensores requieren conexión con la Raspberry por la red local.

### Mezcla y tempo

El reproductor PyQt6 utiliza dos decks de Ignacio Aguilar y una salida estéreo de miniaudio a 44,1 kHz. Si vienes de la versión anterior, actualiza las dependencias en el entorno del proyecto con el comando de instalación de abajo. El indicador **Deck A** o **Deck B** muestra la pista activa y su tempo estimado. Si el dispositivo no se abre, se avisa y se intenta usar Qt Multimedia. También puedes ejecutar `Abrir-MotionDJ.bat --clasico` para usar el reproductor anterior.

- **AutoMix** se inicia desactivado. Al marcarlo, el programa precarga una candidata y mezcla al final de la pista. Si está desmarcado, el final avanza en orden. **Mezclar ahora** permite pedir una transición durante la reproducción en ambos casos.
- **Crossfade** arranca en **Inteligente**. Estima el pulso de los extremos y adelanta el fundido para aproximar los golpes cerca del centro. Usa 2, 4 u 8 pulsos según la diferencia de tempo, entre 1,2 y 6 segundos. Si no se detectan dos pulsos fiables usa 3 segundos. No estira el audio ni sincroniza continuamente la velocidad. También puedes elegir una duración fija de 1 a 8 segundos. Las pistas breves y los saltos cerca del final pueden acortar el fundido.
- Al mezclar, el programa analiza hasta 12 segundos de cada extremo para evitar márgenes casi mudos. En modo inteligente puede omitir hasta 3,7 segundos adicionales de introducción muy débil antes de una entrada sostenida. El motor suaviza picos por encima de 0,94 durante el cruce y mantiene el balance estéreo. Los archivos originales quedan intactos. Con dos o más archivos importados, AutoMix y Mezclar ahora eligen solo entre ellos. La biblioteca mantiene las pistas de ensayo disponibles. Los títulos se limpian solo en pantalla.
- Cambiar de pista con el joystick o buscar otra posición termina la mezcla. La pausa manual y el radar congelan ambas pistas y el progreso del fundido.
- El análisis usa los primeros 60 segundos, estima el tempo por autocorrelación y valora tempos cercanos, dobles y mitades sin cambiar la velocidad de las canciones. Se evitan repeticiones hasta recorrer la lista. Si falta el tempo se puede usar el orden de la biblioteca. **Para ti** recomienda pistas por similitud espectral con los favoritos del perfil activo.
- La decodificación del siguiente tema se ejecuta en segundo plano. Los decks guardan el audio en memoria. Para la demostración usa canciones de duración habitual. El modo de ensayo sin sonido y el modo clásico no activan el mezclador.

### Inicio con sensores

**Iniciar-MotionDJ.bat** abre el reproductor y supervisa el enlace SSH. Antes de usarlo, cierra el puente, el túnel y el reproductor manuales. Deja centrado el joystick. Al cerrar la ventana se solicita el cierre del puente. Para volver al modo manual usa **Abrir-MotionDJ.bat**.

El inicio automático utiliza OpenSSH de Windows, la clave id_ed25519 y el usuario raspi. Guarda en .env.motiondj una única línea con la IPv4 cuya clave de host ED25519 ya verificaste en known_hosts. El archivo queda fuera de Git. Si cambia la red, usa `./Iniciar-MotionDJ.bat --ip 192.0.2.8` sustituyendo la IP de ejemplo por la actual. Se conserva la verificación contra la identidad original.

Requiere el despliegue 3.1B en ~/motiondj_31b, ~/venvs/tic y ~/perfiles-motiondj.json en la Pi. El supervisor se ejecuta en memoria. Comprueba salud antes de iniciar y cada tres segundos. Si falla la red o los sensores están ocupados, reintenta tras ocho segundos. Si falla la identidad, la autenticación o el proceso de sensores, revisa la causa y vuelve a abrir.

El túnel automático empieza en 18766. Si SSH rechaza el reenvío, prueba hasta 18775 y espera 30 segundos antes de repetir el ciclo. El receptor de Windows permanece en 8765. La interfaz muestra el puerto de la Pi y el tiempo desde el último evento. El equipo verificó el arranque automático y los controles físicos en la Pi 3. Queda pendiente comprobar la recuperación tras un corte real de WiFi.

![Reproductor en Windows](docs/reproductor-windows.png)

Desde la raíz abre **Abrir-MotionDJ.bat**. Usa el Python de .venv y el receptor integrado en 127.0.0.1:8765. Cierra antes cualquier receptor independiente que use el mismo puerto. Si la ventana indica «Sin receptor HTTP», solo funcionarán los controles locales.

En una copia nueva, con autorización para instalar, prepara el entorno una vez en PowerShell:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-gui.txt
```

Para ensayar sin salida de audio ni red ejecuta `.\Abrir-MotionDJ.bat --ensayo --sin-red`. En **Sensores** usa los botones virtuales o «Iniciar secuencia» para probar los 16 eventos. Evita mezclar la simulación con entradas físicas. Para usar solo el receptor de terminal sigue la sección de demostración, con la interfaz cerrada.

- El encoder ajusta el volumen de 0 a 100 en pasos de 5. Ambos pulsadores alternan reproducción y pausa.
- El joystick cambia de pista con izquierda y derecha, y ajusta volumen con arriba y abajo.
- RFID selecciona Sebastián (llavero, perfil rojo), Javi (tarjeta 1, morado) o Wenako (tarjeta 2, azul) por alias. El mapa privado se conserva en la Pi. El perfil sigue activo al retirar la tarjeta. Para salir elige **Invitado**. El selector solo muestra estos cuatro perfiles. Estos perfiles personalizan la biblioteca compartida y no son un mecanismo de autenticación.
- **Biblioteca → Historial** muestra las pistas más recientes primero y su número de reproducciones por perfil. Se cuenta una vez por carga al detectar avance del audio. Pausar, reanudar o cambiar de perfil a mitad de una reproducción ya contabilizada no la duplica. Al quitar una pista de la biblioteca se quita también de favoritos e historial de todos los perfiles. **Para ti** utiliza los favoritos del perfil activo y la similitud espectral. Las preferencias y el historial se guardan localmente en Windows.
- En **Sensores → Zona del radar** puedes ajustar el límite de pausa entre 60 y 600 cm. El umbral de regreso queda 50 cm por debajo. Al iniciar se activan ambas opciones y se restablecen los límites de 150 y 100 cm. Una distancia superior a 150 cm durante 3 s pausa la pista. Volver a 150 cm o menos cancela el conteo. Entre 101 y 150 cm se conserva el estado. A 100 cm o menos se reanuda solo una pausa automática de la misma sesión. La ausencia confirmada sigue pausando inmediatamente.
- Usa el puente con `--distancias`. La Pi solo transmite cambios. El contador usa la última distancia recibida. Una pausa manual, un cambio de pista o perfil, un error UART o un aviso de falta de datos cancelan la automatización pendiente. Si el túnel se corta sin aviso durante la cuenta, esta puede completarse igualmente.
- La recepción HTTP confirma la aceptación del evento. El motor informa el estado de audio. «Último evento» mide actividad reciente y no garantiza que el túnel continúe abierto.

### Pruebas de integración

Desde la raíz, con el entorno preparado:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s pruebas -v
.\.venv\Scripts\python.exe -B -m windows.prueba_gui
```

La segunda suite prueba el motor de dos decks y el modo clásico con volumen cero, un dispositivo de salida disponible y HTTP local en un puerto temporal. La validación física de las mezclas y de la reconexión WiFi requiere la Raspberry.

Para ensayar en una biblioteca sin archivos importados, reproduce Órbita, espera a ver el BPM, activa AutoMix y adelanta a 0:27. Con las tres pistas de ejemplo debe entrar Eclipse en el deck B. Durante la mezcla, pulsa el encoder para pausar y reanudar. Comprueba el retorno al deck A con Mezclar ahora. Repite la pausa mediante el radar y confirma que acercarse después de una pausa manual conserva el silencio.

| Carpeta | Responsabilidad |
|---|---|
| `raspberry/` | Lectores, coordinador concurrente, adaptador de eventos y emisor HTTP con cola acotada |
| `windows/` | Receptor local, simulador, controlador, interfaz, biblioteca, análisis y audio |
| `comun/` | Tipos y validación del contrato JSON v1 |
| `pruebas/` | Suite automatizada con hardware simulado |
| `pruebas/originales/` | Cinco programas individuales para ejecución manual en la Pi |
| `docs/` | Ejemplos JSON con perfiles ficticios |

Ejecutar los comandos desde la raíz del repositorio. Para el receptor de terminal y las pruebas sin interfaz basta Python y su biblioteca estándar. Referencias del proyecto: Python 3.13 en la Pi y 3.14 en Windows.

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
ssh -N -o ExitOnForwardFailure=yes -R 127.0.0.1:18766:127.0.0.1:8765 USUARIO@HOST_PI
```

En la Pi comprobar que 18766 escucha únicamente en loopback y consultar salud. Usar un mapa de perfiles privado fuera del repositorio. Sin mapa se omiten las tarjetas desconocidas.

```sh
ss -ltn 'sport = :18766'
curl --fail --max-time 3 http://127.0.0.1:18766/v1/salud
python -m raspberry.puente --receptor http://127.0.0.1:18766 --perfiles "$HOME/perfiles-motiondj.json" --distancias
```

El adaptador convierte el UID a un alias local y preserva la hora de captura. El emisor reintenta hasta tres veces con el mismo ID. Al terminar, revisar los contadores de aceptados, envíos sin confirmar y pendientes. La cola es volátil. Consultar `ESTADO_PROYECTO.md` antes de interpretar estos resultados como aprobación de un bloque.
