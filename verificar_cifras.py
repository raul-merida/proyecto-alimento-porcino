"""Recalcula en Python las cifras que muestra el mapa interactivo, para verificarlas.

Uso:
    python verificar_cifras.py <carpeta datos> [estados] [min_cerdos] [min_poblacion] [radio_km]

Ejemplo (los valores iniciales del mapa):
    python verificar_cifras.py datos "Campeche,Quintana Roo,Tabasco,Yucatán" 10000 10000 50
"""

import sys
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

import pandas as pd

datos = Path(sys.argv[1])
estados = (sys.argv[2] if len(sys.argv) > 2 else "Campeche,Quintana Roo,Tabasco,Yucatán").split(",")
min_cerdos = int(sys.argv[3]) if len(sys.argv) > 3 else 10_000
min_pob = int(sys.argv[4]) if len(sys.argv) > 4 else 10_000
radio = float(sys.argv[5]) if len(sys.argv) > 5 else 50


def km(a, b):
    lat1, lon1, lat2, lon2 = map(radians, (a.lat, a.lon, b.lat, b.lon))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(h))


mun = pd.read_csv(datos / "municipios_cerdos.csv")
cen = pd.read_csv(datos / "centros_poblacion.csv")
pla = pd.read_csv(datos / "plantas_alimento.csv")

mun = mun[mun.estado.isin(estados) & (mun.cerdos_total >= min_cerdos)]
cen = cen[cen.estado.isin(estados) & (cen.poblacion >= min_pob)]
pla = pla[pla.estado.isin(estados)]

print(f"Estados: {', '.join(estados)} | mín. cerdos {min_cerdos:,} | mín. habitantes {min_pob:,} | radio {radio:g} km")
print(f"Cerdos seleccionados: {mun.cerdos_total.sum():,} en {len(mun)} municipios")
print(f"Habitantes en centros de población: {cen.poblacion.sum():,} en {len(cen)} centros")
print(f"Plantas de alimento: {len(pla)}")

ranking = []
for s in mun.itertuples():
    cerdos = sum(m.cerdos_total for m in mun.itertuples() if km(s, m) <= radio)
    competencia = sum(1 for p in pla.itertuples() if km(s, p) <= radio)
    poblacion = sum(c.poblacion for c in cen.itertuples() if km(s, c) <= radio)
    ranking.append((cerdos, competencia, s.municipio, s.estado, poblacion))
# Desempate: más cerdos, luego menos plantas, luego orden alfabético (igual que el mapa).
ranking.sort(key=lambda r: (-r[0], r[1], r[2]))

print(f"\nTop 5 sitios por cerdos a {radio:g} km:")
for cerdos, competencia, municipio, estado, poblacion in ranking[:5]:
    pct = round(100 * cerdos / mun.cerdos_total.sum()) if len(mun) else 0
    print(f"  {municipio}, {estado}: {cerdos:,} cerdos ({pct}%), {poblacion:,} hab., {competencia} plantas")
