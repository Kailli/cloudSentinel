# CloudSentinel

Intelligent infrastructure monitoring and incident management platform. CloudSentinel models service ownership and monitoring policy so operators can investigate symptoms such as repeated HTTP errors, latency, and resource exhaustion.

## Status

Phase 1 provides account provisioning, expiring access and refresh tokens, owner-scoped resource registration, audit records, and PostgreSQL migrations. The [architecture](docs/architecture.md) shows the planned monitoring and incident flow.

## Run locally

Install uv and start Docker Desktop. From the CloudSentinel repository root:

```sh
test -f .env || cp .env.example .env
docker compose up --build -d --wait
docker compose exec api python -m app.seed local-admin admin
```

Open [Swagger](http://127.0.0.1:8090/docs). Sign in with `POST /api/v1/auth/login`, paste the access token into **Authorize**, and call `GET /api/v1/auth/me`. The API uses port 8090 through Nginx.

Create a Linux resource with `POST /api/v1/resources`.

```json
{"name":"Development host","kind":"linux","environment":"development","interval_seconds":60}
```

HTTP and certificate resources require an exact URL in `APPROVED_TARGETS`. The setting maps each authorized URL to an approved public IP address. Provision monitored destinations only for systems you operate or are authorized to monitor.

## Tests

```sh
cd backend
uv sync --locked
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
```
