# Gol Radar

Complemento para el lector de pantalla NVDA que permite seguir partidos de fútbol. Versión preliminar.

## Funciones

- Ligas, equipos y partidos favoritos.
- Avisos de goles, goles anulados, tarjetas rojas, inicio, descanso y final, también con la ventana cerrada.
- Sonidos personalizables (archivos WAV).
- Voz independiente opcional para los avisos (voces de Windows).
- Estadísticas y clasificación en tablas accesibles.

## Instalación

[Descargar la versión más reciente](https://github.com/Brayanrc18/Mis-Score/releases/latest). Si usabas la versión de prueba llamada Fútbol Accesible, desinstálala para no recibir avisos repetidos.

Descarga el archivo `.nvda-addon` desde la sección Releases y ábrelo con NVDA en ejecución. Las instrucciones de uso están en la ayuda del complemento.

## Límites

Los datos provienen de direcciones públicas de ESPN que no son oficiales ni están garantizadas. Este proyecto no está afiliado a ESPN ni a NV Access.

## Desarrollo

- Pruebas: `python3 tests/probar.py`
- Empaquetado: `python3 construir.py`
- Publicar: actualizar la versión en `addon/manifest.ini` y, en la pestaña Actions, ejecutar «Publicar versión» sobre la rama main.

## Autor y licencia

Copyright (C) 2026 Brayan Rueda. Distribuido bajo la Licencia Pública General de GNU, versión 2. Ver el archivo `LICENSE`.
