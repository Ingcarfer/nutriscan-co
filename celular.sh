#!/usr/bin/env bash
# Abre NutriScan CO en el celular (PWA con cámara).
#
# Uso (desde la carpeta nutriscan-co):   bash celular.sh
#
# El celular necesita https:// para usar la cámara e instalar la app. Este script:
#   1. inicia la API en el puerto 8000 (si no está corriendo), y
#   2. abre un túnel temporal de Cloudflare (gratis, sin cuenta) que da un enlace
#      https://....trycloudflare.com hacia tu PC.
# Abre ese enlace en el celular (con datos o cualquier wifi). El enlace cambia
# cada vez que se ejecuta el script y deja de funcionar al cerrarlo (Ctrl + C).
# Mientras esté abierto, cualquiera con el enlace puede consultar la API (solo lectura).
set -euo pipefail
cd "$(dirname "$0")"

if ! curl -s localhost:8000/salud > /dev/null; then
  echo "Iniciando la API..."
  PYTHONPATH=src .venv/bin/uvicorn api:app --app-dir app --port 8000 > reports/logs/api.log 2>&1 &
  API_PID=$!
  trap 'kill $API_PID 2>/dev/null' EXIT
  for _ in $(seq 1 30); do curl -s localhost:8000/salud > /dev/null && break; sleep 1; done
fi

if ! command -v cloudflared > /dev/null; then
  echo "Falta cloudflared. Instálalo con:"
  echo "  curl -L -o /tmp/cloudflared.deb https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb && sudo dpkg -i /tmp/cloudflared.deb"
  exit 1
fi

echo "Abriendo el túnel https... (espera el enlace https://....trycloudflare.com y ábrelo en el celular)"
cloudflared tunnel --no-autoupdate --url http://localhost:8000 2>&1 | grep --line-buffered -oE "https://[a-z0-9-]+\.trycloudflare\.com" | while read -r url; do
  echo
  echo "=============================================================="
  echo "  Abre en el celular:  $url"
  echo "  Para instalarla: menú del navegador > «Instalar app» o «Agregar a pantalla de inicio»"
  echo "  Para cerrar: Ctrl + C"
  echo "=============================================================="
done
