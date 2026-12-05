"""Pruebas de interacción reales de Streamlit sin llamar a Gemini."""

import asyncio
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from wattwise.core import Almacen

PROYECTO = Path(__file__).resolve().parent.parent


class BucleSinRed(asyncio.AbstractEventLoop):
    """Bucle inactivo para AppTest en entornos que bloquean socketpair()."""

    def __init__(self):
        self.cerrado = False

    def close(self):
        self.cerrado = True

    def is_closed(self):
        return self.cerrado

    def is_running(self):
        return False


def por_etiqueta(controles, etiqueta):
    return next(elemento for elemento in controles if elemento.label == etiqueta)


class PruebasInterfaz(unittest.TestCase):
    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.entorno = patch.dict(os.environ, {
            "WATTWISE_DATA_DIR": self.temporal.name,
            "WATTWISE_MODO_DATOS": "local",
        })
        self.entorno.start()
        self.bucle = None
        if os.environ.get("WATTWISE_PRUEBA_SIN_RED") == "1":
            self.bucle = patch.object(asyncio, "new_event_loop", BucleSinRed)
            self.bucle.start()
        self.app = AppTest.from_file(str(PROYECTO / "app.py"), default_timeout=30).run()
        self.sin_errores()

    def tearDown(self):
        if self.bucle:
            self.bucle.stop()
        self.entorno.stop()
        self.temporal.cleanup()

    def sin_errores(self):
        self.assertEqual([e.message for e in self.app.exception], [])

    def navegar(self, pagina):
        self.app.radio(key="ww_pagina").set_value(pagina).run()
        self.sin_errores()

    def test_panel_y_navegacion(self):
        valores = {e.label: e.value for e in self.app.metric}
        self.assertEqual(valores["ENERGÍA REGISTRADA"], "112.46 kWh")
        self.assertEqual(valores["COSTO ESTIMADO"], "Sin tarifa")
        self.assertEqual(valores["REGISTROS"], "14")
        for pagina in ("Mis datos", "Mi tarifa", "Witts", "Mi resumen"):
            self.navegar(pagina)

    def test_crear_conjunto_y_registro(self):
        self.navegar("Mis datos")
        por_etiqueta(self.app.text_input, "Nombre del conjunto").set_value("Mi casa")
        por_etiqueta(self.app.button, "Crear conjunto").click().run()
        self.sin_errores()
        por_etiqueta(self.app.date_input, "Fecha").set_value(date(2026, 12, 3))
        por_etiqueta(self.app.text_input, "Consumo de energía (kWh)").set_value("4.5")
        por_etiqueta(self.app.button, "Guardar registro").click().run()
        self.sin_errores()
        db = Almacen(Path(self.temporal.name) / "wattwise.sqlite3")
        conjunto = next(c for c in db.conjuntos() if c["nombre"] == "Mi casa")
        self.assertEqual(db.resumen(conjunto["id"])["energia_kwh"], 4.5)

    def test_importar_csv_desde_el_navegador(self):
        self.navegar("Mis datos")
        self.app.file_uploader[0].upload(
            "prueba.csv", b"fecha,consumo_kwh\n2026-12-01,2\n2026-12-02,3\n", "text/csv"
        )
        por_etiqueta(self.app.text_input, "Nombre del nuevo conjunto").set_value("Archivo de prueba")
        por_etiqueta(self.app.button, "Importar datos").click().run()
        self.sin_errores()
        db = Almacen(Path(self.temporal.name) / "wattwise.sqlite3")
        conjunto = next(c for c in db.conjuntos() if c["nombre"] == "Archivo de prueba")
        self.assertEqual(db.resumen(conjunto["id"])["energia_kwh"], 5)

    def test_ejemplo_historico_de_la_casa_francesa(self):
        self.navegar("Mis datos")
        por_etiqueta(self.app.button, "Cargar casa francesa").click().run()
        self.sin_errores()
        db = Almacen(Path(self.temporal.name) / "wattwise.sqlite3")
        conjunto = next(c for c in db.conjuntos() if c["nombre"] == "Casa francesa · mayo 2007")
        resumen = db.resumen(conjunto["id"])
        self.assertEqual(resumen["mediciones"], 44640)
        self.assertAlmostEqual(resumen["energia_kwh"], 733.48, places=2)
        self.assertEqual(resumen["inconsistencias_circuitos"], 2)

    def test_tarifa_y_chat_con_respuesta_simulada(self):
        self.navegar("Mi tarifa")
        por_etiqueta(self.app.text_input, "Precio por kWh").set_value("0.18")
        por_etiqueta(self.app.text_input, "Moneda").set_value("USD")
        por_etiqueta(self.app.button, "Guardar tarifa").click().run()
        self.sin_errores()
        self.navegar("Mi resumen")
        valores = {e.label: e.value for e in self.app.metric}
        self.assertEqual(valores["COSTO ESTIMADO"], "20.24 USD")
        self.navegar("Witts")
        por_etiqueta(self.app.text_input, "Clave de API de Gemini").set_value("clave-de-prueba")
        with patch("google.genai.models.Models.generate_content", return_value=SimpleNamespace(text="Respuesta simulada de Witts.")) as consulta:
            self.app.chat_input[0].set_value("Explícame mi consumo").run()
        self.sin_errores()
        self.assertEqual(consulta.call_count, 1)
        self.assertIn('"costo_variable": "20.24"', str(consulta.call_args.kwargs["contents"]))
        self.assertTrue(any("Respuesta simulada de Witts" in e.value for e in self.app.markdown))

    def test_modo_temporal_aísla_los_conjuntos_por_sesion(self):
        with patch.dict(os.environ, {"WATTWISE_MODO_DATOS": "sesion"}):
            primera = AppTest.from_file(str(PROYECTO / "app.py"), default_timeout=30).run()
            primera.radio(key="ww_pagina").set_value("Mis datos").run()
            por_etiqueta(primera.text_input, "Nombre del conjunto").set_value("Solo primera sesión")
            por_etiqueta(primera.button, "Crear conjunto").click().run()
            self.assertEqual([e.message for e in primera.exception], [])
            segunda = AppTest.from_file(str(PROYECTO / "app.py"), default_timeout=30).run()
            self.assertEqual([e.message for e in segunda.exception], [])
            db_primera = Almacen(Path(primera.session_state["ww_temporal"].name) / "wattwise.sqlite3")
            db_segunda = Almacen(Path(segunda.session_state["ww_temporal"].name) / "wattwise.sqlite3")
            self.assertIn("Solo primera sesión", [c["nombre"] for c in db_primera.conjuntos()])
            self.assertNotIn("Solo primera sesión", [c["nombre"] for c in db_segunda.conjuntos()])
            primera.session_state["ww_temporal"].cleanup()
            segunda.session_state["ww_temporal"].cleanup()


if __name__ == "__main__":
    unittest.main()
