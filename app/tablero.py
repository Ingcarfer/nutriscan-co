"""Tablero de NutriScan CO (Streamlit).

Ejecutar (desde la raíz del repositorio, con el entorno activado):
    PYTHONPATH=src streamlit run app/tablero.py

Lee solo archivos pequeños ya calculados:
  - reports/indicadores/  (copia de data/gold/indicadores/, para que el tablero
                           funcione sin ejecutar el flujo completo)
  - reports/modelos/, reports/segmentacion/, reports/cobertura_colombia.json
La pestaña "Consultar producto" usa el índice local (data/api/productos.sqlite).
"""

import json
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "app"))
REP = RAIZ / "reports"
IND = RAIZ / "data" / "gold" / "indicadores"
if not IND.exists():
    IND = REP / "indicadores"

# Colores fijos por entidad (nunca por posición): validados para daltonismo.
PAISES = {"colombia": "Colombia", "chile": "Chile", "mexico": "México", "peru": "Perú", "otros": "Resto del mundo"}
COLOR_PAIS = {"Colombia": "#257de0", "Chile": "#f47230", "México": "#00b894", "Perú": "#f2a600",
              "Resto del mundo": "#9c9c9c"}
SELLOS = {"pct_azucares": "Azúcares", "pct_grasas_saturadas": "Grasas saturadas",
          "pct_grasas_trans": "Grasas trans", "pct_sodio": "Sodio", "pct_edulcorantes": "Edulcorantes"}
MODELOS = {"reglas": "Reglas (marcadores)", "regresion_logistica": "Regresión logística",
           "red_neuronal": "Red neuronal", "rl_sin_marcadores": "Regresión sin marcadores"}
COLOR_MODELO = {"Reglas (marcadores)": "#9c9c9c", "Regresión logística": "#257de0",
                "Red neuronal": "#f47230", "Regresión sin marcadores": "#00b894"}
AZUL = "#257de0"
CATEGORIAS = {
    "Biscuits and cakes": "Galletas y ponqués", "Milk and yogurt": "Leche y yogur", "Sweets": "Dulces",
    "Breakfast cereals": "Cereales de desayuno", "Bread": "Pan", "Cereals": "Cereales y harinas",
    "Dressings and sauces": "Aderezos y salsas", "Sweetened beverages": "Bebidas azucaradas",
    "Appetizers": "Pasabocas", "Chocolate products": "Chocolates", "Plant-based milk substitutes": "Bebidas vegetales",
    "Nuts": "Frutos secos", "Artificially sweetened beverages": "Bebidas con edulcorantes", "Cheese": "Quesos",
    "Fats": "Grasas y aceites", "Fish and seafood": "Pescados y mariscos", "Processed meat": "Carnes procesadas",
    "Legumes": "Leguminosas", "Dried fruits": "Frutas deshidratadas", "Eggs": "Huevos",
}


def escala(colores: dict) -> alt.Scale:
    return alt.Scale(domain=list(colores), range=list(colores.values()))


def num(x, dec=1) -> str:
    """Formato colombiano: 1.234,5"""
    return f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


@st.cache_data
def leer(nombre: str) -> pd.DataFrame:
    return pd.read_csv(IND / nombre)


st.set_page_config(page_title="NutriScan CO", page_icon="🥫", layout="wide")
st.title("NutriScan CO")
st.caption("Sellos de advertencia (Res. 2492 de 2022) y nivel de procesamiento (NOVA) de los alimentos "
           "empacados en Colombia, con la base mundial de Open Food Facts (volcado del 18 nov. 2026).")

cob = json.loads((REP / "cobertura_colombia.json").read_text())
sellos_pais = leer("sellos_por_pais.csv").assign(pais=lambda d: d.pais_grupo.map(PAISES))
nova_pais = leer("nova_por_pais.csv").assign(pais=lambda d: d.pais_grupo.map(PAISES))
co = sellos_pais.set_index("pais_grupo").loc["colombia"]
nova4_co = nova_pais[(nova_pais.pais_grupo == "colombia") & (nova_pais.nova_group == 4)].pct.iloc[0]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Productos procesados (mundo)", num(cob["productos_mundo"], 0))
c2.metric("Productos colombianos", num(cob["productos_colombia"], 0))
c3.metric("Con al menos un sello*", f"{num(co.pct_con_algun_sello)} %")
c4.metric("Ultraprocesados (NOVA 4)**", f"{num(nova4_co)} %")
st.caption(f"\\* De los {num(co.productos, 0)} productos colombianos con datos suficientes para evaluar los sellos. "
           f"\\*\\* De los {num(cob['con_nova'], 0)} productos colombianos con grupo NOVA.")

