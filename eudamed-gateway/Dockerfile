FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8100 \
    DATA_DIR=/data

# Optional: alternativer PyPI-Index (z. B. Firmen-Proxy), über docker-compose build arg
ARG PIP_INDEX_URL=https://pypi.org/simple
WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY schemas ./schemas
COPY openapi.json ./openapi.json

RUN useradd --uid 10001 --create-home gateway \
    && mkdir -p /data \
    && chown -R gateway:gateway /data
USER gateway

EXPOSE 8100
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8100/health').status==200 else 1)"

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
