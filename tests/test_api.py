import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import api  # noqa: E402

GALLETA = {
    "code": "0000000000017", "product_name": "Galleta de prueba", "marca": "x", "image_url": None,
    "categoria": "Galletas", "es_colombia": True, "energia_kcal": 480.0, "sugars_100g": 30.0,
    "saturated_fat_100g": 10.0, "trans_fat_100g": 0.0, "sodio_mg_100g": 350.0, "es_bebida": False,
    "aditivos": [], "nova_group": 4,
    "ingredientes_norm": "harina de trigo, azucar, aceite de palma, jarabe de glucosa, lecitina de soya, saborizante",
}


@pytest.fixture
def cliente(monkeypatch):
    monkeypatch.setattr(api, "buscar_producto",
                        lambda c, en_linea: (GALLETA, "prueba") if c == "17" else (None, None))
    return TestClient(api.app)


def test_producto_encontrado(cliente):
    r = cliente.get("/producto/17")
    assert r.status_code == 200
    d = r.json()
    assert d["sellos"]["azucares"]["sello"] is True
    assert d["sellos"]["sodio"]["sello"] is True
    assert d["sellos"]["edulcorantes"]["sello"] is False
    assert d["nova"]["reglas"]["ultraprocesado"] is True
    assert 0 <= d["nova"]["modelo"]["probabilidad_ultraprocesado"] <= 1
    assert "aviso" in d and d["tiempo_ms"] >= 0


def test_producto_no_encontrado(cliente):
    assert cliente.get("/producto/99999999").status_code == 404


def test_codigo_invalido(cliente):
    assert cliente.get("/producto/abc").status_code == 400


def test_variantes_upc_ean():
    assert api.variantes("016000157606") == ["016000157606", "0016000157606", "16000157606"]


def test_pagina_principal(cliente):
    r = cliente.get("/")
    assert r.status_code == 200 and "NutriScan" in r.text


def test_archivos_de_la_pwa(cliente):
    m = cliente.get("/manifest.webmanifest")
    assert m.status_code == 200 and m.json()["display"] == "standalone"
    sw = cliente.get("/sw.js")
    assert sw.status_code == 200 and "javascript" in sw.headers["content-type"]
    assert cliente.get("/static/icono-512.png").status_code == 200
    assert cliente.get("/static/vendor/zxing.min.js").status_code == 200
