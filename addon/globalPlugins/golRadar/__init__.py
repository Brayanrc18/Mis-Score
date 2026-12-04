# -*- coding: utf-8 -*-
"""Gol Radar: complemento global de NVDA."""
import threading

import config
import globalPluginHandler
import globalVars
import gui
import ui
import wx
from gui.settingsDialogs import NVDASettingsDialog
from logHandler import log
from scriptHandler import script

from . import datos, logica, migracion, sonidos, voz
from .interfaz import PanelAjustes, DialogoPartidos

SECCION = "golRadar"
ESPECIFICACION = {
	"avisos": "boolean(default=True)",
	"goles": "boolean(default=True)",
	"rojas": "boolean(default=True)",
	"inicioFin": "boolean(default=True)",
	"sonidos": "boolean(default=True)",
	"intervalo": "integer(default=30, min=20, max=300)",
	"ligas": "string_list(default=list())",
	"equipos": "string_list(default=list())",
	"partidos": "string_list(default=list())",
	"voz": "string(default='')",
	"vozVolumen": "integer(default=100, min=0, max=100)",
	"vozVelocidad": "integer(default=0, min=-10, max=10)",
	"vozTono": "integer(default=0, min=-10, max=10)",
	**{"sonido_" + t[0]: "string(default='')" for t in sonidos.TIPOS},
}
config.conf.spec[SECCION] = ESPECIFICACION

CATEGORIA = "Gol Radar"


class Vigilante(threading.Thread):
	"""Consulta las ligas favoritas en segundo plano y anuncia los cambios."""

	def __init__(self):
		super().__init__(daemon=True, name="GolRadar")
		self._detener = threading.Event()
		self._despertar = threading.Event()
		self._fotos = {}

	def despertar(self):
		self._despertar.set()

	def detener(self):
		self._detener.set()
		self._despertar.set()

	def run(self):
		while not self._detener.is_set():
			espera = 60
			try:
				espera = self.revisar()
			except Exception:
				log.error("Gol Radar: error al revisar partidos", exc_info=True)
			self._despertar.wait(espera)
			self._despertar.clear()

	def revisar(self):
		"""Una pasada. Devuelve los segundos que conviene esperar hasta la siguiente."""
		ajustes = config.conf[SECCION]
		ligas, equipos, sueltos, consultar = logica.seguimiento(ajustes)
		if not ajustes["avisos"] or not consultar:
			self._fotos.clear()
			return 60
		opciones = {c: ajustes[c] for c in ("goles", "rojas", "inicioFin")}
		rapido = False
		for liga in sorted(consultar):
			if self._detener.is_set():
				break
			for p in self._partidos(liga, sueltos):
				if not logica.esFavorito(p, ligas, equipos, sueltos):
					continue
				rapido = rapido or p["estado"] == "in" or logica.empiezaPronto(p)
				anterior = self._fotos.get(p["id"])
				avisos = logica.novedades(anterior, p, opciones)
				# Un partido seguido a mano que ya está en juego se anuncia al verlo por primera vez.
				if anterior is None and p["id"] in sueltos and p["estado"] == "in":
					avisos = [("inicio", "Siguiendo en vivo: %s" % logica.lineaPartido(p))]
				self._fotos[p["id"]] = logica.foto(p)
				for tipo, mensaje in avisos:
					if not self._detener.is_set():
						wx.CallAfter(anunciar, tipo, mensaje)
		# Sin partidos en juego ni a punto de empezar se consulta con menos frecuencia.
		return ajustes["intervalo"] if rapido else max(120, ajustes["intervalo"])

	def _partidos(self, liga, sueltos):
		"""Jornada actual y, si falta algún partido seguido, la de su fecha."""
		encontrados = {}
		try:
			encontrados = {p["id"]: p for p in datos.partidosDeLiga(liga)}
			faltan = {fecha for i, (l, fecha) in sueltos.items()
				if l == liga and i not in encontrados and fecha <= logica.fechaESPN()}
			for fecha in faltan:
				encontrados.update({p["id"]: p for p in datos.partidosDeLiga(liga, fecha)})
		except Exception:
			log.debugWarning("Gol Radar: sin datos de %s" % liga, exc_info=True)
		return list(encontrados.values())


