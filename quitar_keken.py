"""Crea una copia de datos/ sin las plantas de Kekén (Grupo Porcícola Mexicano).

Todos los demás archivos se copian sin cambios; solo plantas_alimento.csv pierde
los establecimientos de Kekén.

Uso:
    python quitar_keken.py <carpeta datos> <carpeta salida>
"""

import shutil
import sys
from pathlib import Path

import pandas as pd

origen = Path(sys.argv[1])
salida = Path(sys.argv[2])
salida.mkdir(parents=True, exist_ok=True)

for archivo in origen.glob("*.csv"):
    if archivo.name != "plantas_alimento.csv":
        shutil.copy2(archivo, salida / archivo.name)

plantas = pd.read_csv(origen / "plantas_alimento.csv", dtype={"cve_ent": str})
# Kekén opera con la razón social Grupo Porcícola Mexicano; algunos registros solo dicen "KEKEN" en el nombre.
es_keken = (plantas["planta"].str.contains("KEKEN", case=False, na=False)
            | plantas["raz_social"].str.contains("GRUPO PORCICOLA MEXICANO", case=False, na=False))
plantas[~es_keken].to_csv(salida / "plantas_alimento.csv", index=False, encoding="utf-8")

print(f"Plantas de Kekén quitadas: {es_keken.sum()}")
for nombre, municipio in plantas.loc[es_keken, ["planta", "municipio"]].itertuples(index=False):
    print(f"  - {nombre} ({municipio})")
print(f"Quedan {(~es_keken).sum()} plantas en {salida / 'plantas_alimento.csv'}")
