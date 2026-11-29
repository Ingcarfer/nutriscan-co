"""Leer con OCR (Tesseract) la foto de la tabla nutricional y de los ingredientes.

Se usa cuando un producto NO está en Open Food Facts: la persona toma fotos y la
app calcula los sellos con el mismo motor (sellos.py).

Las tablas colombianas (Resolución 810 de 2021) tienen una fila por nutriente y
columnas "Por 100 g" (o 100 mL) y "Por porción", a veces con "%VD". Aquí:
  1. Se mejora la foto (gris, más grande, contraste) y Tesseract la pasa a texto.
  2. En cada fila se busca el nombre del nutriente y se toman sus números.
  3. Se elige la columna "por 100 g/mL" mirando el encabezado; si no se ve,
     se asume la primera columna, que es el orden de la resolución.

El OCR puede equivocarse: por eso la app muestra los valores leídos y la persona
los confirma o corrige antes de calcular los sellos.
"""

from __future__ import annotations

import io
import re
import shutil
import subprocess

from nutriscan.producto import sin_tildes

# Nutriente -> palabras que identifican su fila (texto en minúscula y sin tildes).
# El orden importa: "grasa saturada" y "grasa trans" antes que "grasa total".
FILAS = [
    ("saturated_fat_100g", ["saturad"]),
    ("trans_fat_100g", ["trans"]),
    ("azucares_anadidos", ["anadid", "adicionad"]),
    ("sugars_100g", ["azucar"]),
    ("sodio_mg_100g", ["sodio"]),
    ("sal_g", [" sal "]),
    ("energia_kcal", ["calori", "energia", "kcal"]),
]
_NUM = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(kcal|kj|mg|g|%)?", re.I)


def _a_numero(t: str) -> float:
    return float(t.replace(",", "."))


def _limpiar(texto: str) -> list[str]:
    """Minúscula, sin tildes y arreglos típicos del OCR en los números (O->0, l->1)."""
    lineas = []
    for li in (sin_tildes(texto) or "").splitlines():
        li = re.sub(r"(?<=\d)[oO](?=\d|\s*(?:g|mg|kcal)\b)", "0", li)
        li = re.sub(r"(?<=\s)[oO](?=[.,]\d)", "0", li)
        li = re.sub(r"(?<=\s)[oO](?=\s*(?:g|mg|kcal)\b)", "0", li)
        li = re.sub(r"(?<=\d)[lI](?=\d)", "1", li)
        li = re.sub(r"\(\s*[9q]\s*\)", "(g)", li)          # "(g)" leído como "(9)"
        li = re.sub(r"\b100\s*[9yq]\b", "100 g", li)        # "100 g" leído como "100 9" o "100 y"
        lineas.append(" " + li.strip() + " ")
    return lineas


def _columna_100(lineas: list[str]) -> int:
    """0 si la columna "por 100 g/mL" va primero (lo normal), 1 si va después de "porcion"."""
    for li in lineas:
        i100 = re.search(r"100\s*(g|ml|m1)\b", li)
        ipor = li.find("porcion")
        if i100 and ipor >= 0:
            return 0 if i100.start() < ipor else 1
    return 0


def _valores(linea: str) -> list[tuple[float, str]]:
    """Números de una fila sin los porcentajes (%VD)."""
    # Unidad escrita en el nombre de la fila, p. ej. "Sodio (mg)  450  135".
    en_nombre = re.search(r"\((kcal|mg|g)\)", linea)
    salida = []
    for m in _NUM.finditer(re.sub(r"\((kcal|mg|g)\)", " ", linea)):
        unidad = (m.group(2) or "").lower()
        if unidad == "%":
            continue
        salida.append((_a_numero(m.group(1)), unidad or (en_nombre.group(1) if en_nombre else "")))
    return salida


