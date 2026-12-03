"""Empaqueta la carpeta addon en un archivo .nvda-addon."""
import re
import zipfile
from pathlib import Path

raiz = Path(__file__).resolve().parent
addon = raiz / "addon"
manifiesto = (addon / "manifest.ini").read_text(encoding="utf-8")
nombre = re.search(r"^name = (\S+)", manifiesto, re.M).group(1)
version = re.search(r'^version = "([^"]+)"', manifiesto, re.M).group(1)
salida = raiz / f"{nombre}-{version}.nvda-addon"

with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as paquete:
	for archivo in sorted(addon.rglob("*")):
		if archivo.is_file() and "__pycache__" not in archivo.parts:
			paquete.write(archivo, archivo.relative_to(addon).as_posix())
	paquete.write(raiz / "LICENSE", "LICENSE")
print(salida.name)