def anunciar(tipo, mensaje):
	if config.conf[SECCION]["sonidos"]:
		sonidos.reproducir(tipo)
	voz.decir(mensaje)


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	scriptCategory = CATEGORIA

	def __init__(self):
		super().__init__()
		self._vigilante = None
		self._dialogo = None
		self._elementoMenu = None
		# En pantallas seguras (inicio de sesión) no se accede a internet.
		if globalVars.appArgs.secure:
			return
		migracion.migrar(ESPECIFICACION)
		PanelAjustes.alGuardar = self._alGuardar
		NVDASettingsDialog.categoryClasses.append(PanelAjustes)
		menu = gui.mainFrame.sysTrayIcon.toolsMenu
		self._elementoMenu = menu.Append(wx.ID_ANY, "Gol Radar...")
		gui.mainFrame.sysTrayIcon.Bind(wx.EVT_MENU, self._abrir, self._elementoMenu)
		self._vigilante = Vigilante()
		self._vigilante.start()

	def terminate(self):
		if self._vigilante:
			self._vigilante.detener()
		voz.callar()
		if PanelAjustes in NVDASettingsDialog.categoryClasses:
			NVDASettingsDialog.categoryClasses.remove(PanelAjustes)
		if self._elementoMenu:
			try:
				gui.mainFrame.sysTrayIcon.toolsMenu.Remove(self._elementoMenu)
			except Exception:
				log.debugWarning("Gol Radar: no se quitó el menú", exc_info=True)
		if self._dialogo:
			self._dialogo.Destroy()
		super().terminate()

	def _alGuardar(self):
		if self._vigilante:
			self._vigilante.despertar()

	def _abrir(self, evento=None):
		if self._dialogo:
			self._dialogo.Raise()
			self._dialogo.SetFocus()
			return
		gui.mainFrame.prePopup()
		self._dialogo = DialogoPartidos(gui.mainFrame, self._olvidar, self._alGuardar)
		self._dialogo.Show()
		gui.mainFrame.postPopup()

	def _olvidar(self):
		self._dialogo = None

	@script(description="Abre la ventana de partidos de Gol Radar", gesture="kb:NVDA+alt+f")
	def script_abrir(self, gesture):
		if not globalVars.appArgs.secure:
			wx.CallAfter(self._abrir)

	@script(description="Anuncia los marcadores en vivo de tus favoritos", gesture="kb:NVDA+alt+m")
	def script_marcadores(self, gesture):
		if globalVars.appArgs.secure:
			return
		ligas, equipos, sueltos, consultar = logica.seguimiento(config.conf[SECCION])
		if not consultar:
			ui.message("Aún no tienes favoritos. Márcalos en las opciones de NVDA, categoría Gol Radar.")
			return
		ui.message("Consultando marcadores")

		def trabajo():
			lineas, fallos = [], 0
			for liga in sorted(consultar):
				try:
					lineas += [logica.lineaPartido(p) for p in datos.partidosDeLiga(liga)
						if p["estado"] == "in" and logica.esFavorito(p, ligas, equipos, sueltos)]
				except Exception:
					fallos += 1
					log.debugWarning("Gol Radar: sin datos de %s" % liga, exc_info=True)
			texto = ". ".join(lineas) or "No hay partidos favoritos en juego"
			if fallos:
				texto += ". No se pudieron consultar %d competiciones" % fallos
			wx.CallAfter(ui.message, texto)

		threading.Thread(target=trabajo, daemon=True).start()

	@script(description="Calla la voz independiente de los avisos de fútbol")
	def script_callar(self, gesture):
		voz.callar()

	@script(description="Activa o desactiva los avisos de partidos", gesture="kb:NVDA+alt+shift+f")
	def script_alternarAvisos(self, gesture):
		activo = not config.conf[SECCION]["avisos"]
		config.conf[SECCION]["avisos"] = activo
		self._alGuardar()
		if not activo:
			voz.callar()
		ui.message("Avisos de fútbol activados" if activo else "Avisos de fútbol desactivados")
