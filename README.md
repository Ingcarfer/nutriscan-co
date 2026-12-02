# NutriScan CO

Análisis a gran escala del nivel de procesamiento (NOVA) y del etiquetado frontal de
advertencia de los alimentos empacados en Colombia, con la base mundial de
[Open Food Facts](https://world.openfoodfacts.org).

Proyecto final de **Ciencia de Datos y Big Data**, Facultad de Sistemas, ETITC (2026).

- Carlos Alfonso Fernández Salas: ingeniería de datos (ingesta, Spark, almacenamiento, backend)
- Santiago Sandoval Urrego: análisis y modelado (EDA, motor de sellos, modelos)

## Alcance

Según la retroalimentación de la docente, el alcance se divide en un **mínimo entregable**
y unos **extras opcionales**:

| Bloque | Contenido | Alcance |
|---|---|---|
| 0 | Repositorio, entorno, umbrales configurables | Mínimo |
| 1 | Ingesta, capa bronce, informe de calidad y **cobertura de Colombia** | Mínimo |
| 2 | Limpieza (capas plata y oro) y EDA de Colombia frente a Chile, México y Perú | Mínimo |
| 3 | Motor de sellos (Res. 2492/2022) con tests e indicadores por categoría y fabricante | Mínimo |
| 4 | TF-IDF + regresión logística, MLP y K-means. Evaluación **global, con ruido y Colombia, por separado** | Mínimo |
| 5 | API por código de barras (FastAPI) y tablero (Streamlit) | Mínimo |
| 6 | DistilBERT, app de escaneo con cámara/OCR, MongoDB | Opcional |

## Arquitectura (data lake por capas)

```
Open Food Facts (CSV ~9 GB)
        │  src/ (descarga)
        ▼
data/raw      → archivo original, sin tocar
data/bronze   → mismo contenido, en Parquet (rápido de leer)
data/silver   → datos limpios: unidades corregidas, sin duplicados
data/gold     → indicadores y tablas listas para el tablero y la API
```

## Estructura del repositorio

```
config/      Parámetros del proyecto y umbrales de los sellos (editables)
src/nutriscan/  Código Python reutilizable (Spark, sellos, modelos)
notebooks/   Análisis exploratorio y experimentos
app/         API y tablero
tests/       Pruebas automáticas (pytest)
reports/     Informes generados (calidad, cobertura, evaluación)
docs/        Documentación (diccionario de datos, guías)
data/        Datos (NO se suben a GitHub)
```

## Instalación (una sola vez)

Requisitos: Python 3.10 o superior y Java 17 o superior (se probó con Java 21).

```bash
cd nutriscan-co
python3 -m venv .venv               # crea el entorno virtual
source .venv/bin/activate           # lo activa (hacerlo cada vez que abras una terminal)
pip install -r requirements.txt     # instala las librerías
```

La red neuronal usa el perceptrón multicapa de Spark MLlib, así que no necesita librerías extra.
Todo el proyecto corre en un PC local (no se usó Google Colab ni Databricks).

## Verificar que todo funciona

```bash
source .venv/bin/activate
pytest
```

Todas las pruebas deben salir en verde (`passed`).

## Ejecutar el flujo completo

```bash
bash ejecutar_flujo.sh                      # todos los pasos, de la descarga al índice de la API
bash ejecutar_flujo.sh oro modelos          # solo algunos pasos
```

Necesita unos 10 GB de disco y tarda alrededor de 35 minutos (más la descarga de 1,5 GB).
Cada paso guarda su registro en `reports/logs/`. Los resultados se ven en
`notebooks/01_eda.ipynb` y `notebooks/02_modelos.ipynb`. El informe de avance está en
`docs/avance/` (se genera desde `avance.html` con Chrome: Imprimir → Guardar como PDF).

### Comparación con las reglas NOVA

`python -m nutriscan.comparacion` (incluido en el flujo) compara los modelos con un clasificador
por reglas (marcadores de `config/nova_marcadores.yaml`) y con una regresión entrenada **sin**
esos marcadores, en los conjuntos global, de Colombia y con ruido. Resultados en
`reports/modelos/comparacion.csv` y en la sección 6 de `notebooks/02_modelos.ipynb`.

## Prototipo: API y página de consulta por código de barras

Requiere haber ejecutado el flujo (al menos `oro`, `modelo_ligero` e `indice`). El modelo NOVA
para la API ya viene exportado en `app/modelo_nova.json`.

```bash
source .venv/bin/activate
PYTHONPATH=src uvicorn api:app --app-dir app --port 8000
```

- Página del prototipo: http://localhost:8000 (en Chrome para Android también escanea con la cámara)
- Documentación automática de la API: http://localhost:8000/docs
- Ejemplo: http://localhost:8000/producto/7702025186921

La API busca el producto en el índice local (`data/api/productos.sqlite`, 4,85 millones de
productos) y, si no está, en la API pública de Open Food Facts. Devuelve los sellos estimados,
el NOVA de Open Food Facts, la probabilidad de ultraprocesado del modelo y los marcadores
encontrados. La regresión logística se aplica en Python puro (`src/nutriscan/modelo_ligero.py`),
con resultados idénticos a Spark, para no arrancar Spark en cada consulta.

### En el celular (PWA con cámara)

La página es una **PWA**: se puede instalar en el celular como una app y funciona con la cámara.

```bash
bash celular.sh
```

El script inicia la API y abre un túnel temporal de Cloudflare que muestra un enlace
`https://....trycloudflare.com`. Ábrelo en el celular (con datos o cualquier wifi). Hace falta
`https` porque los navegadores solo dan acceso a la cámara en páginas seguras.

- **📷 Escanear**: pide permiso para usar la cámara y lee el código en vivo.
- **🖼️ Tomar foto**: abre la cámara del celular (o la galería) y lee el código de la foto.
- **Instalar**: en Android, botón «Instalar la app» o menú de Chrome → «Instalar app»; en iPhone,
  Safari → Compartir → «Agregar a pantalla de inicio».

La lectura del código usa el detector nativo del navegador cuando existe (Chrome en Android) y,
si no, la librería ZXing (`app/static/vendor/`), así que también funciona en iPhone. Las fotos no
salen del celular: solo se envía el número del código.

### En el servidor (publicada en internet)

La app también corre en un servidor propio, siempre encendida: **https://nutriscan.codefp.com**.
Corre en un contenedor Docker (`despliegue/Dockerfile` y `despliegue/docker-compose.yml`) en el
puerto local 3007, y un túnel de Cloudflare la publica con `https`. Para actualizarla:

```bash
bash despliegue/subir.sh               # sube código + índice (1,35 GB) y reinicia el contenedor
bash despliegue/subir.sh --sin-indice  # solo el código (cuando el índice no cambió)
```

### Productos que no están en Open Food Facts: registro con fotos

Open Food Facts es colaborativa y no tiene todos los productos (sobre todo marcas pequeñas). Si un
código no aparece, la app ofrece **registrarlo con fotos**: tabla nutricional (obligatoria), frente
del producto e ingredientes (opcionales). El servidor lee la tabla con **OCR** (Tesseract, en
`src/nutriscan/ocr_tabla.py`), toma la columna "por 100 g/mL", la persona confirma o corrige los
números y se calculan los sellos con el mismo motor. El producto queda guardado en
`data/registros/<código>/` y aparece en las siguientes consultas.

**Latencia** (`python -m nutriscan.latencia`, con la API corriendo; resultados en `reports/latencia.json`): mediana de 1,3 ms y máximo de 2,8 ms en 300 productos colombianos del índice local; mediana de 0,65 s y máximo de 1,1 s cuando se consulta en línea a Open Food Facts. La meta del anteproyecto era menos de 3 s.

## Tablero (Streamlit)

```bash
source .venv/bin/activate
PYTHONPATH=src streamlit run app/tablero.py
```

Se abre en http://localhost:8501. Tiene seis pestañas: Colombia frente a Chile, México y Perú;
Colombia por categoría y marca; calidad de los datos; modelos NOVA (con la prueba de ruido);
segmentación; y consulta por código de barras. Lee los indicadores de `reports/indicadores/`
(copia pequeña de la capa oro), así que funciona sin ejecutar el flujo completo. Solo la consulta
por código necesita el índice local o internet.

### Validación de los sellos con empaques reales

Ver `docs/validacion/INSTRUCCIONES.md`: se llena `docs/validacion/validacion_sellos.csv` con los
sellos que trae cada empaque fotografiado y se ejecuta `PYTHONPATH=src python -m nutriscan.validacion_sellos`.

## Configuración

- `config/proyecto.yaml`: rutas, tamaño de la muestra de desarrollo, países y memoria de Spark.
- `config/nova_marcadores.yaml`: marcadores de ultraprocesamiento (NOVA 4) para las reglas.
- `config/sellos.yaml`: umbrales de la Resolución 2492 de 2022. Si la norma cambia, se edita
  solo este archivo.

## Licencia de los datos

Los datos de Open Food Facts se publican bajo la
[Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/1-0/) y sus contenidos
bajo la Database Contents License. Toda base derivada se comparte con la misma licencia.
Los resultados del proyecto son **estimaciones informativas**, no un concepto oficial de
cumplimiento normativo.
