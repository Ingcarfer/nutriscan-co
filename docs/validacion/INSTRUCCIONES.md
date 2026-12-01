# Validación del motor de sellos con productos fotografiados

En el anteproyecto se prometió revisar el motor de sellos con **30 productos colombianos
fotografiados** y lograr una **exactitud de al menos 90 %**. Esta carpeta contiene la plantilla.

## 1. Elegir los productos (unos 30)

Busquen variedad: gaseosas, jugos, galletas, snacks, lácteos, cereales, embutidos, salsas, pan,
productos "light" o "cero" (para el sello de edulcorantes) y **algunos sin sellos** (agua, arroz,
leche entera, atún en agua...). Si un producto no tiene ningún sello, también sirve.

## 2. Tomar dos fotos de cada producto

1. **El frente**, donde se vean los octágonos negros ("EXCESO EN ...", "CONTIENE EDULCORANTE").
2. **El código de barras** (los números de abajo).

Opcional, pero muy útil: una tercera foto de la **tabla nutricional**.

Guarden las fotos en `docs/validacion/fotos/`, con el código de barras como nombre
(por ejemplo `7702535011119_frente.jpg`). No es obligatorio subirlas a GitHub.

## 3. Llenar `validacion_sellos.csv` (una fila por producto)

Ábranlo con LibreOffice Calc o Excel y **guárdenlo como CSV** (separado por comas).

| Columna | Qué poner | Obligatoria |
|---|---|---|
| `codigo_barras` | Los números del código de barras, sin espacios (si no se ve, se deja vacío y el producto solo se evalúa con la tabla) | Recomendada |
| `producto`, `marca` | Nombre y marca | Sí |
| `sello_azucares` | `si` si el empaque trae "EXCESO EN AZÚCARES", si no `no` | Sí |
| `sello_grasas_saturadas` | `si` / `no` | Sí |
| `sello_grasas_trans` | `si` / `no` | Sí |
| `sello_sodio` | `si` / `no` | Sí |
| `sello_edulcorantes` | `si` / `no` ("CONTIENE EDULCORANTE") | Sí |
| `foto` | Nombre del archivo de la foto | No |
| `energia_kcal_100g` ... `sodio_mg_100g` | Valores **por 100 g (o 100 ml)** de la tabla nutricional | No |
| `es_bebida` | `si` si es una bebida | No |
| `notas` | Cualquier cosa rara (empaque viejo, sello tapado...) | No |

**Ojo con la tabla nutricional:** muchas tablas colombianas traen la columna "por 100 g" y la
columna "por porción". Usen **siempre la de 100 g o 100 ml**. El sodio va en **mg**.

## 4. Calcular la exactitud

```bash
source .venv/bin/activate
PYTHONPATH=src python -m nutriscan.validacion_sellos
```

El resultado queda en `reports/validacion_sellos.json` (resumen) y `reports/validacion_sellos.csv`
(detalle por producto y sello). Se calculan dos exactitudes:

- **Con los datos de Open Food Facts**: lo que vería un usuario del prototipo.
- **Con la tabla nutricional que ustedes anotaron** (si la llenaron): mide solo el motor de reglas,
  sin los errores de la base de datos.
