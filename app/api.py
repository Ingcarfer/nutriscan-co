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
`python -m nutriscan.indice`); luego en los productos registrados por los usuarios
(data/registros/); si no está, consulta la API pública de Open Food Facts.

Registro con fotos: si un producto no existe en ninguna parte, la app pide fotos de la
tabla nutricional (y, si se quiere, del producto y de los ingredientes). El servidor las
lee con OCR (Tesseract, ver src/nutriscan/ocr_tabla.py), la persona confirma los valores
y el producto queda guardado para las próximas consultas. Solo se guardan esas fotos y
los valores confirmados; no se guardan datos de las personas.
"""

import json
import os
import re
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from fastapi.staticfiles import StaticFiles

from nutriscan.categorias import categoria_es
from nutriscan.config import RAIZ, cargar_proyecto, cargar_sellos
from nutriscan.indice import ARCHIVO as INDICE
from nutriscan.indice import buscar
from nutriscan.modelo_ligero import ModeloNova
from nutriscan import ocr_tabla
from nutriscan.producto import desde_off, sin_tildes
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
    # Primero los registros confirmados por usuarios (más recientes y revisados contra el empaque).
    for c in variantes(codigo):
        p = leer_registro(c)
        if p:
            return p, "registro"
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
    # Sin caché: así el celular siempre recibe la última versión de la app.
    return FileResponse(ESTATICOS / "index.html", headers={"Cache-Control": "no-cache"})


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
        raise HTTPException(404, "Este producto todavía no está en Open Food Facts.")
    r = {"codigo": codigo, "fuente": fuente, **analizar(p), "aviso": AVISO}
    r["tiempo_ms"] = round((time.perf_counter() - inicio) * 1000, 1)
    return r


# ---------- Registro de productos nuevos con fotos ----------

REGISTROS = Path(os.environ.get("NUTRISCAN_REGISTROS", RAIZ / "data" / "registros"))
MAX_FOTO = 12 * 1024 * 1024          # 12 MB por foto
FOTOS = ("tabla", "producto", "ingredientes")


def _carpeta(codigo: str) -> Path:
    c = "".join(ch for ch in codigo if ch.isdigit())
    if not re.fullmatch(r"\d{8,14}", c):
        raise HTTPException(400, "El código de barras debe tener de 8 a 14 dígitos.")
    return REGISTROS / c


def leer_registro(codigo: str) -> dict | None:
    if not re.fullmatch(r"\d{8,14}", codigo or ""):
        return None
    archivo = REGISTROS / codigo / "registro.json"
    if not archivo.exists():
        return None
    return json.loads(archivo.read_text(encoding="utf-8"))["producto"]


async def _guardar_foto(foto: UploadFile | None, destino: Path) -> bytes | None:
    if foto is None:
        return None
    datos = await foto.read(MAX_FOTO + 1)
    if len(datos) > MAX_FOTO:
        raise HTTPException(413, "La foto es muy grande (máximo 12 MB).")
    if not datos:
        return None
    destino.write_bytes(datos)
    return datos


@app.post("/registrar/{codigo}/leer")
async def registrar_leer(codigo: str, tabla: UploadFile = File(...), producto: UploadFile | None = File(None),
                         ingredientes: UploadFile | None = File(None)):
    """Recibe las fotos, las guarda y lee la tabla nutricional (y los ingredientes) con OCR.
    Devuelve los valores leídos para que la persona los confirme."""
    carpeta = _carpeta(codigo)
    carpeta.mkdir(parents=True, exist_ok=True)
    datos_tabla = await _guardar_foto(tabla, carpeta / "tabla.jpg")
    await _guardar_foto(producto, carpeta / "producto.jpg")
    datos_ing = await _guardar_foto(ingredientes, carpeta / "ingredientes.jpg")
    if not ocr_tabla.ocr_disponible():
        raise HTTPException(503, "El lector de fotos (OCR) no está instalado en el servidor.")
    inicio = time.perf_counter()
    texto = ocr_tabla.leer_texto(datos_tabla) if datos_tabla else ""
    valores = ocr_tabla.extraer_nutrientes(texto)
    texto_ing = ocr_tabla.leer_texto(datos_ing, modo=4) if datos_ing else ""
    ing = ocr_tabla.extraer_ingredientes(texto_ing) if texto_ing.strip() else None
    (carpeta / "ocr.txt").write_text(f"--- tabla ---\n{texto}\n--- ingredientes ---\n{texto_ing}\n", encoding="utf-8")
    return {"codigo": carpeta.name, "valores": valores, "ingredientes": ing,
            "leidos": sum(valores[k] is not None for k in valores if k != "es_bebida"),
            "tiempo_ms": round((time.perf_counter() - inicio) * 1000)}


class Registro(BaseModel):
    nombre: str | None = Field(None, max_length=120)
    marca: str | None = Field(None, max_length=60)
    energia_kcal: float | None = Field(None, ge=0, le=900)
    sugars_100g: float | None = Field(None, ge=0, le=100)
    saturated_fat_100g: float | None = Field(None, ge=0, le=100)
    trans_fat_100g: float | None = Field(None, ge=0, le=100)
    sodio_mg_100g: float | None = Field(None, ge=0, le=40000)
    es_bebida: bool = False
    ingredientes: str | None = Field(None, max_length=3000)


@app.post("/registrar/{codigo}")
def registrar(codigo: str, r: Registro):
    """Guarda los valores confirmados y devuelve el análisis completo (igual que /producto)."""
    carpeta = _carpeta(codigo)
    carpeta.mkdir(parents=True, exist_ok=True)
    p = {
        "code": carpeta.name, "product_name": (r.nombre or "").strip() or None,
        "marca": (r.marca or "").strip().lower() or None,
        "image_url": f"/registros/{carpeta.name}/producto.jpg" if (carpeta / "producto.jpg").exists() else None,
        "categoria": None, "es_colombia": True,
        "energia_kcal": r.energia_kcal, "sugars_100g": r.sugars_100g,
        "saturated_fat_100g": r.saturated_fat_100g, "trans_fat_100g": r.trans_fat_100g,
        "sodio_mg_100g": r.sodio_mg_100g, "es_bebida": r.es_bebida, "aditivos": [],
        "ingredientes_norm": sin_tildes(r.ingredientes), "nova_group": None,
    }
    registro = {"fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"), "producto": p}
    (carpeta / "registro.json").write_text(json.dumps(registro, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"codigo": carpeta.name, "fuente": "registro", **analizar(p), "aviso": AVISO, "tiempo_ms": 0}


@app.get("/registros/{codigo}/producto.jpg", include_in_schema=False)
def foto_registrada(codigo: str):
    archivo = _carpeta(codigo) / "producto.jpg"
    if not archivo.exists():
        raise HTTPException(404, "Sin foto.")
    return FileResponse(archivo, media_type="image/jpeg")
