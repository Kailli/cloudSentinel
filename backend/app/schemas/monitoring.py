from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class Metrics(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    cpu_percent: float = Field(ge=0, le=100)
    memory_percent: float = Field(ge=0, le=100)
    disk_percent: float = Field(ge=0, le=100)
    disk_free_bytes: int = Field(ge=0, le=2**63 - 1)
    disk_read_bytes: int = Field(ge=0, le=2**63 - 1)
    disk_write_bytes: int = Field(ge=0, le=2**63 - 1)
    network_sent_bytes: int = Field(ge=0, le=2**63 - 1)
    network_received_bytes: int = Field(ge=0, le=2**63 - 1)
    uptime_seconds: float = Field(ge=0)
    load_average: float = Field(ge=0)
    process_count: int = Field(ge=0, le=1000000)


class HealthResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    resource_id: int
    healthy: bool
    status_code: int | None
    latency_ms: float
    certificate_days: float | None
    reason: str
    checked_at: datetime


class MetricSnapshot(BaseModel):
    observed_at: datetime
    metrics: Metrics


class ServiceStatus(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    healthy: bool
    latency_ms: float = Field(ge=0, le=60000)
