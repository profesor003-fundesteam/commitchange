"""WattWise: aplicación web local con Streamlit y consultor Witts."""

from __future__ import annotations

import os
import tempfile
from datetime import date, datetime, time
from pathlib import Path

import pandas as pd
import streamlit as st

from wattwise.core import WattWiseError
from wattwise.servicio_web import CASA_FRANCESA, carpeta_local, exportar_bytes, importar_bytes, inicializar_almacen
from wattwise.witts import MODELO_INICIAL, consultar


ESTILOS = """
<style>
  [data-testid="stAppViewContainer"] { background-color: #f5f9f6; }
  [data-testid="stSidebar"] { background-color: #123d35; }
  [data-testid="stSidebar"] * { color: #f0f9f2; }
  [data-testid="stSidebar"] [data-baseweb="select"] * { color: #18362f; }
  [data-testid="stSidebar"] [role="radiogroup"] { gap: .5rem; }
  [data-testid="stSidebar"] hr { border-color: #397467; }
  [data-testid="stMetric"] {
    background: #ffffff; border: 1px solid #deebe3;
    border-radius: 14px; padding: 1rem 1.15rem;
  }
  [data-testid="stMetricValue"] { color: #154b3e; }
  [data-testid="stButton"] button[kind="primaryFormSubmit"],
  [data-testid="stButton"] button[kind="primary"] {
    background: #16825a; border-color: #16825a; color: white;
  }
  [data-testid="stChatMessage"] { border-radius: 13px; }
  .ww-hero { color: #174c3e; font-weight: 750; font-size: 2.05rem;
             letter-spacing: -.035em; margin-bottom: .15rem; }
  .ww-sub { color: #667f74; margin-bottom: 1.3rem; }
  .ww-brand { color: white; font-weight: 750; font-size: 1.75rem;
              letter-spacing: -.04em; line-height: 1.15; }
  .ww-caption { color: #badbd0; font-size: .86rem; margin-top: .35rem; }
</style>
"""


def encabezado(titulo: str, descripcion: str) -> None:
    # Los textos de estos encabezados son constantes definidas por el programa.
    st.markdown(f'<div class="ww-hero">{titulo}</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="ww-sub">{descripcion}</div>', unsafe_allow_html=True)


def aviso_despues(texto: str) -> None:
    st.session_state["ww_aviso"] = texto
    st.rerun()


def obtener_almacen():
    modo = os.environ.get("WATTWISE_MODO_DATOS", "local").strip().lower()
    if modo not in {"local", "sesion"}:
        raise WattWiseError("WATTWISE_MODO_DATOS debe ser 'local' o 'sesion'.")
    if modo == "sesion":
        if "ww_temporal" not in st.session_state:
            st.session_state["ww_temporal"] = tempfile.TemporaryDirectory(prefix="wattwise-sesion-")
        carpeta = Path(st.session_state["ww_temporal"].name)
    else:
        carpeta = carpeta_local()
    return inicializar_almacen(carpeta / "wattwise.sqlite3"), modo


def menu(db, modo):
    with st.sidebar:
        st.markdown('<div class="ww-brand">⚡ WattWise</div>', unsafe_allow_html=True)
        st.markdown('<div class="ww-caption">Tu energía, más clara.</div>', unsafe_allow_html=True)
        st.divider()
        pagina = st.radio("Navegación", ["Mi resumen", "Mis datos", "Mi tarifa", "Witts"], label_visibility="collapsed", key="ww_pagina")
        st.divider()
        conjuntos = db.conjuntos()
        ident = None
        mes = ""
        if conjuntos:
            nombres = {elemento["id"]: elemento["nombre"] for elemento in conjuntos}
            opciones = list(nombres)
            elegido = st.session_state.pop("ww_conjunto_pendiente", None)
            if elegido in opciones:
                st.session_state["ww_conjunto"] = elegido
            elif st.session_state.get("ww_conjunto") not in opciones:
                st.session_state["ww_conjunto"] = opciones[0]
            ident = st.selectbox("Conjunto activo", opciones, format_func=lambda valor: nombres[valor], key="ww_conjunto")
            meses = [""] + db.meses(ident)
            if st.session_state.get("ww_mes", "") not in meses:
                st.session_state["ww_mes"] = ""
            mes = st.selectbox("Período", meses, format_func=lambda valor: valor or "Todos los datos", key="ww_mes")
        else:
            st.info("Crea o importa un conjunto en Mis datos.")
        st.divider()
        if modo == "sesion":
            st.caption("Demostración temporal: los datos duran mientras permanezca esta sesión.")
        else:
            st.caption("Modo personal: los datos se guardan en el equipo que ejecuta la aplicación.")
        st.caption("Witts · tu consultor de energía")
    return pagina, ident, mes


