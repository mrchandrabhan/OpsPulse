from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class AssetIn(BaseModel):
    hostname: str = Field(min_length=1, max_length=255, pattern=r"^[A-Za-z0-9.-]+$")
    asset_type: Literal["server", "workstation", "network", "vm"]
    os: str = ""
    ip_address: str = ""
    owner: str = ""
    location: str = ""
    status: Literal["active", "maintenance", "retired"] = "active"


class AssetOut(AssetIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime


class ServiceIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    url: HttpUrl
    asset_id: int | None = None


class ServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    url: str
    asset_id: int | None
    last_status: str
    last_latency_ms: float | None
    last_checked: datetime | None


class IncidentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    service_id: int
    title: str
    severity: str
    detail: str
    opened_at: datetime
    resolved_at: datetime | None
