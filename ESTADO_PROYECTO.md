# Estado de MotionDJ AI — 15 de diciembre de 2026

La rama local de integración de AutoMix parte de main en 7984f21. El reproductor PyQt6 incorpora BPM, dos decks, mezcla manual y automática. Las pruebas de escritorio incluyen eventos HTTP simulados y salida de audio silenciada. El equipo confirmó previamente los cuatro dispositivos, los tres perfiles y el arranque conjunto con la versión anterior. Queda comprobar la mezcla audible con el montaje físico y la recuperación tras un corte real de WiFi.

El fundido inteligente analiza los extremos, adapta la duración e intenta alinear los golpes en el centro de la transición. En el ensayo con cinco MP3 locales y volumen silenciado, las cinco selecciones individuales excluyeron las demos. En dos pares se detectaron pulsos en ambos extremos. Los tres restantes conservaron el fundido de respaldo. No se incluyen archivos musicales de usuarios.

## Registro histórico del 3 de diciembre de 2026

| Bloque | Evidencia y decisión |
|---|---|
| 2.2A | Aprobado físicamente por planificación. RFID y encoder juntos, deduplicación, cierre y segunda ejecución en Pi 3. |
| 2.2B | Aprobado físicamente por planificación. Añade radar concurrente y estados distintos para ausencia confirmada y datos caducados. |
| 2.2C | Implementado. Pasaron 17 pruebas de escritorio. La prueba física conjunta sigue pendiente de aprobación. Se observaron errores I²C y voltajes fuera de rango con recuperaciones posteriores. |
| 3.1A | Prueba local Windows aprobada: 16 eventos simulados y un duplicado reconocido. |
| 3.1B | Preparación aprobada en simulación: cinco pruebas nuevas y 17 de regresión. Es la base del código reunido. |
| 3.1C | Pruebas de campo parciales. Los registros de ambos equipos muestran una sesión con 24 aceptados e identifican eventos de los cuatro dispositivos. En otra sesión hubo 23 sin confirmar y 24 pendientes al cierre. La consulta posterior de salud desde la Pi recibió respuesta vacía. Recuperación del enlace y aprobación final pendientes. |

## Procedencia y recuperación

En el notebook se localizaron carpetas y ZIP para 2.2A, 2.2B, 2.2C, 3.1A y 3.1B. Se cotejó el contenido de cada ZIP con sus archivos de entrega. Se eligió el puente 3.1B, que incorpora el integrador 2.2C, y se recuperó de 3.1A el simulador, sus ejemplos y pruebas. La suite integra las pruebas de 2.2C, 3.1A y 3.1B. El ensayo histórico de 2.2A usaba un wheel local de referencia y la distribución anterior; se conserva con los materiales locales históricos.

Los cinco originales de sensores se copiaron byte por byte de MotionDJ-pruebas-completas.zip. Los archivos históricos permanecen en el notebook. El SHA-256 del ZIP 3.1B desplegado se verificó en la Pi durante la transferencia. Falta comparar la carpeta actualmente desplegada con ese ZIP para detectar posibles cambios posteriores. No se identificó un programa de sensores imprescindible que solo exista en la Pi.

Para completar el inventario en la Pi mediante consultas de lectura:

```sh
cat /etc/os-release
python --version
python -m pip list
python -m pip check
(cd "$HOME/motiondj_31b" && sha256sum *.py)
```

Usar el entorno virtual de la prueba conjunta. Contrastar los hashes con los archivos **del ZIP desplegado**, antes de la reorganización por paquetes. Recuperar únicamente diferencias de código revisadas y registros mínimos anonimizados si aún existen. El mapa UID→perfil es privado y temporal; cada desarrollador debe preparar sus propios datos de prueba fuera del repositorio.

## Próximos pasos

1. Revisar la carpeta candidata y el historial remoto con una cuenta que tenga acceso. Si el remoto contiene trabajo, integrarlo en una copia clonada antes de preparar el primer commit.
2. Ejecutar la suite desde la raíz y revisar el diff completo, incluida la lista de archivos que Git incorporaría. Esperar autorización explícita para el commit y para publicar.
3. En otra sesión autorizada, diagnosticar las lecturas del joystick y comprobar la recuperación del enlace tras un corte controlado mientras el puente sigue activo. Registrar cierre, reinicio y evidencia en ambos extremos.

## Mezcla local

Se ajustó la detección de finales débiles y el análisis de ataques graves
en precarga. En cinco cruces renderizados sin altavoces no se observaron ventanas completas de
100 ms por debajo de −40 dBFS ni muestras saturadas. Falta evaluación auditiva en sala.

## Reproductor local · 16 de diciembre

Se restauró la biblioteca sencilla con favoritos, historial y sugerencias por perfil.
Se mantienen los ajustes de entrada, detección del pulso y control de picos del fundido.

En cinco transiciones renderizadas en memoria con el volumen al 100 % no se observaron muestras
saturadas. En el caso con la introducción más débil, el nivel RMS mínimo en ventanas de 100 ms
pasó de −36,1 a −25,9 dBFS al ajustar el punto de entrada. Esta medida describe el nivel de señal.
Queda pendiente la escucha en sala con los sensores físicos.
