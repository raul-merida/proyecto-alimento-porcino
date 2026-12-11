# Fuentes de datos

Proyecto: ¿Dónde poner un centro de distribución de alimento balanceado para granjas porcícolas en el sureste?
Abarca Campeche (04), Quintana Roo (23), Tabasco (27) y Yucatán (31).

Todos los datos son abiertos y públicos. Ninguno identifica a una persona.

## Entregables (carpeta `entregables/`)

| Archivo | Qué es | Cómo se genera |
|---|---|---|
| `mapa_interactivo.html` | Mapa con controles de estados, mínimo de cerdos (múltiplos de 10,000), mínimo de habitantes (múltiplos de 10,000) y radio de reparto. Se abre con doble clic; necesita internet para el fondo del mapa (Esri) y la librería Leaflet | `generar_mapa.py` |
| `app.py` (en la raíz) | App de Streamlit con el mismo cálculo: controles de estados, cerdos, habitantes y radio; recomendación, cifra clave, mapa, gráficas, fuentes, límites y equipo. Se corre con `streamlit run app.py` | Lee `datos/` |
| `presentacion_centro_distribucion.pptx` | 10 diapositivas con gráficas nativas de PowerPoint y notas del orador con las cifras | `generar_presentacion.py` |

## Archivos limpios (carpeta `datos/`)

### `municipios_cerdos.csv`: 147 municipios

| Columna | Qué es | Fuente |
|---|---|---|
| `cve_ent`, `estado`, `municipio` | Estado y municipio | Censo Agropecuario 2022 |
| `cabecera`, `lat`, `lon` | Cabecera municipal (localidad 0001 del ITER) y sus coordenadas. Es la ubicación aproximada de los cerdos del municipio | INEGI, Censo de Población y Vivienda 2020, ITER |
| `cerdos_total` | Existencias de porcinos (cabezas) | INEGI, Censo Agropecuario 2022, cuadro `ca2022_gan25` |
| `lechones`, `engorda`, `reemplazo`, `desecho`, `sementales`, `hembras_paridas` | Existencias por función zootécnica | Mismo cuadro |
| `unidades_produccion` | Unidades de producción con cría de porcinos (columna C; hasta la versión sin Kekén se leía por error la A, total de unidades agropecuarias) | INEGI, Censo Agropecuario 2022, cuadro `ca2022_gan24` |

- **Fecha:** existencias al 15 de septiembre de 2022.
- **Totales:** Yucatán 1,606,202; Tabasco 96,016; Campeche 72,833; Quintana Roo 17,729. Suman 1,792,780 cerdos.
- **Publicado en:** <https://www.inegi.org.mx/programas/ca/2022/#tabulados>
  - <https://www.inegi.org.mx/contenidos/programas/ca/2022/tabulados/ca2022_gan25.xlsx>
  - <https://www.inegi.org.mx/contenidos/programas/ca/2022/tabulados/ca2022_gan24.xlsx>

### `centros_poblacion.csv`: 69 localidades de 10,000 habitantes o más

| Columna | Qué es | Fuente |
|---|---|---|
| `municipio`, `localidad`, `lat`, `lon`, `poblacion` | Localidad, coordenadas y población total | INEGI, Censo de Población y Vivienda 2020, ITER |
| `gasto_carne_anual_hab`, `gasto_puerco_anual_hab` | Gasto en carne y en carne de puerco por habitante al año, en pesos (promedio del estado) | ENIGH 2024 (ver abajo) |
| `gasto_carne_anual_mdp` | Gasto en carne estimado de la localidad: población × gasto por habitante, en millones de pesos | Cálculo propio |

- **ITER:** <https://www.inegi.org.mx/contenidos/programas/ccpv/2020/datosabiertos/iter/iter_04_cpv2020_csv.zip>. Lo mismo con `iter_23`, `iter_27` e `iter_31`.

### `consumo_carne_estado.csv`: 4 estados

- **Fuente:** INEGI, Encuesta Nacional de Ingresos y Gastos de los Hogares (ENIGH) 2024, tabulados por entidad federativa: <https://www.inegi.org.mx/contenidos/programas/enigh/nc/2024/tabulados/enigh2024_ns_ef_tabulados.xlsx>
- **Cálculo:** gasto trimestral en miles de pesos del cuadro 4.4 (carne de res y ternera, de puerco, de aves y otras carnes) × 1,000 × 4 ÷ población del cuadro 1.1.

| Estado | Carne total ($/hab/año) | Puerco ($/hab/año) |
|---|---|---|
| Campeche | 4,100.85 | 1,069.08 |
| Quintana Roo | 4,125.91 | 1,165.42 |
| Tabasco | 5,484.80 | 634.12 |
| Yucatán | 3,430.22 | 1,414.72 |

### `plantas_alimento.csv`: 27 plantas (la competencia)

| Columna | Qué es |
|---|---|
| `planta` | Nombre del establecimiento tal como aparece en el DENUE (`nom_estab`) |
| `raz_social` | Razón social del DENUE (vacía si no la publica) |
| `codigo_act`, `nombre_act` | SCIAN 311110, Elaboración de alimentos balanceados para animales |
| `personal_ocupado` | Rango de personas que trabajan en la planta |
| `estado`, `municipio`, `localidad`, `lat`, `lon` | Ubicación |
| `fecha_alta` | Mes en que el establecimiento entró al DENUE |

