from pathlib import Path

from streamlit.testing.v1 import AppTest

TABLERO = Path(__file__).resolve().parents[1] / "app" / "tablero.py"


def test_tablero_carga_sin_errores():
    at = AppTest.from_file(str(TABLERO), default_timeout=60).run()
    assert not at.exception
    etiquetas = [m.label for m in at.metric]
    assert "Productos colombianos" in etiquetas
    assert len(at.tabs) == 6
