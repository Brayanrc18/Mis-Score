# -*- coding: utf-8 -*-
"""Conserva los ajustes y sonidos de las versiones de prueba, llamadas Fútbol Accesible."""
import os
import shutil

import config
import globalVars
from logHandler import log

ANTERIOR = "futbolAccesible"
NUEVA = "golRadar"


def migrar(especificacion):
	"""Copia los ajustes una sola vez: solo si Gol Radar todavía no tiene ninguno."""
	try:
		guardado = config.conf.profiles[0]
		if ANTERIOR not in guardado or NUEVA in guardado:
			return
		# La especificación hace que cada valor antiguo se lea con su tipo correcto.
		config.conf.spec[ANTERIOR] = dict(especificacion)
		for clave in especificacion:
			config.conf[NUEVA][clave] = config.conf[ANTERIOR][clave]
		base = globalVars.appArgs.configPath
		origen = os.path.join(base, ANTERIOR + "Sonidos")
		destino = os.path.join(base, NUEVA + "Sonidos")
		if os.path.isdir(origen) and not os.path.exists(destino):
			shutil.copytree(origen, destino)
	except Exception:
		log.error("Gol Radar: no se pudieron recuperar los ajustes anteriores", exc_info=True)
