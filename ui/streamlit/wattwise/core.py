"""Almacenamiento y cálculos de WattWise.

Cada fila representa energía ya consumida durante un intervalo. Los cálculos
se hacen aquí, antes de enviar un resumen al consultor de IA.
"""

from __future__ import annotations

import csv
import math
import re
import sqlite3
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path


class WattWiseError(Exception):
    """Error que se puede explicar directamente a quien usa la aplicación."""


def numero(valor, nombre="Valor") -> float:
    try:
        resultado = float(str(valor).strip().replace(",", "."))
    except (TypeError, ValueError):
        raise WattWiseError(f"{nombre}: escribe un número, por ejemplo 2.5.") from None
    if not math.isfinite(resultado) or resultado < 0:
        raise WattWiseError(f"{nombre}: debe ser un número finito y no negativo.")
    return resultado


def validar_precio(valor: str) -> str:
    try:
        precio = Decimal(str(valor).strip().replace(",", "."))
    except InvalidOperation:
        raise WattWiseError("Escribe una tarifa válida, por ejemplo 0.18.") from None
    if not precio.is_finite() or precio < 0 or precio > Decimal("1000000"):
        raise WattWiseError("La tarifa debe ser un número entre 0 y 1 000 000.")
    return format(precio, "f")


def convertir_fecha(valor: str) -> tuple[str, str]:
    valor = str(valor).strip()
    if not valor:
        raise WattWiseError("Falta una fecha.")
    diaria = bool(re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}|\d{1,2}/\d{1,2}/\d{4}", valor))
    fecha = None
    try:
        fecha = datetime.fromisoformat(valor.replace("Z", "+00:00"))
    except ValueError:
        for formato in ("%d/%m/%Y", "%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S"):
            try:
                fecha = datetime.strptime(valor, formato)
                break
            except ValueError:
                continue
    if fecha is None:
        raise WattWiseError(f"Fecha no reconocida: {valor!r}.")
    if fecha.tzinfo is not None:
        raise WattWiseError("Usa fechas sin zona horaria en el CSV.")
    return fecha.strftime("%Y-%m-%d %H:%M:%S"), "diario" if diaria else "intervalo"


