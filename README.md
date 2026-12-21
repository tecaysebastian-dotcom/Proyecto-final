# MotionDJ AI

**Universidad de Concepción · Taller de Aplicación TIC I · Proyecto final 2026**

Sebastián Tecay · Javier Espinoza · Ignacio Aguilar

MotionDJ AI permite controlar un reproductor de música local desde una mesa con sensores. Una tarjeta recupera los favoritos de cada persona. Al alejarse, el radar puede pausar la música. Al volver, el sistema recuerda si la pausa fue automática o si alguien decidió detener la canción.

**[Video de demostración (2:13)](https://youtu.be/bAgPjhUe1tc) · [Informe técnico](entrega/Informe-MotionDJ.pdf) · [Presentación](entrega/MotionDJ-Final.pdf)**

[Material de evaluación](entrega/README.md) · [Montaje y conexión](docs/montaje.md) · [Esquema de señales](docs/circuito.pdf) · [Flujo de eventos](docs/logica.pdf)

![MotionDJ AI en Windows con la pista Órbita, el perfil Sebastián y AutoMix](docs/reproductor-windows.png)

## Probar en Windows sin Raspberry Pi

Con Python 3.14 y un dispositivo de audio disponible, abre PowerShell en la raíz del proyecto. Los dos primeros comandos preparan el entorno una sola vez.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-gui.txt
.\Abrir-MotionDJ.bat --sin-red
```

1. Reproduce **Órbita**. La aplicación genera tres pistas de ejemplo y permite importar archivos locales. La música personal queda fuera del repositorio.
2. Activa **AutoMix**, espera a que aparezca el tempo y adelanta la pista a 0:25. Observa cómo cambia el deck activo al final del fundido. **Mezclar ahora** solicita la transición manualmente.
3. Marca una favorita, cambia de perfil y vuelve al anterior. Comprueba que cada perfil conserva sus preferencias.
4. En **Sensores**, usa los controles virtuales para ensayar los eventos. Con la Raspberry conectada, utiliza únicamente los controles físicos.

## Funcionamiento

La Raspberry Pi 3 B+ lee cuatro dispositivos y envía eventos JSON por HTTP mediante un túnel SSH. Windows interpreta las órdenes, actualiza la interfaz PyQt6 y reproduce el audio. La música se procesa localmente. El montaje físico requiere comunicación entre los equipos por la red local.

| Entrada | Acción |
|---|---|
| RFID RC522 | Elige Sebastián, Javi o Wenako. Invitado se selecciona en pantalla. |
| Encoder KY-040 | Ajusta el volumen en pasos de cinco puntos. Al pulsarlo alterna reproducción y pausa. |
| Joystick KY-023 | Cambia de pista en horizontal, ajusta el volumen en vertical y permite pausar con el pulsador. |
| Radar LD2410C | Con los ajustes iniciales, pausa al superar 150 cm durante 3 s o ante ausencia confirmada. A 100 cm o menos reanuda una pausa automática de la misma sesión. |

**Para ti** compara el espectro de cada pista con el de los favoritos del perfil activo. **AutoMix** usa el tempo estimado para elegir la pista siguiente y prepara el segundo deck en segundo plano. El fundido inteligente aproxima los golpes en el centro de la mezcla y conserva la velocidad original de cada canción.

Para el equipo configurado del proyecto, abre **Iniciar-MotionDJ.bat** con la palanca centrada. La [guía técnica](docs/montaje.md) detalla el montaje, la configuración del enlace y la ejecución por módulos desde una copia nueva.

## Verificación

El equipo comprobó el funcionamiento de los cuatro dispositivos, el cambio de perfil y la pausa por presencia. Las pruebas de escritorio cubren también entradas simuladas, HTTP local, la interfaz y el motor de audio. La recuperación tras un corte real de WiFi sigue pendiente de validación en sala.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s pruebas -v
.\.venv\Scripts\python.exe -B -m windows.prueba_gui
```

**88 pruebas aprobadas** en Windows, 69 generales y 19 de interfaz. La segunda suite utiliza una salida de audio disponible con el volumen del reproductor en cero.

## Organización del código

| Carpeta | Responsabilidad |
|---|---|
| `raspberry/` | Lectores, coordinador concurrente, adaptador de eventos y emisor HTTP con cola acotada |
| `windows/` | Receptor local, simulador, controlador, interfaz, biblioteca, análisis y audio |
| `comun/` | Tipos y validación del contrato JSON v1 |
| `pruebas/` | Suite automatizada con hardware simulado |
| docs/ | Guía técnica, diagramas, captura y eventos de ejemplo |
| entrega/ | Índice de materiales de evaluación |
