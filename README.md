# CloudSentinel

**CloudSentinel is a self-hosted infrastructure monitoring and incident management platform.** It brings resource inventory, HTTP health checks, host telemetry, incident tracking, and alert delivery together behind a web console and REST API.

Built with **FastAPI · React · PostgreSQL · Celery · Redis · Docker Compose**.

**Quick start:** configure `.env`, then run `docker compose up --build -d --wait`. Open the console at [http://127.0.0.1:8090](http://127.0.0.1:8090).

## System architecture

```mermaid
flowchart LR
    Operator[Operator] --> Console[React and TypeScript console]
    Console --> Nginx[Nginx · port 8090]
    Nginx --> API[FastAPI]
    API --> Auth[Authentication and access control]
    API --> Registry[Resources and monitoring API]
    Auth --> DB[(PostgreSQL)]
    Registry --> DB
    Beat[Celery Beat scheduler] --> Redis[(Redis queue)]
    API --> Redis
    Redis --> Worker[Celery workers]
    Worker --> Checks[Health checks and incident evaluation]
    Checks --> DB
    Checks --> Notify[Email · Telegram · Webhook]
    Host[Optional host agent] -->|telemetry| API
    Prom[Optional Prometheus] -. metrics .-> Grafana[Optional Grafana]
    Demo[Local demo scenarios] --> API
```

CloudSentinel accepts operator requests through the console or API. The API stores identities, resources, observations, and incident history in PostgreSQL. Celery workers process scheduled checks and notification attempts from Redis. The optional host agent sends authenticated machine metrics; Prometheus/Grafana and Ollama can be enabled when needed.

## What it does

- **Manage resources:** register monitored infrastructure and scope access by owner and role.
- **Check availability:** schedule HTTP health checks and evaluate incoming host telemetry.
- **Track incidents:** record state, evidence, audit history, and recovery.
- **Send alerts:** deliver notifications through configured channels and retry failures.
- **Explore scenarios:** run isolated synthetic incidents for local demonstrations.

## Technology stack

| Area | Technology | Role |
| --- | --- | --- |
| API | Python 3.11+, FastAPI, SQLAlchemy | REST endpoints, authentication, and monitoring workflows |
| Web console | React 18, TypeScript, Vite | Browser interface served by the API |
| Database | PostgreSQL 16, Alembic | Application data and schema migrations |
| Background jobs | Celery, Redis 7 | Scheduled checks, heartbeat evaluation, and notification delivery |
| Reverse proxy | Nginx | Local entry point and API routing |
| Host agent | Python, psutil, Prometheus client | Read-only host metrics collection and telemetry submission |
| Observability | Prometheus and Grafana | Optional metrics and dashboards |
| AI runtime | Ollama | Optional local model integration |

## Run locally with Docker Compose

### Requirements

- Docker Desktop (or Docker Engine) with the Compose plugin.
- Git, if you are cloning the repository.

Docker builds the Python API and starts PostgreSQL, Redis, Celery worker and scheduler, Nginx, and the isolated demo service. Node.js is only needed if you want to rebuild the console yourself.

### 1. Configure environment variables

The repository currently has no `.env.example`, so create `.env` in the project root with the following local values:

```dotenv
POSTGRES_PASSWORD=local-postgres-password
JWT_SECRET=replace-this-with-a-random-secret-of-at-least-32-bytes
APPROVED_TARGETS={}
```

`JWT_SECRET` must be at least 32 bytes. `APPROVED_TARGETS` is a JSON object mapping each explicitly permitted HTTP(S) URL to an approved public IP address. Leave it as `{}` if you are not configuring external targets. Only add systems you own or are authorized to monitor.

### 2. Start the services

From the repository root:

```sh
docker compose up --build -d --wait
```

This starts the database migrations as part of API startup. To stop the containers while keeping local database data:

```sh
docker compose down
```

To remove the containers and the database volume as well:

```sh
docker compose down -v
```

### 3. Create a local administrator

```sh
docker compose exec api python -m app.seed local-admin admin
```

The command prompts for a password and asks you to confirm it. Use a password of at least 12 characters.

### Demo preview

The preview images are shown as soon as the README opens. They are illustrative examples and are not screenshots of live data.

**Dashboard preview**

![Illustrative CloudSentinel dashboard with monitoring summaries and sample projects](docs/images/demo-overview.svg)

**Incident preview**

![Illustrative CloudSentinel incident list grouped by sample project](docs/images/demo-incidents.svg)

Click **Load Demo Records** to expand the sample project and monitoring records. These rows are illustrative and are not inserted into your database.

<details>
<summary><strong>▶ Load Demo Records</strong></summary>

| Project | Resource | Type | Environment | Status | Example signal |
| --- | --- | --- | --- | --- | --- |
| Test Project A | web-api-01 | HTTP API | production | Healthy | 200 OK · 84 ms |
| Test Project A | app-server-01 | Linux host | production | Warning | CPU usage · 92% |
| Test Project B | postgres-main | PostgreSQL | staging | Healthy | Connection available |
| Test Project B | worker-02 | Container | staging | Critical | Heartbeat missing |
| Test Project C | public-site | HTTP endpoint | development | Healthy | 200 OK · 126 ms |

These sample rows show the kind of project and monitoring information CloudSentinel is designed to present. To create real records in your local instance, sign in to the console, open **Infrastructure** or **API monitoring**, and use **Register resource**. Resource names such as `Test Project A - web-api-01` can be used there.

</details>

To generate actual synthetic incidents in the running app, set `DEMO_ENABLED=true` in `.env`, then restart the services:

```sh
docker compose up --build -d --wait
```

Sign in to the console and open **Demo**. Choose **Start** for a scenario to create simulated monitoring data and an incident; choose **Recover** to record recovery samples. These built-in scenarios use names such as `Demo / High CPU` and are separate from the preview rows above.

### 4. Open the console and API docs

- Web console: [http://127.0.0.1:8090/](http://127.0.0.1:8090/)
- Interactive API documentation: [http://127.0.0.1:8090/docs](http://127.0.0.1:8090/docs)
- Readiness endpoint: [http://127.0.0.1:8090/health/ready](http://127.0.0.1:8090/health/ready)

Sign in to the console with the administrator credentials. In Swagger, call `POST /api/v1/auth/login`, then use the returned access token with **Authorize**. `GET /api/v1/auth/me` checks the signed-in identity.

## Register a resource through the API

After signing in, create a resource with `POST /api/v1/resources`. For example:

```json
{
  "name": "Development host",
  "kind": "linux",
  "environment": "development",
  "interval_seconds": 60
}
```

HTTP and certificate targets must be explicitly present in `APPROVED_TARGETS`. This allowlist is used to constrain outbound checks.

## Optional services

Start Prometheus and Grafana with:

```sh
docker compose --profile observability up --build -d --wait
```

Grafana is exposed locally at [http://127.0.0.1:3090/](http://127.0.0.1:3090/). The default local admin password is `cloudsentinel-local`; set `GRAFANA_PASSWORD` in `.env` to change it.

The `ai` profile adds an Ollama service:

```sh
docker compose --profile ai up -d
```

Configure `OLLAMA_URL` and `OLLAMA_MODEL` in `.env` when connecting the application to a model. These optional profiles are not needed for the core API and console.

## Run backend checks

The project uses `uv` to manage Python dependencies. From `backend/`:

```sh
uv sync --locked
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
```

## Repository layout

```text
backend/          FastAPI application, workers, migrations, tests, and ML helpers
frontend/         React and TypeScript console source
monitoring_agent/ Read-only host metrics collector
demo/             Isolated synthetic demo service
infrastructure/   Nginx configuration
observability/    Prometheus and Grafana provisioning
docs/             Architecture notes
docker-compose.yml Local service definitions
```

## Security notes

- Do not commit `.env` or production secrets.
- Use strong, unique values for `JWT_SECRET` and `POSTGRES_PASSWORD` outside a disposable local environment.
- Keep `APPROVED_TARGETS` limited to destinations you are authorized to monitor.
- The host agent requires an agent token; use HTTPS when it connects to a remote API.
