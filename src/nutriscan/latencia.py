"""Mide la latencia de la API (meta del anteproyecto: < 3 s por consulta).

Uso (con la API corriendo en otra terminal):
    PYTHONPATH=src uvicorn api:app --app-dir app --port 8000
    python -m nutriscan.latencia

Hace consultas HTTP reales:
  - 300 productos colombianos al azar (están en el índice local), y
  - 20 códigos que NO están en el índice, para forzar la consulta en línea a la
    API de Open Food Facts (depende de internet y del servidor de OFF).
Salida: reports/latencia.json
"""

import json
import random
import sqlite3
import statistics
import time

import requests

from nutriscan.config import ruta
from nutriscan.indice import ARCHIVO

URL = "http://localhost:8000/producto/{}"
META_MS = 3000


def medir(codigos: list[str], en_linea: bool = True) -> dict:
    tiempos, estados = [], []
    for c in codigos:
        t = time.perf_counter()
        r = requests.get(URL.format(c), params={"en_linea": en_linea}, timeout=30)
        tiempos.append((time.perf_counter() - t) * 1000)
        estados.append(r.status_code)
    tiempos.sort()
    return {
        "consultas": len(tiempos),
        "encontrados": estados.count(200),
        "mediana_ms": round(statistics.median(tiempos), 1),
        "p95_ms": round(tiempos[int(len(tiempos) * 0.95) - 1], 1),
        "maximo_ms": round(tiempos[-1], 1),
        "porcentaje_bajo_3s": round(sum(t < META_MS for t in tiempos) / len(tiempos) * 100, 1),
    }


def main():
    random.seed(42)
    con = sqlite3.connect(ARCHIVO)
    colombia = [r[0] for r in con.execute("SELECT code FROM productos WHERE es_colombia = 1")]
    locales = random.sample(colombia, 300)
    # Códigos con prefijo colombiano (770) que no están en el índice
    existentes = set(colombia)
    externos = []
    while len(externos) < 20:
        c = "770" + "".join(random.choice("0123456789") for _ in range(10))
        if c not in existentes:
            externos.append(c)
    requests.get(URL.format(locales[0]), timeout=30)  # calentamiento
    res = {
        "meta_ms": META_MS,
        "indice_local": medir(locales),
        "consulta_en_linea_open_food_facts": medir(externos),
        "nota": "Los códigos en línea son inventados (no existen): miden el tiempo de ida y vuelta a la API de OFF.",
    }
    (ruta("reportes") / "latencia.json").write_text(json.dumps(res, indent=2, ensure_ascii=False))
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
