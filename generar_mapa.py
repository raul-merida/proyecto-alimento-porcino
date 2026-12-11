"""Genera el mapa interactivo descargable (un solo archivo HTML) a partir de datos/.

Uso:
    python generar_mapa.py <carpeta datos> <archivo html de salida>

El HTML usa Leaflet y el mapa base de OpenStreetMap, así que necesita
internet para dibujar el fondo del mapa; los datos van incluidos en el archivo.
"""

import json
import sys
from pathlib import Path

import pandas as pd

datos = Path(sys.argv[1])
salida = Path(sys.argv[2])
salida.parent.mkdir(parents=True, exist_ok=True)

municipios = pd.read_csv(datos / "municipios_cerdos.csv", dtype={"cve_ent": str})
centros = pd.read_csv(datos / "centros_poblacion.csv", dtype={"cve_ent": str})
plantas = pd.read_csv(datos / "plantas_alimento.csv", dtype={"cve_ent": str})
consumo = pd.read_csv(datos / "consumo_carne_estado.csv", dtype={"cve_ent": str})

paquete = {
    "municipios": municipios[["estado", "municipio", "cabecera", "lat", "lon", "cerdos_total", "engorda",
                              "hembras_paridas", "unidades_produccion"]].to_dict("records"),
    "centros": centros[["estado", "municipio", "localidad", "lat", "lon", "poblacion",
                        "gasto_carne_anual_hab", "gasto_puerco_anual_hab", "gasto_carne_anual_mdp"]].to_dict("records"),
    "plantas": plantas[["planta", "estado", "municipio", "localidad", "lat", "lon", "personal_ocupado",
                        "fecha_alta"]].to_dict("records"),
    "consumo": consumo.to_dict("records"),
}

