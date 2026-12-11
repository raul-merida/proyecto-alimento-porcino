"""Prepara los datos limpios del sureste (Campeche, Quintana Roo, Tabasco y Yucatán)
para el mapa y la presentación del centro de distribución de alimento balanceado.

Lee los archivos originales de INEGI de datos_crudos/ y escribe en datos/:

- municipios_cerdos.csv: cerdos y unidades de producción por municipio
  (Censo Agropecuario 2022), ubicados en la cabecera municipal (ITER 2020).
- centros_poblacion.csv: localidades de 10,000 habitantes o más (Censo de
  Población 2020) con el gasto en carne por habitante de su estado (ENIGH 2024).
- plantas_alimento.csv: plantas de alimento balanceado (DENUE, SCIAN 311110),
  con su nombre de establecimiento y razón social, sin dirección ni contacto.
- consumo_carne_estado.csv: gasto en carne por habitante por estado (ENIGH 2024).

Uso:
    python preparar_datos.py <carpeta datos_crudos> <carpeta salida>
"""

import io
import re
import sys
import zipfile
from pathlib import Path

import pandas as pd

crudos = Path(sys.argv[1])
salida = Path(sys.argv[2])
salida.mkdir(parents=True, exist_ok=True)

ESTADOS = {  # clave INEGI: (etiqueta en el censo agropecuario, nombre, nombre en ENIGH)
    "04": ("04 CAM", "Campeche", "CAMPECHE"),
    "23": ("23 QTR", "Quintana Roo", "QUINTANA ROO"),
    "27": ("27 TAB", "Tabasco", "TABASCO"),
    "31": ("31 YUC", "Yucatán", "YUCATÁN"),
}
# Nombres del censo agropecuario que se escriben distinto en el ITER 2020.
NOMBRES_CENSO_A_ITER = {("31", "Dzan"): "Dzán"}
# Dzitbalché se separó de Calkiní en 2019: en el ITER 2020 es una localidad de Calkiní.
CABECERAS_ESPECIALES = {("04", "Dzitbalché"): ("Calkiní", "Dzitbalché")}
POBLACION_MINIMA_CENTRO = 10_000


def dms_a_decimal(texto: str) -> float:
    """Convierte 89°40'51.191" W a -89.680886."""
    g, m, s, hemisferio = re.match(r"(\d+)°(\d+)'([\d.]+)\"\s*([NSEW])", texto.strip()).groups()
    valor = int(g) + int(m) / 60 + float(s) / 3600
    return -valor if hemisferio in "SW" else valor


# --- ITER 2020: localidades con población y coordenadas -----------------------
partes = []
for clave in ESTADOS:
    with zipfile.ZipFile(crudos / f"iter_{clave}_cpv2020_csv.zip") as z:
        nombre = next(n for n in z.namelist() if "conjunto_de_datos_iter" in n)
        partes.append(pd.read_csv(io.BytesIO(z.read(nombre)), dtype=str, low_memory=False))
iter_ = pd.concat(partes, ignore_index=True)
localidades = iter_[~iter_["LOC"].isin(["0000", "9998", "9999"]) & iter_["LATITUD"].notna()].copy()
localidades["lat"] = localidades["LATITUD"].map(dms_a_decimal)
localidades["lon"] = localidades["LONGITUD"].map(dms_a_decimal)
localidades["poblacion"] = pd.to_numeric(localidades["POBTOT"]).astype(int)
localidades["estado"] = localidades["ENTIDAD"].map(lambda c: ESTADOS[c][1])

