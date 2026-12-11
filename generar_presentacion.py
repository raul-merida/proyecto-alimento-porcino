"""Genera la presentación (PowerPoint) del proyecto a partir de datos/.

Todas las cifras se calculan aquí desde los CSV limpios, con la misma lógica
que el mapa interactivo (generar_mapa.py) y que verificar_cifras.py.

Uso:
    python generar_presentacion.py <carpeta datos> <archivo pptx de salida> [NOTA] [MAPA] [--traspatio | --comentarios]

    --traspatio    agrega las diapositivas con la estimación de unidades de traspatio
    --comentarios  en lugar de la presentación de resultados, genera la de comentarios y observaciones
"""

import math
import sys
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

import pandas as pd
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

args = [a for a in sys.argv[1:] if not a.startswith("--")]
opciones = {a for a in sys.argv[1:] if a.startswith("--")}
datos = Path(args[0])
salida = Path(args[1])
NOTA = args[2] if len(args) > 2 else ""  # etiqueta opcional de la versión, p. ej. "Sin plantas de Kekén"
MAPA = args[3] if len(args) > 3 else "mapa_interactivo_v2.html"  # archivo del mapa que acompaña a esta versión
TRASPATIO = "--traspatio" in opciones
COMENTARIOS = "--comentarios" in opciones
salida.parent.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Cifras
# ---------------------------------------------------------------------------
mun = pd.read_csv(datos / "municipios_cerdos.csv")
cen = pd.read_csv(datos / "centros_poblacion.csv")
pla = pd.read_csv(datos / "plantas_alimento.csv")
con = pd.read_csv(datos / "consumo_carne_estado.csv")

MIN_CERDOS, RADIO = 10_000, 50
KG_BASE = 25  # valor inicial de la barra de consumo del mapa (0 a 50 kg, de 5 en 5)


def km(a, b):
    la1, lo1, la2, lo2 = map(radians, (a.lat, a.lon, b.lat, b.lon))
    return 2 * 6371 * asin(sqrt(sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2))


def ranking(radio):
    sel = mun[mun.cerdos_total >= MIN_CERDOS]
    filas = []
    for s in sel.itertuples():
        filas.append({
            "municipio": s.municipio, "estado": s.estado,
            "cerdos": sum(m.cerdos_total for m in sel.itertuples() if km(s, m) <= radio),
            "plantas": sum(1 for p in pla.itertuples() if km(s, p) <= radio),
            "poblacion": sum(c.poblacion for c in cen.itertuples() if km(s, c) <= radio),
        })
    # Desempate: más cerdos, luego menos plantas, luego orden alfabético (igual que el mapa).
    r = pd.DataFrame(filas).sort_values(["cerdos", "plantas", "municipio"], ascending=[False, True, True]).reset_index(drop=True)
    r["pct"] = 100 * r.cerdos / sel.cerdos_total.sum()
    return r


por_estado = mun.groupby("estado")[["cerdos_total", "unidades_produccion"]].sum()
por_estado["por_unidad"] = por_estado.cerdos_total / por_estado.unidades_produccion
total_cerdos = int(por_estado.cerdos_total.sum())
pct_yuc = 100 * por_estado.loc["Yucatán", "cerdos_total"] / total_cerdos
top10 = mun.nlargest(10, "cerdos_total")
pct_top10 = 100 * top10.cerdos_total.sum() / total_cerdos
r50 = ranking(RADIO)
mejor = r50.iloc[0]
rankings = {r: ranking(r) for r in (30, 50, 80, 100)}
sensibilidad = [(r, rk.iloc[0]) for r, rk in rankings.items()]
# Municipios empatados con el ganador en cerdos y plantas (el mapa y la presentación eligen el primero alfabético).
empates = {r: list(rk[(rk.cerdos == rk.iloc[0].cerdos) & (rk.plantas == rk.iloc[0].plantas)].municipio)
           for r, rk in rankings.items()}
plantas_mun = pla.groupby(["municipio", "estado"]).size().sort_values(ascending=False)
plantas_yuc = int((pla.estado == "Yucatán").sum())
plantas_merida_uman = int(pla.municipio.isin(["Mérida", "Umán"]).sum())
pob_centros_estado = cen.groupby("estado").poblacion.sum().sort_values(ascending=False)
ton_por_kg = cen.poblacion.sum() / 1000  # toneladas al año por cada kg de consumo por habitante
hocaba = r50[r50.municipio == "Hocabá"].iloc[0]

# Granjas porcícolas de Yucatán (SEMARNAT), si están en la carpeta de datos
HAY_GRANJAS = (datos / "granjas_semarnat.csv").exists()
if HAY_GRANJAS:
    gra = pd.read_csv(datos / "granjas_semarnat.csv")
    gra_cap = gra[gra.capacidad.notna()]
    sitio = mun[mun.municipio == mejor.municipio].iloc[0]
    gra_cerca = gra_cap[[km(sitio, g) <= RADIO for g in gra_cap.itertuples()]]
    limites_tramos = list(range(0, 55_000, 5_000)) + [float("inf")]
    etiquetas_tramos = [f"{a // 1000}–{(a + 5000) // 1000}" for a in range(0, 50_000, 5_000)] + ["50 o más"]
    tramos = pd.cut(gra_cap.capacidad, limites_tramos, right=False, labels=etiquetas_tramos).value_counts().reindex(etiquetas_tramos)
fuera_yuc = r50[r50.estado != "Yucatán"].iloc[0]

# Traspatio (estimación). Ninguna fuente abierta lista las granjas de traspatio. Se estima por municipio:
#   unidades de traspatio = unidades con cerdos (Censo 2022) - granjas grandes de SEMARNAT (solo hay en Yucatán)
#   cerdos de traspatio   = cerdos del Censo - capacidad de esas granjas (por estado; por municipio no cuadra,
#                           porque la capacidad no es la existencia y algunas granjas se registran en otro municipio)
if (TRASPATIO or COMENTARIOS) and HAY_GRANJAS:
    g_mun = gra.assign(municipio=gra.municipio.replace({"Dzan": "Dzán", "Suma de Hidalgo": "Suma"}))  # nombres como en el Censo
    g_mun = g_mun.groupby("municipio").agg(granjas=("clave", "size"), capacidad=("capacidad", "sum"))
    tras = mun.merge(g_mun, left_on="municipio", right_index=True, how="left").fillna({"granjas": 0, "capacidad": 0})
    tras.loc[tras.estado != "Yucatán", ["granjas", "capacidad"]] = 0
    tras["unidades_traspatio"] = (tras.unidades_produccion - tras.granjas).clip(lower=0)
    sitio = mun[mun.municipio == mejor.municipio].iloc[0]
    tras["cerca"] = [km(sitio, m) <= RADIO for m in tras.itertuples()]
    tras_estado = tras.groupby("estado").agg(unidades=("unidades_produccion", "sum"), granjas=("granjas", "sum"),
                                             traspatio=("unidades_traspatio", "sum"), cerdos=("cerdos_total", "sum"),
                                             capacidad=("capacidad", "sum"))
    tras_estado["cerdos_traspatio"] = (tras_estado.cerdos - tras_estado.capacidad).clip(lower=0)
    tras_estado["por_unidad"] = tras_estado.cerdos_traspatio / tras_estado.traspatio
    tras_estado = tras_estado.sort_values("traspatio", ascending=False)
    total_tras = int(tras_estado.traspatio.sum())
    cerdos_tras = int(tras_estado.cerdos_traspatio.sum())
    tras_cerca = int(tras[tras.cerca].unidades_traspatio.sum())
    top_tras = tras.nlargest(10, "unidades_traspatio")
    mun_negativos = tras[(tras.estado == "Yucatán") & (tras.capacidad > tras.cerdos_total)]

