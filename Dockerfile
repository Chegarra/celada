# syntax=docker/dockerfile:1

# uv se copia de su imagen oficial, con la misma versión que se usa en el PC.
FROM ghcr.io/astral-sh/uv:0.13.16 AS uv

# --- Etapa 1: instala las dependencias de ejecución en un entorno virtual ------
FROM python:3.15-slim AS builder
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /app
COPY pyproject.toml uv.lock .python-version README.md LICENSE ./
RUN uv sync --locked --no-dev --no-install-project

# --- Etapa 2: imagen final, solo con el entorno y el código --------------------
FROM python:3.15-slim
# Usuario sin privilegios, sin shell y con un UID fijo.
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin celada
COPY --from=builder /opt/venv /opt/venv
WORKDIR /app
COPY app ./app
COPY alembic.ini ./
COPY migrations ./migrations
# El sistema de archivos va en solo lectura: el bytecode se compila ahora.
RUN /opt/venv/bin/python -m compileall -q app
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
USER 10001
EXPOSE 8000
# Dentro del contenedor hay que escuchar en 0.0.0.0; Compose publica el puerto
# solo en 127.0.0.1 del PC.
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
