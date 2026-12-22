FROM node:22-slim AS console
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/index.html frontend/tsconfig.json frontend/vite.config.js ./
COPY frontend/src ./src
RUN npm run build

FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.12.3 /uv /usr/local/bin/uv
WORKDIR /srv/cloudsentinel
ENV PATH=/srv/cloudsentinel/.venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
COPY backend/pyproject.toml backend/uv.lock ./
ARG UV_EXTRAS=
RUN uv sync --locked --no-dev $UV_EXTRAS && useradd --system --no-create-home cloudsentinel
COPY backend/app ./app
COPY backend/ml_engine ./ml_engine
COPY backend/alembic ./alembic
COPY backend/alembic.ini ./
COPY --from=console /build/dist ./app/console
USER cloudsentinel
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
