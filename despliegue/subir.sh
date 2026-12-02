#!/usr/bin/env bash
# Sube el código y el índice al servidor y (re)inicia el contenedor.
#   bash despliegue/subir.sh            -> código + índice
#   bash despliegue/subir.sh --sin-indice -> solo código (más rápido)
set -euo pipefail
SERVIDOR="${SERVIDOR:-dismin}"
DESTINO="NutriScan"
cd "$(dirname "$0")/.."
ssh "$SERVIDOR" "mkdir -p $DESTINO/data/api $DESTINO/data/registros"
rsync -az --delete --exclude '__pycache__' config src app despliegue "$SERVIDOR:$DESTINO/"
if [[ "${1:-}" != "--sin-indice" ]]; then
  rsync -az --partial --info=progress2 data/api/productos.sqlite "$SERVIDOR:$DESTINO/data/api/"
fi
ssh "$SERVIDOR" "cd $DESTINO/despliegue && sudo docker compose up -d --build && sleep 4 && curl -s http://127.0.0.1:3007/salud"
echo
echo "Listo. Pública en https://nutriscan.codefp.com (si el nombre ya está configurado en Cloudflare)."
