"""Un producto suelto: convertir la respuesta de la API de Open Food Facts al
mismo formato de la capa plata, para que el motor de sellos y las reglas NOVA
funcionen igual que en el flujo de Spark.

Las conversiones son las mismas de plata.py:
  - sodio (mg) = sodio (g) x 1000; si falta, sodio = sal / 2,5
  - energía (kcal): reportada; si no, kJ / 4,184; si no, Atwater (4-4-9)
  - ingredientes en minúscula y sin tildes
  - valores imposibles (negativos, > 100 g o > 900 kcal) -> tabla anulada
"""

from nutriscan.config import cargar_sellos

_TILDES = str.maketrans("áàäâãéèëêíìïîóòöôõúùüûñç", "aaaaaeeeeiiiiooooouuuunc")
_NUTRIENTES = {
    "fat_100g": "fat_100g", "saturated_fat_100g": "saturated-fat_100g",
    "trans_fat_100g": "trans-fat_100g", "carbohydrates_100g": "carbohydrates_100g",
    "sugars_100g": "sugars_100g", "proteins_100g": "proteins_100g",
    "salt_100g": "salt_100g", "sodium_100g": "sodium_100g",
}


def sin_tildes(texto: str | None) -> str | None:
    if texto is None or not str(texto).strip():
        return None
    return str(texto).lower().translate(_TILDES)


def _numero(v) -> float | None:
    try:
        return None if v is None or v == "" else float(v)
    except (TypeError, ValueError):
        return None


def desde_off(p: dict) -> dict:
    """p = campo "product" de https://world.openfoodfacts.org/api/v2/product/<codigo>.json"""
    n = p.get("nutriments") or {}
    v = {k: _numero(n.get(off)) for k, off in _NUTRIENTES.items()}
    kcal, kj = _numero(n.get("energy-kcal_100g")), _numero(n.get("energy-kj_100g"))

    imposible = any(x is not None and not 0 <= x <= 100 for x in v.values()) \
        or (kcal is not None and not 0 <= kcal <= 900) or (kj is not None and not 0 <= kj <= 900 * 4.184)
    if imposible:
        v = {k: None for k in v}
        kcal = kj = None

    sodio_g = v["sodium_100g"] if v["sodium_100g"] is not None else (
        v["salt_100g"] / 2.5 if v["salt_100g"] is not None else None)
    at = cargar_sellos()["energia_kcal_por_gramo"]
    partes = [v["carbohydrates_100g"], v["proteins_100g"], v["fat_100g"]]
    atwater = None if None in partes else (partes[0] * at["carbohidratos"] + partes[1] * at["proteinas"]
                                           + partes[2] * at["grasas"])
    energia = kcal if kcal is not None else (kj / 4.184 if kj is not None else atwater)

    nova = p.get("nova_group")
    categorias = p.get("categories_tags") or []
    return {
        "code": p.get("code") or p.get("_id"),
        "product_name": p.get("product_name_es") or p.get("product_name"),
        "marca": (p.get("brands") or "").split(",")[0].strip().lower() or None,
        "image_url": p.get("image_front_url") or p.get("image_url"),
        "energia_kcal": energia,
        "sugars_100g": v["sugars_100g"],
        "saturated_fat_100g": v["saturated_fat_100g"],
        "trans_fat_100g": v["trans_fat_100g"],
        "sodio_mg_100g": sodio_g * 1000 if sodio_g is not None else None,
        "es_bebida": "en:beverages" in categorias,
        "aditivos": p.get("additives_tags") or [],
        "ingredientes_norm": sin_tildes(p.get("ingredients_text_es") or p.get("ingredients_text")),
        "nova_group": int(nova) if nova not in (None, "") else None,
        "es_colombia": "en:colombia" in (p.get("countries_tags") or []),
    }


# ---------- Búsqueda en la capa oro (sin Spark, con pyarrow) ----------

COLUMNAS_ORO = [
    "code", "product_name", "marca", "image_url", "categoria", "pais_grupo", "es_colombia",
    "energia_kcal", "sugars_100g", "saturated_fat_100g", "trans_fat_100g", "sodio_mg_100g",
    "es_bebida", "aditivos", "ingredientes_norm", "nova_group",
    "sello_azucares", "sello_grasas_saturadas", "sello_grasas_trans", "sello_sodio",
    "sello_edulcorantes", "n_sellos", "aplica", "evaluable",
]


def buscar_en_oro(codigos: list[str], carpeta=None) -> dict[str, dict]:
    """Devuelve {codigo: fila} de los códigos que estén en data/gold/productos."""
    import pyarrow.dataset as ds

    from nutriscan.config import ruta
    carpeta = carpeta or ruta("gold") / "productos"
    if not carpeta.exists() or not codigos:
        return {}
    tabla = ds.dataset(str(carpeta), format="parquet", partitioning="hive").to_table(
        columns=[c for c in COLUMNAS_ORO if c != "pais_grupo"] + ["pais_grupo"],
        filter=ds.field("code").isin([str(c) for c in codigos]))
    return {f["code"]: f for f in tabla.to_pylist()}