# ---------------------------------------------------------------------------
# Estilo
# ---------------------------------------------------------------------------
OSCURO = RGBColor(0x1F, 0x2A, 0x37)
CERDO = RGBColor(0xC2, 0x41, 0x0C)
CERDO_CLARO = RGBColor(0xF5, 0xC4, 0xA8)
PLANTA = RGBColor(0x0F, 0x76, 0x6E)
CENTRO = RGBColor(0x7C, 0x3A, 0xED)
TENUE = RGBColor(0x5B, 0x64, 0x76)
FONDO_TARJETA = RGBColor(0xF3, 0xF4, 0xF6)
REJILLA = RGBColor(0xD9, 0xDD, 0xE5)
BLANCO = RGBColor(0xFF, 0xFF, 0xFF)
AMBAR = RGBColor(0xFD, 0xE6, 0x8A)
TITULAR, CUERPO = "Cambria", "Calibri"
ANCHO, ALTO = 13.333, 7.5

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(ANCHO), Inches(ALTO)
VACIA = prs.slide_layouts[6]
avisos = []


def texto(slide, x, y, w, h, parrafos, size=16, color=OSCURO, font=CUERPO, bold=False,
          align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, nombre=None, espacio=6):
    """Caja de texto; parrafos es un str o una lista de str / listas de (texto, opciones)."""
    caja = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if nombre:
        caja.name = nombre
    tf = caja.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    if isinstance(parrafos, str):
        parrafos = [parrafos]
    lineas = 0.0
    for i, par in enumerate(parrafos):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(espacio)
        runs = [(par, {})] if isinstance(par, str) else par
        largo = 0
        for t, op in runs:
            r = p.add_run()
            r.text = t
            f = r.font
            f.name = op.get("font", font)
            f.size = Pt(op.get("size", size))
            f.bold = op.get("bold", bold)
            f.italic = op.get("italic", False)
            f.color.rgb = op.get("color", color)
            largo += len(t)
        # Estimación de líneas para detectar desbordes (ancho medio de carácter ≈ 0.5 em).
        ancho_car = 0.5 * size / 72 * (1.1 if bold or font == TITULAR else 1)
        lineas += max(1, math.ceil(largo * ancho_car / w))
    alto_necesario = lineas * size * 1.2 / 72 + (len(parrafos) - 1) * espacio / 72
    if alto_necesario > h + 0.02:
        avisos.append(f"Posible desborde en '{nombre or parrafos[0]}': necesita {alto_necesario:.2f}\" y tiene {h:.2f}\"")
    return caja


def titulo(slide, t, oscuro=False):
    texto(slide, 0.6, 0.45, 12.1, 1.25, t, size=34, bold=True, font=TITULAR,
          color=BLANCO if oscuro else OSCURO, anchor=MSO_ANCHOR.TOP, nombre="Título")


def fuente(slide, t, oscuro=False):
    texto(slide, 0.6, 6.85, 12.1, 0.35, t, size=10, color=AMBAR if oscuro else TENUE, nombre="Fuente")


def numero_pagina(slide, n=None, oscuro=False):
    n = len(prs.slides)  # se llama justo después de crear la diapositiva: su número es el total actual
    texto(slide, 12.2, 6.85, 0.55, 0.35, str(n), size=10, color=AMBAR if oscuro else TENUE,
          align=PP_ALIGN.RIGHT, nombre="Número de diapositiva")


def fondo(slide, color):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = color


def tarjeta(slide, x, y, w, h, color=FONDO_TARJETA, nombre="Tarjeta"):
    s = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    s.name = nombre
    s.adjustments[0] = 0.08
    s.fill.solid()
    s.fill.fore_color.rgb = color
    s.line.fill.background()
    s.shadow.inherit = False
    return s


def circulo(slide, x, y, d, color, etiqueta, nombre="Círculo"):
    s = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
    s.name = nombre
    s.fill.solid()
    s.fill.fore_color.rgb = color
    s.line.fill.background()
    s.shadow.inherit = False
    tf = s.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = etiqueta
    r.font.size, r.font.bold, r.font.name = Pt(18), True, CUERPO
    r.font.color.rgb = BLANCO
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    return s


def cifra(slide, x, y, w, valor, etiqueta, color=CERDO, oscuro=False, size=40):
    texto(slide, x, y, w, size * 1.25 / 72, valor, size=size, bold=True, color=color, font=CUERPO, nombre=f"Cifra {etiqueta}")
    texto(slide, x, y + size * 1.3 / 72, w, 0.75, etiqueta, size=14, color=BLANCO if oscuro else TENUE, nombre=f"Etiqueta {etiqueta}")


def grafica(slide, tipo, x, y, w, h, categorias, series, colores, formato="#,##0", etiquetas=True,
            leyenda=False, invertir=False, colores_puntos=None, nombre="Gráfica", eje_valores=False,
            posicion=XL_LABEL_POSITION.OUTSIDE_END, superpuesta=None, ancho_hueco=60):
    cd = CategoryChartData()
    cd.categories = categorias
    for nombre_serie, valores in series:
        cd.add_series(nombre_serie, valores)
    gf = slide.shapes.add_chart(tipo, Inches(x), Inches(y), Inches(w), Inches(h), cd)
    gf.name = nombre
    ch = gf.chart
    ch.font.name, ch.font.size = CUERPO, Pt(12)
    ch.font.color.rgb = TENUE
    ch.has_title = False
    ch.has_legend = leyenda
    if leyenda:
        ch.legend.position = XL_LEGEND_POSITION.TOP
        ch.legend.include_in_layout = False
        ch.legend.font.size = Pt(12)
    plot = ch.plots[0]
    plot.gap_width = ancho_hueco
    if superpuesta is not None:
        plot.overlap = superpuesta
    for i, s in enumerate(plot.series):
        s.format.fill.solid()
        s.format.fill.fore_color.rgb = colores[i % len(colores)]
        s.invert_if_negative = False
    if colores_puntos:
        for j, c in enumerate(colores_puntos):
            pt = plot.series[0].points[j]
            pt.format.fill.solid()
            pt.format.fill.fore_color.rgb = c
    if etiquetas:
        plot.has_data_labels = True
        dl = plot.data_labels
        dl.number_format, dl.number_format_is_linked = formato, False
        dl.font.size, dl.font.color.rgb = Pt(12), OSCURO
        dl.position = posicion
    va, ca = ch.value_axis, ch.category_axis
    va.has_major_gridlines = eje_valores
    if eje_valores:
        va.major_gridlines.format.line.color.rgb = REJILLA
        va.tick_labels.font.size = Pt(11)
        va.tick_labels.number_format, va.tick_labels.number_format_is_linked = formato, False
    va.visible = eje_valores
    # Margen a la derecha/arriba para que las etiquetas de datos no choquen con el borde.
    va.minimum_scale = 0
    va.maximum_scale = max(v for _, vals in series for v in vals) * 1.15
    va.format.line.fill.background()
    ca.format.line.color.rgb = REJILLA
    ca.tick_labels.font.size = Pt(12)
    ca.tick_labels.font.color.rgb = OSCURO
    ca.has_major_gridlines = False
    if invertir:
        ca.reverse_order = True
    return ch


def tabla(slide, x, y, w, filas, anchos, encabezado, nombre="Tabla", size=10, alto_fila=0.36):
    """Tabla simple: encabezado en color de planta y filas alternas en gris claro."""
    t = slide.shapes.add_table(len(filas) + 1, len(encabezado), Inches(x), Inches(y), Inches(w),
                               Inches(alto_fila * (len(filas) + 1)))
    t.name = nombre
    tb = t.table
    tb.first_row = True
    for j, a in enumerate(anchos):
        tb.columns[j].width = Inches(a)
    for i in range(len(filas) + 1):
        tb.rows[i].height = Inches(alto_fila)
        for j in range(len(encabezado)):
            c = tb.cell(i, j)
            c.margin_left = c.margin_right = Inches(0.06)
            c.margin_top = c.margin_bottom = Inches(0.02)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            c.fill.solid()
            c.fill.fore_color.rgb = PLANTA if i == 0 else (FONDO_TARJETA if i % 2 == 0 else BLANCO)
            p = c.text_frame.paragraphs[0]
            c.text_frame.word_wrap = True
            r = p.add_run()
            r.text = encabezado[j] if i == 0 else str(filas[i - 1][j])
            r.font.name, r.font.size, r.font.bold = CUERPO, Pt(size), i == 0
            r.font.color.rgb = BLANCO if i == 0 else OSCURO
    return t


