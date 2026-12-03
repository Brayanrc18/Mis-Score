# -*- coding: utf-8 -*-
"""Detección de novedades y generación de textos. Sin dependencias de NVDA."""
import datetime
from html import escape

from .datos import ESTADISTICAS, NOMBRES_LIGAS


def esFavorito(partido, ligas, equipos, sueltos=()):
	return (partido["liga"] in ligas or partido["local"]["id"] in equipos
		or partido["visita"]["id"] in equipos or partido["id"] in sueltos)


# ESPN agrupa las jornadas por fecha del este de Estados Unidos, parecida a UTC-5.
ZONA_ESPN = datetime.timezone(datetime.timedelta(hours=-5))


def fechaESPN(momento=None):
	return (momento or datetime.datetime.now(ZONA_ESPN)).astimezone(ZONA_ESPN).date()


def seguimiento(ajustes):
	"""Devuelve (ligas, equipos, partidos sueltos, ligas que hay que consultar)."""
	ligas = set(ajustes["ligas"])
	# Equipos: "liga|id|nombre". Partidos: "liga|id|AAAAMMDD".
	partes = [e.split("|", 2) for e in ajustes["equipos"]]
	partes = [p for p in partes if len(p) == 3]
	sueltos = {}
	for entrada in ajustes["partidos"]:
		try:
			liga, idPartido, dia = entrada.split("|")
			fecha = datetime.datetime.strptime(dia, "%Y%m%d").date()
		except ValueError:
			continue
		if (fechaESPN() - fecha).days <= 2:
			sueltos[idPartido] = (liga, fecha)
	consultar = ligas | {p[0] for p in partes} | {liga for liga, _ in sueltos.values()}
	return ligas, {p[1] for p in partes}, sueltos, consultar


def alternarPartido(entradas, partido):
	"""Devuelve (lista nueva, True si ahora se sigue). Descarta los partidos viejos."""
	_, _, vigentes, _ = seguimiento({"ligas": [], "equipos": [], "partidos": entradas})
	# Se conservan solo las entradas bien formadas, vigentes y de otros partidos.
	otros = set(vigentes) - {partido["id"]}
	nuevas = [e for e in entradas if e.count("|") == 2 and e.split("|")[1] in otros]
	if partido["id"] in vigentes:
		return nuevas, False
	dia = fechaESPN(partido["fecha"]).strftime("%Y%m%d")
	return nuevas + ["%s|%s|%s" % (partido["liga"], partido["id"], dia)], True


def empiezaPronto(p):
	if p["estado"] != "pre" or not p["fecha"] or _suspendido(p):
		return False
	faltan = (p["fecha"] - datetime.datetime.now(datetime.timezone.utc)).total_seconds()
	return -1800 <= faltan <= 600


def _suspendido(p):
	return "POSTPONED" in p["codigo"] or "CANCEL" in p["codigo"]


def textoEstado(p):
	codigo = p["codigo"]
	if "POSTPONED" in codigo:
		return "aplazado"
	if "CANCEL" in codigo:
		return "cancelado"
	if p["estado"] == "pre":
		return p["fecha"].strftime("programado %d/%m a las %H:%M") if p["fecha"] else "programado"
	if p["estado"] == "post":
		return "finalizado"
	if "HALFTIME" in codigo:
		return "descanso"
	return "en juego, minuto %s" % p["minuto"] if p["minuto"] else "en juego"


def marcador(p):
	if p["estado"] == "pre" or _suspendido(p):
		return "%s contra %s" % (p["local"]["nombre"], p["visita"]["nombre"])
	return "%s %d, %s %d" % (p["local"]["nombre"], p["local"]["goles"], p["visita"]["nombre"], p["visita"]["goles"])


def lineaPartido(p):
	return "%s. %s" % (marcador(p), textoEstado(p))


def _nombreEquipo(p, idEquipo):
	for lado in ("local", "visita"):
		if p[lado]["id"] == idEquipo:
			return p[lado]["nombre"]
	return ""


def textoSuceso(p, s):
	nombre = {"gol": "Gol", "roja": "Tarjeta roja", "amarilla": "Tarjeta amarilla"}[s["clase"]]
	if s["autogol"]:
		nombre = "Autogol"
	elif s["penal"] and s["clase"] == "gol":
		nombre = "Gol de penal"
	partes = [nombre, s["minuto"], s["jugador"], _nombreEquipo(p, s["equipo"])]
	return ", ".join(x for x in partes if x)


def _rojas(p):
	return [s for s in p["sucesos"] if s["clase"] == "roja"]


def foto(p):
	"""Resumen mínimo de un partido para comparar entre dos consultas."""
	return {
		"estado": p["estado"],
		"codigo": p["codigo"],
		"local": p["local"]["goles"],
		"visita": p["visita"]["goles"],
		"rojas": len(_rojas(p)),
	}