PLANTILLA = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>¿Dónde poner un centro de distribución de alimento balanceado en el sureste?</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
  :root {
    --tinta: #1d2433; --suave: #5b6476; --borde: #d9dde5; --fondo: #f6f7f9;
    --cerdos: #c2410c; --centros: #7c3aed; --plantas: #0f766e; --sitio: #111827;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; height: 100%; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; color: var(--tinta); }
  .app { display: grid; grid-template-columns: 360px 1fr; height: 100vh; }
  aside { overflow-y: auto; padding: 18px 18px 24px; background: var(--fondo); border-right: 1px solid var(--borde); }
  h1 { font-size: 1.15rem; line-height: 1.3; margin: 0 0 4px; }
  .sub { color: var(--suave); font-size: .85rem; margin: 0 0 16px; }
  h2 { font-size: .8rem; text-transform: uppercase; letter-spacing: .05em; color: var(--suave); margin: 18px 0 8px; }
  .control { background: #fff; border: 1px solid var(--borde); border-radius: 10px; padding: 12px; margin-bottom: 10px; }
  .control label.titulo { display: flex; justify-content: space-between; font-weight: 600; font-size: .9rem; margin-bottom: 8px; }
  .control label.titulo output { font-variant-numeric: tabular-nums; color: var(--cerdos); }
  input[type=range] { width: 100%; accent-color: #1d4ed8; }
  .marcas { display: flex; justify-content: space-between; color: var(--suave); font-size: .72rem; }
  .estados { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .switch { display: flex; align-items: center; gap: 8px; font-size: .88rem; cursor: pointer; user-select: none; }
  .switch input { position: absolute; opacity: 0; width: 1px; height: 1px; }
  .pista { width: 36px; height: 20px; border-radius: 999px; background: #c7ccd6; position: relative; transition: background .15s; flex: none; }
  .pista::after { content: ""; position: absolute; top: 2px; left: 2px; width: 16px; height: 16px; border-radius: 50%; background: #fff; transition: transform .15s; box-shadow: 0 1px 2px rgba(0,0,0,.25); }
  .switch input:checked + .pista { background: #1d4ed8; }
  .switch input:checked + .pista::after { transform: translateX(16px); }
  .switch input:focus-visible + .pista { outline: 2px solid #1d4ed8; outline-offset: 2px; }
  .kpis { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .kpi { background: #fff; border: 1px solid var(--borde); border-radius: 10px; padding: 10px; }
  .kpi .v { font-size: 1.15rem; font-weight: 700; font-variant-numeric: tabular-nums; }
  .kpi .e { font-size: .75rem; color: var(--suave); }
  .recomendacion { background: #111827; color: #fff; border-radius: 10px; padding: 12px; margin-top: 10px; font-size: .9rem; line-height: 1.4; }
  .recomendacion b { color: #fde68a; }
  .leyenda div { display: flex; align-items: center; gap: 8px; font-size: .82rem; margin: 4px 0; }
  .punto { width: 12px; height: 12px; border-radius: 50%; flex: none; }
  .fuentes { font-size: .72rem; color: var(--suave); line-height: 1.45; margin-top: 16px; }
  #mapa { height: 100%; }
  .estrella { font-size: 26px; line-height: 26px; text-align: center; color: #111827; text-shadow: 0 0 3px #fff, 0 0 6px #fff; }
  table.consumo { width: 100%; border-collapse: collapse; font-size: .78rem; }
  table.consumo td, table.consumo th { padding: 3px 4px; text-align: right; border-bottom: 1px solid var(--borde); }
  table.consumo td:first-child, table.consumo th:first-child { text-align: left; }
  @media (max-width: 800px) { .app { grid-template-columns: 1fr; grid-template-rows: auto 70vh; height: auto; } }
</style>
</head>
<body>
<div class="app">
<aside>
  <h1>¿Dónde poner un centro de distribución de alimento balanceado en el sureste?</h1>
  <p class="sub">Cerdos por municipio, centros de población y plantas de alimento en Campeche, Quintana Roo, Tabasco y Yucatán.</p>

  <h2>Controles</h2>
  <div class="control">
    <label class="titulo">Estados</label>
    <div class="estados" id="estados"></div>
  </div>
  <div class="control">
    <label class="titulo" for="minCerdos">Granjas: municipios con al menos <output id="vCerdos"></output></label>
    <input type="range" id="minCerdos" min="0" step="10000">
    <div class="marcas"><span>0</span><span id="maxCerdosTxt"></span></div>
  </div>
  <div class="control">
    <label class="titulo" for="minPob">Centros de población con al menos <output id="vPob"></output></label>
    <input type="range" id="minPob" min="10000" step="10000">
    <div class="marcas"><span>10,000 hab.</span><span id="maxPobTxt"></span></div>
  </div>
  <div class="control">
    <label class="titulo" for="radio">Radio de reparto del centro <output id="vRadio"></output></label>
    <input type="range" id="radio" min="10" max="150" step="10" value="50">
    <div class="marcas"><span>10 km</span><span>150 km</span></div>
  </div>

  <h2>Números clave de la selección</h2>
  <div class="kpis">
    <div class="kpi"><div class="v" id="kCerdos"></div><div class="e">cerdos en municipios seleccionados</div></div>
    <div class="kpi"><div class="v" id="kMun"></div><div class="e">municipios con granjas seleccionados</div></div>
    <div class="kpi"><div class="v" id="kPob"></div><div class="e">habitantes en centros de población</div></div>
    <div class="kpi"><div class="v" id="kPlantas"></div><div class="e">plantas de alimento (competencia)</div></div>
  </div>
  <div class="recomendacion" id="recomendacion"></div>

  <h2>Leyenda</h2>
  <div class="leyenda">
    <div><span class="punto" style="background:var(--cerdos)"></span>Cerdos por municipio (tamaño = número de cerdos)</div>
    <div><span class="punto" style="background:var(--centros)"></span>Centro de población (tamaño = habitantes; tono = gasto en carne por habitante del estado)</div>
    <div><span class="punto" style="background:var(--plantas); border-radius:2px"></span>Planta de alimento balanceado</div>
    <div><span class="estrella" style="font-size:16px;line-height:16px">★</span>Sitio sugerido y su radio de reparto</div>
  </div>

  <h2>Gasto en carne por habitante al año</h2>
  <table class="consumo" id="tablaConsumo"></table>

  <div class="fuentes">
    <b>Fuentes:</b> INEGI, Censo Agropecuario 2022 (existencias de porcinos y unidades de producción por municipio, al 15 de septiembre de 2022);
    INEGI, Censo de Población y Vivienda 2020, ITER (población y coordenadas de localidades);
    INEGI, ENIGH 2024, tabulados por entidad federativa, cuadros 1.1 y 4.4 (gasto en carnes de los hogares);
    INEGI, DENUE 11/2026, SCIAN 311110 (plantas de alimento balanceado).<br>
    <b>Límites:</b> los cerdos se ubican en la cabecera de su municipio porque no hay datos abiertos de cada granja;
    el gasto en carne es un promedio estatal (todas las localidades de un estado tienen el mismo valor);
    las distancias son en línea recta.
  </div>
</aside>
<div id="mapa" role="region" aria-label="Mapa del sureste con cerdos por municipio, centros de población y plantas de alimento"></div>
</div>

<script>
const DATOS = __DATOS__;
const fmt = n => Math.round(n).toLocaleString("es-MX");
const ESTADOS = ["Campeche", "Quintana Roo", "Tabasco", "Yucatán"];

const mapa = L.map("mapa", { preferCanvas: true }).setView([19.6, -90.0], 7);
// Fondo de Esri: funciona aunque el archivo se abra con doble clic (file://).
// OpenStreetMap bloquea esas peticiones porque llegan sin sitio de origen; queda como respaldo.
const fondoEsri = L.tileLayer(
  "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}", {
  attribution: "Fondo: Esri, HERE, Garmin, &copy; colaboradores de OpenStreetMap",
  maxZoom: 18,
}).addTo(mapa);
let erroresFondo = 0;
fondoEsri.on("tileerror", () => {
  if (++erroresFondo === 5 && location.protocol !== "file:") {
    mapa.removeLayer(fondoEsri);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
      maxZoom: 18,
    }).addTo(mapa);
  }
});
mapa.fitBounds(L.latLngBounds([...DATOS.municipios, ...DATOS.centros].map(p => [p.lat, p.lon])), { padding: [20, 20] });

const capaMunicipios = L.layerGroup().addTo(mapa);
const capaCentros = L.layerGroup().addTo(mapa);
const capaPlantas = L.layerGroup().addTo(mapa);
const capaSitio = L.layerGroup().addTo(mapa);

// Controles de estado (interruptores deslizables)
const cajaEstados = document.getElementById("estados");
ESTADOS.forEach(e => {
  const id = "e_" + e.replace(/\W/g, "");
  cajaEstados.insertAdjacentHTML("beforeend",
    `<label class="switch" for="${id}"><input type="checkbox" id="${id}" value="${e}" checked><span class="pista"></span>${e}</label>`);
});

const maxCerdos = Math.ceil(Math.max(...DATOS.municipios.map(m => m.cerdos_total)) / 10000) * 10000;
const maxPob = Math.ceil(Math.max(...DATOS.centros.map(c => c.poblacion)) / 10000) * 10000;
const sCerdos = document.getElementById("minCerdos");
const sPob = document.getElementById("minPob");
const sRadio = document.getElementById("radio");
sCerdos.max = maxCerdos; sCerdos.value = 10000;
sPob.max = maxPob; sPob.value = 10000;
document.getElementById("maxCerdosTxt").textContent = fmt(maxCerdos);
document.getElementById("maxPobTxt").textContent = fmt(maxPob) + " hab.";

// Tono de los centros según el gasto en carne por habitante de su estado
const gastos = DATOS.consumo.map(c => c.gasto_carne_anual_hab);
const gMin = Math.min(...gastos), gMax = Math.max(...gastos);
const tono = g => {
  const t = gMax === gMin ? 1 : (g - gMin) / (gMax - gMin);
  const claro = [221, 214, 254], oscuro = [76, 29, 149];
  const c = claro.map((v, i) => Math.round(v + (oscuro[i] - v) * t));
  return `rgb(${c.join(",")})`;
};

// Tabla de consumo por estado
document.getElementById("tablaConsumo").innerHTML =
  "<tr><th>Estado</th><th>Carne total</th><th>Puerco</th></tr>" +
  [...DATOS.consumo].sort((a, b) => b.gasto_carne_anual_hab - a.gasto_carne_anual_hab).map(c =>
    `<tr><td><span class="punto" style="display:inline-block;background:${tono(c.gasto_carne_anual_hab)};margin-right:4px"></span>${c.estado}</td>` +
    `<td>$${fmt(c.gasto_carne_anual_hab)}</td><td>$${fmt(c.gasto_puerco_anual_hab)}</td></tr>`).join("");

function km(a, b) {
  const r = Math.PI / 180, R = 6371;
  const dLat = (b.lat - a.lat) * r, dLon = (b.lon - a.lon) * r;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}

function actualizar() {
  const activos = new Set([...cajaEstados.querySelectorAll("input:checked")].map(i => i.value));
  const minC = +sCerdos.value, minP = +sPob.value, radio = +sRadio.value;
  document.getElementById("vCerdos").textContent = fmt(minC) + " cerdos";
  document.getElementById("vPob").textContent = fmt(minP) + " hab.";
  document.getElementById("vRadio").textContent = radio + " km";

  const mun = DATOS.municipios.filter(m => activos.has(m.estado) && m.cerdos_total >= minC);
  const cen = DATOS.centros.filter(c => activos.has(c.estado) && c.poblacion >= minP);
  const pla = DATOS.plantas.filter(p => activos.has(p.estado));

  capaMunicipios.clearLayers(); capaCentros.clearLayers(); capaPlantas.clearLayers(); capaSitio.clearLayers();

  mun.forEach(m => L.circleMarker([m.lat, m.lon], {
    radius: 4 + Math.sqrt(m.cerdos_total) / 30, color: "#7c2d12", weight: 1, fillColor: "#c2410c", fillOpacity: .55,
  }).bindPopup(`<b>${m.municipio}, ${m.estado}</b><br>${fmt(m.cerdos_total)} cerdos<br>${fmt(m.engorda)} en engorda · ${fmt(m.hembras_paridas)} hembras paridas<br>${fmt(m.unidades_produccion)} unidades de producción<br><small>Ubicado en la cabecera: ${m.cabecera}</small>`).addTo(capaMunicipios));

  cen.forEach(c => L.circleMarker([c.lat, c.lon], {
    radius: 3 + Math.sqrt(c.poblacion) / 90, color: "#4c1d95", weight: 1, fillColor: tono(c.gasto_carne_anual_hab), fillOpacity: .85,
  }).bindPopup(`<b>${c.localidad}</b> (${c.municipio}, ${c.estado})<br>${fmt(c.poblacion)} habitantes<br>Gasto en carne: $${fmt(c.gasto_carne_anual_hab)} por habitante al año (puerco: $${fmt(c.gasto_puerco_anual_hab)})<br>Gasto total estimado en carne: $${c.gasto_carne_anual_mdp.toLocaleString("es-MX")} millones al año`).addTo(capaCentros));

  pla.forEach(p => L.marker([p.lat, p.lon], {
    icon: L.divIcon({ className: "", html: '<div style="width:11px;height:11px;background:#0f766e;border:1.5px solid #fff;box-shadow:0 0 0 1px #0f766e"></div>', iconSize: [11, 11] }),
  }).bindPopup(`<b>${p.planta}</b> · alimento balanceado<br>${p.localidad}, ${p.municipio}, ${p.estado}<br>${p.personal_ocupado}<br><small>En el DENUE desde ${p.fecha_alta}</small>`).addTo(capaPlantas));

  // Sitio sugerido: la cabecera seleccionada que alcanza más cerdos dentro del radio
  let mejor = null;
  mun.forEach(s => {
    const cerdos = mun.reduce((t, m) => t + (km(s, m) <= radio ? m.cerdos_total : 0), 0);
    const competencia = pla.filter(p => km(s, p) <= radio).length;
    // Desempate: más cerdos, luego menos plantas, luego orden alfabético.
    if (!mejor || cerdos > mejor.cerdos || (cerdos === mejor.cerdos && (competencia < mejor.competencia ||
        (competencia === mejor.competencia && s.municipio.localeCompare(mejor.sitio.municipio, "es") < 0)))) {
      mejor = { sitio: s, cerdos, competencia };
    }
  });

  const totCerdos = mun.reduce((t, m) => t + m.cerdos_total, 0);
  document.getElementById("kCerdos").textContent = fmt(totCerdos);
  document.getElementById("kMun").textContent = fmt(mun.length);
  document.getElementById("kPob").textContent = fmt(cen.reduce((t, c) => t + c.poblacion, 0));
  document.getElementById("kPlantas").textContent = fmt(pla.length);

  const rec = document.getElementById("recomendacion");
  if (mejor) {
    const s = mejor.sitio;
    const pobRadio = cen.filter(c => km(s, c) <= radio).reduce((t, c) => t + c.poblacion, 0);
    const pct = totCerdos ? Math.round(100 * mejor.cerdos / totCerdos) : 0;
    rec.innerHTML = `<b>Recomendación:</b> poner el centro de distribución en <b>${s.municipio}, ${s.estado}</b>. ` +
      `A ${radio} km alcanza <b>${fmt(mejor.cerdos)} cerdos</b> (${pct}% de la selección), ` +
      `${fmt(pobRadio)} habitantes en centros de población y compite con ${mejor.competencia} planta${mejor.competencia === 1 ? "" : "s"} de alimento.`;
    L.circle([s.lat, s.lon], { radius: radio * 1000, color: "#111827", weight: 1.5, dashArray: "6 6", fill: false }).addTo(capaSitio);
    L.marker([s.lat, s.lon], { icon: L.divIcon({ className: "estrella", html: "★", iconSize: [26, 26] }), zIndexOffset: 1000 })
      .bindPopup(`<b>Sitio sugerido:</b> ${s.municipio} (${s.cabecera})<br>${fmt(mejor.cerdos)} cerdos a ${radio} km`).addTo(capaSitio);
  } else {
    rec.innerHTML = "No hay municipios que cumplan los filtros. Baja el mínimo de cerdos o activa más estados.";
  }
}

[sCerdos, sPob, sRadio].forEach(s => s.addEventListener("input", actualizar));
cajaEstados.addEventListener("change", actualizar);
actualizar();
</script>
</body>
</html>
"""

html = PLANTILLA.replace("__DATOS__", json.dumps(paquete, ensure_ascii=False))
salida.write_text(html, encoding="utf-8")
print(f"Mapa escrito en {salida} ({salida.stat().st_size / 1024:.0f} KB)")
print(f"{len(paquete['municipios'])} municipios, {len(paquete['centros'])} centros, {len(paquete['plantas'])} plantas")
