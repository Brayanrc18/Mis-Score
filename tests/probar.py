# Pruebas sin NVDA: datos simulados y módulos falsos para importar todo el complemento.
import sys, types, copy, zipfile
from unittest import mock
from pathlib import Path
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "addon" / "globalPlugins"))

class Falso(mock.MagicMock):
	pass
for n in "braille nvwave config globalPluginHandler globalVars gui gui.guiHelper gui.nvdaControls gui.settingsDialogs logHandler scriptHandler tones ui wx".split():
	sys.modules[n] = Falso()
sys.modules["globalPluginHandler"].GlobalPlugin = object
sys.modules["gui.settingsDialogs"].SettingsPanel = object
sys.modules["wx"].Dialog = object
sys.modules["scriptHandler"].script = lambda **k: (lambda f: f)

import golRadar as fa
from golRadar import datos, logica

def evento(gl, gv, estado="in", codigo="STATUS_FIRST_HALF", detalles=()):
	lado = lambda h, i, n, g: {"homeAway": h, "score": str(g), "team": {"id": i, "displayName": n},
		"statistics": [{"name": "possessionPct", "displayValue": "50"}]}
	return {"events": [{"id": "1", "date": "2026-12-02T20:00Z", "competitions": [{
		"status": {"displayClock": "30'", "type": {"state": estado, "name": codigo}},
		"competitors": [lado("away", "20", "Visita <B>", gv), lado("home", "10", "Local A", gl)],
		"details": list(detalles)}]}]}

gol = {"scoringPlay": True, "team": {"id": "10"}, "clock": {"displayValue": "30'"}, "athletesInvolved": [{"displayName": "Pérez"}]}
roja = {"redCard": True, "team": {"id": "20"}, "clock": {"displayValue": "31'"}}
op = {"goles": True, "rojas": True, "inicioFin": True}
leer = lambda d: datos.leerPartidos(d, "col.1")[0]

a = leer(evento(0, 0, "pre", "STATUS_SCHEDULED"))
assert a["local"]["nombre"] == "Local A" and logica.novedades(None, a, op) == []
b = leer(evento(0, 0))
assert [t for t, _ in logica.novedades(logica.foto(a), b, op)] == ["inicio"]
c = leer(evento(1, 0, detalles=[gol]))
av = logica.novedades(logica.foto(b), c, op)
assert av[0][0] == "gol" and "Pérez" in av[0][1], av
assert logica.novedades(logica.foto(c), c, op) == []
d = leer(evento(1, 0, detalles=[gol, roja]))
assert [t for t, _ in logica.novedades(logica.foto(c), d, op)] == ["roja"]
assert "anulado" in logica.novedades(logica.foto(c), b, op)[0][1]
e = leer(evento(1, 0, "post", "STATUS_FULL_TIME", [gol, roja]))
assert "Final" in logica.novedades(logica.foto(d), e, op)[0][1]
for m in [x for _, x in av]:
	print(m)

atrasado = leer(evento(2, 0, detalles=[gol]))
assert "Pérez" not in logica.novedades(logica.foto(c), atrasado, op)[0][1]
aplazado = leer(evento(0, 0, "post", "STATUS_POSTPONED"))
assert logica.novedades(logica.foto(a), aplazado, op) == []
res = datos.leerResumen({"boxscore": {"teams": [{"team": {"id": "10"}, "statistics": [{"name": "totalShots", "displayValue": "7"}]}]}})
html = logica.informePartido(d, res)
assert "Visita &lt;B&gt;" in html and 'scope="row">Remates<' in html
assert datos.leerPartidos({"events": [{"id": "x"}]}, "col.1") == [] and datos.leerPartidos({}, "col.1") == []
equipos = datos.leerEquipos({"sports": [{"leagues": [{"teams": [{"team": {"id": "5", "displayName": "Zeta"}}, {"team": {"id": "6", "displayName": "Alfa"}}]}]}]})
assert equipos[0] == ("6", "Alfa")
st = lambda n, v: {"name": n, "value": v, "displayValue": str(v)}
g = datos.leerClasificacion({"children": [{"name": "T", "standings": {"entries": [
	{"team": {"displayName": "Dos"}, "stats": [st("rank", 2), st("points", 3)]},
	{"team": {"displayName": "Uno"}, "stats": [st("rank", 1), st("points", 6)]}]}}]})
assert g[0][1][0][:2] == ["1", "Uno"] and "Uno" in logica.informeClasificacion("col.1", g)

