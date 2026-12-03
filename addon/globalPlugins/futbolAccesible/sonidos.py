# -*- coding: utf-8 -*-
"""Sonido de cada tipo de aviso: tono predeterminado, archivo WAV propio o silencio."""
import os
import shutil
import wave

import config
import globalVars
import nvwave
import tones
from logHandler import log

SECCION = "futbolAccesible"
SILENCIO = "-"
# (clave, nombre, frecuencia y duración del tono predeterminado)
TIPOS = (
	("gol", "Gol", (880, 200)),
	("anulado", "Marcador corregido o gol anulado", (880, 200)),
	("roja", "Tarjeta roja", (220, 350)),
	("inicio", "Inicio o partido en juego", (550, 90)),
	("descanso", "Descanso", (550, 90)),
	("final", "Final del partido", (550, 90)),
)
TONOS = {clave: tono for clave, _, tono in TIPOS}


def carpeta():
	# Fuera de la carpeta del complemento para que las actualizaciones no borren los sonidos.
	return os.path.join(globalVars.appArgs.configPath, "futbolAccesibleSonidos")


def ruta(valor):
	"""Convierte lo guardado en la configuración en una ruta completa."""
	return valor if os.path.isabs(valor) else os.path.join(carpeta(), valor)


def describir(valor):
	if not valor:
		return "Tono predeterminado"
	if valor == SILENCIO:
		return "Sin sonido"
	nombre = os.path.basename(valor)
	# Los archivos guardados llevan delante el tipo de aviso y dos guiones bajos.
	return nombre if os.path.isabs(valor) else nombre.split("__", 1)[-1]


def esValido(archivo):
	try:
		with wave.open(archivo, "rb") as audio:
			return audio.getnframes() > 0
	except (OSError, EOFError, wave.Error):
		return False


def importar(tipo, origen):
	"""Copia el archivo elegido y devuelve el nombre que se guarda en la configuración."""
	os.makedirs(carpeta(), exist_ok=True)
	nombre = "%s__%s" % (tipo, os.path.basename(origen))
	destino = os.path.join(carpeta(), nombre)
	if os.path.abspath(origen) != os.path.abspath(destino):
		shutil.copyfile(origen, destino)
	return nombre


def reproducir(tipo, valor=None):
	if valor is None:
		valor = config.conf[SECCION]["sonido_" + tipo]
	if valor == SILENCIO:
		return
	if valor:
		archivo = ruta(valor)
		if os.path.isfile(archivo):
			try:
				nvwave.playWaveFile(archivo)
				return
			except Exception:
				log.error("Fútbol Accesible: no se pudo reproducir %s" % archivo, exc_info=True)
	# Sin archivo propio, o si falla, suena el tono de siempre.
	tones.beep(*TONOS[tipo])