def novedades(anterior, p, opciones):
	"""Lista de (tipo, mensaje). La primera vez que se ve un partido no avisa nada."""
	if anterior is None:
		return []
	avisos = []
	liga = NOMBRES_LIGAS.get(p["liga"], p["liga"])
	if opciones.get("inicioFin"):
		if anterior["estado"] == "pre" and p["estado"] == "in":
			avisos.append(("inicio", "Comienza el partido: %s. %s" % (marcador(p), liga)))
		if "HALFTIME" in p["codigo"] and "HALFTIME" not in anterior["codigo"]:
			avisos.append(("descanso", "Descanso: %s" % marcador(p)))
		if anterior["estado"] != "post" and p["estado"] == "post" and not _suspendido(p):
			avisos.append(("final", "Final del partido: %s" % marcador(p)))
	if opciones.get("goles"):
		for lado in ("local", "visita"):
			actual = p[lado]["goles"]
			if actual > anterior[lado]:
				goles = [s for s in p["sucesos"] if s["clase"] == "gol" and s["equipo"] == p[lado]["id"]]
				detalle = ""
				# Si el detalle va atrasado, se omite para no nombrar al goleador anterior.
				if len(goles) == actual:
					ultimo = goles[-1]
					detalle = " ".join(x for x in (ultimo["jugador"], ultimo["minuto"]) if x)
				mensaje = "¡Gol de %s! %s." % (p[lado]["nombre"], marcador(p))
				if detalle:
					mensaje += " " + detalle
				avisos.append(("gol", mensaje))
			elif actual < anterior[lado]:
				avisos.append(("anulado", "Marcador corregido, posible gol anulado: %s" % marcador(p)))
	if opciones.get("rojas"):
		for s in _rojas(p)[anterior["rojas"]:]:
			avisos.append(("roja", "%s. %s" % (textoSuceso(p, s), marcador(p))))
	return avisos


def tabla(titulo, encabezados, filas):
	"""Tabla HTML navegable: la primera celda de cada fila es su encabezado."""
	salida = ["<table border=\"1\"><caption>%s</caption><thead><tr>" % escape(titulo)]
	salida += ["<th scope=\"col\">%s</th>" % escape(e) for e in encabezados]
	salida.append("</tr></thead><tbody>")
	for fila in filas:
		salida.append("<tr><th scope=\"row\">%s</th>" % escape(str(fila[0])))
		salida += ["<td>%s</td>" % escape(str(c)) for c in fila[1:]]
		salida.append("</tr>")
	salida.append("</tbody></table>")
	return "".join(salida)


def informePartido(p, estadisticas):
	local, visita = p["local"], p["visita"]
	html = ["<h1>%s</h1>" % escape(marcador(p))]
	html.append("<p>%s. %s</p>" % (escape(NOMBRES_LIGAS.get(p["liga"], p["liga"])), escape(textoEstado(p))))
	filas = []
	propias = estadisticas.get(local["id"]) or local["estadisticas"]
	ajenas = estadisticas.get(visita["id"]) or visita["estadisticas"]
	for clave, nombre in ESTADISTICAS:
		a, b = propias.get(clave), ajenas.get(clave)
		if a not in (None, "") or b not in (None, ""):
			filas.append((nombre, a or "-", b or "-"))
	html.append("<h2>Estadísticas</h2>")
	if filas and p["estado"] != "pre":
		html.append(tabla("Estadísticas del partido", ("Dato", local["nombre"], visita["nombre"]), filas))
	else:
		html.append("<p>Todavía no hay estadísticas disponibles.</p>")
	html.append("<h2>Goles y tarjetas</h2>")
	if p["sucesos"]:
		html.append("<ul>%s</ul>" % "".join("<li>%s</li>" % escape(textoSuceso(p, s)) for s in p["sucesos"]))
	else:
		html.append("<p>Sin incidencias registradas.</p>")
	return "".join(html)


def informeClasificacion(liga, grupos):
	nombre = NOMBRES_LIGAS.get(liga, liga)
	html = ["<h1>Clasificación: %s</h1>" % escape(nombre)]
	encabezados = ("Posición", "Equipo", "Jugados", "Ganados", "Empatados", "Perdidos",
		"Goles a favor", "Goles en contra", "Diferencia", "Puntos")
	if not grupos:
		html.append("<p>No hay clasificación disponible para esta competición.</p>")
	for grupo, filas in grupos:
		html.append("<h2>%s</h2>" % escape(grupo or nombre))
		# El equipo va primero para que sea el encabezado de cada fila.
		reordenadas = [[f[1], f[0]] + f[2:] for f in filas]
		html.append(tabla(grupo or nombre, ("Equipo", "Posición") + encabezados[2:], reordenadas))
	return "".join(html)
