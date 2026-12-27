FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PORT=8080 DATA_DIR=/data/data APP_LANGUAGE=auto TLS_ENABLED=1 TLS_HOST=localhost TLS_PORT=8443 HTTP_REDIRECT_PORT=0
RUN apt-get update && apt-get install -y --no-install-recommends openssl ca-certificates && rm -rf /var/lib/apt/lists/*
LABEL org.opencontainers.image.title="PixelArchive" org.opencontainers.image.description="Self-hosted video game collection manager" org.opencontainers.image.version="3.6.2" org.opencontainers.image.source="https://github.com/The-Weasel/pixelarchive" org.opencontainers.image.licenses="MIT"
WORKDIR /app
RUN groupadd --system --gid 10001 pixelarchive && useradd --system --uid 10001 --gid pixelarchive --no-create-home pixelarchive \
    && mkdir -p /data && chown pixelarchive:pixelarchive /data
COPY app.py access.py igdb.py tls_server.py container_start.py platforms.json ./
COPY static ./static
USER pixelarchive
EXPOSE 443 8080 8443
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 CMD ["python", "-c", "import os,ssl,urllib.request; tls=os.getenv('TLS_ENABLED')=='1'; port=os.getenv('TLS_PORT','443') if tls else os.getenv('PORT','8080'); urllib.request.urlopen(('https' if tls else 'http')+'://127.0.0.1:'+port+'/health', timeout=3, context=ssl._create_unverified_context() if tls else None).close()"]
ENTRYPOINT ["python", "-I", "/app/container_start.py"]
CMD ["python", "app.py"]
