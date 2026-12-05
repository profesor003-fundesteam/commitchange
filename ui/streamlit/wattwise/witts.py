"""Consultor Witts. Los números se calculan localmente; Gemini los interpreta."""

from __future__ import annotations

import json
import os

from .core import WattWiseError

MODELO_INICIAL = "gemini-flash-latest"

INSTRUCCIONES = """Eres Witts, el consultor de consumo eléctrico de WattWise.
Responde en español claro, amable y preciso. Trabaja con el RESUMEN ACTUAL
incluido en el último mensaje, que tiene prioridad sobre cifras anteriores.
No inventes medidas, aparatos, horas, hábitos, tarifas, precios por horario,
porcentajes de ahorro ni causas que no estén en los datos. Diferencia hipótesis
de mediciones y explica cuando no se pueda saber algo. Energía (kWh) no es
potencia (kW). El costo mostrado es solo energía por una tarifa fija y no una
factura completa. No prometas ahorros. Si se pregunta por recomendaciones,
ofrece comprobaciones concretas y proporcionadas a lo que sí se midió.
Los promedios horarios consideran solo días con registros en cada hora y pueden
estar sesgados por horas incompletas. Los datos históricos o de ejemplo no son
necesariamente del hogar del usuario. Si falta una tarifa, no estimes un costo.
"""


def resumen_para_witts(resumen: dict) -> dict:
    datos = dict(resumen)
    diarios = datos.pop("diarios", [])
    datos["ultimos_dias"] = diarios[-45:]
    datos["dias_grafica_enviados"] = len(datos["ultimos_dias"])
    return datos


def construir_contenido(historial: list[tuple[str, str]], pregunta: str, resumen: dict):
    contenidos = []
    for rol, texto in historial[-12:]:
        if rol in ("user", "model"):
            contenidos.append({"role": rol, "parts": [{"text": texto}]})
    contexto = json.dumps(resumen_para_witts(resumen), ensure_ascii=False, indent=2, allow_nan=False)
    contenidos.append({"role": "user", "parts": [{"text": f"RESUMEN ACTUAL DE WATTWISE:\n{contexto}\n\nPREGUNTA DEL USUARIO:\n{pregunta}"}]})
    return contenidos


def consultar(pregunta: str, resumen: dict, historial: list[tuple[str, str]], clave: str = "", modelo: str = MODELO_INICIAL) -> str:
    clave = clave.strip() or os.environ.get("GEMINI_API_KEY", "").strip() or os.environ.get("GOOGLE_API_KEY", "").strip()
    if not clave:
        raise WattWiseError("Escribe tu clave de Gemini o configura GEMINI_API_KEY antes de consultar a Witts.")
    if not modelo.strip():
        raise WattWiseError("Escribe el nombre de un modelo de Gemini.")
    try:
        from google import genai
    except ImportError:
        raise WattWiseError("Falta instalar google-genai. Ejecuta: python -m pip install -r requirements.txt") from None
    try:
        cliente = genai.Client(api_key=clave, http_options={"timeout": 45000})
        try:
            respuesta = cliente.models.generate_content(
                model=modelo.strip(), contents=construir_contenido(historial, pregunta, resumen),
                config={"system_instruction": INSTRUCCIONES},
            )
            texto = (respuesta.text or "").strip()
        finally:
            cerrar = getattr(cliente, "close", None)
            if cerrar:
                cerrar()
    except Exception as exc:
        codigo = getattr(exc, "code", None) or getattr(getattr(exc, "response", None), "status_code", None)
        pistas = {
            400: "Revisa la clave y los parámetros de la solicitud.",
            401: "Revisa tu clave de Gemini.",
            403: "Revisa los permisos del proyecto y la clave en Google AI Studio.",
            404: "El modelo no está disponible para esa cuenta; prueba otro nombre.",
            429: "Se alcanzó un límite de cuota. Revisa la cuota y la facturación.",
            500: "El servicio tuvo un problema. Inténtalo más tarde.",
            503: "El servicio está temporalmente ocupado. Inténtalo más tarde o cambia de modelo.",
            504: "El servicio tardó demasiado. Inténtalo más tarde.",
        }
        try:
            codigo = int(codigo)
        except (TypeError, ValueError):
            codigo = None
        pista = pistas.get(codigo, "Revisa Internet, la clave, el modelo y vuelve a intentarlo.")
        raise WattWiseError(f"No pude conectar con Gemini{f' (código {codigo})' if codigo else ''}. {pista}") from None
    if not texto:
        raise WattWiseError("Gemini no devolvió una respuesta de texto. Inténtalo de nuevo.")
    return texto
