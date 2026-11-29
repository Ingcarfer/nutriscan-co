"""Modelo NOVA "ligero" para la API: la regresión logística de Spark, exportada a
un JSON y aplicada con Python puro (sin arrancar Spark).

¿Por qué? Arrancar Spark tarda unos 10 s y cada predicción con Spark tarda casi
un segundo, lo que pone en riesgo la meta del anteproyecto (< 3 s por consulta).
El modelo es una fórmula sencilla, así que se puede reproducir exactamente:

  texto -> palabras -> pares de palabras -> conteos de los 5000 términos
        -> x IDF -> puntaje = coeficientes · x + intercepto
        -> probabilidad de NOVA 4 = 1 / (1 + e^-puntaje)

Uso:
    python -m nutriscan.modelo_ligero   # exporta app/modelo_nova.json y verifica
                                        # que dé lo mismo que Spark
"""

import json
import math
import re
from collections import Counter
from pathlib import Path

from nutriscan.config import RAIZ

ARCHIVO = RAIZ / "app" / "modelo_nova.json"
# Equivale al patrón de Spark [^\p{L}\p{N}]+ : todo lo que no sea letra o número separa palabras.
_SEPARADOR = re.compile(r"[\W_]+")


def terminos(texto: str) -> list[str]:
    """Igual que RegexTokenizer(minTokenLength=2) + NGram(2) + concat de pipeline_texto()."""
    palabras = [p for p in _SEPARADOR.split(texto.lower()) if len(p) >= 2]
    pares = [f"{a} {b}" for a, b in zip(palabras, palabras[1:])]
    return palabras + pares


class ModeloNova:
    def __init__(self, archivo: Path = ARCHIVO):
        d = json.loads(Path(archivo).read_text(encoding="utf-8"))
        self.indice = {t: i for i, t in enumerate(d["vocabulario"])}
        self.vocabulario = d["vocabulario"]
        self.idf, self.coef, self.intercepto = d["idf"], d["coeficientes"], d["intercepto"]

    def explicar(self, texto: str) -> list[tuple[str, float]]:
        """Aporte de cada término del texto al puntaje (positivo = empuja a NOVA 4)."""
        conteos = Counter(t for t in terminos(texto) if t in self.indice)
        return [(t, n * self.idf[self.indice[t]] * self.coef[self.indice[t]]) for t, n in conteos.items()]

    def probabilidad(self, texto: str | None) -> float | None:
        """Probabilidad de que el producto sea ultraprocesado (NOVA 4)."""
        if not texto or len(texto) < 3:
            return None
        puntaje = self.intercepto + sum(a for _, a in self.explicar(texto))
        return 1 / (1 + math.exp(-puntaje))


def exportar():
    """Lee los modelos de Spark (models/) y escribe app/modelo_nova.json."""
    from nutriscan.modelos import cargar_modelos
    from nutriscan.spark import crear_spark
    spark = crear_spark("exportar-modelo")
    texto, lr, _, _ = cargar_modelos()
    d = {
        "descripcion": "TF-IDF + regresión logística (NOVA 4 frente al resto). Exportado de Spark MLlib.",
        "vocabulario": list(texto.stages[3].vocabulary),
        "idf": [float(x) for x in texto.stages[4].idf.toArray()],
        "coeficientes": [float(x) for x in lr.coefficients.toArray()],
        "intercepto": float(lr.intercept),
    }
    ARCHIVO.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    print(f"Modelo exportado a {ARCHIVO} ({ARCHIVO.stat().st_size / 1024:.0f} KB)")
    return spark, texto, lr


def verificar(spark, texto, lr, n: int = 5000) -> dict:
    """Compara Python puro contra Spark en n productos al azar."""
    from pyspark.ml.functions import vector_to_array
    from pyspark.sql import functions as F

    from nutriscan.config import ruta
    df = (spark.read.parquet(str(ruta("gold") / "productos"))
          .filter(F.length("ingredientes_norm") >= 3).select("code", "ingredientes_norm")
          .sample(0.002, seed=7).limit(n))
    pred = lr.transform(texto.transform(df)).select(
        "ingredientes_norm", vector_to_array("probability")[1].alias("p")).collect()
    m = ModeloNova()
    dif = [abs(m.probabilidad(r["ingredientes_norm"]) - r["p"]) for r in pred]
    iguales = sum((m.probabilidad(r["ingredientes_norm"]) >= 0.5) == (r["p"] >= 0.5) for r in pred)
    res = {"productos": len(pred), "misma_clase_pct": round(iguales / len(pred) * 100, 2),
           "diferencia_max_probabilidad": round(max(dif), 6),
           "diferencia_media_probabilidad": round(sum(dif) / len(dif), 8)}
    print(json.dumps(res, indent=2))
    return res


if __name__ == "__main__":
    from nutriscan.config import ruta
    s, t, l = exportar()
    r = verificar(s, t, l)
    (ruta("reportes") / "modelos" / "modelo_ligero_verificacion.json").write_text(json.dumps(r, indent=2))
    s.stop()
