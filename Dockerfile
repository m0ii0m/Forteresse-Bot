FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    FORTERESSE_DB_PATH=/data/forteresse.sqlite3

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY bot ./bot
COPY tests ./tests

# Utilisateur non privilégié + volume de données
RUN useradd --create-home --uid 10001 forteresse \
    && mkdir -p /data \
    && chown -R forteresse:forteresse /data /app
USER forteresse

VOLUME ["/data"]

# Sain = la boucle de fond a touché son fichier de battement de cœur récemment,
# ce qui n'arrive qu'une fois la connexion à Discord établie.
HEALTHCHECK --interval=60s --timeout=10s --start-period=90s --retries=3 \
    CMD ["python", "-m", "bot.healthcheck"]

CMD ["python", "-m", "bot"]