def obtener_resumen(db, ident, mes):
    return db.resumen(ident, mes) if ident is not None else None


def pagina_resumen(db, ident, mes):
    encabezado("Tu energía, de un vistazo", "Comprende tu consumo y descubre qué te dicen tus datos.")
    r = obtener_resumen(db, ident, mes)
    if r is None:
        st.info("Ve a Mis datos para crear un conjunto o importar un archivo CSV.")
        return
    energia, costo, dias, registros = st.columns(4)
    energia.metric("ENERGÍA REGISTRADA", f"{r['energia_kwh']:,.2f} kWh")
    costo.metric("COSTO ESTIMADO", f"{r['costo_variable']} {r['moneda']}" if r["costo_variable"] is not None else "Sin tarifa")
    dias.metric("DÍAS CON DATOS", f"{r['dias_con_datos']:,}")
    registros.metric("REGISTROS", f"{r['mediciones']:,}")
    st.caption("El costo es energía por tarifa fija. No incluye cargos o subsidios fuera de esa tarifa.")
    st.write("")
    with st.container(border=True):
        st.subheader("Consumo por día")
        st.caption("kWh · últimos 31 días con registros del período seleccionado")
        if r["diarios"]:
            datos = pd.DataFrame(r["diarios"][-31:]).rename(columns={"energia": "Energía (kWh)", "fecha": "Fecha"})
            st.bar_chart(datos.set_index("Fecha"), color="#2eaa72", height=260)
        else:
            st.info("Añade o importa registros para ver la gráfica.")
    izquierda, derecha = st.columns([1, 1])
    with izquierda, st.container(border=True):
        st.subheader("Momento de mayor consumo promedio")
        if r["hora_pico"]:
            pico = r["hora_pico"]
            st.metric("Hora con mayor promedio registrado", f"{pico['hora']:02d}:00–{(pico['hora'] + 1) % 24:02d}:00", f"{pico['energia']:.3f} kWh por día con datos")
            st.caption(f"Calculado sobre {pico['dias']} días con registros en esa hora. Horas incompletas pueden afectar el promedio.")
            if r["circuitos_hora_pico_kwh_promedio"]:
                st.write("**Circuitos durante la hora pico**, promedio en kWh:")
                for nombre, valor in r["circuitos_hora_pico_kwh_promedio"].items():
                    st.write(f"{nombre}: {valor:.3f} kWh")
        else:
            st.write("Sin datos horarios suficientes para mostrar un momento pico.")
            st.caption("Los registros diarios no indican a qué hora ocurrió el consumo.")
    with derecha, st.container(border=True):
        st.subheader("¿Qué significa para ti?")
        st.write("Witts puede ayudarte a interpretar tus datos y pensar en qué investigar.")
        st.caption("Selecciona Witts en el menú para conversar sobre el conjunto y período activos.")
        if r["inconsistencias_circuitos"]:
            st.warning(f"Hay {r['inconsistencias_circuitos']:,} registros con diferencias entre la energía total y la suma de circuitos.")
    if r["horas"]:
        with st.container(border=True):
            st.subheader("Perfil por hora")
            st.caption("Energía promedio registrada por día con datos en cada hora; no se completan intervalos faltantes.")
            tabla = pd.DataFrame(r["horas"])
            tabla["Hora"] = tabla["hora"].map(lambda h: f"{h:02d}:00")
            tabla = tabla.rename(columns={"energia": "Energía promedio (kWh)"})
            st.bar_chart(tabla.set_index("Hora")[["Energía promedio (kWh)"]], color="#55bd84", height=220)