tabs = st.tabs(["Colombia frente a la región", "Colombia por categoría y marca", "Calidad de los datos",
                "Modelos NOVA", "Segmentación", "Consultar producto"])

# ---------------- 1. Comparación entre países ----------------
with tabs[0]:
    st.subheader("Porcentaje de productos con cada sello, por país")
    largo = sellos_pais.melt(id_vars=["pais"], value_vars=list(SELLOS), var_name="sello", value_name="pct")
    largo["sello"] = largo.sello.map(SELLOS)
    paises_sel = st.multiselect("Países", list(COLOR_PAIS), default=["Colombia", "Chile", "México", "Perú"])
    d = largo[largo.pais.isin(paises_sel)]
    st.altair_chart(
        alt.Chart(d).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
            x=alt.X("pais:N", title=None, sort=list(COLOR_PAIS), axis=alt.Axis(labels=False, ticks=False)),
            y=alt.Y("pct:Q", title="% de productos"),
            color=alt.Color("pais:N", title="País",
                            scale=escala({p: c for p, c in COLOR_PAIS.items() if p in paises_sel})),
            column=alt.Column("sello:N", title=None, sort=list(SELLOS.values())),
            tooltip=[alt.Tooltip("pais:N", title="País"), alt.Tooltip("sello:N", title="Sello"),
                     alt.Tooltip("pct:Q", title="% de productos", format=".1f")],
        ).properties(width=110, height=260), use_container_width=False)
    st.markdown(
        "Colombia tiene una proporción de sellos parecida a la de Chile, México y Perú. Destacan un **menor "
        "uso de edulcorantes** que en Chile y México y una menor proporción de productos con exceso de sodio.")

    st.subheader("Distribución de los grupos NOVA, por país")
    nombres_nova = {1: "1 · Sin procesar", 2: "2 · Ingrediente culinario", 3: "3 · Procesado", 4: "4 · Ultraprocesado"}
    nv = nova_pais[nova_pais.pais.isin(paises_sel)].assign(grupo=lambda d: d.nova_group.map(nombres_nova))
    st.altair_chart(
        alt.Chart(nv).mark_bar(stroke="white", strokeWidth=2).encode(
            y=alt.Y("pais:N", title=None, sort=list(COLOR_PAIS)),
            x=alt.X("pct:Q", title="% de productos con NOVA", stack="normalize", axis=alt.Axis(format="%", tickCount=5)),
            color=alt.Color("grupo:N", title="Grupo NOVA",
                            scale=alt.Scale(domain=list(nombres_nova.values()),
                                            range=["#b6d5f8", "#6aabf1", "#2370cd", "#0e3d7e"])),
            order=alt.Order("nova_group:Q"),
            tooltip=[alt.Tooltip("pais:N", title="País"), alt.Tooltip("grupo:N", title="Grupo"),
                     alt.Tooltip("pct:Q", title="%", format=".1f"), alt.Tooltip("count:Q", title="Productos")],
        ).properties(height=220), use_container_width=True)

# ---------------- 2. Colombia por categoría y marca ----------------
with tabs[1]:
    opciones = {"Con al menos un sello": "pct_con_algun_sello", **{f"Sello de {v.lower()}": k for k, v in SELLOS.items()},
                "Ultraprocesados (NOVA 4)": "pct_nova4"}
    elegido = st.selectbox("Indicador", list(opciones))
    col = opciones[elegido]
    izq, der = st.columns(2)
    for cont, archivo, campo, titulo in [(izq, "sellos_colombia_por_categoria.csv", "categoria", "Por categoría"),
                                         (der, "sellos_colombia_por_marca.csv", "marca", "Por marca (fabricante)")]:
        d = leer(archivo)
        if campo == "categoria":
            d = d.assign(categoria=d.categoria.map(lambda c: CATEGORIAS.get(c, c)))
        with cont:
            st.subheader(titulo)
            st.altair_chart(
                alt.Chart(d).mark_bar(color=AZUL, cornerRadiusTopRight=4, cornerRadiusBottomRight=4).encode(
                    y=alt.Y(f"{campo}:N", title=None, sort="-x", axis=alt.Axis(labelOverlap=False, labelLimit=220)),
                    x=alt.X(f"{col}:Q", title=f"% de productos ({elegido.lower()})", scale=alt.Scale(domain=[0, 100])),
                    tooltip=[alt.Tooltip(f"{campo}:N", title=titulo.split()[1].capitalize()),
                             alt.Tooltip(f"{col}:Q", title="%", format=".1f"),
                             alt.Tooltip("productos:Q", title="Productos evaluados"),
                             alt.Tooltip("sellos_promedio:Q", title="Sellos en promedio", format=".2f")],
                ).properties(height=alt.Step(22)), use_container_width=True)
    st.caption("Solo categorías y marcas con suficientes productos evaluables. Las categorías son las de Open Food Facts (PNNS).")

    st.subheader("Número de sellos por producto en Colombia")
    ns = leer("colombia_numero_de_sellos.csv")
    st.altair_chart(
        alt.Chart(ns).mark_bar(color=AZUL, cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
            x=alt.X("n_sellos:O", title="Número de sellos", axis=alt.Axis(labelAngle=0)), y=alt.Y("count:Q", title="Productos"),
            tooltip=[alt.Tooltip("n_sellos:O", title="Sellos"), alt.Tooltip("count:Q", title="Productos")],
        ).properties(height=240), use_container_width=True)

