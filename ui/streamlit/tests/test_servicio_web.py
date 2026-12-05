import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from wattwise.core import Almacen, WattWiseError
from wattwise.servicio_web import carpeta_local, exportar_bytes, importar_bytes, inicializar_almacen


class PruebasServicioWeb(unittest.TestCase):
    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.ruta = Path(self.temporal.name) / "datos.sqlite3"

    def tearDown(self):
        self.temporal.cleanup()

    def test_ejemplo_se_crea_una_vez_y_no_reaparece_al_eliminarlo(self):
        db = inicializar_almacen(self.ruta)
        conjuntos = db.conjuntos()
        self.assertEqual(len(conjuntos), 1)
        self.assertIn("ficticio", conjuntos[0]["nombre"])
        self.assertEqual(db.resumen(conjuntos[0]["id"])["mediciones"], 14)
        self.assertEqual(len(inicializar_almacen(self.ruta).conjuntos()), 1)
        db.eliminar_conjunto(conjuntos[0]["id"])
        self.assertEqual(inicializar_almacen(self.ruta).conjuntos(), [])

    def test_base_existente_de_escritorio_se_conserva(self):
        anterior = Almacen(self.ruta)
        ident = anterior.crear_conjunto("Mi vivienda", "diario")
        anterior.agregar(ident, "2026-12-01", 5)
        anterior.guardar_tarifa("0.18", "USD")
        web = inicializar_almacen(self.ruta)
        self.assertEqual([x["nombre"] for x in web.conjuntos()], ["Mi vivienda"])
        self.assertEqual(web.resumen(ident)["costo_variable"], "0.90")

    def test_importacion_y_descarga_de_csv(self):
        db = inicializar_almacen(self.ruta, crear_ejemplo=False)
        contenido = b"fecha,consumo_kwh\n2026-12-01,2.5\n2026-12-02,3.5\n"
        ident, cantidad = importar_bytes(db, contenido, "Mis datos")
        self.assertEqual(cantidad, 2)
        self.assertEqual(db.resumen(ident)["energia_kwh"], 6)
        copia, cantidad_copia = importar_bytes(db, exportar_bytes(db, ident), "Copia")
        self.assertEqual(cantidad_copia, 2)
        self.assertEqual(db.resumen(copia)["energia_kwh"], 6)

    def test_importacion_invalida_no_deja_conjunto_parcial(self):
        db = inicializar_almacen(self.ruta, crear_ejemplo=False)
        csv = b"fecha,consumo_kwh\n2026-12-01,1\n2026-12-01,2\n"
        with self.assertRaises(WattWiseError):
            importar_bytes(db, csv, "Duplicados")
        self.assertEqual(db.conjuntos(), [])

    def test_carpeta_personalizable(self):
        with patch.dict("os.environ", {"WATTWISE_DATA_DIR": str(self.ruta.parent)}):
            self.assertEqual(carpeta_local(), self.ruta.parent)


if __name__ == "__main__":
    unittest.main()
