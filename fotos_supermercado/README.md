# Fotos de supermercado (validación del motor de sellos)

76 fotos tomadas el 30 nov. y el 1 dic. de 2026 de 21 empaques reales: el frente con los sellos,
la tabla nutricional y el código de barras.

- `indice_fotos.csv` relaciona el nombre corto que usa `docs/validacion/validacion_sellos.csv`
  (columna `foto`, por ejemplo `f03`) con el archivo y el producto. Las fotos sin producto son
  tomas adicionales de un empaque ya incluido.
- Resultados: `reports/validacion_sellos.json` (98,8 % de exactitud con la tabla del empaque y
  89,7 % con los datos de Open Food Facts). Detalle en la sección 6 del informe final.
- Para recalcular: `PYTHONPATH=src python -m nutriscan.validacion_sellos`.
