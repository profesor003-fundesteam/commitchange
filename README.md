# Commit4Change
# WattWise

> WattWise ayuda a las familias a ver en qué momento usan más electricidad y a elegir un cambio práctico para probar en casa.

Proyecto del equipo **Commint4Change** (Samsung Innovation Campus Panamá). Usa las lecturas de una vivienda
(UCI *Individual Household Electric Power Consumption*) para encontrar la hora de mayor consumo, ver qué
circuito aporta más en esa franja y proponer, con ayuda de Gemini, una acción que la familia pueda probar.
ODS 7: eficiencia energética.

## Estructura

```
wattwise/
├── analisis/            # análisis real de mayo de 2007 (analisis_real.py, CSV, resumen_real.json)
├── data/raw/            # archivo completo de UCI (NO se sube a GitHub; ver data/README.md)
├── data/processed/      # tablas intermedias
├── notebooks/           # esqueleto opcional del cuaderno
├── src/wattwise/
│   ├── config.py        # nombres de grupos, colores, tamaños (un solo lugar)
│   └── plots.py         # las 2 gráficas con el estilo del producto
├── gemini/              # plantilla del resumen enviado a Gemini + respuesta revisada
├── ui/
│   ├── build_from_analysis.py # gráficas en español + números de las pantallas desde analisis/
│   ├── screen_content.json    # textos de las 3 pantallas
│   └── make_screens.py        # genera los PNG de las pantallas
├── outputs/
│   ├── figures/         # fig1_hourly_profile.png, fig2_peak_breakdown.png (finales)
│   └── screens/         # 3 pantallas finales
└── docs/                # documentación del análisis y notas de diseño
```

## Cómo reproducir

```bash
python -m venv .venv && source .venv/bin/activate      # en Windows: .venv\Scripts\activate
pip install -r requirements.txt
# 1. Análisis real (genera gráficas originales y resumen_real.json)
cd analisis && python analisis_real.py && cd ..
# 2. Gráficas en español con el estilo de la interfaz + números de las pantallas
python ui/build_from_analysis.py
# 3. Pantallas finales (1920x1080)
python ui/make_screens.py
```

## Resultados (mayo de 2007, 44 640 mediciones)

- Hora pico: 21:00 a 22:00, con 2.25 kWh en promedio. Fue la hora de mayor consumo del día en 12 de 31 días (38.7 %).
- Durante esa hora: Otros usos del hogar 1.16 kWh (51.7 %), Calentador de agua y aire acondicionado 0.55 kWh (24.6 %), Cocina 0.38 kWh (16.8 %), Lavandería 0.16 kWh (6.9 %).
- Los resultados describen patrones históricos; no permiten atribuir el consumo a un aparato ni prometer un porcentaje de ahorro.

## Datos y licencia

Hébrail, G. y Berard, A. (2006). *Individual Household Electric Power Consumption* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C58K54. Licencia CC BY 4.0: se puede compartir y adaptar con la atribución correspondiente. `analisis/wattwise_mayo_2007.csv` es un subconjunto preparado de ese conjunto, así que debe conservar esta atribución.

## Equipo
Commint4Change, Panamá. Datos: Hébrail y Berard, UCI Machine Learning Repository (vivienda en Sceaux, Francia).

## Interfaz web de WattWise

WattWise cuenta con una interfaz web desarrollada con
Streamlit, que permite visualizar y analizar el consumo
eléctrico de una vivienda.

La aplicación incluye las siguientes secciones:

- Mi resumen: estadísticas y gráficas de consumo.
- Mis datos: carga y consulta de archivos CSV.
- Mi tarifa: estimación de costos eléctricos.
- Witts: asistente de inteligencia artificial con Gemini.

### Ejecutar la interfaz

Desde la carpeta principal del repositorio:

```bash
pip install -r ui/streamlit/requirements.txt
streamlit run ui/streamlit/app.py
```

El código de la aplicación está disponible en `ui/streamlit/`.

### Formato de los archivos CSV

En la sección **Mis datos** es posible importar archivos CSV con datos de
consumo eléctrico. Los archivos deben estar codificados en UTF-8 y pueden
contener registros diarios o registros con fecha y hora.

Ejemplo de registros diarios:

```csv
fecha,consumo_kwh
2026-12-01,8.5
2026-12-02,7.8
2026-12-03,9.2
```

Ejemplo de registros con fecha y hora:

```csv
timestamp,energy_kwh
2026-12-01 08:00:00,0.32
2026-12-01 09:00:00,0.27
2026-12-01 10:00:00,0.41
```

Cada valor debe representar la energía consumida durante el intervalo
correspondiente, expresada en **kWh**. No se deben introducir valores de
potencia en kW ni lecturas acumuladas del medidor como si fueran consumo
por intervalo.

No se pueden mezclar registros diarios y registros con hora en un mismo
conjunto. También es responsabilidad de quien prepara los datos comprobar
que los intervalos no se superpongan.

### Uso de Witts

Para consultar a Witts, abre la sección **Conexión con Gemini** dentro de
la aplicación e introduce una clave válida de la API de Gemini. También
puedes configurar la clave mediante las variables de entorno
`GEMINI_API_KEY` o `GOOGLE_API_KEY`.

Al enviar una consulta, se comparten con Gemini la pregunta, la conversación
reciente y un resumen del conjunto seleccionado, que puede incluir hasta
45 días de consumo diario. El archivo CSV completo no se envía.

La clave no debe incluirse en el código ni subirse al repositorio. Las
funciones de análisis y visualización pueden utilizarse sin Gemini.

### Almacenamiento de los datos

Por defecto, la aplicación guarda los datos en una base SQLite en el equipo
que ejecuta Streamlit. Si se publica en un servidor, las sesiones que usen
el modo predeterminado compartirán esa base.

Para una demostración con datos temporales separados por sesión, configura
la variable `WATTWISE_MODO_DATOS` como `sesion` antes de iniciar la
aplicación. Por ejemplo, desde PowerShell y desde la carpeta principal del
repositorio:

```powershell
$env:WATTWISE_MODO_DATOS = "sesion"
streamlit run ui/streamlit/app.py
```

En este modo, los datos pueden perderse al terminar o reiniciar la sesión.
Para conservarlos, utiliza la opción de descarga CSV en **Mis datos**.

## Viviendas analizadas

El proyecto utiliza tres conjuntos de datos reales:

| Vivienda | Período | Registros |
|---|---|---:|
| Francia | Mayo de 2007 | 44,640 |
| Alemania Residential 2 | Mayo de 2015 | 2,976 |
| Alemania Residential 5 | Enero de 2017 | 2,976 |

Las viviendas permiten evaluar el análisis con diferentes
frecuencias de medición y categorías de consumo.
La integración completa de los tres casos en la interfaz
se encuentra en desarrollo.