def pagina_datos(db, ident, mes):
    encabezado("Tus datos", "Crea conjuntos, registra consumos o importa tus mediciones desde un CSV.")
    izquierda, derecha = st.columns(2)
    with izquierda, st.expander("Crear conjunto", expanded=ident is None):
        with st.form("nuevo_conjunto", clear_on_submit=True):
            nombre = st.text_input("Nombre del conjunto", placeholder="Ejemplo: Mi casa")
            tipo = st.radio("Tipo de registro", ["Diario", "Con fecha y hora"], horizontal=True)
            crear = st.form_submit_button("Crear conjunto", type="primary")
        if crear:
            try:
                nuevo = db.crear_conjunto(nombre, "diario" if tipo == "Diario" else "intervalo")
                st.session_state["ww_conjunto_pendiente"] = nuevo
                aviso_despues("Conjunto creado. Ya puedes añadir registros.")
            except WattWiseError as error:
                st.error(str(error))
    with derecha, st.expander("Importar CSV", expanded=False):
        st.caption("Compatible con fecha/consumo_kwh y con el archivo de la vivienda francesa.")
        with st.form("importar_csv", clear_on_submit=True):
            archivo = st.file_uploader("Archivo CSV en UTF-8", type=["csv"])
            nombre_importacion = st.text_input("Nombre del nuevo conjunto", placeholder="Ejemplo: Casa francesa 2007")
            importar = st.form_submit_button("Importar datos", type="primary")
        if importar:
            try:
                if archivo is None:
                    raise WattWiseError("Selecciona primero un archivo CSV.")
                nombre = nombre_importacion.strip() or Path(archivo.name).stem
                with st.spinner("Importando y validando los datos…"):
                    nuevo, cantidad = importar_bytes(db, archivo.getvalue(), nombre)
                st.session_state["ww_conjunto_pendiente"] = nuevo
                aviso_despues(f"Se importaron {cantidad:,} registros en un conjunto nuevo.")
            except (WattWiseError, OSError) as error:
                st.error(str(error))
    with st.expander("Cargar el ejemplo real del proyecto", expanded=False):
        st.write("Vivienda francesa · mayo de 2007. Es un conjunto histórico; no representa necesariamente tu vivienda actual.")
        st.caption("El archivo procesado del proyecto contiene 44 640 registros y se cargará como conjunto independiente.")
        if st.button("Cargar casa francesa", type="primary"):
            try:
                with st.spinner("Cargando y validando los datos históricos…"):
                    nuevo, cantidad = db.importar_csv(CASA_FRANCESA, "Casa francesa · mayo 2007")
                st.session_state["ww_conjunto_pendiente"] = nuevo
                aviso_despues(f"Se cargaron {cantidad:,} registros históricos de la casa francesa.")
            except (WattWiseError, OSError) as error:
                st.error(str(error))
    if ident is None:
        return
    conjunto = next((elemento for elemento in db.conjuntos() if elemento["id"] == ident), None)
    if conjunto is None:
        st.info("El conjunto ya no existe. Selecciona otro.")
        return
    with st.expander("Añadir un registro", expanded=False):
        st.caption("Introduce la energía consumida en un intervalo que no se superponga con otro.")
        with st.form("anadir_registro", clear_on_submit=True):
            fecha = st.date_input("Fecha", value=date.today())
            hora = st.time_input("Hora de inicio", value=time(12, 0), step=60) if conjunto["tipo"] == "intervalo" else None
            consumo = st.text_input("Consumo de energía (kWh)", placeholder="Ejemplo: 2.5")
            anadir = st.form_submit_button("Guardar registro", type="primary")
        if anadir:
            try:
                if not isinstance(fecha, date):
                    raise WattWiseError("Selecciona una fecha.")
                instante = fecha.isoformat() if hora is None else datetime.combine(fecha, hora).strftime("%Y-%m-%d %H:%M:%S")
                db.agregar(ident, instante, consumo)
                aviso_despues("Registro guardado.")
            except WattWiseError as error:
                st.error(str(error))
    st.subheader("Registros recientes")
    resumen = db.resumen(ident, mes)
    filas = db.filas(ident, mes)
    if filas:
        tabla = pd.DataFrame(filas)
        if conjunto["tipo"] == "diario":
            tabla["fecha"] = tabla["fecha"].str.slice(0, 10)
        tabla = tabla[["fecha", "energia"]].rename(columns={"fecha": "Fecha y hora", "energia": "Energía (kWh)"})
        st.dataframe(tabla, hide_index=True, width="stretch")
        st.caption(f"Mostrando {len(filas)} de {resumen['mediciones']:,} registros del período. La descarga contiene todo el conjunto.")
        st.download_button("Descargar conjunto completo en CSV", data=exportar_bytes(db, ident), file_name="wattwise_datos.csv", mime="text/csv", on_click="ignore")
        with st.expander("Eliminar un registro"):
            opciones = {f["id"]: f"{f['fecha']} · {f['energia']:.6f} kWh" for f in filas}
            fila_id = st.selectbox("Registro", list(opciones), format_func=lambda valor: opciones[valor])
            confirmar = st.checkbox("Confirmo que deseo eliminar este registro", key=f"confirmar_registro_{ident}_{fila_id}")
            if st.button("Eliminar registro", disabled=not confirmar):
                db.eliminar_registro(fila_id, ident)
                aviso_despues("Registro eliminado.")
    else:
        st.info("Este período no tiene registros.")
    with st.expander("Administrar conjunto"):
        st.write("Eliminar el conjunto borra todos sus registros de la base de datos.")
        confirmar = st.checkbox("Confirmo que deseo eliminar el conjunto activo", key=f"confirmar_conjunto_{ident}")
        if st.button("Eliminar conjunto", disabled=not confirmar):
            db.eliminar_conjunto(ident)
            aviso_despues("Conjunto eliminado.")