# Pasada completa del vigilante con configuración simulada.
conf = {"avisos": True, "goles": True, "rojas": True, "inicioFin": True, "intervalo": 30, "ligas": [], "equipos": ["col.1|10|Local A"], "partidos": []}
fa.config.conf.__getitem__.side_effect = lambda k: conf
anuncios = []
fa.wx.CallAfter.side_effect = lambda f, *a: anuncios.append(a)
v = fa.Vigilante()
with mock.patch.object(datos, "partidosDeLiga", side_effect=[[b], [c]]):
	assert v.revisar() == 30 and not anuncios
	v.revisar()
assert anuncios[0][0] == "gol"
with mock.patch.object(datos, "partidosDeLiga", side_effect=IOError):
	assert v.revisar() == 120
# Seguir un partido suelto, sin liga ni equipo favoritos.
import datetime, tempfile, wave, os
b["fecha"] = datetime.datetime.now(datetime.timezone.utc)
lista, seguido = logica.alternarPartido(["col.1|99|20000101", "basura"], b)
assert seguido and len(lista) == 1 and lista[0].startswith("col.1|1|"), lista
assert logica.alternarPartido(lista, b) == ([], False)
conf.update(equipos=[], partidos=lista)
anuncios.clear()
v = fa.Vigilante()
with mock.patch.object(datos, "partidosDeLiga", side_effect=[[b], [c]]):
	v.revisar(); v.revisar()
assert [x[0] for x in anuncios] == ["inicio", "gol"], anuncios

# Sonidos propios.
from golRadar import sonidos
carpeta = tempfile.mkdtemp()
sonidos.globalVars.appArgs.configPath = carpeta
origen = os.path.join(carpeta, "mi gol.wav")
with wave.open(origen, "wb") as w:
	w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000); w.writeframes(bytes(1600))
assert sonidos.esValido(origen) and not sonidos.esValido(__file__)
nombre = sonidos.importar("gol", origen)
os.remove(origen)
assert sonidos.describir(nombre) == "mi gol.wav"
sonidos.reproducir("gol", nombre)
sonidos.nvwave.playWaveFile.assert_called_once_with(sonidos.ruta(nombre))
sonidos.tones.beep.reset_mock()
sonidos.reproducir("gol", "-")
assert not sonidos.tones.beep.called
sonidos.reproducir("gol", "gol__borrado.wav")
sonidos.tones.beep.assert_called_once_with(880, 200)
# Voz independiente.
from golRadar import voz
motor, categoria, token = mock.MagicMock(), mock.MagicMock(), mock.MagicMock()
token.Id = "v1"
token.GetDescription.return_value = "Sabina"
categoria.EnumerateTokens.return_value.Count = 1
categoria.EnumerateTokens.return_value.Item.return_value = token
voz._crear = lambda n: motor if n == "SAPI.SpVoice" else categoria
assert voz.listarVoces()[0] == ("v1", "Sabina")
aj = {"voz": "v1", "vozVolumen": 80, "vozVelocidad": 2, "vozTono": -3}
voz.ui.message.reset_mock()
voz.decir("A <B> & C", aj)
assert motor.Speak.call_args[0] == ('<pitch absmiddle="-3">A &lt;B&gt; &amp; C</pitch>', 9)
assert motor.Volume == 80 and motor.Rate == 2 and not voz.ui.message.called
voz.decir("sin voz propia", dict(aj, voz=""))
voz.decir("voz desinstalada", dict(aj, voz="no existe"))
motor.Speak.side_effect = OSError
voz.decir("motor roto", aj)
assert [c[0][0] for c in voz.ui.message.call_args_list] == ["sin voz propia", "voz desinstalada", "motor roto"]
voz.callar()
# Recuperación de ajustes de la versión con el nombre anterior.
from golRadar import migracion
viejo = {"ligas": ["col.1"], "voz": "v1"}
class Conf(dict):
	pass
cfg = Conf({"futbolAccesible": viejo, "golRadar": {}})
cfg.spec, cfg.profiles = {}, [{"futbolAccesible": viejo}]
os.makedirs(os.path.join(carpeta, "futbolAccesibleSonidos"))
migracion.globalVars.appArgs.configPath = carpeta
migracion.shutil.rmtree(os.path.join(carpeta, "golRadarSonidos"), ignore_errors=True)
with mock.patch.object(migracion.config, "conf", cfg):
	migracion.migrar({"ligas": "", "voz": ""})
	assert cfg["golRadar"] == viejo and os.path.isdir(os.path.join(carpeta, "golRadarSonidos"))
	cfg.profiles[0]["golRadar"] = {}
	cfg["golRadar"] = {"ligas": []}
	migracion.migrar({"ligas": "", "voz": ""})
	assert cfg["golRadar"] == {"ligas": []}
print("TODAS LAS PRUEBAS PASARON")
