from nutriscan.validacion_sellos import a_booleano, comparar, producto_desde_tabla, resumir


def test_a_booleano_acepta_si_y_no():
    assert a_booleano("Sí") is True and a_booleano("si") is True and a_booleano("x") is True
    assert a_booleano("no") is False and a_booleano("") is False
    assert a_booleano(float("nan")) is None and a_booleano("quizas") is None


def test_comparar_ignora_sellos_no_evaluables():
    reales = {"azucares": True, "grasas_saturadas": False, "grasas_trans": False,
              "sodio": True, "edulcorantes": False}
    calc = {"azucares": True, "grasas_saturadas": True, "grasas_trans": False,
            "sodio": None, "edulcorantes": False}
    c = comparar(reales, calc)
    assert (c["aciertos"], c["evaluados"]) == (3, 4)
    assert c["producto_exacto"] is False


def test_resumir_calcula_exactitud_y_meta():
    bien = comparar({"azucares": True}, {"azucares": True})
    mal = comparar({"azucares": True}, {"azucares": False})
    r = resumir([bien] * 9 + [mal])
    assert r["exactitud"] == 0.9 and r["cumple_meta_90"] is True
    assert r["por_sello"]["azucares"]["evaluados"] == 10


def test_producto_desde_tabla_anotada():
    fila = {"energia_kcal_100g": "42", "azucares_g_100g": "10,5", "grasa_saturada_g_100g": "0",
            "grasa_trans_g_100g": "", "sodio_mg_100g": "10", "es_bebida": "si"}
    p = producto_desde_tabla(fila, None)
    assert p["sugars_100g"] == 10.5 and p["trans_fat_100g"] is None and p["es_bebida"] is True
    assert producto_desde_tabla({"energia_kcal_100g": ""}, None) is None
