"""Paso 5b: ¿los modelos aportan algo más que las reglas de Open Food Facts?

Uso (después de `python -m nutriscan.modelos`):
    python -m nutriscan.comparacion

Responde a la retroalimentación de la docente: como la etiqueta NOVA de Open
Food Facts sale de reglas sobre los ingredientes, un F1 alto con texto limpio
dice poco. Aquí se comparan, con los MISMOS conjuntos de prueba (global,
Colombia y con ingredientes dañados):

  - reglas:               NOVA 4 si el texto tiene algún marcador (reglas_nova.py).
  - regresion_logistica:  el modelo base ya entrenado (models/).
  - red_neuronal:         la red ya entrenada (models/).
  - rl_sin_marcadores:    regresión logística entrenada y evaluada con los
                          marcadores BORRADOS del texto. Si acierta, aprendió
                          señales distintas a las de las reglas (tipo de
                          producto, combinaciones de ingredientes...).

Salida: reports/modelos/comparacion.csv y comparacion_resumen.json.
"""

import json
import time

import pandas as pd
from pyspark.ml import Pipeline
from pyspark.ml.classification import LogisticRegression
from pyspark.sql import functions as F

from nutriscan.config import cargar_proyecto, ruta
from nutriscan.modelos import cargar_modelos, con_ruido, evaluar, pipeline_texto, preparar_datos
from nutriscan.reglas_nova import quitar_marcadores_spark, reglas_spark
from nutriscan.spark import crear_spark


def main():
    inicio = time.time()
    cfg = cargar_proyecto()["modelado"]
    salida = ruta("reportes") / "modelos"
    spark = crear_spark("comparacion")
    spark.sparkContext.setLogLevel("ERROR")

    entrena, _, prueba, colombia = preparar_datos(spark)
    texto, lr, selector, rn = cargar_modelos()

    # Modelo sin marcadores: se borran los marcadores ANTES de vectorizar
    t0 = time.time()
    entrena_sm = entrena.withColumn("ingredientes_norm", quitar_marcadores_spark()).cache()
    texto_sm = Pipeline(stages=pipeline_texto(cfg)).fit(entrena_sm)
    tr_sm = texto_sm.transform(entrena_sm).select("features", "label").cache()
    lr_cfg = cfg["regresion_logistica"]
    lr_sm = LogisticRegression(maxIter=lr_cfg["iteraciones"], regParam=lr_cfg["regularizacion"]).fit(tr_sm)
    seg_sm = time.time() - t0
    # Proporción de productos de entrenamiento que quedan sin ningún marcador
    prop_con_marcador = entrena.agg(F.avg(reglas_spark())).first()[0]

    conjuntos = {"global": prueba, "colombia": colombia}
    for nivel in cfg["ruido"]["niveles"]:
        conjuntos[f"global_errores_{int(nivel * 100)}"] = con_ruido(prueba, nivel, "errores", cfg["semilla"])
        conjuntos[f"colombia_errores_{int(nivel * 100)}"] = con_ruido(colombia, nivel, "errores", cfg["semilla"])
    for nivel in cfg["ruido"]["truncado"]:
        conjuntos[f"global_truncado_{int(nivel * 100)}"] = con_ruido(prueba, nivel, "truncado", cfg["semilla"])
        conjuntos[f"colombia_truncado_{int(nivel * 100)}"] = con_ruido(colombia, nivel, "truncado", cfg["semilla"])

    filas = []
    for nombre_conj, conj in conjuntos.items():
        conj = conj.cache()
        x = texto.transform(conj).select("features", "label")
        conj_sm = conj.withColumn("ingredientes_norm", quitar_marcadores_spark())
        preds = {
            "reglas": conj.select("label", reglas_spark().alias("prediction")),
            "regresion_logistica": lr.transform(x),
            "red_neuronal": rn.transform(
                selector.transform(x).select(F.col("features_rn").alias("features"), "label")),
            "rl_sin_marcadores": lr_sm.transform(texto_sm.transform(conj_sm).select("features", "label")),
        }
        for nombre_mod, pred in preds.items():
            met = evaluar(pred)
            filas.append({"modelo": nombre_mod, "conjunto": nombre_conj, **met})
            print(f"{nombre_conj:24s} {nombre_mod:20s} F1={met['f1']:.3f} F1macro={met['f1_macro']:.3f}",
                  flush=True)
        conj.unpersist()

    pd.DataFrame(filas).to_csv(salida / "comparacion.csv", index=False)

    vocab = texto_sm.stages[3].vocabulary
    coef = lr_sm.coefficients.toArray()
    pal = pd.DataFrame({"termino": vocab, "coeficiente": coef}).sort_values("coeficiente")
    pd.concat([pal.head(25), pal.tail(25)]).to_csv(salida / "palabras_clave_sin_marcadores.csv", index=False)

    resumen = {
        "proporcion_entrenamiento_con_marcador": round(prop_con_marcador, 4),
        "segundos_rl_sin_marcadores": round(seg_sm, 1),
        "segundos_total": round(time.time() - inicio, 1),
    }
    (salida / "comparacion_resumen.json").write_text(json.dumps(resumen, indent=2, ensure_ascii=False))
    print(json.dumps(resumen, indent=2, ensure_ascii=False))
    spark.stop()


if __name__ == "__main__":
    main()