# ---------------- 3. Calidad de los datos ----------------
with tabs[2]:
    st.subheader("Completitud de los datos por país (%)")
    cb = leer("cobertura_por_pais.csv")
    cb["pais_grupo"] = cb.pais_grupo.map(PAISES)
    cb = cb.rename(columns={"pais_grupo": "País", "productos": "Productos", "pct_nombre": "Nombre", "pct_marca": "Marca",
                            "pct_categoria": "Categoría", "pct_ingredientes": "Ingredientes", "pct_nova": "NOVA",
                            "pct_energia": "Energía", "pct_azucares": "Azúcares", "pct_grasa_saturada": "Grasa sat.",
                            "pct_grasa_trans": "Grasa trans", "pct_sodio": "Sodio", "pct_aditivos": "Aditivos",
                            "pct_evaluable_sellos": "Evaluable sellos"})
    st.dataframe(cb.set_index("País").style.format("{:.1f}", subset=cb.columns[2:]).format("{:,.0f}", subset=["Productos"])
                 .background_gradient(cmap="Blues", subset=cb.columns[2:], vmin=0, vmax=100), use_container_width=True)
    st.markdown(
        f"De los **{num(cob['productos_colombia'], 0)}** productos colombianos, solo **{num(cob['con_ingredientes'], 0)}** "
        f"tienen ingredientes y **{num(cob['con_ingredientes_y_nova'], 0)}** tienen ingredientes y NOVA (los que sirven para "
        f"evaluar el modelo). **{num(cob['evaluables_para_sellos'], 0)}** tienen la tabla nutricional suficiente para "
        "calcular los sellos. Colombia es el país con menos ingredientes registrados de los cuatro: es la "
        "principal limitación del estudio.")

# ---------------- 4. Modelos ----------------
with tabs[3]:
    comp = pd.read_csv(REP / "modelos" / "comparacion.csv")
    comp["modelo_n"] = comp.modelo.map(MODELOS)
    st.subheader("F1 macro con texto limpio")
    limpio = comp[comp.conjunto.isin(["global", "colombia"])].pivot_table(index="modelo_n", columns="conjunto", values="f1_macro")
    limpio = limpio.loc[list(MODELOS.values()), ["global", "colombia"]].rename(columns={"global": "Prueba global", "colombia": "Colombia"})
    limpio.index.name = "Modelo"
    st.dataframe(limpio.style.format("{:.3f}"), use_container_width=True)
    st.caption("F1 macro = promedio del F1 de las dos clases. La línea base (siempre «ultraprocesado») obtiene 0,40.")

    st.subheader("Robustez: ingredientes con errores de escritura (como los de un OCR)")
    base = st.radio("Conjunto", ["Colombia", "Prueba global"], horizontal=True)
    pref = "colombia" if base == "Colombia" else "global"
    filas = []
    for _, r in comp.iterrows():
        if r.conjunto == pref:
            filas.append((0, r.modelo_n, r.f1_macro))
        elif r.conjunto.startswith(pref + "_errores_"):
            filas.append((int(r.conjunto.split("_")[-1]), r.modelo_n, r.f1_macro))
    rc = pd.DataFrame(filas, columns=["nivel", "modelo", "f1_macro"])
    lineas = alt.Chart(rc).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=70, filled=True)).encode(
        x=alt.X("nivel:Q", title="% de palabras con errores", scale=alt.Scale(domain=[0, 50]),
                axis=alt.Axis(values=[0, 10, 20, 30, 50])),
        y=alt.Y("f1_macro:Q", title="F1 macro", scale=alt.Scale(zero=False)),
        color=alt.Color("modelo:N", scale=escala(COLOR_MODELO), title="Modelo"),
        strokeDash=alt.condition(alt.datum.modelo == "Reglas (marcadores)", alt.value([5, 4]), alt.value([1, 0])),
        tooltip=[alt.Tooltip("modelo:N", title="Modelo"), alt.Tooltip("nivel:Q", title="% errores"),
                 alt.Tooltip("f1_macro:Q", title="F1 macro", format=".3f")],
    ).properties(height=320)
    st.altair_chart(lineas, use_container_width=True)
    st.markdown(
        "- Con texto limpio, la **regresión logística** supera a las reglas de marcadores NOVA.\n"
        "- Con muchos errores la ventaja desaparece: en la prueba global empatan y en Colombia ganan las reglas.\n"
        "- **Sin los marcadores** de la lista, la regresión mantiene un F1 macro de 0,880 porque descubre "
        "marcadores en otros idiomas que la lista no cubre (p. ej. *glucosestroop*, *guarkernmehl*).")

