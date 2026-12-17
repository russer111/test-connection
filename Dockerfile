FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml README.md alembic.ini ./
COPY migrations ./migrations
COPY config ./config
COPY src ./src

RUN pip install --no-cache-dir ".[api]"

EXPOSE 8000
CMD ["uvicorn", "bot.api:app", "--host", "0.0.0.0", "--port", "8000"]
