# CloudSentinel architecture

CloudSentinel is a modular FastAPI application. The API handles identity, resource ownership, registration, and incident workflows. Background jobs use the same application services. PostgreSQL holds configuration and operator history. Prometheus is the intended store for raw infrastructure metrics.

```mermaid
flowchart LR
    Operator --> API[FastAPI]
    API --> Auth[Identity and resource authorization]
    API --> Registry[Resource registry]
    Auth --> DB[(PostgreSQL)]
    Registry --> DB
    API -.-> Queue[(Redis)]
    Queue -.-> Worker[Celery worker]
    Worker -.-> Targets[Allowlisted targets]
    Agent[Read-only host agent] -.-> Prometheus[(Prometheus)]
    Worker -.-> Incidents[Incident and notification services]
    Incidents -.-> DB
    API -.-> Dashboard[React dashboard]
```

Solid edges cover the foundation. Dashed edges describe the next implementation milestones. Dashboard data will be derived from stored observations and labeled synthetic scenarios.

An administrator activates outbound targets in operator-managed settings. Resource editors may select exact URLs from that configuration. Public HTTP checks will dial a pinned destination, preserve the original TLS identity, omit redirects, and enforce timeouts. The isolated demo service will be the only built-in internal HTTP destination.
