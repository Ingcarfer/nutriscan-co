"""Clasificador NOVA por REGLAS y limpieza de marcadores.

Open Food Facts asigna el grupo NOVA 4 (ultraprocesado) cuando la lista de
ingredientes contiene ciertos "marcadores" (colorantes, saborizantes, jarabes,
proteínas aisladas...). Aquí se replica esa idea de forma simplificada con los
marcadores de config/nova_marcadores.yaml, para dos usos:

1. Línea de comparación: ¿los modelos aguantan mejor que las reglas cuando el
   texto viene con errores (como el de un OCR) o cortado?
2. Modelo "sin marcadores": se borran los marcadores del texto antes de entrenar.
   Si el modelo sigue acertando, aprendió señales que van más allá de las reglas.

Hay versión en Python (un producto, para la API y los tests) y en Spark
(millones de productos). Ambas usan la MISMA expresión regular.
"""

import re
from functools import lru_cache

from pyspark.sql import Column
from pyspark.sql import functions as F

from nutriscan.config import cargar_marcadores_nova, cargar_modificadores_nova

# Un marcador debe empezar una palabra: no puede ir pegado a una letra o número
# anterior (así "aroma" no se encuentra dentro de "paroma").
_INICIO = r"(?<![a-z0-9])"


@lru_cache
def patron_marcadores() -> str:
    """Una sola expresión regular con todos los marcadores: (?<!...)(?:m1|m2|...)."""
    todos = [m for grupo in cargar_marcadores_nova().values() for m in grupo]
    return _INICIO + "(?:" + "|".join(todos) + ")"


@lru_cache
def patron_borrado() -> str:
    """Marcador completo + adjetivos que lo acompañan antes o después
    ("natural flavor", "aroma natural", "artificial color")."""
    mods = "(?:" + "|".join(cargar_modificadores_nova()) + ")[a-z]*"
    return (rf"(?:{_INICIO}{mods}[\s,]+)?" + patron_marcadores() + rf"[a-z0-9]*(?:\s+{mods}(?![a-z0-9]))?")


@lru_cache
def _patrones_por_grupo() -> dict[str, re.Pattern]:
    # Se agrega [a-z0-9]* para devolver la palabra completa ("acesulfame", no "acesulfam")
    return {g: re.compile(_INICIO + "(?:" + "|".join(ms) + ")[a-z0-9]*")
            for g, ms in cargar_marcadores_nova().items()}


def marcadores_encontrados(texto: str | None) -> dict[str, list[str]]:
    """Grupo -> palabras del texto que son marcadores (para explicar la predicción)."""
    if not texto:
        return {}
    texto = texto.lower()
    salida = {}
    for grupo, patron in _patrones_por_grupo().items():
        hallados = sorted({m.group(0).strip() for m in patron.finditer(texto)})
        if hallados:
            salida[grupo] = hallados
    return salida


def es_ultraprocesado_por_reglas(texto: str | None) -> bool | None:
    """True si hay algún marcador NOVA 4; None si no hay texto."""
    if not texto:
        return None
    return re.search(patron_marcadores(), texto.lower()) is not None


def quitar_marcadores(texto: str | None) -> str | None:
    """Borra cada marcador (palabra completa) y los adjetivos que lo acompañan."""
    if texto is None:
        return None
    return re.sub(patron_borrado(), " ", texto.lower())


# ---------- Versiones Spark (misma expresión regular) ----------

def reglas_spark(col: str = "ingredientes_norm") -> Column:
    """1.0 si el texto tiene algún marcador, 0.0 si no."""
    return F.col(col).rlike(patron_marcadores()).cast("double")


def quitar_marcadores_spark(col: str = "ingredientes_norm") -> Column:
    return F.regexp_replace(F.lower(F.col(col)), patron_borrado(), " ")
