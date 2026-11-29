from nutriscan.reglas_nova import (es_ultraprocesado_por_reglas, marcadores_encontrados,
                                   quitar_marcadores, quitar_marcadores_spark, reglas_spark)
from nutriscan.spark import crear_spark

GASEOSA = "agua carbonatada, azucar, colorante caramelo, acido fosforico, saborizante natural, cafeina"
ARROZ = "arroz blanco"
GALLETA_EN = "wheat flour, sugar, palm oil, glucose syrup, soy lecithin, natural flavor, e322"


def test_detecta_marcadores_en_espanol_e_ingles():
    assert es_ultraprocesado_por_reglas(GASEOSA) is True
    assert es_ultraprocesado_por_reglas(GALLETA_EN) is True
    assert es_ultraprocesado_por_reglas(ARROZ) is False
    assert es_ultraprocesado_por_reglas(None) is None


def test_marcador_debe_iniciar_palabra():
    # "lactos" no debe encontrarse dentro de otra palabra, ni "e150" dentro de "e1500"
    assert es_ultraprocesado_por_reglas("galactosa natural") is False
    assert es_ultraprocesado_por_reglas("lote e1500") is False
    assert es_ultraprocesado_por_reglas("color caramelo (e150d)") is True


def test_marcadores_encontrados_por_grupo():
    m = marcadores_encontrados(GASEOSA)
    assert "colorantes" in m and "saborizantes" in m
    assert "edulcorantes" not in m


def test_quitar_marcadores_deja_solo_lo_demas():
    limpio = quitar_marcadores(GASEOSA)
    assert "colorante" not in limpio and "saborizante" not in limpio
    assert "agua" in limpio and "cafeina" in limpio
    assert es_ultraprocesado_por_reglas(limpio) is False


def test_spark_coincide_con_python():
    spark = crear_spark("test-reglas")
    textos = [GASEOSA, ARROZ, GALLETA_EN, "galactosa natural", "leche entera, lactosa",
              "sugar, natural flavor, salt, artificial color, natural cheese", "小麦粉, 香料"]
    df = spark.createDataFrame([(t,) for t in textos], ["ingredientes_norm"])
    filas = df.select(reglas_spark().alias("r"), quitar_marcadores_spark().alias("q")).collect()
    for t, fila in zip(textos, filas):
        assert bool(fila["r"]) == es_ultraprocesado_por_reglas(t)
        assert fila["q"] == quitar_marcadores(t)
    spark.stop()


def test_quitar_marcadores_borra_adjetivos_que_los_acompanan():
    t = quitar_marcadores("sugar, natural flavor, salt, aroma natural, artificial color, natural cheese")
    assert "natural" not in t.replace("natural cheese", "") and "artificial" not in t
    assert "natural cheese" in t  # "natural" sin marcador al lado se conserva
    assert "sugar" in t and "salt" in t


def test_marcadores_en_otros_idiomas():
    assert es_ultraprocesado_por_reglas("suiker, kleurstof e150") is True
    assert es_ultraprocesado_por_reglas("farina, aromi naturali") is True
    assert es_ultraprocesado_por_reglas("小麦粉, 香料") is True