class Almacen:
    def __init__(self, ruta: Path | str):
        self.ruta = Path(ruta)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        with self.conexion() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS conjuntos (
                    id INTEGER PRIMARY KEY, nombre TEXT NOT NULL,
                    tipo TEXT NOT NULL CHECK(tipo IN ('diario','intervalo'))
                );
                CREATE TABLE IF NOT EXISTS registros (
                    id INTEGER PRIMARY KEY,
                    conjunto_id INTEGER NOT NULL REFERENCES conjuntos(id) ON DELETE CASCADE,
                    fecha TEXT NOT NULL, energia REAL NOT NULL CHECK(energia >= 0),
                    cocina REAL, lavado REAL, agua_clima REAL, otros REAL,
                    UNIQUE(conjunto_id, fecha)
                );
                CREATE INDEX IF NOT EXISTS idx_fecha ON registros(conjunto_id, fecha);
                CREATE TABLE IF NOT EXISTS ajustes (clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
            """)

    @contextmanager
    def conexion(self):
        db = sqlite3.connect(self.ruta, timeout=20)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def conjuntos(self):
        with self.conexion() as db:
            return [dict(f) for f in db.execute("SELECT * FROM conjuntos ORDER BY id")]

    def crear_conjunto(self, nombre: str, tipo: str) -> int:
        nombre = nombre.strip()
        if not nombre or len(nombre) > 100:
            raise WattWiseError("Escribe un nombre de conjunto de hasta 100 caracteres.")
        if tipo not in ("diario", "intervalo"):
            raise WattWiseError("Tipo de registro desconocido.")
        with self.conexion() as db:
            return db.execute("INSERT INTO conjuntos(nombre,tipo) VALUES (?,?)", (nombre, tipo)).lastrowid

    def eliminar_conjunto(self, conjunto_id: int):
        with self.conexion() as db:
            db.execute("DELETE FROM conjuntos WHERE id=?", (conjunto_id,))

    def eliminar_registro(self, registro_id: int, conjunto_id: int):
        with self.conexion() as db:
            db.execute("DELETE FROM registros WHERE id=? AND conjunto_id=?", (registro_id, conjunto_id))

    def agregar(self, conjunto_id: int, fecha: str, energia):
        instante, tipo = convertir_fecha(fecha)
        cantidad = numero(energia, "Consumo")
        try:
            with self.conexion() as db:
                fila = db.execute("SELECT tipo FROM conjuntos WHERE id=?", (conjunto_id,)).fetchone()
                if not fila:
                    raise WattWiseError("El conjunto ya no existe.")
                if fila["tipo"] != tipo:
                    raise WattWiseError("La fecha no corresponde al tipo de registros de este conjunto.")
                db.execute("INSERT INTO registros(conjunto_id,fecha,energia) VALUES (?,?,?)", (conjunto_id, instante, cantidad))
        except sqlite3.IntegrityError:
            raise WattWiseError("Ya existe un registro para esa fecha y hora en este conjunto.") from None

    def importar_csv(self, ruta: str | Path, nombre: str) -> tuple[int, int]:
        nombre = nombre.strip()
        if not nombre or len(nombre) > 100:
            raise WattWiseError("Escribe un nombre de conjunto de hasta 100 caracteres.")
        mapa = {
            "fecha": ("timestamp", "fecha_hora", "datetime", "fecha", "date"),
            "energia": ("energy_kwh", "energia_kwh", "consumo_kwh", "energia", "consumo"),
            "cocina": ("kitchen_kwh", "cocina_kwh"),
            "lavado": ("laundry_kwh", "lavanderia_kwh", "lavado_kwh"),
            "agua_clima": ("water_ac_kwh", "agua_clima_kwh"),
            "otros": ("other_kwh", "otros_kwh"),
        }
        try:
            with open(ruta, "r", encoding="utf-8-sig", newline="") as archivo, self.conexion() as db:
                muestra = archivo.read(8192)
                archivo.seek(0)
                try:
                    dialecto = csv.Sniffer().sniff(muestra, delimiters=",;\t")
                except csv.Error:
                    dialecto = csv.excel
                lector = csv.DictReader(archivo, dialect=dialecto)
                if not lector.fieldnames:
                    raise WattWiseError("El CSV está vacío o no tiene encabezados.")
                nombres = {n.strip().lower(): n for n in lector.fieldnames if n}
                columnas = {k: next((nombres[a] for a in opciones if a in nombres), None) for k, opciones in mapa.items()}
                if not columnas["fecha"] or not columnas["energia"]:
                    raise WattWiseError("El CSV necesita columnas timestamp y energy_kwh, o fecha y consumo_kwh.")
                circuitos = [columnas[k] for k in ("cocina", "lavado", "agua_clima", "otros")]
                if any(circuitos) and not all(circuitos):
                    raise WattWiseError("Para analizar circuitos incluye las cuatro columnas, o ninguna.")
                cantidad, conjunto_id, tipo_esperado = 0, None, None
                for linea, fila in enumerate(lector, start=2):
                    if not any(str(v or "").strip() for v in fila.values() if not isinstance(v, list)):
                        continue
                    try:
                        instante, tipo = convertir_fecha(fila[columnas["fecha"]])
                        energia = numero(fila[columnas["energia"]], "Consumo")
                        valores_circuitos = [str(fila[c] or "").strip() for c in circuitos] if all(circuitos) else []
                        if any(valores_circuitos) and not all(valores_circuitos):
                            raise WattWiseError("Completa los cuatro circuitos de la fila o déjalos todos vacíos.")
                        extras = [numero(x, "Circuito") for x in valores_circuitos] if any(valores_circuitos) else [None]*4
                        if conjunto_id is None:
                            tipo_esperado = tipo
                            conjunto_id = db.execute("INSERT INTO conjuntos(nombre,tipo) VALUES (?,?)", (nombre, tipo)).lastrowid
                        if tipo != tipo_esperado:
                            raise WattWiseError("No mezcles fechas diarias con fechas que incluyen hora.")
                        db.execute("INSERT INTO registros(conjunto_id,fecha,energia,cocina,lavado,agua_clima,otros) VALUES (?,?,?,?,?,?,?)", (conjunto_id, instante, energia, *extras))
                        cantidad += 1
                    except (WattWiseError, sqlite3.IntegrityError, KeyError, TypeError) as exc:
                        detalle = "fecha y hora duplicadas" if isinstance(exc, sqlite3.IntegrityError) else str(exc)
                        raise WattWiseError(f"Línea {linea}: {detalle}. No se importó ningún dato.") from None
                if not cantidad:
                    raise WattWiseError("El CSV no contiene registros.")
                return conjunto_id, cantidad
        except UnicodeError:
            raise WattWiseError("Guarda el CSV con codificación UTF-8 e inténtalo de nuevo.") from None
        except OSError as exc:
            raise WattWiseError(f"No se pudo abrir el CSV: {exc.strerror or 'error de lectura'}.") from None

    def tarifa(self):
        with self.conexion() as db:
            ajuste = dict(db.execute("SELECT clave,valor FROM ajustes").fetchall())
        return ajuste.get("tarifa", ""), ajuste.get("moneda", "USD")

    def guardar_tarifa(self, precio: str, moneda: str):
        precio = validar_precio(precio)
        moneda = moneda.strip().upper()
        if not re.fullmatch(r"[A-Z]{3}", moneda):
            raise WattWiseError("Usa un código de moneda de tres letras, por ejemplo USD.")
        with self.conexion() as db:
            db.executemany("INSERT OR REPLACE INTO ajustes(clave,valor) VALUES (?,?)", [("tarifa", precio), ("moneda", moneda)])

    def meses(self, conjunto_id: int):
        with self.conexion() as db:
            return [f[0] for f in db.execute("SELECT DISTINCT substr(fecha,1,7) mes FROM registros WHERE conjunto_id=? ORDER BY mes DESC", (conjunto_id,))]

    def filas(self, conjunto_id: int, mes: str = "", limite: int = 400):
        where, parametros = self._filtro(conjunto_id, mes)
        with self.conexion() as db:
            return [dict(f) for f in db.execute(f"SELECT id,fecha,energia FROM registros WHERE {where} ORDER BY fecha DESC LIMIT ?", (*parametros, limite))]

    @staticmethod
    def _filtro(conjunto_id: int, mes: str):
        if mes:
            return "conjunto_id=? AND substr(fecha,1,7)=?", (conjunto_id, mes)
        return "conjunto_id=?", (conjunto_id,)

    def resumen(self, conjunto_id: int, mes: str = "") -> dict:
        where, p = self._filtro(conjunto_id, mes)
        tarifa, moneda = self.tarifa()
        with self.conexion() as db:
            conjunto = db.execute("SELECT * FROM conjuntos WHERE id=?", (conjunto_id,)).fetchone()
            if not conjunto:
                raise WattWiseError("Selecciona un conjunto de datos.")
            tot = db.execute(f"SELECT COUNT(*) n, COALESCE(SUM(energia),0) energia, COUNT(DISTINCT substr(fecha,1,10)) dias, MIN(fecha) inicio, MAX(fecha) fin FROM registros WHERE {where}", p).fetchone()
            diarios = [dict(r) for r in db.execute(f"SELECT substr(fecha,1,10) fecha,SUM(energia) energia FROM registros WHERE {where} GROUP BY 1 ORDER BY 1", p)]
            hora_diaria = [dict(r) for r in db.execute(f"SELECT substr(fecha,1,10) dia, CAST(substr(fecha,12,2) AS INTEGER) hora, SUM(energia) energia FROM registros WHERE {where} GROUP BY 1,2 ORDER BY 1,2", p)] if conjunto["tipo"] == "intervalo" else []
            inconsistencias = db.execute(f"SELECT COUNT(*) FROM registros WHERE {where} AND cocina IS NOT NULL AND ABS(energia-cocina-lavado-agua_clima-otros)>0.000001", p).fetchone()[0]
        grupos = defaultdict(list)
        for fila in hora_diaria:
            grupos[fila["hora"]].append(fila["energia"])
        horas = [{"hora": h, "energia": sum(v)/len(v), "dias": len(v)} for h, v in sorted(grupos.items())]
        pico = max(horas, key=lambda x: x["energia"]) if horas else None
        circuitos_pico = None
        if pico:
            with self.conexion() as db:
                dato = db.execute(f"""SELECT COUNT(*) n, COUNT(cocina) completos,
                    SUM(cocina) cocina, SUM(lavado) lavado,
                    SUM(agua_clima) agua_clima, SUM(otros) otros
                    FROM registros WHERE {where} AND CAST(substr(fecha,12,2) AS INTEGER)=?""", (*p, pico["hora"])).fetchone()
            if dato["n"] and dato["completos"] == dato["n"]:
                circuitos_pico = {titulo: dato[clave] / pico["dias"] for clave, titulo in (
                    ("cocina", "Cocina"), ("lavado", "Lavandería"),
                    ("agua_clima", "Agua caliente y climatización"), ("otros", "Otros consumos"))}
        energia = float(tot["energia"])
        costo = None
        if tarifa:
            costo = str((Decimal(str(energia))*Decimal(tarifa)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        return {
            "conjunto": conjunto["nombre"], "tipo": conjunto["tipo"], "periodo_seleccionado": mes or "Todos los datos",
            "inicio": tot["inicio"], "fin": tot["fin"], "mediciones": tot["n"], "dias_con_datos": tot["dias"],
            "energia_kwh": energia, "promedio_diario_kwh": energia/tot["dias"] if tot["dias"] else 0,
            "tarifa_por_kwh": tarifa or None, "moneda": moneda, "costo_variable": costo,
            "diarios": diarios, "horas": horas, "hora_pico": pico, "circuitos_hora_pico_kwh_promedio": circuitos_pico, "inconsistencias_circuitos": inconsistencias,
            "notas": ["Los registros son energía en kWh, no potencia en kW.", "El costo es solo energía por tarifa fija: no incluye cargos adicionales, impuestos no incluidos ni subsidios.", "El promedio horario considera los días que tienen registros para cada hora; horas incompletas y datos faltantes pueden sesgarlo.", "No se conoce automáticamente qué aparato causó el consumo."]
        }

    def exportar_csv(self, conjunto_id: int, destino: str):
        with self.conexion() as db, open(destino, "w", encoding="utf-8-sig", newline="") as archivo:
            escritor = csv.writer(archivo)
            tipo = db.execute("SELECT tipo FROM conjuntos WHERE id=?", (conjunto_id,)).fetchone()[0]
            tiene_circuitos = db.execute("SELECT 1 FROM registros WHERE conjunto_id=? AND cocina IS NOT NULL LIMIT 1", (conjunto_id,)).fetchone() is not None
            encabezado = ["timestamp", "energy_kwh"]
            if tiene_circuitos:
                encabezado += ["kitchen_kwh", "laundry_kwh", "water_ac_kwh", "other_kwh"]
            escritor.writerow(encabezado)
            for fila in db.execute("SELECT fecha,energia,cocina,lavado,agua_clima,otros FROM registros WHERE conjunto_id=? ORDER BY fecha", (conjunto_id,)):
                valores = [fila["fecha"][:10] if tipo == "diario" else fila["fecha"], fila["energia"]]
                if tiene_circuitos:
                    valores.extend(fila[x] for x in ("cocina", "lavado", "agua_clima", "otros"))
                escritor.writerow(valores)
