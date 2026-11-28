from typing import Literal

from pydantic import BaseModel

from app.schemas.common import Envelope as Envelope


class LiveStatus(BaseModel):
    status: Literal["ok"] = "ok"


class ReadyStatus(BaseModel):
    status: Literal["ready", "notReady"]
