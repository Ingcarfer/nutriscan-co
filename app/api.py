"""API de NutriScan CO: consulta por código de barras.

Ejecutar (desde la raíz del repositorio, con el entorno activado):
    PYTHONPATH=src uvicorn api:app --app-dir app --port 8000

Luego abrir http://localhost:8000 (página del prototipo) o
http://localhost:8000/docs (documentación automática de la API).

Para cada código de barras devuelve:
  - los sellos de advertencia estimados (Resolución 2492 de 2022),
  - el grupo NOVA de Open Food Facts (si lo tiene),
  - la predicción del modelo (probabilidad de ultraprocesado) y
  - los marcadores de ultraprocesamiento encontrados en los ingredientes.

Primero busca en el índice local (data/api/productos.sqlite, creado con
`python -m nutriscan.indice`); si no está, consulta la API pública de Open Food Facts.
No guarda ningún dato de los usuarios.
"""

import sqlite3
import time
from pathlib import Path

import requests
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from nutriscan.categorias import categoria_es
from nutriscan.config import cargar_proyecto, cargar_sellos
from nutriscan.indice import ARCHIVO as INDICE
from nutriscan.indice import buscar
from nutriscan.modelo_ligero import ModeloNova
from nutriscan.producto import desde_off
from nutriscan.reglas_nova import es_ultraprocesado_por_reglas, marcadores_encontrados
from nutriscan.sellos import SELLOS, calcular_sellos

AVISO = ("Resultados estimados con fines informativos a partir de datos colaborativos de "
         "Open Food Facts (ODbL). No constituyen un concepto oficial de cumplimiento normativo.")
ESTATICOS = Path(__file__).parent / "static"

app = FastAPI(title="NutriScan CO", version="1.0",
              description="Sellos de advertencia y nivel de procesamiento (NOVA) por código de barras.")
app.mount("/static", StaticFiles(directory=ESTATICOS), name="static")
_modelo = ModeloNova()
_leyendas = {s: cargar_sellos()["sellos"][s]["leyenda"] for s in SELLOS}


def _conexion() -> sqlite3.Connection | None:
    if not INDICE.exists():
        return None
    return sqlite3.connect(f"file:{INDICE}?mode=ro", uri=True, check_same_thread=False)


_con = _conexion()


def variantes(codigo: str) -> list[str]:
    """Un mismo producto puede estar como UPC-12 o EAN-13 (con un cero adelante)."""
    c = "".join(ch for ch in codigo if ch.isdigit())
    return list(dict.fromkeys([c, c.zfill(13), c.lstrip("0")]))


def buscar_producto(codigo: str, en_linea: bool) -> tuple[dict | None, str | None]:
    if _con is not None:
        for c in variantes(codigo):
            p = buscar(c, _con)
            if p:
                return p, "indice_local"
    if en_linea:
        url = cargar_proyecto()["fuente"]["api_url"].format(codigo=codigo)
        try:
            r = requests.get(url, timeout=2.5, headers={"User-Agent": "NutriScanCO/1.0 (proyecto academico)"})
            datos = r.json()
            if datos.get("status") == 1:
                return desde_off(datos["product"]), "api_open_food_facts"
        except (requests.RequestException, ValueError):
            pass
    return None, None


def analizar(p: dict) -> dict:
    sellos = calcular_sellos(p)
    texto = p.get("ingredientes_norm")
    prob = _modelo.probabilidad(texto)
    aportes = sorted(_modelo.explicar(texto), key=lambda t: -t[1])[:5] if texto else []
    return {
        "producto": {"nombre": p.get("product_name"), "marca": p.get("marca"),
                     "imagen": p.get("image_url"), "categoria": categoria_es(p.get("categoria")),
                     "en_colombia": p.get("es_colombia"), "ingredientes": texto},
        "sellos": {
            **{s: {"sello": sellos[s], "leyenda": _leyendas[s]} for s in SELLOS},
            "numero_de_sellos": sellos["n_sellos"],
            "aplica": sellos["aplica"],
            "evaluable": sellos["evaluable"],
        },
        "nova": {
            "open_food_facts": p.get("nova_group"),
            "modelo": None if prob is None else {
                "probabilidad_ultraprocesado": round(prob, 4),
                "ultraprocesado": prob >= 0.5,
                "terminos_que_mas_pesan": [t for t, a in aportes if a > 0],
            },
            "reglas": {"ultraprocesado": es_ultraprocesado_por_reglas(texto),
                       "marcadores": marcadores_encontrados(texto)},
        },
    }


@app.get("/", include_in_schema=False)
def pagina():
    return FileResponse(ESTATICOS / "index.html")


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    # Se sirve desde la raíz para que controle toda la app (requisito de las PWA).
    return FileResponse(ESTATICOS / "sw.js", media_type="text/javascript",
                        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifiesto():
    return FileResponse(ESTATICOS / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/salud")
def salud():
    return {"estado": "ok", "indice_local": INDICE.exists()}


@app.get("/producto/{codigo}")
def producto(codigo: str, en_linea: bool = Query(True, description="Consultar Open Food Facts si no está en el índice")):
    inicio = time.perf_counter()
    if not any(ch.isdigit() for ch in codigo) or len(codigo) > 20:
        raise HTTPException(400, "El código de barras debe tener solo números (8 a 14 dígitos).")
    p, fuente = buscar_producto(codigo, en_linea)
    if p is None:
        raise HTTPException(404, "Producto no encontrado en Open Food Facts. Puedes agregarlo con su app.")
    r = {"codigo": codigo, "fuente": fuente, **analizar(p), "aviso": AVISO}
    r["tiempo_ms"] = round((time.perf_counter() - inicio) * 1000, 1)
    return r