def pagina_tarifa(db):
    encabezado("Tu tarifa", "Configura el precio que se aplicará al consumo seleccionado.")
    precio, moneda = db.tarifa()
    with st.container(border=True):
        st.subheader("Tarifa fija por energía")
        with st.form("tarifa_formulario"):
            uno, dos = st.columns(2)
            valor = uno.text_input("Precio por kWh", value=precio, placeholder="Ejemplo: 0.18")
            divisa = dos.text_input("Moneda", value=moneda, max_chars=3, help="Código de tres letras, por ejemplo USD o EUR.")
            guardar = st.form_submit_button("Guardar tarifa", type="primary")
        if guardar:
            try:
                db.guardar_tarifa(valor, divisa)
                aviso_despues("Tarifa guardada y aplicada al período seleccionado.")
            except WattWiseError as error:
                st.error(str(error))
        st.caption("El costo es energía × tarifa: no representa necesariamente el total de una factura.")


def pagina_witts(db, ident, mes):
    encabezado("Hola, soy Witts", "Tu consultor de consumo eléctrico, listo para conversar contigo.")
    r = obtener_resumen(db, ident, mes)
    with st.expander("Conexión con Gemini", expanded=False):
        clave = st.text_input("Clave de API de Gemini", value=st.session_state.get("ww_clave", ""), type="password", help="Se conserva solo en la memoria de esta sesión.")
        st.session_state["ww_clave"] = clave
        modelo = st.text_input("Modelo", value=st.session_state.get("ww_modelo", MODELO_INICIAL))
        st.session_state["ww_modelo"] = modelo
        st.caption("También puedes usar GEMINI_API_KEY o GOOGLE_API_KEY como variable de entorno en el servidor.")
        st.caption("Al enviar una pregunta se transmiten a Gemini la pregunta, la conversación reciente y un resumen del conjunto y período activos.")
    if "ww_chat" not in st.session_state:
        st.session_state["ww_chat"] = []
    if "ww_historial_ia" not in st.session_state:
        st.session_state["ww_historial_ia"] = []
    izq, der = st.columns([4, 1])
    izq.caption("Witts usará los datos seleccionados en el menú lateral.")
    if der.button("Nueva conversación"):
        st.session_state["ww_chat"] = []
        st.session_state["ww_historial_ia"] = []
        st.rerun()
    if not st.session_state["ww_chat"]:
        with st.chat_message("assistant"):
            st.write("¡Hola! Puedo ayudarte a comprender tu consumo y las limitaciones de los datos. ¿Qué te gustaría saber?")
    for mensaje in st.session_state["ww_chat"]:
        with st.chat_message(mensaje["rol"]):
            st.write(mensaje["texto"])
            if mensaje.get("contexto"):
                st.caption(mensaje["contexto"])
    pregunta = st.chat_input("Pregúntale a Witts sobre tu consumo", disabled=r is None)
    if r is None:
        st.info("Crea o importa un conjunto para consultar a Witts.")
    if pregunta:
        clave = st.session_state.get("ww_clave", "")
        modelo = st.session_state.get("ww_modelo", MODELO_INICIAL)
        contexto = f"Conjunto: {r['conjunto']} · Período: {r['periodo_seleccionado']}"
        st.session_state["ww_chat"].append({"rol": "user", "texto": pregunta, "contexto": contexto})
        with st.chat_message("user"):
            st.write(pregunta)
            st.caption(contexto)
        with st.chat_message("assistant"):
            try:
                with st.spinner("Witts está pensando…"):
                    respuesta = consultar(pregunta, r, list(st.session_state["ww_historial_ia"]), clave, modelo)
                st.write(respuesta)
                st.session_state["ww_historial_ia"].extend([("user", pregunta), ("model", respuesta)])
            except WattWiseError as error:
                respuesta = str(error)
                st.error(respuesta)
            st.session_state["ww_chat"].append({"rol": "assistant", "texto": respuesta})


def main():
    st.set_page_config(page_title="WattWise", page_icon="⚡", layout="wide", initial_sidebar_state="expanded")
    st.markdown(ESTILOS, unsafe_allow_html=True)
    try:
        db, modo = obtener_almacen()
        pagina, ident, mes = menu(db, modo)
        aviso = st.session_state.pop("ww_aviso", "")
        if aviso:
            st.success(aviso)
        if pagina == "Mi resumen":
            pagina_resumen(db, ident, mes)
        elif pagina == "Mis datos":
            pagina_datos(db, ident, mes)
        elif pagina == "Mi tarifa":
            pagina_tarifa(db)
        else:
            pagina_witts(db, ident, mes)
    except (WattWiseError, OSError) as error:
        st.error(f"No se pudieron abrir o actualizar los datos: {error}")


if __name__ == "__main__":
    main()
