import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from wattwise.core import Almacen, WattWiseError, convertir_fecha, numero
from wattwise.witts import construir_contenido, consultar


class PruebasWattWise(unittest.TestCase):
    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.ruta = Path(self.temporal.name)
        self.db = Almacen(self.ruta / "datos.sqlite3")

    def tearDown(self):
        self.temporal.cleanup()

    def escribir(self, contenido, nombre="datos.csv"):
        ruta = self.ruta / nombre
        ruta.write_text(contenido, encoding="utf-8")
        return ruta

    def test_registros_diarios_tarifa_y_reapertura(self):
        ident = self.db.crear_conjunto("Mi casa", "diario")
        self.db.agregar(ident, "2026-12-01", "2,5")
        self.db.agregar(ident, "2026-12-02", "3.5")
        self.db.guardar_tarifa("0,18", "usd")
        r = Almacen(self.ruta / "datos.sqlite3").resumen(ident, "2026-12")
        self.assertEqual(r["energia_kwh"], 6)
        self.assertEqual(r["costo_variable"], "1.08")
        self.assertEqual(r["dias_con_datos"], 2)
        self.assertIsNone(r["hora_pico"])
        self.assertEqual(r["moneda"], "USD")

    def test_importar_formato_frances_y_promedio_horario(self):
        ruta = self.escribir("timestamp,energy_kwh,kitchen_kwh,laundry_kwh,water_ac_kwh,other_kwh\n"
            "2007-05-01 08:00:00,1,0.2,0.3,0.1,0.4\n"
            "2007-05-01 09:00:00,2,0.5,0.5,0.5,0.5\n"
            "2007-05-02 08:00:00,3,0.5,0.5,1,1\n"
            "2007-05-02 09:00:00,2,0.5,0.5,0.5,0.5\n")
        ident, cantidad = self.db.importar_csv(ruta, "Francia")
        self.assertEqual(cantidad, 4)
        r = self.db.resumen(ident)
        self.assertEqual(r["energia_kwh"], 8)
        self.assertEqual(r["hora_pico"]["energia"], 2)
        self.assertIn(r["hora_pico"]["hora"], (8, 9))
        self.assertEqual(r["inconsistencias_circuitos"], 0)
        self.assertAlmostEqual(sum(r["circuitos_hora_pico_kwh_promedio"].values()), 2)
        self.db.agregar(ident, "2007-05-02 10:00:00", "0.5")
        salida = self.ruta / "salida.csv"
        self.db.exportar_csv(ident, salida)
        ident2, cantidad2 = self.db.importar_csv(salida, "Reimportado")
        self.assertEqual(cantidad2, 5)
        self.assertAlmostEqual(self.db.resumen(ident2)["energia_kwh"], 8.5)

    def test_importacion_atomica_rechaza_fecha_duplicada(self):
        ruta = self.escribir("fecha,consumo_kwh\n2026-12-01,1\n2026-12-01,2\n")
        with self.assertRaisesRegex(WattWiseError, "duplicadas"):
            self.db.importar_csv(ruta, "Inválido")
        self.assertEqual(self.db.conjuntos(), [])

    def test_importacion_atomica_rechaza_datos_mezclados(self):
        ruta = self.escribir("timestamp,energy_kwh\n2026-12-01,1\n2026-12-02 10:00:00,2\n")
        with self.assertRaisesRegex(WattWiseError, "mezcles"):
            self.db.importar_csv(ruta, "Mezcla")
        self.assertEqual(self.db.conjuntos(), [])

    def test_valores_invalidos(self):
        for valor in ("nan", "inf", "-1", ""):
            with self.subTest(valor=valor), self.assertRaises(WattWiseError):
                numero(valor)
        for valor in ("nan", "inf", "-1", ""):
            with self.subTest(tarifa=valor), self.assertRaises(WattWiseError):
                self.db.guardar_tarifa(valor, "USD")
        with self.assertRaises(WattWiseError):
            convertir_fecha("2026-12-01T10:00:00+01:00")

    def test_punto_y_coma_y_decimales_con_coma(self):
        ruta = self.escribir("fecha;consumo_kwh\n01/12/2026;1,5\n02/12/2026;2,25\n")
        ident, _ = self.db.importar_csv(ruta, "CSV español")
        self.assertEqual(self.db.resumen(ident)["energia_kwh"], 3.75)

    def test_costo_no_finge_factura_y_contexto_actual(self):
        ident = self.db.crear_conjunto("Ejemplo ficticio", "diario")
        self.db.agregar(ident, "2026-12-01", "10")
        sin_tarifa = self.db.resumen(ident)
        self.assertIsNone(sin_tarifa["costo_variable"])
        contenido = construir_contenido([("user", "Hola"), ("model", "Hola")], "¿Cuánto?", sin_tarifa)
        texto = contenido[-1]["parts"][0]["text"]
        self.assertIn("RESUMEN ACTUAL", texto)
        self.assertIn("Ejemplo ficticio", texto)
        self.assertIn("costo_variable", texto)
        self.assertIn("cargos adicionales", texto)

    def test_conexion_ia_simulada(self):
        capturado = {}
        class Modelos:
            def generate_content(self, **kwargs):
                capturado.update(kwargs)
                return types.SimpleNamespace(text="Tu consumo fue de 10 kWh.")
        class Cliente:
            def __init__(self, **kwargs):
                self.models = Modelos()
                capturado["parametros_cliente"] = kwargs
            def close(self):
                capturado["cerrado"] = True
        falso = types.ModuleType("google")
        falso.genai = types.SimpleNamespace(Client=Cliente)
        with patch.dict(sys.modules, {"google": falso}):
            respuesta = consultar("¿Cuánto?", {"energia_kwh": 10, "diarios": []}, [], "clave-de-prueba", "modelo-prueba")
        self.assertEqual(respuesta, "Tu consumo fue de 10 kWh.")
        self.assertEqual(capturado["model"], "modelo-prueba")
        self.assertTrue(capturado["cerrado"])
        self.assertNotIn("clave-de-prueba", json.dumps(capturado["contents"]))


if __name__ == "__main__":
    unittest.main()