def nueva(oscuro=False):
    s = prs.slides.add_slide(VACIA)
    fondo(s, OSCURO if oscuro else BLANCO)
    return s


fmt = lambda n: f"{n:,.0f}"
F_CA = "Fuente: INEGI, Censo Agropecuario 2022 (existencias al 15 de septiembre de 2022)."
F_ITER = "INEGI, Censo de Población y Vivienda 2020 (ITER)."
F_DENUE = "INEGI, DENUE 11/2026 (SCIAN 311110)."
F_ENIGH = "INEGI, ENIGH 2024 (cuadros 1.1 y 4.4 por entidad federativa)."

# ---------------------------------------------------------------------------
# Presentación de comentarios y observaciones (solo con --comentarios)
# ---------------------------------------------------------------------------
if COMENTARIOS:
    if not HAY_GRANJAS:
        raise SystemExit("--comentarios necesita granjas_semarnat.csv en la carpeta de datos")
    F_TODAS = ("Fuentes: INEGI, Censo Agropecuario 2022; Censo de Población 2020 (ITER); ENIGH 2024; DENUE 11/2026; "
               "SEMARNAT, granjas porcícolas de Yucatán.")
    pct_cap_cerca = 100 * gra_cerca.capacidad.sum() / gra_cap.capacidad.sum()

    # C1. Portada
    s = nueva(oscuro=True)
    texto(s, 0.8, 0.9, 11.5, 0.4, "BIG DATA · PROYECTO FINAL · COMENTARIOS Y OBSERVACIONES", size=14, bold=True,
          color=AMBAR, nombre="Antetítulo")
    texto(s, 0.8, 1.5, 11.5, 2.4, "Comentarios y observaciones sobre el análisis del centro de distribución",
          size=44, bold=True, font=TITULAR, color=BLANCO, nombre="Título")
    texto(s, 0.8, 4.15, 11.5, 0.5, "Qué sostiene la recomendación, qué tan confiables son los datos y qué sigue"
          + (f"  ·  {NOTA}" if NOTA else ""), size=20, color=CERDO_CLARO, nombre="Subtítulo")
    texto(s, 0.8, 5.4, 11.5, 0.9, ["Equipo: Jenaro Medina · Juan José Molina · Raúl Sandoval",
                                   "Universidad Marista de Mérida · Big Data"], size=16, color=BLANCO, nombre="Equipo")
    s.notes_slide.notes_text_frame.text = (
        "Acompaña a la presentación de resultados con traspatio. Aquí no hay datos nuevos: son las lecturas, "
        "las dudas sobre los datos y los siguientes pasos.")

    # C2. La recomendación se sostiene
    s = nueva()
    titulo(s, f"La recomendación se sostiene: {mejor.municipio} llega a la mayoría de los cerdos y de las granjas grandes")
    puntos = [
        (f"{mejor.pct:.0f}%", f"de los cerdos del Censo están a {RADIO} km", "Calculado con la cabecera de cada municipio.", CERDO),
        (f"{pct_cap_cerca:.0f}%", f"de la capacidad de las granjas SEMARNAT está a {RADIO} km",
         "Confirma el sitio con la ubicación de cada granja, no solo con la cabecera.", CERDO),
        (str(int(mejor.plantas)), f"plantas de alimento compiten a {RADIO} km",
         "Es el costo de estar cerca de la demanda: casi todas están en Mérida y Umán.", PLANTA),
    ]
    for i, (v, et, com, color) in enumerate(puntos):
        x = 0.6 + i * 4.1
        tarjeta(s, x, 2.1, 3.8, 4.2, nombre=f"Tarjeta {i + 1}")
        cifra(s, x + 0.35, 2.4, 3.1, v, et, color=color, size=48)
        texto(s, x + 0.35, 4.0, 3.1, 1.5, com, size=15, color=OSCURO, nombre=f"Comentario {i + 1}")
    fuente(s, F_TODAS)
    numero_pagina(s)
    s.notes_slide.notes_text_frame.text = (
        f"{mejor.municipio}: {fmt(mejor.cerdos)} cerdos a {RADIO} km; {len(gra_cerca)} de {len(gra_cap)} granjas SEMARNAT con capacidad "
        f"({fmt(gra_cerca.capacidad.sum())} cerdos). Las dos fuentes, medidas de forma distinta, apuntan al mismo sitio.")

    # C3. Observaciones sobre los datos
    s = nueva()
    titulo(s, "Observaciones sobre los datos: lo que hay que leer con cuidado")
    peor = mun_negativos.assign(dif=mun_negativos.capacidad - mun_negativos.cerdos_total).nlargest(1, "dif").iloc[0]
    hop = tras[tras.estado == "Campeche"].nlargest(1, "unidades_traspatio").iloc[0]
    obs = [
        ("Corregimos las unidades de producción",
         "Las versiones anteriores contaban todas las unidades agropecuarias, con o sin cerdos. Ahora contamos solo las que crían "
         f"cerdos (Tabasco: {fmt(por_estado.loc['Tabasco', 'unidades_produccion'])}). La conclusión no cambia."),
        ("Capacidad no es existencia",
         f"En {len(mun_negativos)} municipios de Yucatán la capacidad de SEMARNAT supera los cerdos del Censo "
         f"({peor.municipio}: {fmt(peor.capacidad)} contra {fmt(peor.cerdos_total)}). Una granja no siempre está llena."),
        ("El traspatio es una estimación",
         "Ninguna fuente lista las granjas de traspatio. En Yucatán la resta incluye granjas medianas de menos de 1,000 cerdos, "
         "que SEMARNAT no registra."),
        ("Solo Yucatán tiene granjas ubicadas",
         "SENASICA no publica su padrón. Fuera de Yucatán todo cuenta como traspatio, aunque "
         f"{hop.municipio} promedia {hop.cerdos_total / hop.unidades_produccion:.0f} cerdos por unidad: puede haber granjas medianas."),
    ]
    for i, (cab, cuerpo) in enumerate(obs):
        x, y = 0.6 + (i % 2) * 6.15, 1.95 + (i // 2) * 2.4
        tarjeta(s, x, y, 5.95, 2.2, nombre=f"Tarjeta {cab}")
        circulo(s, x + 0.3, y + 0.3, 0.55, CERDO if i < 2 else CENTRO, str(i + 1), nombre=f"Número {i + 1}")
        texto(s, x + 1.05, y + 0.3, 4.65, 0.45, cab, size=18, bold=True, nombre=f"Encabezado {cab}")
        texto(s, x + 1.05, y + 0.8, 4.65, 1.3, cuerpo, size=14, color=TENUE, nombre=f"Texto {cab}")
    fuente(s, F_TODAS)
    numero_pagina(s)
    s.notes_slide.notes_text_frame.text = (
        "1) preparar_datos.py leía la columna A del cuadro ca2022_gan24 (total de unidades agropecuarias); ahora lee la C "
        "(con cría de porcinos). Afectaba la diapositiva de cerdos por unidad de las presentaciones anteriores. "
        "2) Municipios donde la capacidad supera las existencias: " + ", ".join(mun_negativos.municipio) + ".")

    # C4. El traspatio es otro cliente
    s = nueva()
    titulo(s, "El traspatio es otro cliente: muchos productores, lejos del centro y con pocos cerdos")
    lados = [
        ("Granjas grandes (SEMARNAT)", CERDO, [
            (fmt(len(gra)), "granjas en Yucatán"),
            (fmt(gra_cap.capacidad.sum()), "cerdos de capacidad"),
            (f"{pct_cap_cerca:.0f}%", f"de la capacidad a {RADIO} km de {mejor.municipio}"),
        ], "Compran por tonelada: son el cliente del centro de distribución."),
        ("Traspatio (estimación)", CENTRO, [
            (fmt(total_tras), "unidades en los 4 estados"),
            (fmt(cerdos_tras), "cerdos"),
            (f"{100 * tras_cerca / total_tras:.0f}%", f"de las unidades a {RADIO} km de {mejor.municipio}"),
        ], "Compran por bulto: conviene llegarles con forrajeras y distribuidores locales."),
    ]
    for i, (cab, color, cifras_lado, cierre) in enumerate(lados):
        x = 0.6 + i * 6.15
        tarjeta(s, x, 1.95, 5.95, 4.75, nombre=f"Tarjeta {cab}")
        texto(s, x + 0.35, 2.15, 5.3, 0.45, cab, size=20, bold=True, color=color, nombre=f"Encabezado {cab}")
        for j, (v, et) in enumerate(cifras_lado):
            texto(s, x + 0.35, 2.8 + j * 0.9, 2.3, 0.6, v, size=30, bold=True, color=OSCURO, nombre=f"Cifra {cab} {j}")
            texto(s, x + 2.75, 2.9 + j * 0.9, 2.95, 0.6, et, size=14, color=TENUE, nombre=f"Etiqueta {cab} {j}")
        texto(s, x + 0.35, 5.6, 5.3, 0.9, cierre, size=15, bold=True, color=OSCURO, nombre=f"Cierre {cab}")
    fuente(s, F_CA + " SEMARNAT, granjas porcícolas de Yucatán. Traspatio: estimación propia.")
    numero_pagina(s)
    s.notes_slide.notes_text_frame.text = (
        "Comentario del equipo, no un dato: la forma de compra (tonelada contra bulto) es lo usual en el mercado y habría que "
        f"confirmarla con productores. El traspatio está sobre todo en {tras_estado.index[0]} "
        f"({fmt(tras_estado.traspatio.iloc[0])} unidades).")

    # C5. El radio cambia el sitio
    s = nueva()
    titulo(s, "El sitio depende del radio de reparto: hay que medirlo con tiempos reales")
    filas = [[f"{r} km", f"{row.municipio}, {row.estado}", fmt(row.cerdos), f"{row.pct:.0f}%", str(int(row.plantas))]
             for r, row in sensibilidad]
    tabla(s, 0.6, 2.1, 7.6, filas, [1.2, 2.6, 1.5, 1.1, 1.2],
          ["Radio", "Mejor sitio", "Cerdos", "% del total", "Plantas"], nombre="Tabla sensibilidad", size=14, alto_fila=0.55)
    tarjeta(s, 8.6, 2.1, 4.1, 2.75, nombre="Tarjeta lectura")
    texto(s, 8.9, 2.35, 3.5, 2.35, [
        [("Comentario", {"bold": True, "color": OSCURO, "size": 18})],
        f"Con {RADIO} km gana {mejor.municipio}; con otros radios ganan municipios vecinos del mismo corredor.",
        "Las distancias son en línea recta: con tiempos por carretera el radio real puede ser otro.",
    ], size=15, color=TENUE, espacio=10, nombre="Texto lectura")
    fuente(s, F_CA + " Mismo cálculo que el mapa interactivo (municipios con 10,000 cerdos o más).")
    numero_pagina(s)
    s.notes_slide.notes_text_frame.text = "Sensibilidad: " + "; ".join(
        f"{r} km: {row.municipio} ({fmt(row.cerdos)} cerdos, {int(row.plantas)} plantas)" for r, row in sensibilidad)

    # C6. Recomendaciones y siguientes pasos
    s = nueva(oscuro=True)
    titulo(s, "Recomendaciones y siguientes pasos", oscuro=True)
    pasos = [
        f"Visitar {mejor.municipio} y el corredor Maxcanú–Opichén–Muna para validar terrenos, caminos y clientes.",
        "Pedir a SENASICA el padrón de granjas de los 4 estados para ubicar granjas medianas y de traspatio.",
        "Preguntar a las granjas grandes cuánto alimento compran: las integradas, como Kekén, hacen el suyo.",
        "Medir tiempos reales por carretera para fijar el radio de reparto.",
        f"Para el traspatio, buscar distribuidores en {tras_estado.index[0]} y el sur de Campeche en lugar de reparto directo.",
    ]
    for i, p in enumerate(pasos):
        y = 1.95 + i * 0.92
        circulo(s, 0.6, y, 0.6, CERDO, str(i + 1), nombre=f"Paso {i + 1}")
        texto(s, 1.45, y + 0.1, 11.2, 0.75, p, size=18, color=BLANCO, nombre=f"Texto paso {i + 1}")
    fuente(s, "Recomendaciones del equipo a partir del análisis; no son datos de las fuentes.", oscuro=True)
    numero_pagina(s, oscuro=True)
    s.notes_slide.notes_text_frame.text = "Cerrar con los pasos que harían más confiable la decisión antes de invertir."

    prs.save(salida)
    print(f"Presentación de comentarios escrita en {salida} ({len(prs.slides)} diapositivas)")
    for a in avisos:
        print("AVISO:", a)
    sys.exit()

# ---------------------------------------------------------------------------
# 1. Portada
# ---------------------------------------------------------------------------
s = nueva(oscuro=True)
texto(s, 0.8, 0.9, 11.5, 0.4, "BIG DATA · PROYECTO FINAL · DE LOS DATOS A LA DECISIÓN", size=14, bold=True,
      color=AMBAR, nombre="Antetítulo")
texto(s, 0.8, 1.5, 11.5, 2.4, "¿Dónde poner un centro de distribución de alimento balanceado para granjas porcícolas en el sureste?",
      size=44, bold=True, font=TITULAR, color=BLANCO, nombre="Título")
texto(s, 0.8, 4.15, 11.5, 0.5, "Campeche · Quintana Roo · Tabasco · Yucatán" + (f"  ·  {NOTA}" if NOTA else ""), size=20,
      color=CERDO_CLARO, nombre="Subtítulo")
texto(s, 0.8, 5.4, 11.5, 0.9, ["Equipo: Jenaro Medina · Juan José Molina · Raúl Sandoval",
                               "Universidad Marista de Mérida · Big Data"], size=16, color=BLANCO, nombre="Equipo")
s.notes_slide.notes_text_frame.text = (
    "Presentar al equipo y la pregunta. "
    f"Tener abierto el mapa interactivo ({MAPA}) para la demostración en vivo.")

# ---------------------------------------------------------------------------
# 2. Pregunta y criterio
# ---------------------------------------------------------------------------
s = nueva()
titulo(s, "Decidimos dónde ubicar el centro con un solo criterio: llegar a más cerdos")
tarjetas = [
    ("1", "Qué decidimos", "En qué municipio del sureste conviene poner un centro de distribución de alimento balanceado.", CERDO),
    ("2", "Para quién", "Una empresa de alimento balanceado que quiere vender a granjas de cerdos de Campeche, Quintana Roo, Tabasco y Yucatán.", PLANTA),
    ("3", "Con qué criterio", f"Eficiencia: el sitio que alcanza más cerdos a {RADIO} km. Si hay empate, el que tiene menos plantas competidoras cerca.", CENTRO),
]
for i, (n, cab, cuerpo, color) in enumerate(tarjetas):
    x = 0.6 + i * 4.1
    tarjeta(s, x, 2.15, 3.8, 3.9, nombre=f"Tarjeta {cab}")
    circulo(s, x + 0.35, 2.5, 0.7, color, n, nombre=f"Número {n}")
    texto(s, x + 0.35, 3.45, 3.1, 0.45, cab, size=20, bold=True, nombre=f"Encabezado {cab}")
    texto(s, x + 0.35, 4.0, 3.1, 1.9, cuerpo, size=16, color=TENUE, nombre=f"Texto {cab}")
fuente(s, "El mapa interactivo permite cambiar estados, mínimos de cerdos y habitantes, el radio de reparto y el consumo de cerdo por habitante.")
numero_pagina(s, 2)
s.notes_slide.notes_text_frame.text = (
    "Pregunta, destinatario y criterio. El criterio guía todo: maximizar cerdos alcanzables dentro del radio de reparto "
    f"(por omisión {RADIO} km, en línea recta); desempate: menos plantas de alimento cerca.")

# ---------------------------------------------------------------------------
# 3. Evidencia 1: Yucatán concentra los cerdos
# ---------------------------------------------------------------------------
s = nueva()
titulo(s, f"Yucatán tiene 9 de cada 10 cerdos del sureste")
orden = por_estado.sort_values("cerdos_total", ascending=False)
grafica(s, XL_CHART_TYPE.COLUMN_CLUSTERED, 0.6, 2.3, 7.6, 4.4, list(orden.index),
        [("Cerdos", [int(v) for v in orden.cerdos_total])], [CERDO_CLARO],
        colores_puntos=[CERDO] + [CERDO_CLARO] * 3, nombre="Gráfica cerdos por estado")
texto(s, 0.6, 1.95, 7.6, 0.3, "Cerdos por estado (cabezas)", size=14, bold=True, color=TENUE, nombre="Subtítulo gráfica")
cifra(s, 8.8, 2.5, 3.9, f"{pct_yuc:.1f}%", "de los cerdos de los 4 estados están en Yucatán")
cifra(s, 8.8, 4.5, 3.9, fmt(total_cerdos), "cerdos en total en los 4 estados", color=OSCURO)
fuente(s, F_CA)
numero_pagina(s, 3)
s.notes_slide.notes_text_frame.text = (
    "Verificación: datos/municipios_cerdos.csv agrupado por estado. "
    + "; ".join(f"{e}: {fmt(v)}" for e, v in orden.cerdos_total.items()) + f". Total {fmt(total_cerdos)}.")

# ---------------------------------------------------------------------------
# 4. Evidencia 2: pocos municipios concentran los cerdos
# ---------------------------------------------------------------------------
s = nueva()
titulo(s, f"Diez municipios de Yucatán tienen {pct_top10:.0f}% de los cerdos de la región")
etiquetas10 = list(top10.municipio)
grafica(s, XL_CHART_TYPE.BAR_CLUSTERED, 0.6, 2.3, 8.2, 4.4, etiquetas10,
        [("Cerdos", [int(v) for v in top10.cerdos_total])], [CERDO], invertir=True, ancho_hueco=45,
        nombre="Gráfica top 10 municipios")
texto(s, 0.6, 1.95, 8.2, 0.3, "Los 10 municipios con más cerdos (cabezas)", size=14, bold=True, color=TENUE, nombre="Subtítulo gráfica")
tarjeta(s, 9.2, 2.3, 3.5, 4.4, nombre="Tarjeta lectura")
texto(s, 9.5, 2.6, 2.9, 3.9, [
    [("Qué significa", {"bold": True, "color": OSCURO, "size": 18})],
    "Los cerdos están en un corredor al sur y poniente de Mérida: Maxcanú, Opichén, Muna y Abalá.",
    "Un centro bien ubicado ahí llega a la mayoría de la demanda con un solo punto.",
], size=15, color=TENUE, espacio=10, nombre="Texto lectura")
fuente(s, F_CA + " En el mapa: control de granjas en múltiplos de 10,000 cerdos.")
numero_pagina(s, 4)
s.notes_slide.notes_text_frame.text = "Top 10: " + "; ".join(f"{m} {fmt(v)}" for m, v in zip(top10.municipio, top10.cerdos_total))

# ---------------------------------------------------------------------------
# 5. Evidencia 3: granjas grandes vs traspatio
# ---------------------------------------------------------------------------
s = nueva()
titulo(s, "En Yucatán las granjas son grandes; en los demás estados son de traspatio")
orden_u = por_estado.sort_values("por_unidad", ascending=False)
grafica(s, XL_CHART_TYPE.COLUMN_CLUSTERED, 0.6, 2.3, 6.4, 4.4, list(orden_u.index),
        [("Cerdos por unidad", [round(float(v), 1) for v in orden_u.por_unidad])], [CERDO_CLARO],
        colores_puntos=[CERDO] + [CERDO_CLARO] * 3, formato="#,##0.0", nombre="Gráfica cerdos por unidad")
texto(s, 0.6, 1.95, 6.4, 0.3, "Cerdos por unidad de producción", size=14, bold=True, color=TENUE, nombre="Subtítulo gráfica 1")
orden_n = por_estado.sort_values("unidades_produccion", ascending=False)
grafica(s, XL_CHART_TYPE.BAR_CLUSTERED, 7.4, 2.3, 5.3, 4.4, list(orden_n.index),
        [("Unidades", [int(v) for v in orden_n.unidades_produccion])], [TENUE], invertir=True,
        nombre="Gráfica unidades de producción")
texto(s, 7.4, 1.95, 5.3, 0.3, "Unidades de producción con cerdos", size=14, bold=True, color=TENUE, nombre="Subtítulo gráfica 2")
fuente(s, F_CA + " Unidades: cuadro ca2022_gan24.")
numero_pagina(s, 5)
s.notes_slide.notes_text_frame.text = (
    "Cerdos por unidad = cerdos / unidades de producción. "
    + "; ".join(f"{e}: {v:.1f}" for e, v in orden_u.por_unidad.items())
    + f". Tabasco tiene más unidades con cerdos que nadie ({fmt(por_estado.loc['Tabasco', 'unidades_produccion'])}), "
    f"pero con unos {por_estado.loc['Tabasco', 'por_unidad']:.0f} cerdos cada una: el cliente de un centro de distribución está en Yucatán. "
    "Unidades = unidades de producción con cría de porcinos (columna C del cuadro ca2022_gan24).")

# ---------------------------------------------------------------------------
# 5b. Granjas porcícolas de SEMARNAT (solo si datos/ trae granjas_semarnat.csv)
# ---------------------------------------------------------------------------
if HAY_GRANJAS:
    s = nueva()
    titulo(s, f"SEMARNAT ubica {len(gra_cap)} granjas de más de 1,000 cerdos en Yucatán; {len(gra_cerca)} están a {RADIO} km de {mejor.municipio}")
    grafica(s, XL_CHART_TYPE.COLUMN_CLUSTERED, 0.6, 2.3, 8.0, 4.4, list(tramos.index), [("Granjas", [int(v) for v in tramos.values])],
            [CERDO], ancho_hueco=40, nombre="Gráfica granjas por capacidad")
    texto(s, 0.6, 1.95, 8.0, 0.3, "Granjas por capacidad, en miles de cerdos (tramos de 5,000, como la barra del mapa)", size=14, bold=True,
          color=TENUE, nombre="Subtítulo gráfica")
    cifra(s, 9.1, 2.5, 3.6, fmt(gra_cap.capacidad.sum()), f"cerdos de capacidad en las {len(gra_cap)} granjas", color=OSCURO, size=36)
    cifra(s, 9.1, 4.4, 3.6, f"{100 * gra_cerca.capacidad.sum() / gra_cap.capacidad.sum():.0f}%",
          f"de esa capacidad está a {RADIO} km de {mejor.municipio} ({fmt(gra_cerca.capacidad.sum())} cerdos)", size=36)
    fuente(s, "Fuente: SEMARNAT, Dictamen Diagnóstico Ambiental de la Actividad Porcícola en Yucatán. Solo Yucatán; no es el padrón de SENASICA.")
    numero_pagina(s)
    s.notes_slide.notes_text_frame.text = (
        f"Granjas con capacidad registrada (más de 1,000 cerdos): {len(gra_cap)}; además hay {len(gra) - len(gra_cap)} granjas probables "
        "sin dato de capacidad (10 naves o más), que el mapa muestra en gris solo con la barra en 0. "
        "Por tramo: " + "; ".join(f"{t}: {v}" for t, v in tramos.items())
        + f". Dentro de {RADIO} km de {mejor.municipio}: {len(gra_cerca)} granjas con capacidad, {fmt(gra_cerca.capacidad.sum())} cerdos. "
        "Confirma la recomendación con datos de cada granja, no solo de la cabecera municipal. "
        "En el mapa, la barra de granjas va de 0 a 50,000 cerdos de 5,000 en 5,000.")

# ---------------------------------------------------------------------------
# 5c. Traspatio (estimación; solo con --traspatio)
# ---------------------------------------------------------------------------
if TRASPATIO and HAY_GRANJAS:
    ABREV = {"Campeche": "Camp.", "Quintana Roo": "Q. Roo", "Tabasco": "Tab.", "Yucatán": "Yuc."}
    primero = tras_estado.index[0]
    s = nueva()
    titulo(s, f"Estimamos {fmt(total_tras)} unidades de traspatio con cerdos; "
              f"{100 * tras_estado.traspatio.iloc[0] / total_tras:.0f}% están en {primero}")
    filas = [[e, fmt(r.unidades), fmt(r.granjas), fmt(r.traspatio), fmt(r.cerdos_traspatio), f"{r.por_unidad:.0f}"]
             for e, r in tras_estado.iterrows()]
    filas.append(["Total", fmt(tras_estado.unidades.sum()), fmt(tras_estado.granjas.sum()), fmt(total_tras), fmt(cerdos_tras),
                  f"{cerdos_tras / total_tras:.0f}"])
    tabla(s, 0.6, 2.0, 8.4, filas, [1.5, 1.45, 1.35, 1.4, 1.5, 1.2],
          ["Estado", "Unidades con cerdos", "Granjas SEMARNAT", "Traspatio (est.)", "Cerdos de traspatio (est.)", "Cerdos por unidad"],
          nombre="Tabla traspatio por estado", size=13, alto_fila=0.48)
    tarjeta(s, 0.6, 5.1, 8.4, 1.2, nombre="Tarjeta método")
    texto(s, 0.85, 5.25, 7.9, 0.95, [
        [("Cómo lo estimamos. ", {"bold": True, "color": OSCURO}),
         ("Ninguna fuente abierta lista las granjas de traspatio. Traspatio = unidades con cerdos del Censo menos las granjas de "
          "SEMARNAT; cerdos = existencias del Censo menos la capacidad de esas granjas. Fuera de Yucatán no hay granjas "
          "registradas, así que todas las unidades cuentan como traspatio.", {})]], size=13, color=TENUE, nombre="Texto método")
    cifra(s, 9.5, 2.1, 3.3, fmt(cerdos_tras), f"cerdos de traspatio estimados ({100 * cerdos_tras / total_cerdos:.0f}% del total)",
          size=36)
    cifra(s, 9.5, 4.0, 3.3, f"{cerdos_tras / total_tras:.0f}", "cerdos por unidad de traspatio, en promedio", color=OSCURO, size=36)
    fuente(s, F_CA + " Unidades: cuadro ca2022_gan24 (con cría de porcinos). Granjas: SEMARNAT, Yucatán.")
    numero_pagina(s)
    s.notes_slide.notes_text_frame.text = (
        "Es una estimación, no un conteo. En Yucatán el 'traspatio' incluye también granjas medianas de menos de 1,000 cerdos, "
        f"que SEMARNAT no registra; por eso su promedio ({tras_estado.loc['Yucatán', 'por_unidad']:.0f} cerdos por unidad) es alto. "
        f"Por municipio la resta de cerdos no cuadra: en {len(mun_negativos)} municipios de Yucatán la capacidad de SEMARNAT "
        "supera las existencias del Censo (capacidad no es existencia y hay granjas registradas en otro municipio), "
        "así que los cerdos de traspatio se estiman por estado.")

    s = nueva()
    titulo(s, f"Solo {100 * tras_cerca / total_tras:.0f}% del traspatio está a {RADIO} km de {mejor.municipio}; "
              "se concentra en Tabasco y el sur de Campeche")
    grafica(s, XL_CHART_TYPE.BAR_CLUSTERED, 0.6, 2.3, 8.2, 4.4,
            [f"{m} ({ABREV[e]})" for m, e in zip(top_tras.municipio, top_tras.estado)],
            [("Unidades de traspatio", [int(v) for v in top_tras.unidades_traspatio])], [CERDO_CLARO], invertir=True,
            ancho_hueco=45, nombre="Gráfica traspatio por municipio")
    texto(s, 0.6, 1.95, 8.2, 0.3, "Los 10 municipios con más unidades de traspatio (estimación)", size=14, bold=True, color=TENUE,
          nombre="Subtítulo gráfica")
    tarjeta(s, 9.2, 2.3, 3.5, 4.4, nombre="Tarjeta lectura")
    texto(s, 9.5, 2.6, 2.9, 3.9, [
        [("Qué significa", {"bold": True, "color": OSCURO, "size": 18})],
        f"{fmt(tras_cerca)} unidades de traspatio quedan a {RADIO} km de {mejor.municipio}.",
        "Son muchos productores, lejos y con pocos cerdos: conviene llegarles por medio de forrajeras y distribuidores locales, "
        "no desde el centro.",
    ], size=15, color=TENUE, espacio=10, nombre="Texto lectura")
    fuente(s, F_CA + " Traspatio = unidades con cerdos menos granjas SEMARNAT (solo hay en Yucatán).")
    numero_pagina(s)
    s.notes_slide.notes_text_frame.text = (
        "Top 10: " + "; ".join(f"{m} ({e}) {fmt(u)} unidades, {fmt(c)} cerdos" for m, e, u, c in
                               zip(top_tras.municipio, top_tras.estado, top_tras.unidades_traspatio, top_tras.cerdos_total))
        + ". Algunos promedian más cerdos por unidad que el traspatio típico (p. ej. Hopelchén): puede haber granjas medianas "
        "que ninguna fuente abierta ubica.")

# ---------------------------------------------------------------------------
# 6. Mercado de carne
# ---------------------------------------------------------------------------
s = nueva()
titulo(s, "Yucatán es el estado que más gasta en carne de puerco por habitante")
orden_c = con.sort_values("gasto_puerco_anual_hab", ascending=False)
grafica(s, XL_CHART_TYPE.BAR_CLUSTERED, 0.6, 2.3, 8.0, 4.4, list(orden_c.estado),
        [("Puerco", [round(v) for v in orden_c.gasto_puerco_anual_hab]),
         ("Res", [round(v) for v in orden_c.gasto_res_anual_hab]),
         ("Aves", [round(v) for v in orden_c.gasto_aves_anual_hab])],
        [CERDO, TENUE, REJILLA], formato='"$"#,##0', leyenda=True, invertir=True, ancho_hueco=50, superpuesta=-10,
        nombre="Gráfica gasto en carne")
texto(s, 0.6, 1.95, 8.0, 0.3, "Gasto de los hogares por habitante al año, en pesos", size=14, bold=True, color=TENUE, nombre="Subtítulo gráfica")
pob_centros = int(cen.poblacion.sum())
cifra(s, 9.1, 2.5, 3.6, f"{len(cen)}", "centros de población de 10,000 habitantes o más", color=CENTRO)
cifra(s, 9.1, 4.5, 3.6, f"{pob_centros / 1e6:.1f} millones", "de habitantes viven en esos centros", color=CENTRO, size=32)
fuente(s, "Fuente: " + F_ENIGH + " " + F_ITER)
numero_pagina(s, 6)
s.notes_slide.notes_text_frame.text = (
    "Gasto trimestral del cuadro 4.4 × 4 / población del cuadro 1.1. "
    + "; ".join(f"{r.estado}: puerco ${r.gasto_puerco_anual_hab:,.0f}, carne total ${r.gasto_carne_anual_hab:,.0f}" for r in con.itertuples())
    + ". Es un promedio estatal: el mapa colorea los centros de población con el valor de su estado.")

# ---------------------------------------------------------------------------
# 6b. Consumo estimado de carne de cerdo (barra de kg del mapa)
# ---------------------------------------------------------------------------
s = nueva()
titulo(s, f"Con {KG_BASE} kg por habitante, los centros de población comerían {ton_por_kg * KG_BASE / 1000:,.0f} mil toneladas de cerdo al año")
ESCENARIOS = (10, KG_BASE, 50)
grafica(s, XL_CHART_TYPE.COLUMN_CLUSTERED, 0.6, 2.3, 8.0, 4.4, list(pob_centros_estado.index),
        [(f"{k} kg", [round(v * k / 1000) for v in pob_centros_estado.values]) for k in ESCENARIOS],
        [CERDO_CLARO, CERDO, OSCURO], etiquetas=False, eje_valores=True, leyenda=True, ancho_hueco=60, superpuesta=-10,
        nombre="Gráfica consumo por estado")
texto(s, 0.6, 1.95, 8.0, 0.3, "Toneladas al año en centros de población, según el consumo por habitante",
      size=14, bold=True, color=TENUE, nombre="Subtítulo gráfica")
cifra(s, 9.1, 2.5, 3.6, fmt(ton_por_kg * KG_BASE), f"toneladas al año con {KG_BASE} kg por habitante", color=CENTRO, size=36)
cifra(s, 9.1, 4.4, 3.6, f"+{fmt(ton_por_kg * 5)}", "toneladas por cada 5 kg más de consumo por habitante", color=CERDO, size=32)
fuente(s, "Cálculo propio: habitantes (" + F_ITER + ") × kg por habitante ÷ 1,000. "
          "Los kg son un supuesto: en el mapa se eligen con la barra de 0 a 50 kg, de 5 en 5.")
numero_pagina(s)
s.notes_slide.notes_text_frame.text = (
    f"Toneladas al año = habitantes de los {len(cen)} centros de población × kg por habitante ÷ 1,000. "
    + "; ".join(f"{e}: {fmt(v)} habitantes = {fmt(v * KG_BASE / 1000)} t con {KG_BASE} kg" for e, v in pob_centros_estado.items())
    + f". Total con {KG_BASE} kg: {fmt(ton_por_kg * KG_BASE)} t; con 50 kg: {fmt(ton_por_kg * 50)} t. "
      "El consumo no cambia el sitio recomendado (ese depende de los cerdos), pero dice cuánta carne demanda la zona. "
      "Mostrar en vivo moviendo la barra de consumo del mapa.")

# ---------------------------------------------------------------------------
# 7. Competencia
# ---------------------------------------------------------------------------
s = nueva()
titulo(s, f"{plantas_merida_uman} de las {len(pla)} plantas de alimento están en Mérida y Umán")
top_p = plantas_mun.head(8)
ABREV = {"Campeche": "Camp.", "Quintana Roo": "Q. Roo", "Tabasco": "Tab."}
cats_p = [f"{m} ({ABREV[e]})" if e != "Yucatán" else m for m, e in top_p.index]
grafica(s, XL_CHART_TYPE.BAR_CLUSTERED, 0.6, 2.3, 7.6, 4.4, cats_p, [("Plantas", [int(v) for v in top_p.values])],
        [PLANTA], invertir=True, ancho_hueco=45, nombre="Gráfica plantas por municipio")
texto(s, 0.6, 1.95, 7.6, 0.3, "Plantas de alimento balanceado por municipio", size=14, bold=True, color=TENUE, nombre="Subtítulo gráfica")
cifra(s, 8.8, 2.5, 3.9, f"{plantas_yuc} de {len(pla)}", "plantas están en Yucatán", color=PLANTA)
cifra(s, 8.8, 4.5, 3.9, f"{int(pla.personal_ocupado.isin(['51 a 100 personas', '101 a 250 personas', '251 y más personas']).sum())}",
      "plantas tienen más de 50 empleados", color=PLANTA)
fuente(s, "Fuente: " + F_DENUE + " La lista con el nombre de cada planta está en la siguiente diapositiva.")
numero_pagina(s, 7)
s.notes_slide.notes_text_frame.text = "Plantas por municipio: " + "; ".join(f"{m}, {e}: {v}" for (m, e), v in plantas_mun.items())

# ---------------------------------------------------------------------------
# 7b. Las plantas por nombre
# ---------------------------------------------------------------------------
s = nueva()
titulo(s, f"Las {len(pla)} plantas de alimento balanceado, por nombre")
CORTO = {"0 a 5 personas": "0–5", "6 a 10 personas": "6–10", "11 a 30 personas": "11–30", "31 a 50 personas": "31–50",
         "51 a 100 personas": "51–100", "101 a 250 personas": "101–250", "251 y más personas": "251+"}
orden_pla = pla.assign(_e=pla.estado.map({"Yucatán": 0, "Tabasco": 1, "Campeche": 2, "Quintana Roo": 3})).sort_values(
    ["_e", "municipio", "planta"])
yuc = [(r.planta, r.municipio, CORTO.get(r.personal_ocupado, r.personal_ocupado))
       for r in orden_pla[orden_pla.estado == "Yucatán"].itertuples()]
otros = [(r.planta, f"{r.municipio} ({ABREV[r.estado]})", CORTO.get(r.personal_ocupado, r.personal_ocupado))
         for r in orden_pla[orden_pla.estado != "Yucatán"].itertuples()]
mitad = math.ceil(len(yuc) / 2)
ENC = ("Planta (nombre en el DENUE)", "Municipio", "Personal")
ANCHOS = (2.25, 1.0, 0.75)
for i, (x, filas, cab) in enumerate([(0.6, yuc[:mitad], "Yucatán"), (4.75, yuc[mitad:], "Yucatán (continúa)"),
                                     (8.9, otros, "Tabasco, Campeche y Quintana Roo")]):
    texto(s, x, 1.55, 4.0, 0.3, cab, size=14, bold=True, color=PLANTA, nombre=f"Encabezado tabla {i + 1}")
    tabla(s, x, 1.95, sum(ANCHOS), filas, ANCHOS, ENC, nombre=f"Tabla plantas {i + 1}")
fuente(s, "Fuente: " + F_DENUE + " Nombre del establecimiento tal como aparece en el DENUE"
          + (f". {NOTA}." if NOTA else " (incluye centros de distribución y almacenes registrados en esa clase)."))
numero_pagina(s)
s.notes_slide.notes_text_frame.text = (
    "Nombres tal como los registra el DENUE (por eso hay erratas como BALEANCEADOS). "
    + ("Varias son del mismo grupo: Kekén / Grupo Porcícola Mexicano aparece como planta Hunucmá, planta Umán, P C P del Sureste, almacén y laboratorio. "
       if pla.raz_social.fillna("").str.contains("GRUPO PORCICOLA MEXICANO").any()
       else "Esta versión no incluye las plantas de Kekén (Grupo Porcícola Mexicano). ")
    + "Algunas no son fábricas grandes de alimento para cerdo (repostería para mascotas, dieta BARF, silo de maíz): el DENUE las clasifica en la misma actividad. "
    "Razón social: " + "; ".join(f"{r.planta}: {r.raz_social}" for r in orden_pla.itertuples() if isinstance(r.raz_social, str) and r.raz_social))

# ---------------------------------------------------------------------------
# 8. Recomendación
# ---------------------------------------------------------------------------
s = nueva()
titulo(s, f"Recomendación: poner el centro en {mejor.municipio}, {mejor.estado}")
top5 = r50.head(5)
grafica(s, XL_CHART_TYPE.BAR_CLUSTERED, 0.6, 2.3, 7.4, 4.4, list(top5.municipio),
        [("Cerdos a 50 km", [int(v) for v in top5.cerdos])], [CERDO_CLARO], invertir=True, ancho_hueco=45,
        colores_puntos=[CERDO] + [CERDO_CLARO] * 4, nombre="Gráfica top 5 sitios")
texto(s, 0.6, 1.95, 7.4, 0.3, f"Cerdos alcanzables a {RADIO} km: los 5 mejores sitios", size=14, bold=True, color=TENUE, nombre="Subtítulo gráfica")
tarjeta(s, 8.4, 2.3, 4.3, 4.4, nombre="Tarjeta beneficio")
cifra(s, 8.75, 2.6, 3.7, fmt(mejor.cerdos), f"cerdos a {RADIO} km ({mejor.pct:.0f}% de los municipios con 10,000 o más)", size=36)
cifra(s, 8.75, 4.35, 3.7, f"{mejor.poblacion / 1e6:.2f} millones", "de habitantes en centros de población del radio", color=CENTRO, size=28)
texto(s, 8.75, 5.95, 3.7, 0.5, f"Riesgo: {int(mejor.plantas)} plantas competidoras en el radio.", size=14, bold=True, color=OSCURO,
      nombre="Riesgo")
fuente(s, f"Cálculo propio con {F_CA[8:]} Distancias en línea recta (haversine). Verificable con verificar_cifras.py.")
numero_pagina(s, 8)
s.notes_slide.notes_text_frame.text = (
    f"A cuántos beneficia: {fmt(mejor.cerdos)} cerdos dentro de {RADIO} km. Top 5: "
    + "; ".join(f"{r.municipio} {fmt(r.cerdos)} cerdos, {int(r.plantas)} plantas" for r in top5.itertuples())
    + ". Mostrar en vivo en el mapa: todos los estados, 10,000 cerdos, 10,000 habitantes, radio 50 km.")

# ---------------------------------------------------------------------------
# 9. Alternativas descartadas y sensibilidad
# ---------------------------------------------------------------------------
s = nueva()
titulo(s, "Descartamos otras opciones, pero el radio de reparto cambia el sitio")
cats_s = [f"{r} km · {b.municipio}" for r, b in sensibilidad]
grafica(s, XL_CHART_TYPE.COLUMN_CLUSTERED, 0.6, 2.3, 6.6, 4.4, cats_s,
        [("Cerdos alcanzados", [int(b.cerdos) for _, b in sensibilidad])], [CERDO_CLARO],
        colores_puntos=[CERDO_CLARO, CERDO, CERDO_CLARO, CERDO_CLARO], nombre="Gráfica sensibilidad radio")
texto(s, 0.6, 1.95, 6.6, 0.3, "Mejor sitio y cerdos alcanzados según el radio", size=14, bold=True, color=TENUE, nombre="Subtítulo gráfica")
alternativas = [
    (f"{hocaba.municipio}", f"{fmt(hocaba.cerdos)} cerdos y solo {int(hocaba.plantas)} plantas cerca: "
     f"{100 * (1 - hocaba.cerdos / mejor.cerdos):.0f}% menos cerdos que {mejor.municipio}. Plan B si la competencia pesa más."),
    ("Mérida y Umán", f"Ya concentran {plantas_merida_uman} plantas: el mercado está atendido."),
    (f"{fuera_yuc.municipio}, {fuera_yuc.estado}", f"El mejor sitio fuera de Yucatán solo alcanza {fmt(fuera_yuc.cerdos)} cerdos."),
]
y = 2.3
for cab, cuerpo in alternativas:
    tarjeta(s, 7.6, y, 5.1, 1.3, nombre=f"Tarjeta {cab}")
    texto(s, 7.85, y + 0.15, 4.6, 1.05, [[(cab, {"bold": True, "color": OSCURO, "size": 16})], cuerpo],
          size=14, color=TENUE, espacio=3, nombre=f"Texto {cab}")
    y += 1.47
fuente(s, "Cálculo propio con datos del Censo Agropecuario 2022 y el DENUE 11/2026. Municipios con 10,000 cerdos o más.")
numero_pagina(s, 9)
s.notes_slide.notes_text_frame.text = (
    "Sensibilidad: " + "; ".join(
        f"{r} km: {b.municipio} con {fmt(b.cerdos)} cerdos y {int(b.plantas)} planta{'' if int(b.plantas) == 1 else 's'}"
        for r, b in sensibilidad)
    + ". "
    + ("Empates exactos en cerdos y plantas (" + "; ".join(
        f"{r} km: {', '.join(m[:-1])} y {m[-1]}" for r, m in empates.items() if len(m) > 1)
       + "); se muestra el primero en orden alfabético, igual que el mapa. "
       if any(len(m) > 1 for m in empates.values()) else "")
    + f"El radio de {RADIO} km es un supuesto del equipo, no un dato: con un radio menor el sitio se mueve a "
      f"{sensibilidad[0][1].municipio} (menos cerdos, pero casi sin competencia) y con uno mayor a un punto más al centro del estado. "
      "Se puede mostrar en vivo moviendo el control de radio del mapa.")

# ---------------------------------------------------------------------------
# 10. Limitaciones y siguiente paso
# ---------------------------------------------------------------------------
s = nueva(oscuro=True)
titulo(s, "Límites de los datos y lo que pediríamos para decidir mejor", oscuro=True)
limites = [
    ("Ubicación aproximada",
     "Solo Yucatán tiene granjas ubicadas (SEMARNAT); en los demás estados los cerdos están en la cabecera municipal. Pediríamos el padrón de SENASICA."
     if HAY_GRANJAS else
     "No hay datos abiertos de cada granja: los cerdos se ubican en la cabecera de su municipio. Pediríamos el padrón de granjas de SENASICA."),
    ("Granjas integradas", "Las granjas grandes pueden fabricar su propio alimento. Pediríamos cuánto compran a terceros."),
    ("Fechas y distancias", "Censo de 2022, DENUE de 2026 y distancias en línea recta. Pediríamos tiempos reales por carretera."),
]
for i, (cab, cuerpo) in enumerate(limites):
    x = 0.6 + i * 4.1
    tarjeta(s, x, 2.0, 3.8, 3.55, color=RGBColor(0x2C, 0x3A, 0x4B), nombre=f"Tarjeta {cab}")
    texto(s, x + 0.3, 2.3, 3.2, 0.45, cab, size=20, bold=True, color=AMBAR, nombre=f"Encabezado {cab}")
    texto(s, x + 0.3, 2.9, 3.2, 2.5, cuerpo, size=16, color=BLANCO, nombre=f"Texto {cab}")
texto(s, 0.6, 5.85, 12.1, 0.8, [[("Mapa interactivo: ", {"bold": True, "color": AMBAR}),
                                 (f"{MAPA} — cambia estados, cerdos, habitantes, radio, kg de cerdo por habitante"
                                  + (" y tamaño de granja" if HAY_GRANJAS else "") + " para ver otros escenarios.",
                                  {"color": BLANCO})]], size=16, nombre="Mapa")
fuente(s, "Fuentes: INEGI, Censo Agropecuario 2022; Censo de Población 2020 (ITER); ENIGH 2024; DENUE 11/2026"
          + ("; SEMARNAT, granjas porcícolas de Yucatán." if HAY_GRANJAS else "."), oscuro=True)
numero_pagina(s, 10, oscuro=True)
s.notes_slide.notes_text_frame.text = (
    "Cómo cambiarían la conclusión: si las granjas grandes del corredor Maxcanú-Opichén-Muna fabrican su propio alimento, "
    "la demanda real se movería a las granjas medianas y el sitio podría cambiar. Con tiempos por carretera, el radio efectivo sería distinto.")

prs.save(salida)
print(f"Presentación escrita en {salida} ({len(prs.slides)} diapositivas)")
print(f"Recomendación: {mejor.municipio}, {fmt(mejor.cerdos)} cerdos a {RADIO} km ({mejor.pct:.0f}%), {int(mejor.plantas)} plantas")
for a in avisos:
    print("AVISO:", a)
