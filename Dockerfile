# Backend image. X-01 adds an Angular build stage in front of this one.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
# /app is read-only for the non-root user, so tool caches go to /tmp.
ENV RUFF_CACHE_DIR=/tmp/ruff MYPY_CACHE_DIR=/tmp/mypy
WORKDIR /app

COPY backend/requirements.txt backend/requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt

COPY backend/ /app/
# Read by a test that checks every setting is documented. Holds no secrets.
COPY .env.example /app/.env.example

RUN useradd --create-home app && mkdir -p /app/logs && chown app:app /app/logs
USER app

EXPOSE 8000
CMD ["python", "-m", "app"]
