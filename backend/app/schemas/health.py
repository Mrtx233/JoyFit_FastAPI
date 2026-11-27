from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Envelope[T](BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: int
    message: str
    data: T
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


class LiveStatus(BaseModel):
    status: Literal["ok"] = "ok"


class ReadyStatus(BaseModel):
    status: Literal["ready", "notReady"]
