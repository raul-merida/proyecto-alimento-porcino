"""App de Streamlit: ¿dónde poner un centro de distribución de alimento balanceado
para granjas porcícolas en el sureste de México?

Usa los CSV limpios de datos/ (generados con preparar_datos.py). La regla para elegir
el sitio es la misma del mapa interactivo y de verificar_cifras.py.
"""

from pathlib import Path

import numpy as np
import pandas as pd
import pydeck as pdk
import streamlit as st

DATOS = Path(__file__).parent / "datos"
EQUIPO = ["Integrante 1", "Integrante 2", "Integrante 3"]  # Cambiar por los nombres del equipo
ESTADOS = ["Campeche", "Quintana Roo", "Tabasco", "Yucatán"]

st.set_page_config(page_title="Centro de distribución de alimento porcino", page_icon=":material/agriculture:", layout="wide")


@st.cache_data
def cargar():
    mun = pd.read_csv(DATOS / "municipios_cerdos.csv")
    cen = pd.read_csv(DATOS / "centros_poblacion.csv")
    pla = pd.read_csv(DATOS / "plantas_alimento.csv")
    con = pd.read_csv(DATOS / "consumo_carne_estado.csv")
    return mun, cen, pla, con


def distancias_km(a: pd.DataFrame, b: pd.DataFrame) -> np.ndarray:
    """Matriz de distancias en línea recta (haversine) entre los puntos de a y de b."""
    la1, lo1 = np.radians(a.lat.to_numpy())[:, None], np.radians(a.lon.to_numpy())[:, None]
    la2, lo2 = np.radians(b.lat.to_numpy())[None, :], np.radians(b.lon.to_numpy())[None, :]
    h = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * np.arcsin(np.sqrt(h))


def ranking(sel: pd.DataFrame, centros: pd.DataFrame, plantas: pd.DataFrame, radio: float) -> pd.DataFrame:
    """Para cada municipio seleccionado: cerdos, habitantes y plantas dentro del radio."""
    r = sel[["municipio", "estado", "lat", "lon"]].copy()
    r["cerdos"] = (distancias_km(sel, sel) <= radio) @ sel.cerdos_total.to_numpy()
    r["habitantes"] = (distancias_km(sel, centros) <= radio) @ centros.poblacion.to_numpy() if len(centros) else 0
    r["plantas"] = (distancias_km(sel, plantas) <= radio).sum(axis=1)
    # Desempate: más cerdos, luego menos plantas, luego orden alfabético.
    return r.sort_values(["cerdos", "plantas", "municipio"], ascending=[False, True, True]).reset_index(drop=True)


mun, cen, pla, con = cargar()

