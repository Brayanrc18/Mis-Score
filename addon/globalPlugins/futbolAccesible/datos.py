# -*- coding: utf-8 -*-
"""Acceso a los datos públicos (no documentados) de ESPN. Sin dependencias de NVDA."""
import json
import datetime
from urllib.request import Request, urlopen

HOSTS = ("https://site.api.espn.com", "https://site.web.api.espn.com")
AGENTE = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) FutbolAccesible/0.1"

LIGAS = (
	("col.1", "Colombia, Primera A"),
	("esp.1", "España, LaLiga"),
	("eng.1", "Inglaterra, Premier League"),
	("ita.1", "Italia, Serie A"),
	("ger.1", "Alemania, Bundesliga"),
	("fra.1", "Francia, Ligue 1"),
	("por.1", "Portugal, Primeira Liga"),
	("ned.1", "Países Bajos, Eredivisie"),
	("arg.1", "Argentina, Liga Profesional"),
	("bra.1", "Brasil, Serie A"),
	("mex.1", "México, Liga MX"),
	("chi.1", "Chile, Primera División"),
	("per.1", "Perú, Liga 1"),
	("ecu.1", "Ecuador, LigaPro"),
	("uru.1", "Uruguay, Primera División"),
	("usa.1", "Estados Unidos, MLS"),
	("uefa.champions", "UEFA Champions League"),
	("uefa.europa", "UEFA Europa League"),
	("conmebol.libertadores", "Copa Libertadores"),
	("conmebol.sudamericana", "Copa Sudamericana"),
)
NOMBRES_LIGAS = dict(LIGAS)

ESTADISTICAS = (
	("possessionPct", "Posesión (%)"),
	("totalShots", "Remates"),
	("shotsOnTarget", "Remates al arco"),
	("wonCorners", "Tiros de esquina"),
	("foulsCommitted", "Faltas"),
	("offsides", "Fueras de juego"),
	("yellowCards", "Tarjetas amarillas"),
	("redCards", "Tarjetas rojas"),
	("saves", "Atajadas"),
)


def descargar(ruta, timeout=12):
	error = None
	for host in HOSTS:
		try:
			peticion = Request(host + ruta, headers={"User-Agent": AGENTE, "Accept": "application/json"})
			with urlopen(peticion, timeout=timeout) as respuesta:
				return json.loads(respuesta.read().decode("utf-8"))
		except Exception as e:
			error = e
	raise error


def _entero(valor):
	try:
		return int(valor)
	except (TypeError, ValueError):
		return 0


def _fechaLocal(texto):
	try:
		fecha = datetime.datetime.fromisoformat((texto or "").replace("Z", "+00:00"))
		return fecha.astimezone()
	except ValueError:
		return None


def _jugador(detalle):
	atletas = detalle.get("athletesInvolved") or []
	return atletas[0].get("displayName", "") if atletas else ""


def leerPartidos(datos, liga):
	partidos = []
	for evento in datos.get("events") or []:
		try:
			competicion = evento["competitions"][0]
			lados = {c.get("homeAway"): c for c in competicion["competitors"]}
			local, visita = lados["home"], lados["away"]
			estado = competicion.get("status") or evento.get("status") or {}
			tipo = estado.get("type") or {}
			sucesos = []
			for d in competicion.get("details") or []:
				if d.get("shootout"):
					continue
				if d.get("redCard"):
					clase = "roja"
				elif d.get("scoringPlay"):
					clase = "gol"
				elif d.get("yellowCard"):
					clase = "amarilla"
				else:
					continue
				sucesos.append({
					"clase": clase,
					"minuto": (d.get("clock") or {}).get("displayValue", ""),
					"equipo": str((d.get("team") or {}).get("id", "")),
					"jugador": _jugador(d),
					"penal": bool(d.get("penaltyKick")),
					"autogol": bool(d.get("ownGoal")),
				})
			partido = {
				"id": str(evento["id"]),
				"liga": liga,
				"fecha": _fechaLocal(evento.get("date")),
				"estado": tipo.get("state", "pre"),
				"codigo": tipo.get("name", ""),
				"minuto": estado.get("displayClock", ""),
				"sucesos": sucesos,
			}
			for clave, lado in (("local", local), ("visita", visita)):
				equipo = lado.get("team") or {}
				partido[clave] = {
					"id": str(equipo.get("id") or lado.get("id", "")),
					"nombre": equipo.get("displayName") or equipo.get("name", "Equipo"),
					"goles": _entero(lado.get("score")),
					"estadisticas": {s.get("name"): s.get("displayValue", "") for s in lado.get("statistics") or []},
				}
			partidos.append(partido)
		except (KeyError, IndexError, TypeError):
			continue
	return partidos


def partidosDeLiga(liga, fecha=None):
	"""Sin fecha, ESPN devuelve la jornada actual."""
	ruta = "/apis/site/v2/sports/soccer/%s/scoreboard" % liga
	if fecha:
		ruta += "?dates=" + fecha.strftime("%Y%m%d")
	return leerPartidos(descargar(ruta), liga)


def leerResumen(datos):
	"""Devuelve {idEquipo: {nombreEstadística: valor}} desde el resumen de un partido."""
	resultado = {}
	for bloque in (datos.get("boxscore") or {}).get("teams") or []:
		idEquipo = str((bloque.get("team") or {}).get("id", ""))
		resultado[idEquipo] = {s.get("name"): s.get("displayValue", "") for s in bloque.get("statistics") or []}
	return resultado


def estadisticasDePartido(partido):
	datos = descargar("/apis/site/v2/sports/soccer/%s/summary?event=%s" % (partido["liga"], partido["id"]))
	return leerResumen(datos)


def leerEquipos(datos):
	equipos = []
	for deporte in datos.get("sports") or []:
		for liga in deporte.get("leagues") or []:
			for elemento in liga.get("teams") or []:
				equipo = elemento.get("team") or {}
				if equipo.get("id"):
					equipos.append((str(equipo["id"]), equipo.get("displayName", "")))
	return sorted(equipos, key=lambda e: e[1].lower())


def equiposDeLiga(liga):
	return leerEquipos(descargar("/apis/site/v2/sports/soccer/%s/teams" % liga))


def leerClasificacion(datos):
	"""Lista de (grupo, filas). Cada fila: posición, equipo, PJ, G, E, P, GF, GC, DG, Pts."""
	claves = ("gamesPlayed", "wins", "ties", "losses", "pointsFor", "pointsAgainst", "pointDifferential", "points")
	grupos = []
	for hijo in datos.get("children") or [datos]:
		filas = []
		for entrada in (hijo.get("standings") or {}).get("entries") or []:
			valores = {s.get("name"): s for s in entrada.get("stats") or []}
			cifra = lambda n: str(valores.get(n, {}).get("displayValue", "-"))
			rango = _entero(valores.get("rank", {}).get("value"))
			filas.append([rango, (entrada.get("team") or {}).get("displayName", "")] + [cifra(c) for c in claves])
		filas.sort(key=lambda f: f[0] or 999)
		for i, fila in enumerate(filas, 1):
			fila[0] = str(fila[0] or i)
		if filas:
			grupos.append((hijo.get("name", ""), filas))
	return grupos


def clasificacion(liga):
	return leerClasificacion(descargar("/apis/v2/sports/soccer/%s/standings" % liga))
