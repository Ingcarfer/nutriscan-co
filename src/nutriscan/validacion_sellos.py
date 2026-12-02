"""Validación del motor de sellos contra empaques reales fotografiados.

Uso:
    python -m nutriscan.validacion_sellos [ruta_del_csv]

Lee docs/validacion/validacion_sellos.csv (ver docs/validacion/INSTRUCCIONES.md),
calcula los sellos de cada producto con el motor y los compara con los sellos que
trae el empaque. Se hacen hasta dos comparaciones:

  - "off":   con los datos de Open Food Facts (capa oro o, si el producto no está,
             la API en línea). Es lo que vería el usuario del prototipo.
  - "tabla": con la tabla nutricional que el equipo anotó de la foto (si la llenó).
             Mide solo las reglas, sin los errores de la base colaborativa.

Exactitud = decisiones correctas (producto x sello) / decisiones evaluables.
Meta del anteproyecto: >= 90 %.
"""

import json
import sys
from pathlib import Path

import pandas as pd
import requests

from nutriscan.config import RAIZ, cargar_proyecto, ruta
from nutriscan.producto import buscar_en_oro, desde_off
from nutriscan.sellos import SELLOS, calcular_sellos

CSV = RAIZ / "docs" / "validacion" / "validacion_sellos.csv"
META = 0.90
SI = {"si", "sí", "s", "1", "true", "x", "yes"}
NO = {"no", "n", "0", "false", ""}


def a_booleano(v) -> bool | None:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    t = str(v).strip().lower()
    return True if t in SI else False if t in NO else None


def _num(v):
    return None if v is None or pd.isna(v) or str(v).strip() == "" else float(str(v).replace(",", "."))


def consultar_api(codigo: str) -> dict | None:
    url = cargar_proyecto()["fuente"]["api_url"].format(codigo=codigo)
    try:
        r = requests.get(url, timeout=15, headers={"User-Agent": "NutriScanCO/1.0 (proyecto academico)"})
        datos = r.json()
    except (requests.RequestException, ValueError):
        return None
    return desde_off(datos["product"]) if datos.get("status") == 1 else None


def comparar(reales: dict, calculados: dict) -> dict:
    """reales y calculados: {sello: True/False/None}. Devuelve aciertos y evaluados."""
    detalle = {}
    for s in SELLOS:
        r, c = reales.get(s), calculados.get(s)
        detalle[s] = None if r is None or c is None else (r == c)
    evaluados = [v for v in detalle.values() if v is not None]
    return {"detalle": detalle, "aciertos": sum(evaluados), "evaluados": len(evaluados),
            "producto_exacto": len(evaluados) == len(SELLOS) and all(evaluados)}


def resumir(comparaciones: list[dict]) -> dict:
    if not comparaciones:
        return {"productos": 0}
    aciertos = sum(c["aciertos"] for c in comparaciones)
    evaluados = sum(c["evaluados"] for c in comparaciones)
    por_sello = {}
    for s in SELLOS:
        vals = [c["detalle"][s] for c in comparaciones if c["detalle"][s] is not None]
        por_sello[s] = {"exactitud": round(sum(vals) / len(vals), 4) if vals else None, "evaluados": len(vals)}
    completos = [c for c in comparaciones if c["evaluados"] == len(SELLOS)]
    exactitud = aciertos / evaluados if evaluados else None
    return {
        "productos": len(comparaciones), "decisiones_evaluadas": evaluados,
        "exactitud": round(exactitud, 4) if exactitud is not None else None,
        "cumple_meta_90": exactitud is not None and exactitud >= META,
        "productos_todos_los_sellos_bien": sum(c["producto_exacto"] for c in completos),
        "productos_con_los_5_sellos_evaluables": len(completos),
        "por_sello": por_sello,
    }


def producto_desde_tabla(fila: dict, base: dict | None) -> dict | None:
    """Usa la tabla nutricional anotada; ingredientes y aditivos se toman de OFF si existen."""
    vals = {k: _num(fila.get(k)) for k in ["energia_kcal_100g", "azucares_g_100g", "grasa_saturada_g_100g",
                                           "grasa_trans_g_100g", "sodio_mg_100g"]}
    if vals["energia_kcal_100g"] is None:
        return None
    base = base or {}
    return {
        "energia_kcal": vals["energia_kcal_100g"], "sugars_100g": vals["azucares_g_100g"],
        "saturated_fat_100g": vals["grasa_saturada_g_100g"], "trans_fat_100g": vals["grasa_trans_g_100g"],
        "sodio_mg_100g": vals["sodio_mg_100g"],
        "es_bebida": a_booleano(fila.get("es_bebida")) or bool(base.get("es_bebida")),
        "aditivos": base.get("aditivos") or [], "ingredientes_norm": base.get("ingredientes_norm"),
        "nova_group": base.get("nova_group"),
    }


def main(ruta_csv: Path = CSV):
    # Se aceptan filas sin código de barras legible: solo se evalúan con la tabla anotada.
    df = pd.read_csv(ruta_csv, dtype={"codigo_barras": str}).dropna(subset=["producto"])
    df["codigo_barras"] = df["codigo_barras"].fillna("").str.replace(r"\D", "", regex=True)
    if df.empty:
        print(f"La plantilla {ruta_csv} está vacía: primero llénenla (ver INSTRUCCIONES.md).")
        return
    oro = buscar_en_oro([c for c in df["codigo_barras"] if c])

    filas, comp = [], {"off": [], "tabla": []}
    for fila in df.to_dict("records"):
        cod = fila["codigo_barras"]
        reales = {s: a_booleano(fila.get(f"sello_{s}")) for s in SELLOS}
        if not cod:
            base, fuente = None, "sin_codigo"
        else:
            base, fuente = (oro[cod], "capa_oro") if cod in oro else (consultar_api(cod), "api")
        if base is None and cod:
            fuente = "no_encontrado"
        for tipo, prod in [("off", base), ("tabla", producto_desde_tabla(fila, base))]:
            if prod is None:
                continue
            calc = calcular_sellos(prod)
            c = comparar(reales, calc)
            comp[tipo].append(c)
            for s in SELLOS:
                filas.append({"codigo_barras": cod, "producto": fila.get("producto"), "datos": tipo,
                              "fuente": fuente if tipo == "off" else "tabla_anotada", "sello": s,
                              "empaque": reales[s], "motor": calc[s], "acierto": c["detalle"][s]})

    resumen = {
        "productos_en_plantilla": len(df),
        "encontrados_en_open_food_facts": len({f["codigo_barras"] for f in filas if f["datos"] == "off"}),
        "meta": META,
        "con_datos_open_food_facts": resumir(comp["off"]),
        "con_tabla_anotada": resumir(comp["tabla"]),
    }
    salida = ruta("reportes")
    pd.DataFrame(filas).to_csv(salida / "validacion_sellos.csv", index=False)
    (salida / "validacion_sellos.json").write_text(json.dumps(resumen, indent=2, ensure_ascii=False))
    print(json.dumps(resumen, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else CSV)