# --- Controles ------------------------------------------------------------------
with st.sidebar:
    st.header("Controles")
    estados = st.pills("Estados", ESTADOS, selection_mode="multi", default=ESTADOS, key="estados")
    max_cerdos = int(mun.cerdos_total.max() // 10_000 * 10_000)
    min_cerdos = st.slider("Granjas: mínimo de cerdos por municipio", 10_000, max_cerdos, 10_000, step=10_000,
                           format="%d", key="min_cerdos",
                           help="Cada punto naranja son los cerdos de un municipio, ubicados en su cabecera.")
    max_pob = int(cen.poblacion.max() // 10_000 * 10_000)
    min_pob = st.slider("Centros de población: mínimo de habitantes", 10_000, max_pob, 10_000, step=10_000,
                        format="%d", key="min_pob",
                        help="El color indica el gasto en carne por habitante de su estado (ENIGH 2024).")
    radio = st.slider("Radio de reparto (km)", 10, 150, 50, step=10, key="radio",
                      help="Distancia en línea recta desde el centro de distribución.")

# --- Título ---------------------------------------------------------------------
st.title("¿Dónde poner un centro de distribución de alimento balanceado?")
st.caption("Granjas porcícolas de Campeche, Quintana Roo, Tabasco y Yucatán · Criterio: llegar a más cerdos "
           "dentro del radio de reparto; si hay empate, menos plantas competidoras cerca.")

if not estados:
    st.warning("Elige al menos un estado en los controles.", icon=":material/warning:")
    st.stop()

sel = mun[mun.estado.isin(estados) & (mun.cerdos_total >= min_cerdos)].reset_index(drop=True)
centros = cen[cen.estado.isin(estados) & (cen.poblacion >= min_pob)].reset_index(drop=True)
plantas = pla[pla.estado.isin(estados)].reset_index(drop=True)

if sel.empty:
    st.warning(f"Ningún municipio de los estados elegidos tiene {min_cerdos:,} cerdos o más. Baja el mínimo de cerdos.",
               icon=":material/warning:")
    st.stop()

top = ranking(sel, centros, plantas, radio)
mejor = top.iloc[0]
total_sel = int(sel.cerdos_total.sum())
pct = 100 * mejor.cerdos / total_sel

# --- Recomendación y cifra clave ------------------------------------------------
st.success(
    f"Poner el centro de distribución en **{mejor.municipio}, {mejor.estado}**: desde ahí se llega a "
    f"**{int(mejor.cerdos):,} cerdos** a {radio} km ({pct:.0f}% de los cerdos seleccionados), "
    f"con {int(mejor.plantas)} planta{'' if int(mejor.plantas) == 1 else 's'} competidora{'' if int(mejor.plantas) == 1 else 's'} en ese radio.",
    title="Recomendación", icon=":material/location_on:",
)

with st.container(horizontal=True):
    st.metric("Cerdos alcanzables", f"{int(mejor.cerdos):,}", border=True,
              help=f"Cerdos de los municipios seleccionados a {radio} km o menos de {mejor.municipio}.")
    st.metric("Parte de los cerdos seleccionados", f"{pct:.0f}%", border=True,
              help=f"Total seleccionado: {total_sel:,} cerdos en {len(sel)} municipios.")
    st.metric("Habitantes en el radio", f"{int(mejor.habitantes):,}", border=True,
              help="Población de los centros de población seleccionados dentro del radio (ITER 2020).")
    st.metric("Plantas competidoras en el radio", f"{int(mejor.plantas)}", border=True,
              help=f"Plantas de alimento balanceado (DENUE 11/2026). En los estados elegidos hay {len(plantas)}.")

# --- Mapa -----------------------------------------------------------------------
gasto = centros.gasto_carne_anual_hab
t = (gasto - con.gasto_carne_anual_hab.min()) / max(con.gasto_carne_anual_hab.max() - con.gasto_carne_anual_hab.min(), 1)
capa_cerdos = sel.assign(
    info=[f"{m}, {e}<br/>{c:,} cerdos" for m, e, c in zip(sel.municipio, sel.estado, sel.cerdos_total)],
    r=np.sqrt(sel.cerdos_total) * 25)
capa_centros = centros.assign(
    info=[f"{loc} ({e})<br/>{p:,} habitantes<br/>Gasto en carne: ${g:,.0f} por habitante al año"
          for loc, e, p, g in zip(centros.localidad, centros.estado, centros.poblacion, centros.gasto_carne_anual_hab)],
    r=np.sqrt(centros.poblacion) * 8,
    color=[[int(196 - 80 * x), int(181 - 123 * x), 253 - int(16 * x), 170] for x in t])
capa_plantas = plantas.assign(info=[f"{p}<br/>{m}, {e}<br/>{o}" for p, m, e, o in
                                    zip(plantas.planta, plantas.municipio, plantas.estado, plantas.personal_ocupado)])
sitio = pd.DataFrame([{"lat": mejor.lat, "lon": mejor.lon, "info": f"Sitio recomendado: {mejor.municipio}",
                       "radio_m": radio * 1000, "texto": mejor.municipio}])

capas = [
    pdk.Layer("ScatterplotLayer", sitio, get_position="[lon, lat]", get_radius="radio_m", filled=True, stroked=True,
              get_fill_color=[194, 65, 12, 25], get_line_color=[31, 42, 55, 200], line_width_min_pixels=2, pickable=False),
    pdk.Layer("ScatterplotLayer", capa_centros, get_position="[lon, lat]", get_radius="r", get_fill_color="color",
              radius_min_pixels=3, pickable=True),
    pdk.Layer("ScatterplotLayer", capa_cerdos, get_position="[lon, lat]", get_radius="r",
              get_fill_color=[194, 65, 12, 200], radius_min_pixels=3, pickable=True),
    pdk.Layer("ScatterplotLayer", capa_plantas, get_position="[lon, lat]", get_radius=1500,
              get_fill_color=[15, 118, 110, 230], get_line_color=[255, 255, 255], stroked=True,
              line_width_min_pixels=1, radius_min_pixels=4, pickable=True),
    pdk.Layer("ScatterplotLayer", sitio, get_position="[lon, lat]", get_radius=3000, get_fill_color=[31, 42, 55],
              get_line_color=[255, 255, 255], stroked=True, line_width_min_pixels=2, radius_min_pixels=7, pickable=True),
    pdk.Layer("TextLayer", sitio, get_position="[lon, lat]", get_text="texto", get_size=16, get_color=[31, 42, 55],
              get_pixel_offset=[0, -22], font_weight=700),
]
st.subheader("Mapa")
st.caption(":orange[●] Cerdos por municipio · :violet[●] Centros de población (más oscuro = más gasto en carne "
           "por habitante) · :green[●] Plantas de alimento · ● Sitio recomendado con su radio de reparto")
st.pydeck_chart(
    pdk.Deck(layers=capas, initial_view_state=pdk.ViewState(latitude=19.3, longitude=-90.4, zoom=6.4), map_style="light",
             tooltip={"html": "{info}"}),
    height=560, alt=f"Mapa del sureste con el sitio recomendado en {mejor.municipio} y su radio de {radio} km",
)

# --- Gráficas -------------------------------------------------------------------
col1, col2 = st.columns(2)
with col1:
    st.subheader("Los 5 mejores sitios")
    t5 = top.head(5)[["municipio", "cerdos", "plantas"]]
    st.echarts_chart({
        "dataset": {"source": t5},
        "tooltip": {"trigger": "axis", "valueFormatter": "%,d"},
        "grid": {"left": 10, "right": 70, "containLabel": True},
        "xAxis": {"type": "value", "show": False},
        "yAxis": {"type": "category", "inverse": True},
        "series": [{"type": "bar", "name": f"Cerdos a {radio} km", "encode": {"y": "municipio", "x": "cerdos"},
                    "label": {"show": True, "position": "right", "formatter": "%,d"}}],
    }, height=60 + 44 * len(t5), alt=f"Cerdos alcanzables a {radio} km desde los 5 mejores sitios; gana {mejor.municipio}")
    st.dataframe(t5.rename(columns={"municipio": "Municipio", "cerdos": "Cerdos alcanzables", "plantas": "Plantas en el radio"}),
                 hide_index=True, column_config={"Cerdos alcanzables": st.column_config.NumberColumn(format="localized")},
                 alt="Cerdos y plantas competidoras de los 5 mejores sitios")
with col2:
    st.subheader("Cerdos por estado")
    por_estado = (mun[mun.estado.isin(estados)].groupby("estado", as_index=False).cerdos_total.sum()
                  .sort_values("cerdos_total", ascending=False))
    st.echarts_chart({
        "dataset": {"source": por_estado},
        "tooltip": {"trigger": "axis", "valueFormatter": "%,d"},
        "grid": {"left": 10, "right": 80, "containLabel": True},
        "xAxis": {"type": "value", "show": False},
        "yAxis": {"type": "category", "inverse": True},
        "series": [{"type": "bar", "name": "Cerdos", "encode": {"y": "estado", "x": "cerdos_total"},
                    "label": {"show": True, "position": "right", "formatter": "%,d"}}],
    }, height=60 + 44 * len(por_estado), alt="Cerdos por estado: Yucatán concentra casi 9 de cada 10")

st.subheader("Gasto en carne por habitante al año")
gasto_estado = con[con.estado.isin(estados)].rename(columns={
    "gasto_puerco_anual_hab": "Puerco", "gasto_res_anual_hab": "Res", "gasto_aves_anual_hab": "Aves",
    "gasto_otras_anual_hab": "Otras"})[["estado", "Puerco", "Res", "Aves", "Otras"]].round(0)
st.echarts_chart({
    "legend": {},
    "dataset": {"source": gasto_estado},
    "tooltip": {"trigger": "axis", "valueFormatter": "dollar"},
    "xAxis": {"type": "category"},
    "yAxis": {"axisLabel": {"formatter": "dollar"}},
    "series": [{"type": "bar", "stack": "carne", "name": c, "encode": {"x": "estado", "y": c}}
               for c in ["Puerco", "Res", "Aves", "Otras"]],
}, alt="Gasto anual en carne por habitante; Yucatán gasta más en puerco y Tabasco más en carne en total")

# --- Fuentes, fechas, límites y equipo -------------------------------------------
st.subheader("Fuentes, fechas y límites")
st.markdown(
    "- **Cerdos y unidades de producción:** INEGI, Censo Agropecuario 2022, cuadros ca2022_gan25 y ca2022_gan24 "
    "(existencias al 15 de septiembre de 2022).\n"
    "- **Centros de población y cabeceras:** INEGI, Censo de Población y Vivienda 2020, ITER.\n"
    "- **Gasto en carne:** INEGI, ENIGH 2024, cuadros 1.1 y 4.4 por entidad federativa (gasto trimestral × 4 ÷ población).\n"
    "- **Plantas de alimento balanceado:** INEGI, DENUE 11/2026, SCIAN 311110. Sin nombres ni datos de contacto."
)
st.info(
    "Los cerdos se ubican en la cabecera de su municipio porque no hay datos abiertos de cada granja. "
    "El gasto en carne es un promedio por estado. Las distancias son en línea recta, no por carretera. "
    "Las granjas grandes pueden fabricar su propio alimento. Las fuentes son de fechas distintas (2020 a 2026).",
    title="Límites", icon=":material/info:",
)
st.caption("Equipo: " + " · ".join(EQUIPO) + " · Universidad Marista de Mérida · Big Data")
