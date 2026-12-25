FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV BIND_HOST=0.0.0.0 \
    PORT=8000 \
    WEB_CONCURRENCY=1

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host \"$BIND_HOST\" --port \"$PORT\" --workers \"$WEB_CONCURRENCY\""]
