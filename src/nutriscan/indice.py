"""Paso 6: índice de productos para la API (capa oro -> SQLite).

Uso:
    python -m nutriscan.indice

Buscar un código de barras directamente en los Parquet de la capa oro obliga a
revisar millones de filas (unos 3 s). SQLite, con el código como clave primaria,
encuentra un producto en milisegundos. Se guardan solo las columnas que necesita
la API: nombre, marca, nutrientes de la capa plata, ingredientes y NOVA.

Salida: data/api/productos.sqlite
"""

import json
import sqlite3
import time

import pyarrow.dataset as ds

from nutriscan.config import ruta

COLUMNAS = [
    "code", "product_name", "marca", "image_url", "categoria", "es_colombia", "energia_kcal",
    "sugars_100g", "saturated_fat_100g", "trans_fat_100g", "sodio_mg_100g", "es_bebida",
    "aditivos", "ingredientes_norm", "nova_group",
]
ARCHIVO = ruta("raw").parent / "api" / "productos.sqlite"


def construir(origen=None, destino=ARCHIVO) -> int:
    origen = origen or ruta("gold") / "productos"
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporal = destino.with_suffix(".tmp")
    temporal.unlink(missing_ok=True)
    con = sqlite3.connect(temporal)
    con.execute(f"CREATE TABLE productos ({', '.join(c + (' TEXT PRIMARY KEY' if c == 'code' else '') for c in COLUMNAS)}, pais_grupo TEXT)")
    dataset = ds.dataset(str(origen), format="parquet", partitioning="hive")
    total = 0
    for lote in dataset.to_batches(columns=COLUMNAS + ["pais_grupo"], batch_size=100_000):
        filas = []
        for f in lote.to_pylist():
            f["aditivos"] = json.dumps(f["aditivos"] or [])
            filas.append(tuple(f[c] for c in COLUMNAS + ["pais_grupo"]))
        con.executemany(f"INSERT OR REPLACE INTO productos VALUES ({', '.join('?' * (len(COLUMNAS) + 1))})", filas)
        total += len(filas)
    con.commit()
    con.close()
    temporal.replace(destino)
    return total


def buscar(codigo: str, con: sqlite3.Connection) -> dict | None:
    con.row_factory = sqlite3.Row
    fila = con.execute("SELECT * FROM productos WHERE code = ?", (codigo,)).fetchone()
    if fila is None:
        return None
    p = dict(fila)
    p["aditivos"] = json.loads(p["aditivos"] or "[]")
    for c in ["es_colombia", "es_bebida"]:
        p[c] = bool(p[c]) if p[c] is not None else None
    return p


if __name__ == "__main__":
    t = time.time()
    n = construir()
    print(f"{n:,} productos en {ARCHIVO} ({ARCHIVO.stat().st_size / 1e9:.2f} GB) en {time.time() - t:.0f} s")
