# -*- coding: utf-8 -*-
"""Panel de ajustes y ventana de partidos (controles nativos de wxPython)."""
import datetime
import os
import threading

import config
import ui
import wx
from gui import guiHelper, nvdaControls
from gui.settingsDialogs import SettingsPanel
from logHandler import log

from . import datos, logica, sonidos, voz

SECCION = "futbolAccesible"


def enSegundoPlano(ventana, funcion, alTerminar):
	"""Ejecuta una descarga sin bloquear NVDA y entrega (resultado, error) en el hilo de la interfaz."""
	def entregar(resultado, error):
		if ventana:  # La ventana puede haberse cerrado mientras se descargaba.
			alTerminar(resultado, error)

	def trabajo():
		try:
			resultado, error = funcion(), None
		except Exception as e:
			log.debugWarning("Fútbol Accesible: fallo de descarga", exc_info=True)
			resultado, error = None, e
		wx.CallAfter(entregar, resultado, error)

	threading.Thread(target=trabajo, daemon=True).start()


class PanelAjustes(SettingsPanel):
	title = "Fútbol Accesible"
	alGuardar = None

	def makeSettings(self, sizer):
		ajustes = config.conf[SECCION]
		ayuda = guiHelper.BoxSizerHelper(self, sizer=sizer)
		self.casillas = {}
		for clave, etiqueta in (
			("avisos", "Activar los &avisos de partidos"),
			("goles", "Avisar de los &goles y cambios de marcador"),
			("rojas", "Avisar de las tarjetas &rojas"),
			("inicioFin", "Avisar del &inicio, descanso y final"),
			("sonidos", "Reproducir un &sonido antes de cada aviso"),
		):
			casilla = ayuda.addItem(wx.CheckBox(self, label=etiqueta))
			casilla.SetValue(ajustes[clave])
			self.casillas[clave] = casilla
		self.sonidosElegidos = {t[0]: ajustes["sonido_" + t[0]] for t in sonidos.TIPOS}
		self.tipoSonido = ayuda.addLabeledControl(
			"Personalizar el sonido del avis&o:", wx.Choice, choices=[t[1] for t in sonidos.TIPOS])
		self.tipoSonido.SetSelection(0)
		self.sonidoActual = ayuda.addLabeledControl(
			"Sonido asignado:", wx.TextCtrl, style=wx.TE_READONLY)
		botones = guiHelper.ButtonHelper(wx.HORIZONTAL)
		for etiqueta, funcion in (
			("Elegir archivo &WAV...", self.alElegirSonido),
			("Pro&bar sonido", self.alProbarSonido),
			("Usar tono predetermi&nado", lambda e: self.asignarSonido("")),
			("Sin soni&do para este aviso", lambda e: self.asignarSonido(sonidos.SILENCIO)),
		):
			botones.addButton(self, label=etiqueta).Bind(wx.EVT_BUTTON, funcion)
		ayuda.addItem(botones)
		self.tipoSonido.Bind(wx.EVT_CHOICE, lambda e: self.mostrarSonido())
		self.mostrarSonido()
		self.voces = [("", "Voz de NVDA (predeterminada)")] + voz.listarVoces()
		if ajustes["voz"] and ajustes["voz"] not in [v[0] for v in self.voces]:
			self.voces.append((ajustes["voz"], "Voz guardada, no disponible ahora"))
		self.voz = ayuda.addLabeledControl(
			"Voz de los a&visos:", wx.Choice, choices=[nombre for _, nombre in self.voces])
		self.voz.SetSelection([v[0] for v in self.voces].index(ajustes["voz"]))
		self.ajustesVoz = {}
		for clave, etiqueta, minimo, maximo in (
			("vozVolumen", "Volumen de la voz de Windows:", 0, 100),
			("vozVelocidad", "Velocidad de la voz de Windows:", -10, 10),
			("vozTono", "Tono de la voz de Windows:", -10, 10),
		):
			self.ajustesVoz[clave] = ayuda.addLabeledControl(
				etiqueta, nvdaControls.SelectOnFocusSpinCtrl, min=minimo, max=maximo, initial=ajustes[clave])
		self.probarVoz = ayuda.addItem(wx.Button(self, label="Probar vo&z"))
		self.probarVoz.Bind(wx.EVT_BUTTON, self.alProbarVoz)
		self.voz.Bind(wx.EVT_CHOICE, lambda e: self.activarAjustesVoz())
		self.activarAjustesVoz()
		self.intervalo = ayuda.addLabeledControl(
			"Segundos &entre consultas en vivo:", nvdaControls.SelectOnFocusSpinCtrl,
			min=20, max=300, initial=ajustes["intervalo"])

		self.ligas = ayuda.addLabeledControl(
			"&Ligas favoritas:", nvdaControls.CustomCheckListBox,
			choices=[nombre for _, nombre in datos.LIGAS])
		marcadas = set(ajustes["ligas"])
		self.ligas.CheckedItems = [i for i, (codigo, _) in enumerate(datos.LIGAS) if codigo in marcadas]
		self.ligas.SetSelection(0)

		self.favoritos = set(ajustes["equipos"])
		self.ligaEquipos = ayuda.addLabeledControl(
			"Liga &para elegir equipos:", wx.Choice, choices=[nombre for _, nombre in datos.LIGAS])
		self.ligaEquipos.SetSelection(0)
		self.cargar = ayuda.addItem(wx.Button(self, label="Cargar e&quipos de esa liga"))
		self.equipos = ayuda.addLabeledControl(
			"Equipos favoritos de la liga &cargada:", nvdaControls.CustomCheckListBox, choices=[])
		self.resumen = ayuda.addLabeledControl(
			"Todos t&us equipos favoritos (selecciona y pulsa Quitar):", wx.ListBox, choices=[])
		self.quitar = ayuda.addItem(wx.Button(self, label="&Quitar equipo seleccionado"))
		self.listaEquipos = []
		self.cargar.Bind(wx.EVT_BUTTON, self.alCargar)
		self.equipos.Bind(wx.EVT_CHECKLISTBOX, self.alMarcarEquipo)
		self.quitar.Bind(wx.EVT_BUTTON, self.alQuitar)
		self.refrescarResumen()

	def valoresVoz(self):
		valores = {clave: control.GetValue() for clave, control in self.ajustesVoz.items()}
		valores["voz"] = self.voces[self.voz.GetSelection()][0]
		return valores

	def activarAjustesVoz(self):
		# Volumen, velocidad y tono solo se aplican a las voces de Windows.
		propia = bool(self.voces[self.voz.GetSelection()][0])
		for control in self.ajustesVoz.values():
			control.Enable(propia)

	def alProbarVoz(self, evento):
		voz.callar()
		voz.decir("¡Gol! Prueba de la voz de los avisos.", self.valoresVoz())

	def tipoElegido(self):
		return sonidos.TIPOS[self.tipoSonido.GetSelection()][0]

	def mostrarSonido(self):
		self.sonidoActual.SetValue(sonidos.describir(self.sonidosElegidos[self.tipoElegido()]))

	def asignarSonido(self, valor):
		self.sonidosElegidos[self.tipoElegido()] = valor
		self.mostrarSonido()
		ui.message(sonidos.describir(valor))

	def alElegirSonido(self, evento):
		with wx.FileDialog(
			self, "Elige un sonido WAV", wildcard="Archivos WAV (*.wav)|*.wav",
			style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
		) as dialogo:
			if dialogo.ShowModal() != wx.ID_OK:
				return
			archivo = dialogo.GetPath()
		if not sonidos.esValido(archivo):
			ui.message("Ese archivo no es un WAV compatible. Usa un WAV de tipo PCM.")
			return
		self.asignarSonido(archivo)

	def alProbarSonido(self, evento):
		tipo = self.tipoElegido()
		if self.sonidosElegidos[tipo] == sonidos.SILENCIO:
			ui.message("Este aviso no tiene sonido")
			return
		sonidos.reproducir(tipo, self.sonidosElegidos[tipo])

	def refrescarResumen(self):
		self.claves = sorted(
			(e for e in self.favoritos if e.count("|") >= 2), key=lambda e: e.split("|", 2)[2].lower())
		self.resumen.Set(["%s, %s" % (e.split("|", 2)[2], datos.NOMBRES_LIGAS.get(e.split("|")[0], "")) for e in self.claves])
		if self.claves:
			self.resumen.SetSelection(0)

	def alCargar(self, evento):
		liga = datos.LIGAS[self.ligaEquipos.GetSelection()][0]
		ui.message("Cargando equipos")

		def listo(equipos, error):
			if error or not equipos:
				ui.message("No se pudieron cargar los equipos. Revisa tu conexión.")
				return
			self.listaEquipos = [("%s|%s|%s" % (liga, i, nombre), i, nombre) for i, nombre in equipos]
			self.equipos.Set([nombre for _, _, nombre in self.listaEquipos])
			self.sincronizarMarcas()
			self.equipos.SetSelection(0)
			ui.message("%d equipos cargados" % len(equipos))

		enSegundoPlano(self, lambda: datos.equiposDeLiga(liga), listo)

	def sincronizarMarcas(self):
		prefijos = {"|".join(e.split("|")[:2]) for e in self.favoritos}
		self.equipos.CheckedItems = [
			n for n, (clave, _, _) in enumerate(self.listaEquipos) if "|".join(clave.split("|")[:2]) in prefijos]

	def alMarcarEquipo(self, evento):
		evento.Skip()
		indice = evento.GetInt()
		clave = self.listaEquipos[indice][0]
		prefijo = "|".join(clave.split("|")[:2]) + "|"
		self.favoritos = {e for e in self.favoritos if not e.startswith(prefijo)}
		if self.equipos.IsChecked(indice):
			self.favoritos.add(clave)
		self.refrescarResumen()

	def alQuitar(self, evento):
		indice = self.resumen.GetSelection()
		if indice == wx.NOT_FOUND:
			return
		self.favoritos.discard(self.claves[indice])
		self.refrescarResumen()
		if self.listaEquipos:
			seleccion = self.equipos.GetSelection()
			self.sincronizarMarcas()
			self.equipos.SetSelection(max(seleccion, 0))
		ui.message("Equipo quitado")

	def onSave(self):
		ajustes = config.conf[SECCION]
		for clave, casilla in self.casillas.items():
			ajustes[clave] = casilla.GetValue()
		ajustes["intervalo"] = self.intervalo.GetValue()
		for clave, valor in self.valoresVoz().items():
			ajustes[clave] = valor
		for tipo, valor in self.sonidosElegidos.items():
			# Una ruta completa es un archivo recién elegido que aún hay que copiar.
			if os.path.isabs(valor):
				try:
					valor = sonidos.importar(tipo, valor)
				except OSError:
					log.error("Fútbol Accesible: no se pudo copiar el sonido", exc_info=True)
					ui.message("No se pudo copiar uno de los sonidos. Se conserva el anterior.")
					continue
				self.sonidosElegidos[tipo] = valor
			ajustes["sonido_" + tipo] = valor
		ajustes["ligas"] = [datos.LIGAS[i][0] for i in self.ligas.CheckedItems]
		ajustes["equipos"] = sorted(self.favoritos)
		if PanelAjustes.alGuardar:
			PanelAjustes.alGuardar()