# ---------------- 5. Segmentación ----------------
with tabs[4]:
    seg = pd.read_csv(REP / "segmentacion" / "perfiles_con_nombre.csv")
    st.subheader("Nueve perfiles nutricionales (K-means, k elegido por silueta)")
    st.altair_chart(
        alt.Chart(seg).mark_bar(color=AZUL, cornerRadiusTopRight=4, cornerRadiusBottomRight=4).encode(
            y=alt.Y("nombre:N", title=None, sort="-x"),
            x=alt.X("pct_colombia:Q", title="% de los productos colombianos"),
            tooltip=[alt.Tooltip("nombre:N", title="Grupo"), alt.Tooltip("productos_colombia:Q", title="Productos CO"),
                     alt.Tooltip("pct_nova4:Q", title="% NOVA 4 (mundo)", format=".1f"),
                     alt.Tooltip("pct_con_sellos:Q", title="% con sellos (mundo)", format=".1f"),
                     alt.Tooltip("energia_kcal:Q", title="kcal / 100 g (mediana)"),
                     alt.Tooltip("sugars_100g:Q", title="Azúcar g / 100 g (mediana)")],
        ).properties(height=320), use_container_width=True)
    st.dataframe(seg[["nombre", "productos", "energia_kcal", "fat_100g", "saturated_fat_100g", "sugars_100g",
                      "proteins_100g", "sodio_mg_100g", "pct_nova4", "pct_con_sellos", "productos_colombia"]]
                 .rename(columns={"nombre": "Grupo", "productos": "Productos (mundo)", "energia_kcal": "kcal",
                                  "fat_100g": "Grasa g", "saturated_fat_100g": "Grasa sat. g", "sugars_100g": "Azúcar g",
                                  "proteins_100g": "Proteína g", "sodio_mg_100g": "Sodio mg", "pct_nova4": "% NOVA 4",
                                  "pct_con_sellos": "% con sellos", "productos_colombia": "Productos CO"}),
                 hide_index=True, use_container_width=True)
    st.caption("Valores por 100 g: medianas de cada grupo.")

# ---------------- 6. Consulta por código de barras ----------------
with tabs[5]:
    st.subheader("Consultar un producto por código de barras")
    codigo = st.text_input("Código de barras", value="7702025186921")
    if codigo:
        try:
            import api
            p, fuente = api.buscar_producto(codigo, en_linea=True)
        except Exception as e:  # índice no construido, sin internet, etc.
            p, fuente = None, None
            st.warning(f"No se pudo consultar: {e}")
        if p is None:
            st.info("Producto no encontrado en Open Food Facts.")
        else:
            r = api.analizar(p)
            pr, s, n = r["producto"], r["sellos"], r["nova"]
            a, b = st.columns([1, 3])
            if pr["imagen"]:
                a.image(pr["imagen"], width=140)
            b.markdown(f"### {pr['nombre'] or 'Sin nombre'}\n{pr['marca'] or ''} · {CATEGORIAS.get(pr['categoria'], pr['categoria'] or '')}")
            activos = [s[k]["leyenda"] for k in ["azucares", "grasas_saturadas", "grasas_trans", "sodio", "edulcorantes"] if s[k]["sello"]]
            b.markdown("**Sellos estimados:** " + (" · ".join(f"⬛ {x}" for x in activos) if activos else "ninguno"))
            m = n["modelo"]
            b.markdown(f"**NOVA (Open Food Facts):** {n['open_food_facts'] or 'sin dato'} · "
                       f"**Probabilidad de ultraprocesado (modelo):** {num(m['probabilidad_ultraprocesado'] * 100, 0) + ' %' if m else 'sin ingredientes'}")
            marc = sorted({x for v in n["reglas"]["marcadores"].values() for x in v})
            if marc:
                b.markdown("**Marcadores encontrados:** " + ", ".join(marc))
            origen = "índice local de Open Food Facts" if fuente == "indice_local" else "API de Open Food Facts"
            st.caption(f"Fuente: {origen}. {api.AVISO}")

st.divider()
st.caption("Datos: Open Food Facts (ODbL). Proyecto final de Ciencia de Datos y Big Data, ETITC, 2026. "
           "Los resultados son estimaciones informativas, no un concepto oficial de cumplimiento normativo.")
