"""Operaciones compartidas por las pantallas de Streamlit."""

from __future__ import annotations

import csv
import os
import tempfile
from pathlib import Path

from .core import Almacen, WattWiseError, convertir_fecha, numero

RAIZ = Path(__file__).resolve().parent.parent
EJEMPLO = RAIZ / "ejemplos" / "consumo_ficticio.csv"
CASA_FRANCESA = RAIZ / "ejemplos" / "wattwise_mayo_2007.csv"


def carpeta_local() -> Path:
    """Usa la base de escritorio salvo que se configure otro directorio."""
    elegida = os.environ.get("WATTWISE_DATA_DIR", "").strip()
    if elegida:
        return Path(elegida).expanduser()
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "WattWise"


def inicializar_almacen(ruta: Path, crear_ejemplo: bool = True) -> Almacen:
    """Crea la base y, solo una vez, datos ficticios si está vacía.

    La marca en ajustes impide que un usuario que borre el ejemplo lo vea
    reaparecer cada vez que Streamlit vuelve a ejecutar el archivo.
    """
    db = Almacen(ruta)
    with db.conexion() as conexion:
        conexion.execute("BEGIN IMMEDIATE")
        marca = conexion.execute(
            "SELECT valor FROM ajustes WHERE clave=?", ("ejemplo_web_inicializado",)
        ).fetchone()
        if marca:
            return db
        hay_datos = conexion.execute("SELECT 1 FROM conjuntos LIMIT 1").fetchone()
        if crear_ejemplo and not hay_datos:
            with EJEMPLO.open(encoding="utf-8-sig", newline="") as archivo:
                filas = list(csv.DictReader(archivo))
            ident = conexion.execute(
                "INSERT INTO conjuntos(nombre,tipo) VALUES (?,?)",
                ("Ejemplo ficticio · hogar", "diario"),
            ).lastrowid
            for fila in filas:
                fecha, tipo = convertir_fecha(fila["fecha"])
                if tipo != "diario":
                    raise WattWiseError("El ejemplo debe contener datos diarios.")
                conexion.execute(
                    "INSERT INTO registros(conjunto_id,fecha,energia) VALUES (?,?,?)",
                    (ident, fecha, numero(fila["consumo_kwh"], "Consumo")),
                )
        conexion.execute(
            "INSERT OR REPLACE INTO ajustes(clave,valor) VALUES (?,?)",
            ("ejemplo_web_inicializado", "1"),
        )
    return db


def importar_bytes(db: Almacen, contenido: bytes, nombre: str) -> tuple[int, int]:
    """Adapta el CSV cargado en el navegador al importador existente."""
    if not contenido:
        raise WattWiseError("El archivo está vacío.")
    with tempfile.TemporaryDirectory(prefix="wattwise-import-") as carpeta:
        ruta = Path(carpeta) / "datos.csv"
        ruta.write_bytes(contenido)
        return db.importar_csv(ruta, nombre)


def exportar_bytes(db: Almacen, conjunto_id: int) -> bytes:
    """Produce un CSV para descargar sin dejar un archivo temporal."""
    with tempfile.TemporaryDirectory(prefix="wattwise-export-") as carpeta:
        ruta = Path(carpeta) / "datos.csv"
        db.exportar_csv(conjunto_id, str(ruta))
        return ruta.read_bytes()
