from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints

RoleName = Literal["admin", "operator", "viewer"]
Username = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, pattern=r"^[a-zA-Z0-9_.-]{3,64}$"
    ),
]
ResourceName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
Kind = Literal["linux", "ec2", "http", "api", "postgres", "container", "certificate"]
Environment = Literal["development", "staging", "production"]


class Login(BaseModel):
    username: Username
    password: SecretStr = Field(min_length=1, max_length=128)


class Refresh(BaseModel):
    refresh_token: Annotated[str, StringConstraints(min_length=1, max_length=2048)]


class Tokens(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"


class Profile(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    role: RoleName


class HealthPolicy(BaseModel):
    expected_status: int = Field(default=200, ge=100, le=599)
    timeout_seconds: float = Field(default=3, ge=0.2, le=10)
    latency_limit_ms: int = Field(default=1000, ge=50, le=10000)
    failure_threshold: int = Field(default=3, ge=1, le=20)
    recovery_threshold: int = Field(default=2, ge=1, le=20)


class ResourceCreate(BaseModel):
    name: ResourceName
    kind: Kind
    environment: Environment = "development"
    target: str | None = Field(default=None, max_length=512)
    interval_seconds: int = Field(default=60, ge=15, le=86400)
    enabled: bool = True
    policy: HealthPolicy = Field(default_factory=HealthPolicy)


class ResourceUpdate(BaseModel):
    name: ResourceName | None = None
    enabled: bool | None = None
    interval_seconds: int | None = Field(default=None, ge=15, le=86400)
    policy: HealthPolicy | None = None


class ResourceView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    kind: Kind
    environment: Environment
    target: str | None
    interval_seconds: int
    enabled: bool
    simulated: bool


class ResourcePage(BaseModel):
    items: list[ResourceView]
    total: int
