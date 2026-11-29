"""Nombres en español de las categorías PNNS de Open Food Facts (para la API y el tablero)."""

CATEGORIAS = {
    "Biscuits and cakes": "Galletas y ponqués", "Milk and yogurt": "Leche y yogur", "Sweets": "Dulces",
    "Breakfast cereals": "Cereales de desayuno", "Bread": "Pan", "Cereals": "Cereales y harinas",
    "Dressings and sauces": "Aderezos y salsas", "Sweetened beverages": "Bebidas azucaradas",
    "Appetizers": "Pasabocas", "Chocolate products": "Chocolates", "Plant-based milk substitutes": "Bebidas vegetales",
    "Nuts": "Frutos secos", "Artificially sweetened beverages": "Bebidas con edulcorantes", "Cheese": "Quesos",
    "Fats": "Grasas y aceites", "Fish and seafood": "Pescados y mariscos", "Processed meat": "Carnes procesadas",
    "Legumes": "Leguminosas", "Dried fruits": "Frutas deshidratadas", "Eggs": "Huevos",
}


def categoria_es(c: str | None) -> str | None:
    return CATEGORIAS.get(c, c) if c else c
