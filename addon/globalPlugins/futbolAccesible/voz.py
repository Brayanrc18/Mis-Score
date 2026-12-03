# -*- coding: utf-8 -*-
"""Salida de los avisos: la voz de NVDA o una voz de Windows independiente (SAPI 5)."""
from xml.sax.saxutils import escape

import braille
import config
import ui
from logHandler import log

SECCION = "futbolAccesible"
ASINCRONO = 1
BORRAR_COLA = 2
ES_XML = 8
# Voces de escritorio y voces de Windows 10/11 (OneCore). Estas últimas no siempre funcionan.
CATEGORIAS = (
	(r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech\Voices", ""),
	(r"HKEY_CURRENT_USER\SOFTWARE\Microsoft\Speech\Voices", ""),
	(r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices", " (Windows OneCore)"),
)
# Se conserva el mismo objeto para que los avisos hagan cola en vez de pisarse.
_motor = None


def _crear(nombre):
	from comtypes.client import CreateObject
	return CreateObject(nombre)


def _tokens():
	"""Genera (identificador, nombre, token) de cada voz instalada."""
	for ruta, sufijo in CATEGORIAS:
		try:
			categoria = _crear("SAPI.SpObjectTokenCategory")
			categoria.SetId(ruta, False)
			lista = categoria.EnumerateTokens()
			for i in range(lista.Count):
				token = lista.Item(i)
				yield token.Id, token.GetDescription() + sufijo, token
		except Exception:
			log.debugWarning("Fútbol Accesible: no se leyeron las voces de %s" % ruta, exc_info=True)


def listarVoces():
	return [(identificador, nombre) for identificador, nombre, _ in _tokens()]


def _hablarWindows(texto, identificador, volumen, velocidad, tono):
	global _motor
	if _motor is None:
		_motor = _crear("SAPI.SpVoice")
	for actual, _, token in _tokens():
		if actual == identificador:
			break
	else:
		raise LookupError("La voz elegida ya no está instalada")
	_motor.Voice = token
	_motor.Volume = volumen
	_motor.Rate = velocidad
	_motor.Speak('<pitch absmiddle="%d">%s</pitch>' % (tono, escape(texto)), ASINCRONO | ES_XML)


def decir(texto, ajustes=None):
	"""Dice un aviso. Si la voz de Windows falla, lo dice NVDA para no perderlo."""
	if ajustes is None:
		ajustes = {c: config.conf[SECCION][c] for c in ("voz", "vozVolumen", "vozVelocidad", "vozTono")}
	if ajustes["voz"]:
		try:
			_hablarWindows(texto, ajustes["voz"], ajustes["vozVolumen"], ajustes["vozVelocidad"], ajustes["vozTono"])
		except Exception:
			log.error("Fútbol Accesible: falló la voz de Windows", exc_info=True)
		else:
			# La línea braille sigue recibiendo el aviso.
			braille.handler.message(texto)
			return
	ui.message(texto)


def callar():
	if _motor is not None:
		try:
			_motor.Speak("", ASINCRONO | BORRAR_COLA)
		except Exception:
			log.debugWarning("Fútbol Accesible: no se pudo detener la voz", exc_info=True)
