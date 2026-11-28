# BOS API + web console. One small image; Cloud Run supplies $PORT.
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /srv
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY alembic.ini start.sh ./
COPY alembic ./alembic
COPY app ./app

# never run as root
RUN useradd --create-home --uid 10001 bos && chmod +x start.sh && chown -R bos:bos /srv
USER bos

ENV PORT=8080 ENV=prod
EXPOSE 8080
CMD ["./start.sh"]