def extraer_nutrientes(texto: str) -> dict:
    """Texto OCR de la tabla -> valores por 100 g (o 100 mL) con los nombres de la capa plata."""
    lineas = _limpiar(texto)
    col = _columna_100(lineas)
    leido: dict[str, float] = {}
    for li in lineas:
        if "porcion" in li and "100" in li:      # encabezado, no un nutriente
            continue
        for clave, palabras in FILAS:
            if clave in leido or not any(p in li for p in palabras):
                continue
            if clave == "trans_fat_100g" and "grasa" not in li and "acidos" not in li:
                continue
            vals = _valores(li)
            if clave == "energia_kcal":
                kcal = [v for v, u in vals if u == "kcal"] or [v for v, u in vals if u != "kj"]
                kj = [v for v, u in vals if u == "kj"]
                if kcal:
                    leido[clave] = kcal[min(col, len(kcal) - 1)]
                elif kj:
                    leido[clave] = round(kj[min(col, len(kj) - 1)] / 4.184, 1)
            elif vals:
                v, u = vals[min(col, len(vals) - 1)]
                if clave == "sodio_mg_100g" and u == "g":
                    v *= 1000
                if clave == "trans_fat_100g" and u == "mg":
                    v /= 1000
                leido[clave] = v
            break                                   # una fila = un nutriente
    salida = {
        "energia_kcal": leido.get("energia_kcal"),
        # Res. 2492 mide azúcares libres: si la tabla trae los añadidos, se usan esos.
        "sugars_100g": leido.get("azucares_anadidos", leido.get("sugars_100g")),
        "saturated_fat_100g": leido.get("saturated_fat_100g"),
        "trans_fat_100g": leido.get("trans_fat_100g"),
        "sodio_mg_100g": leido.get("sodio_mg_100g"),
        "es_bebida": any(re.search(r"100\s*(ml|m1)\b", li) for li in lineas),
    }
    if salida["sodio_mg_100g"] is None and "sal_g" in leido:
        salida["sodio_mg_100g"] = round(leido["sal_g"] / 2.5 * 1000, 1)
    # Valores imposibles por 100 g: mejor vacío que un sello equivocado.
    for k in ["sugars_100g", "saturated_fat_100g", "trans_fat_100g"]:
        if salida[k] is not None and not 0 <= salida[k] <= 100:
            salida[k] = None
    if salida["energia_kcal"] is not None and not 0 <= salida["energia_kcal"] <= 900:
        salida["energia_kcal"] = None
    return salida


def extraer_ingredientes(texto: str) -> str | None:
    """Texto OCR de la etiqueta -> lista de ingredientes en minúscula y sin tildes."""
    t = " ".join((sin_tildes(texto) or "").split())
    m = re.search(r"ingredientes?\s*[:.;]?\s*(.+)", t)
    if not m:
        return t or None
    ingredientes = m.group(1)
    # Se corta donde empieza otra sección típica de la etiqueta.
    fin = re.search(r"\b(contiene|puede contener|alergenos|informacion nutricional|registro sanitario"
                    r"|rsa-|consumase|conservese|fabricado|lote|vence)\b", ingredientes)
    return (ingredientes[:fin.start()] if fin else ingredientes).strip(" .") or None


# ---------- OCR ----------

def ocr_disponible() -> bool:
    return shutil.which("tesseract") is not None


def preparar_imagen(datos: bytes) -> bytes:
    """Gira según la cámara, pasa a gris, agranda y sube el contraste: el OCR lee mejor."""
    from PIL import Image, ImageFilter, ImageOps

    img = ImageOps.exif_transpose(Image.open(io.BytesIO(datos))).convert("L")
    if img.width < 1600:
        f = 1600 / img.width
        img = img.resize((1600, int(img.height * f)), Image.LANCZOS)
    elif img.width > 2600:
        f = 2600 / img.width
        img = img.resize((2600, int(img.height * f)), Image.LANCZOS)
    img = ImageOps.autocontrast(img, cutoff=1).filter(ImageFilter.SHARPEN)
    salida = io.BytesIO()
    img.save(salida, format="PNG")
    return salida.getvalue()


def leer_texto(datos: bytes, modo: int = 6) -> str:
    """Imagen -> texto con Tesseract (español + inglés). modo 6 = un bloque de texto (tablas)."""
    r = subprocess.run(["tesseract", "stdin", "stdout", "-l", "spa+eng", "--psm", str(modo)],
                       input=preparar_imagen(datos), capture_output=True, timeout=40)
    return r.stdout.decode("utf-8", "ignore")
