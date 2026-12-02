# Imagen de la API + app web de NutriScan CO (para el servidor).
# El índice SQLite (1,35 GB) y los productos registrados NO van dentro de la imagen: son volúmenes.
FROM python:3.12-slim
WORKDIR /app
# Tesseract (OCR) en español e inglés: lee la foto de la tabla nutricional de productos nuevos.
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-spa \
    && rm -rf /var/lib/apt/lists/*
# pyspark y pyarrow solo se importan (no se ejecuta Spark ni Java en el servidor).
RUN pip install --no-cache-dir fastapi==0.115.5 uvicorn==0.32.1 requests==2.32.3 \
        pyyaml==6.0.2 pyarrow==18.1.0 pyspark==4.0.1 \
        pillow==11.3.0 python-multipart==0.0.20
COPY config ./config
COPY src ./src
COPY app ./app
ENV PYTHONPATH=/app/src
EXPOSE 8000
CMD ["uvicorn", "api:app", "--app-dir", "app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
