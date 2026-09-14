# 功能：构建并运行 FastAPI API 服务；数据库迁移由 Compose 的 migrate 服务单独执行。
FROM python:3.12-slim

ARG INSTALL_DEV=false

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY pyproject.toml ./
RUN pip install --upgrade pip && if [ "$INSTALL_DEV" = "true" ]; then pip install ".[dev]"; else pip install .; fi
COPY app ./app
COPY evals ./evals
COPY alembic.ini ./
COPY migrations ./migrations

EXPOSE 8000
HEALTHCHECK --interval=20s --timeout=5s --start-period=15s --retries=5 CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
