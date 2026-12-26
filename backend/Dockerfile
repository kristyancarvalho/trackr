FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV MALLOC_ARENA_MAX=2

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml ./
COPY alembic.ini ./
COPY src ./src
COPY tests ./tests

RUN pip install --no-cache-dir --no-deps . && mkdir -p /data /media && chown -R 10001:10001 /app /data /media

USER 10001:10001

EXPOSE 8000

CMD ["sh", "-c", "alembic -c /app/alembic.ini upgrade head && uvicorn trackr.api.app:app --host 0.0.0.0 --port 8000"]