class DialogoPartidos(wx.Dialog):
	def __init__(self, padre, alCerrar, alCambiar):
		super().__init__(padre, title="Fútbol Accesible", style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
		self.alCerrar = alCerrar
		self.alCambiar = alCambiar
		self.partidos = []
		self.peticion = 0
		principal = wx.BoxSizer(wx.VERTICAL)
		ayuda = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		self.opciones = [("*", "Mis favoritos")] + list(datos.LIGAS)
		self.liga = ayuda.addLabeledControl("&Competición:", wx.Choice, choices=[n for _, n in self.opciones])
		self.liga.SetSelection(0)
		self.dia = ayuda.addLabeledControl(
			"&Fecha:", wx.Choice, choices=["Jornada actual", "Ayer", "Hoy", "Mañana"])
		self.dia.SetSelection(0)
		self.lista = ayuda.addLabeledControl(
			"&Partidos:", wx.ListCtrl, style=wx.LC_REPORT | wx.LC_SINGLE_SEL, size=(760, 320))
		for i, (titulo, ancho) in enumerate((("Partido", 380), ("Estado", 200), ("Competición", 180), ("Seguimiento", 110))):
			self.lista.InsertColumn(i, titulo, width=ancho)
		botones = guiHelper.ButtonHelper(wx.HORIZONTAL)
		for etiqueta, funcion in (
			("&Estadísticas", self.alVerPartido),
			("C&lasificación", self.alVerClasificacion),
			("Se&guir o dejar de seguir partido", self.alSeguir),
			("&Actualizar", lambda e: self.cargar()),
		):
			botones.addButton(self, label=etiqueta).Bind(wx.EVT_BUTTON, funcion)
		botones.addButton(self, id=wx.ID_CLOSE, label="Ce&rrar").Bind(wx.EVT_BUTTON, lambda e: self.Close())
		ayuda.addItem(botones)
		principal.Add(ayuda.sizer, 1, wx.ALL | wx.EXPAND, 10)
		self.SetSizerAndFit(principal)
		self.SetEscapeId(wx.ID_CLOSE)
		self.liga.Bind(wx.EVT_CHOICE, lambda e: self.cargar())
		self.dia.Bind(wx.EVT_CHOICE, lambda e: self.cargar())
		self.lista.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self.alVerPartido)
		self.Bind(wx.EVT_CLOSE, self.alCerrarVentana)
		self.CentreOnScreen()
		self.liga.SetFocus()
		self.cargar()

	def alCerrarVentana(self, evento):
		self.alCerrar()
		self.Destroy()

	def cargar(self):
		codigo = self.opciones[self.liga.GetSelection()][0]
		desplazamiento = (None, -1, 0, 1)[self.dia.GetSelection()]
		fecha = None if desplazamiento is None else datetime.date.today() + datetime.timedelta(days=desplazamiento)
		favoritas, equipos, sueltos, consultar = logica.seguimiento(config.conf[SECCION])
		if codigo == "*":
			ligas = sorted(consultar)
		else:
			ligas = [codigo]
		self.peticion += 1
		numero = self.peticion
		self.lista.DeleteAllItems()
		self.partidos = []
		if not ligas:
			ui.message("Aún no tienes favoritos. Elige una competición o márcalos en las opciones de NVDA.")
			return
		ui.message("Cargando partidos")

		def descargar():
			todos, fallos = [], 0
			for liga in ligas:
				try:
					todos += datos.partidosDeLiga(liga, fecha)
				except Exception:
					fallos += 1
					log.debugWarning("Fútbol Accesible: sin datos de %s" % liga, exc_info=True)
			if fallos == len(ligas):
				raise IOError("Sin respuesta del proveedor de datos")
			if codigo == "*":
				todos = [p for p in todos if logica.esFavorito(p, favoritas, equipos, sueltos)]
			return todos, fallos

		def listo(resultado, error):
			if numero != self.peticion:
				return
			if error:
				ui.message("No se pudieron obtener los partidos. Revisa tu conexión.")
				return
			self.partidos, fallos = resultado
			for fila, p in enumerate(self.partidos):
				self.lista.InsertItem(fila, logica.marcador(p))
				self.lista.SetItem(fila, 1, logica.textoEstado(p))
				self.lista.SetItem(fila, 2, datos.NOMBRES_LIGAS.get(p["liga"], p["liga"]))
				self.lista.SetItem(fila, 3, "Seguido" if p["id"] in sueltos else "")
			if self.partidos:
				self.lista.Select(0)
				self.lista.Focus(0)
			aviso = "%d partidos" % len(self.partidos)
			if fallos:
				aviso += ". Fallaron %d competiciones" % fallos
			ui.message(aviso)

		enSegundoPlano(self, descargar, listo)

	def alSeguir(self, evento):
		indice = self.lista.GetFirstSelected()
		if indice < 0 or indice >= len(self.partidos):
			ui.message("Selecciona un partido de la lista")
			return
		partido = self.partidos[indice]
		ajustes = config.conf[SECCION]
		if partido["estado"] == "post" and partido["id"] not in logica.seguimiento(ajustes)[2]:
			ui.message("Ese partido ya terminó")
			return
		nuevas, seguido = logica.alternarPartido(list(ajustes["partidos"]), partido)
		ajustes["partidos"] = nuevas
		self.lista.SetItem(indice, 3, "Seguido" if seguido else "")
		self.alCambiar()
		if not seguido:
			ui.message("Dejaste de seguir este partido")
		elif ajustes["avisos"]:
			ui.message("Siguiendo el partido. Puedes cerrar la ventana.")
		else:
			ui.message("Partido marcado, pero los avisos están desactivados")

	def alVerPartido(self, evento):
		indice = self.lista.GetFirstSelected()
		if indice < 0 or indice >= len(self.partidos):
			ui.message("Selecciona un partido de la lista")
			return
		partido = self.partidos[indice]
		ui.message("Cargando estadísticas")

		def listo(estadisticas, error):
			# Si falla el resumen se muestran los datos que ya venían en el marcador.
			ui.browseableMessage(
				logica.informePartido(partido, estadisticas or {}), "Estadísticas del partido", isHtml=True)

		enSegundoPlano(self, lambda: datos.estadisticasDePartido(partido), listo)

	def alVerClasificacion(self, evento):
		codigo = self.opciones[self.liga.GetSelection()][0]
		if codigo == "*":
			indice = self.lista.GetFirstSelected()
			if indice < 0 or indice >= len(self.partidos):
				ui.message("Elige una competición o selecciona un partido")
				return
			codigo = self.partidos[indice]["liga"]
		ui.message("Cargando clasificación")

		def listo(grupos, error):
			if error:
				ui.message("No se pudo obtener la clasificación")
				return
			ui.browseableMessage(logica.informeClasificacion(codigo, grupos), "Clasificación", isHtml=True)

		enSegundoPlano(self, lambda: datos.clasificacion(codigo), listo)