# --- 1. Cerdos por municipio --------------------------------------------------
def leer_tabulado(ruta: Path, columnas: dict[int, str]) -> pd.DataFrame:
    df = pd.read_excel(ruta, header=None, dtype=str)
    filas = []
    for clave, (etiqueta, _, _) in ESTADOS.items():
        bloque = df[(df[0] == etiqueta) & df[1].notna()][list(columnas)].rename(columns=columnas)
        bloque.insert(0, "cve_ent", clave)
        filas.append(bloque)
    tabla = pd.concat(filas, ignore_index=True)
    tabla["municipio"] = [
        NOMBRES_CENSO_A_ITER.get((c, m.strip()), m.strip()) for c, m in zip(tabla["cve_ent"], tabla["municipio"])
    ]
    for col in tabla.columns.drop(["cve_ent", "municipio"]):
        tabla[col] = pd.to_numeric(tabla[col], errors="raise").astype(int)
    return tabla


existencias = leer_tabulado(
    crudos / "ca2022_gan25.xlsx",
    {1: "municipio", 3: "cerdos_total", 4: "lechones", 5: "engorda", 6: "reemplazo",
     7: "desecho", 8: "sementales", 9: "hembras_paridas"},
)
# Columna 5 = "Con cría de porcinos" (la 3 es el total de unidades agropecuarias, con o sin cerdos).
unidades = leer_tabulado(crudos / "ca2022_gan24.xlsx", {1: "municipio", 5: "unidades_produccion"})

cabeceras = localidades[localidades["LOC"] == "0001"][["ENTIDAD", "NOM_MUN", "NOM_LOC", "lat", "lon"]]
cabeceras.columns = ["cve_ent", "municipio", "cabecera", "lat", "lon"]
for (clave, municipio), (mun_iter, loc_iter) in CABECERAS_ESPECIALES.items():
    fila = localidades[(localidades["ENTIDAD"] == clave) & (localidades["NOM_MUN"] == mun_iter)
                       & (localidades["NOM_LOC"] == loc_iter)]
    if len(fila) != 1:
        raise SystemExit(f"No se encontró la cabecera de {municipio}")
    cabeceras = pd.concat([cabeceras, pd.DataFrame(
        {"cve_ent": [clave], "municipio": [municipio], "cabecera": [loc_iter],
         "lat": fila["lat"].values, "lon": fila["lon"].values})], ignore_index=True)

municipios = existencias.merge(unidades, on=["cve_ent", "municipio"], how="left", validate="1:1").merge(
    cabeceras, on=["cve_ent", "municipio"], how="left", validate="1:1")
faltan = municipios[municipios["lat"].isna() | municipios["unidades_produccion"].isna()]
if len(faltan):
    raise SystemExit(f"Municipios sin cruce: {faltan[['cve_ent', 'municipio']].values.tolist()}")
municipios.insert(1, "estado", municipios["cve_ent"].map(lambda c: ESTADOS[c][1]))
municipios = municipios[
    ["cve_ent", "estado", "municipio", "cabecera", "lat", "lon", "cerdos_total", "lechones", "engorda",
     "reemplazo", "desecho", "sementales", "hembras_paridas", "unidades_produccion"]
].sort_values("cerdos_total", ascending=False)
municipios.to_csv(salida / "municipios_cerdos.csv", index=False, encoding="utf-8")

# --- 2. Gasto en carne por habitante por estado (ENIGH 2024) -------------------
enigh = crudos / "enigh2024_ns_ef_tabulados.xlsx"
c44 = pd.read_excel(enigh, sheet_name="Cuadro 4.4", header=None)
c11 = pd.read_excel(enigh, sheet_name="Cuadro 1.1", header=None)
CARNES = {"DE RES Y TERNERA": "res", "DE PUERCO": "puerco", "DE AVES": "aves", "OTRAS CARNES": "otras"}
filas = []
for clave, (_, nombre, nombre_enigh) in ESTADOS.items():
    inicio = c44.index[c44[0].astype(str).str.strip() == nombre_enigh][0]
    bloque = c44.iloc[inicio:inicio + 25]
    poblacion = int(c11.loc[c11[0].astype(str).str.strip() == nombre_enigh, 2].iloc[0])
    fila = {"cve_ent": clave, "estado": nombre, "poblacion_enigh": poblacion}
    for etiqueta, corto in CARNES.items():
        miles = float(bloque.loc[bloque[0].astype(str).str.strip() == etiqueta, 3].iloc[0])
        # Gasto trimestral en miles de pesos -> pesos al año por habitante.
        fila[f"gasto_{corto}_anual_hab"] = round(miles * 1000 * 4 / poblacion, 2)
    fila["gasto_carne_anual_hab"] = round(sum(fila[f"gasto_{c}_anual_hab"] for c in CARNES.values()), 2)
    filas.append(fila)