- **Fuente:** INEGI, DENUE versión 11/2026, Industrias manufactureras (sectores 31-33): <https://www.inegi.org.mx/app/descarga/?ti=6> (`denue_00_31-33_csv.zip`).
- **Datos que se quitaron:** dirección, teléfono, correo y página web. El nombre y la razón social se conservan (versión 2) para identificar a la competencia.
- **Por estado:** Yucatán 21 (Mérida 10, Umán 6), Campeche 3, Tabasco 2, Quintana Roo 1.

### `granjas_semarnat.csv`: 113 granjas porcícolas de Yucatán

| Columna | Qué es |
|---|---|
| `clave` | Clave de la granja en la base de SEMARNAT |
| `lat`, `lon`, `municipio` | Ubicación de la granja |
| `naves` | Número de naves (2 sin dato) |
| `capacidad` | Capacidad en cerdos (16 granjas "probables" sin dato: 10 naves o más) |

- **Fuente:** SEMARNAT, base de datos del Dictamen Diagnóstico Ambiental de la Actividad Porcícola en Yucatán: <https://www.gob.mx/cms/uploads/attachment/file/814989/base_datos.pdf>. Tomado de `ventas_alimentos_balanceados/datos/granjas.csv`.
- **Cobertura:** solo Yucatán. No es el padrón de granjas de SENASICA, que no está en datos abiertos.
- **Uso:** capa de granjas del mapa (barra de 0 a 50,000 cerdos, de 5,000 en 5,000) y diapositiva de granjas. Los generadores la usan solo si el archivo está en la carpeta de datos.

### `datos_sin_keken/`

Copia de `datos/` hecha por `quitar_keken.py`: igual en todo, salvo `plantas_alimento.csv`, que no incluye los 6 establecimientos de Kekén (Grupo Porcícola Mexicano).

## Cómo se generan y se verifican

Desde la carpeta del proyecto:

```powershell
.\.venv\Scripts\python.exe preparar_datos.py datos_crudos datos
```

```powershell
.\.venv\Scripts\python.exe generar_mapa.py datos entregables\mapa_interactivo.html
```

```powershell
.\.venv\Scripts\python.exe generar_presentacion.py datos entregables\presentacion_centro_distribucion.pptx
```

Para comprobar cualquier escenario del mapa (estados, mínimo de cerdos, mínimo de habitantes, radio en km):

```powershell
.\.venv\Scripts\python.exe verificar_cifras.py datos "Campeche,Quintana Roo,Tabasco,Yucatán" 10000 10000 50
```

Con esos valores, el mejor sitio es Abalá, Yucatán: 976,801 cerdos a 50 km (63% de los cerdos seleccionados) y 18 plantas en el radio.

## Decisiones de limpieza y de método

- **Dzan/Dzán:** el censo agropecuario escribe "Dzan" y el ITER "Dzán". Se usa "Dzán".
- **Dzitbalché:** se separó de Calkiní en 2019. En el ITER 2020 todavía es una localidad de Calkiní, y de ahí se toman sus coordenadas.
- **Cabecera municipal:** es la localidad 0001 del ITER.
- **Espacios:** se quitaron los espacios de relleno que trae el DENUE en los textos.
- **Distancias:** son en línea recta (fórmula de haversine), no por carretera.
- **Criterio del sitio recomendado:** gana el que alcanza más cerdos dentro del radio. Si hay empate, gana el que tiene menos plantas en el radio y, después, el primero en orden alfabético. El mapa, la presentación y `verificar_cifras.py` usan la misma regla.

## Limitaciones conocidas

- **Ubicación aproximada:** el DENUE no registra granjas de cerdos en estos estados. Por eso los cerdos se ubican en la cabecera de su municipio, no en cada granja.
- **Consumo estatal:** la ENIGH da el gasto en carne por estado, no por localidad. Todas las localidades de un estado tienen el mismo valor por habitante.
- **Fechas distintas:** censo agropecuario de septiembre de 2022, ITER de 2020, ENIGH de 2024 y DENUE de noviembre de 2026.
- **Granjas integradas:** las granjas grandes pueden fabricar su propio alimento y no comprar a terceros.
- **Producción de las plantas:** el DENUE dice cuántas personas trabajan en cada planta, pero no cuánto alimento producen.

## Traspatio (estimación)

Ninguna fuente abierta lista las granjas de traspatio. `generar_presentacion.py --traspatio` las estima así:

- **Unidades de traspatio** = unidades con cría de porcinos del Censo − granjas de SEMARNAT del municipio (solo hay en Yucatán; en los otros 3 estados todas las unidades cuentan como traspatio).
- **Cerdos de traspatio** = cerdos del Censo − capacidad de las granjas de SEMARNAT, **por estado**. Por municipio no cuadra: en 23 municipios de Yucatán la capacidad supera las existencias (capacidad no es existencia y hay granjas registradas en otro municipio).
- En Yucatán el resultado incluye granjas medianas de menos de 1,000 cerdos, que SEMARNAT no registra.
- Nombres corregidos para cruzar con el Censo: `Dzan` → Dzán, `Suma de Hidalgo` → Suma.
