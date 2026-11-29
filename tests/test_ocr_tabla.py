"""Lectura de la tabla nutricional a partir del texto que entrega el OCR."""
from nutriscan.ocr_tabla import extraer_ingredientes, extraer_nutrientes

# Formato colombiano (Res. 810): primero "por 100 g", luego "por porción" y %VD.
TABLA_GALLETA = """
Información Nutricional
Tamaño de porción: 1 paquete (30 g)
Porciones por envase: Aprox. 6
                     Por 100 g   Por porción
Calorías (kcal)        480          144
Grasa total (g)        22           6.6       8%
Grasa saturada (g)     10           3         15%
Grasa trans (mg)       150          45
Carbohidratos totales (g) 64        19
Azúcares totales (g)   30           9
Azúcares añadidos (g)  27           8
Proteína (g)           6            1.8
Sodio (mg)             350          105       4%
"""

# Bebida, con la columna "por porción" PRIMERO y errores típicos del OCR (O en vez de 0, coma decimal).
TABLA_BEBIDA = """
INFORMACION NUTRICIONAL
Por porción (250 mL)   Por 100 mL
Energía 95 kcal  38 kcal
Grasa saturada  O g  O g
Azúcares totales 23,5 g  9,4 g
Sodio 3O mg 12 mg
"""


def test_tabla_colombiana_por_100_g():
    v = extraer_nutrientes(TABLA_GALLETA)
    assert v["energia_kcal"] == 480
    assert v["saturated_fat_100g"] == 10
    assert v["trans_fat_100g"] == 0.15          # 150 mg -> 0,15 g
    assert v["sugars_100g"] == 27               # usa los azúcares AÑADIDOS
    assert v["sodio_mg_100g"] == 350
    assert v["es_bebida"] is False


def test_bebida_con_columna_100_ml_en_segundo_lugar():
    v = extraer_nutrientes(TABLA_BEBIDA)
    assert v["es_bebida"] is True
    assert v["energia_kcal"] == 38
    assert v["sugars_100g"] == 9.4
    assert v["saturated_fat_100g"] == 0
    assert v["sodio_mg_100g"] == 12
    assert v["trans_fat_100g"] is None          # no estaba en la tabla


def test_texto_ilegible_no_inventa_valores():
    v = extraer_nutrientes("@@ ### foto borrosa ###")
    assert all(v[k] is None for k in v if k != "es_bebida")


def test_valor_imposible_se_descarta():
    assert extraer_nutrientes("Azúcares totales 350 g 100 g")["sugars_100g"] is None


def test_ingredientes():
    t = "INGREDIENTES: Harina de trigo, azúcar, aceite de palma, lecitina de soya. CONTIENE GLUTEN. Lote 123"
    assert extraer_ingredientes(t) == "harina de trigo, azucar, aceite de palma, lecitina de soya"


def test_texto_real_de_tesseract_con_g_leida_como_9():
    # Salida real de Tesseract con una foto torcida y borrosa: "(g)" sale como "(9)".
    texto = """Información Nutricional
Tamaño de porción: 1 paquete (30 9)
Por 100 y Por porción
Calorías (kcal) 480 144
Grasa total (9) 22 6,6
Grasa saturada (9) 10 3
Grasa trans (mg) 150 45
| Carbohidratos totales (9) 64 19
Azúcares totales (9) 30 9
Azúcares añadidos (9) 21 8
Sodio (mg) 350 105"""
    v = extraer_nutrientes(texto)
    assert v["saturated_fat_100g"] == 10
    assert v["sugars_100g"] == 21
    assert v["energia_kcal"] == 480 and v["sodio_mg_100g"] == 350 and v["trans_fat_100g"] == 0.15