consumo = pd.DataFrame(filas)
consumo.to_csv(salida / "consumo_carne_estado.csv", index=False, encoding="utf-8")

# --- 3. Centros de población de 10,000 habitantes o más -----------------------
centros = localidades[localidades["poblacion"] >= POBLACION_MINIMA_CENTRO]
centros = centros.rename(columns={"ENTIDAD": "cve_ent", "NOM_MUN": "municipio", "NOM_LOC": "localidad"})
centros = centros[["cve_ent", "estado", "municipio", "localidad", "lat", "lon", "poblacion"]].merge(
    consumo[["cve_ent", "gasto_carne_anual_hab", "gasto_puerco_anual_hab"]], on="cve_ent", how="left")
centros["gasto_carne_anual_mdp"] = (centros["poblacion"] * centros["gasto_carne_anual_hab"] / 1e6).round(1)
centros = centros.sort_values("poblacion", ascending=False)
centros.to_csv(salida / "centros_poblacion.csv", index=False, encoding="utf-8")

# --- 4. Plantas de alimento balanceado (DENUE 311110) ---------------------------
with zipfile.ZipFile(crudos / "denue_00_31-33_csv.zip") as z:
    nombre = next(n for n in z.namelist() if n.startswith("conjunto_de_datos/"))
    denue = pd.read_csv(io.BytesIO(z.read(nombre)), dtype=str, encoding="latin-1", low_memory=False)
denue.columns = denue.columns.str.strip().str.lower()
plantas = denue[denue["cve_ent"].str.zfill(2).isin(ESTADOS) & (denue["codigo_act"] == "311110")].copy()
plantas["cve_ent"] = plantas["cve_ent"].str.zfill(2)
plantas.insert(0, "estado", plantas["cve_ent"].map(lambda c: ESTADOS[c][1]))
# Nombre del establecimiento y razón social tal como los publica el DENUE;
# sin dirección, teléfono, correo ni web.
plantas = plantas[
    ["nom_estab", "raz_social", "cve_ent", "estado", "codigo_act", "nombre_act", "per_ocu", "municipio", "localidad",
     "latitud", "longitud", "fecha_alta"]
].rename(columns={"nom_estab": "planta", "per_ocu": "personal_ocupado", "latitud": "lat", "longitud": "lon"})
texto = plantas.columns.drop(["lat", "lon"])
plantas[texto] = plantas[texto].apply(lambda c: c.str.strip())
plantas["raz_social"] = plantas["raz_social"].fillna("")
plantas[["lat", "lon"]] = plantas[["lat", "lon"]].astype(float)
plantas = plantas.sort_values(["estado", "municipio", "localidad", "planta"]).reset_index(drop=True)
plantas.to_csv(salida / "plantas_alimento.csv", index=False, encoding="utf-8")

# --- 5. Verificación ----------------------------------------------------------
print("Cerdos por estado:")
print(municipios.groupby("estado")[["cerdos_total", "unidades_produccion"]].sum().assign(
    municipios=municipios.groupby("estado").size()).to_string())
print(f"Total: {municipios['cerdos_total'].sum():,} cerdos en {len(municipios)} municipios")
print("\nGasto en carne por habitante al año (pesos):")
print(consumo.drop(columns=["cve_ent"]).to_string(index=False))
print(f"\nCentros de población (>= {POBLACION_MINIMA_CENTRO:,} hab.): {len(centros)}")
print(centros.groupby("estado")["poblacion"].agg(["count", "sum"]).to_string())
print(f"\nPlantas de alimento: {len(plantas)}")
print(plantas.groupby("estado").size().to_string())
