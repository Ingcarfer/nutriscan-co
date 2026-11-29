import pytest

from nutriscan.producto import desde_off, sin_tildes
from nutriscan.sellos import calcular_sellos

GASEOSA_OFF = {
    "code": "7702535011119", "product_name": "Gaseosa", "brands": "Marca X, Otra",
    "categories_tags": ["en:beverages", "en:sodas"], "countries_tags": ["en:colombia"],
    "ingredients_text_es": "Agua carbonatada, azúcar, colorante caramelo, ácido fosfórico",
    "additives_tags": ["en:e150d", "en:e338"], "nova_group": 4,
    "nutriments": {"energy-kj_100g": 176, "sugars_100g": 10.5, "fat_100g": 0,
                   "saturated-fat_100g": 0, "carbohydrates_100g": 10.5, "proteins_100g": 0,
                   "salt_100g": 0.025},
}


def test_conversiones_iguales_a_la_capa_plata():
    p = desde_off(GASEOSA_OFF)
    assert p["energia_kcal"] == pytest.approx(176 / 4.184)
    assert p["sodio_mg_100g"] == pytest.approx(10.0)  # 0,025 g de sal / 2,5 = 0,01 g
    assert p["es_bebida"] and p["es_colombia"]
    assert p["marca"] == "marca x"
    assert p["ingredientes_norm"].startswith("agua carbonatada, azucar")


def test_tabla_imposible_se_anula():
    malo = dict(GASEOSA_OFF, nutriments={"sugars_100g": 250, "energy-kcal_100g": 300})
    p = desde_off(malo)
    assert p["sugars_100g"] is None and p["energia_kcal"] is None


def test_funciona_con_el_motor_de_sellos():
    s = calcular_sellos(desde_off(GASEOSA_OFF))
    assert s["azucares"] is True and s["edulcorantes"] is False


def test_sin_tildes():
    assert sin_tildes("Azúcar, Ñame") == "azucar, name"
    assert sin_tildes("  ") is None
