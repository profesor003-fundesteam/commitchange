# WattWise Web + Witts

WattWise Web es una aplicación en Python y Streamlit que se abre en el navegador. Conserva el análisis y el consultor Gemini de la versión de escritorio, con pantallas para datos, tarifa, gráficas y conversación.

Esta es una **aplicación local para un usuario**. Al iniciarla se abre en `http://localhost:8501` u otra dirección indicada en la terminal. Una dirección `localhost` no es un enlace público.

## Iniciar en Windows

1. Descomprime el ZIP en una carpeta y abre esa carpeta. `app.py`, `requirements.txt` y los archivos `.bat` deben estar al mismo nivel.
2. Abre `Instalar_WattWise_Web.bat` y espera a que termine. Necesitas conexión a Internet para esta instalación. Si encuentra el entorno creado para la versión anterior en `Downloads\WattWise_Interfaz\.venv`, lo utiliza; si no, crea un entorno `.venv` en esta carpeta.
3. Abre `Iniciar_WattWise_Web.bat`. Mantén abierta la ventana de comandos mientras usas WattWise. Para detenerlo, vuelve a esa ventana y pulsa `Ctrl+C` o ciérrala.

Python 3.11 o posterior y el instalador `py` deben estar disponibles para crear un entorno nuevo. Si ya tienes otro entorno de Python, puedes usarlo con las instrucciones siguientes.

### Desde Visual Studio Code o la terminal

Abre la carpeta que contiene `app.py` y ejecuta estas instrucciones. Funcionan desde CMD y PowerShell en Windows:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

Para usar el entorno anterior desde CMD, en lugar de crear otro:

```bat
"%USERPROFILE%\Downloads\WattWise_Interfaz\.venv\Scripts\python.exe" -m pip install -r requirements.txt
"%USERPROFILE%\Downloads\WattWise_Interfaz\.venv\Scripts\python.exe" -m streamlit run app.py --server.address 127.0.0.1
```

En PowerShell usa `& "$env:USERPROFILE\Downloads\WattWise_Interfaz\.venv\Scripts\python.exe"` en lugar de la ruta entre comillas anterior.

## Usar la aplicación

- En el menú lateral selecciona `Mi resumen`, `Mis datos`, `Mi tarifa` o `Witts`, el conjunto activo y el período.
- En **Mis datos** puedes crear conjuntos diarios o con fecha y hora, añadir registros, importar un CSV, descargarlo o eliminar registros.
- En **Mi tarifa** introduce el precio por kWh y la moneda. El costo es energía × precio; no incluye cargos que no estén incorporados en ese precio.
- En **Witts** abre `Conexión con Gemini`, introduce tu clave y envía una pregunta. Puedes utilizar también la variable de entorno `GEMINI_API_KEY` o `GOOGLE_API_KEY`.

Al hacer una pregunta, se envían a Gemini la pregunta, la conversación reciente y un resumen del conjunto y período activos. Ese resumen incluye nombre del conjunto, fechas, tarifa y estadísticas, además de hasta 45 días de consumos diarios. El CSV completo no se envía. El modelo inicial es `gemini-flash-latest`, que puedes modificar en la aplicación. El servicio requiere conexión, acceso al modelo y cuota disponible.

La clave escrita en el navegador y la conversación solo se conservan en la memoria de esa sesión; no se guardan en la base de datos. Usa una clave propia y no la subas a GitHub.

## Dónde se guardan los datos

Por defecto, en Windows la aplicación usa `%LOCALAPPDATA%\WattWise\wattwise.sqlite3`, la misma ubicación que la versión de escritorio. Si ya la usaste con el mismo usuario de Windows, deberían aparecer tus conjuntos y tu tarifa. La base pertenece al equipo que ejecuta el servidor; en una aplicación remota sería el servidor, no el dispositivo de cada visitante.

Cuando la base está vacía por primera vez, se carga un ejemplo **ficticio**. Puedes eliminarlo. También se incluye el archivo procesado `wattwise_mayo_2007.csv`: para usarlo abre Mis datos y pulsa `Cargar casa francesa`. Se creará un conjunto independiente con las mediciones históricas de mayo de 2007.

El ejemplo de Francia es una adaptación ya procesada para el proyecto a partir de Hebrail, G. y Berard, A. (2006), *Individual Household Electric Power Consumption*, UCI Machine Learning Repository, [doi:10.24432/C58K54](https://doi.org/10.24432/C58K54). El conjunto original se distribuye bajo [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); este archivo selecciona mayo de 2007 y contiene columnas de energía y circuitos procesadas para WattWise. Los datos describen una vivienda francesa de ese período, no necesariamente la vivienda de quien usa el programa.

Para usar otra carpeta de datos local, configura `WATTWISE_DATA_DIR` antes de ejecutar la aplicación.

## Archivos CSV

Los valores son **energía consumida por intervalo en kWh**, no potencia en kW ni lecturas acumuladas del medidor. Los intervalos no deben superponerse. Se admiten archivos UTF-8 separados por coma, punto y coma o tabulación.

Para registros diarios:

```csv
fecha,consumo_kwh
2026-12-01,8.5
2026-12-02,7.8
```

Para registros con hora:

```csv
timestamp,energy_kwh
2026-12-01 08:00:00,0.32
2026-12-01 09:00:00,0.27
```

No mezcles fechas diarias y fechas con hora en el mismo conjunto. Se reconoce el formato procesado de la vivienda francesa, incluidas las cuatro columnas opcionales `kitchen_kwh`, `laundry_kwh`, `water_ac_kwh` y `other_kwh`. Si se incluye alguna columna de circuitos, deben incluirse las cuatro; las cuatro pueden quedar vacías en filas sin desglose.

La tabla muestra hasta los 400 registros más recientes del período; la descarga contiene el conjunto completo. El promedio horario usa los días que tienen datos en cada hora; intervalos incompletos pueden afectarlo.

## Compartir una demostración

Este paquete no incluye cuentas de usuario ni aislamiento para un despliegue público persistente. Para una demostración temporal se puede ejecutar con `WATTWISE_MODO_DATOS=sesion`: cada sesión inicia con una base temporal separada y sus datos se pierden al terminar la sesión. Por ejemplo, en PowerShell:

```powershell
$env:WATTWISE_MODO_DATOS = "sesion"
.\.venv\Scripts\python.exe -m streamlit run app.py
```

En CMD usa `set WATTWISE_MODO_DATOS=sesion` en vez de la primera línea. Para una aplicación pública con datos duraderos por persona se necesitan autenticación y un almacenamiento apropiado; la base SQLite local no garantiza persistencia en Streamlit Community Cloud.

## Pruebas

Desde la carpeta del proyecto:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

La aplicación usa Streamlit para la interfaz; `wattwise/core.py` mantiene la validación y cálculos; `wattwise/servicio_web.py` adapta los archivos cargados desde el navegador; y `wattwise/witts.py` prepara las consultas a Gemini.
