"""共享的 API envelope、校验错误及分页 Schema。"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Self, TypeVar

from pydantic import BaseModel, ConfigDict, Field, model_validator


T = TypeVar("T")


def _total_pages(total: int, size: int) -> int:
    return (total + size - 1) // size if total else 0


class ApiModel(BaseModel):
    """使用显式 camelCase alias，并拒绝未声明字段。"""

    model_config = ConfigDict(
        alias_generator=lambda name: _to_camel(name),
        extra="forbid",
    )


def _to_camel(name: str) -> str:
    head, *tail = name.split("_")
    return head + "".join(part[:1].upper() + part[1:] for part in tail)


class Envelope[T](ApiModel):
    code: int
    message: str
    data: T
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ErrorItem(ApiModel):
    field: str
    message: str


class ValidationErrorData(ApiModel):
    errors: list[ErrorItem]


ErrorEnvelope = Envelope[ValidationErrorData | None]


class PageParams(ApiModel):
    page: int = Field(default=1, ge=1)
    size: int = Field(default=10, ge=1, le=200)


class Page[T](ApiModel):
    records: list[T]
    total: int = Field(ge=0)
    total_pages: int = Field(ge=0)
    page: int = Field(ge=1)
    size: int = Field(ge=1, le=200)

    @model_validator(mode="after")
    def validate_page_shape(self) -> Self:
        expected_pages = _total_pages(self.total, self.size)
        if self.total_pages != expected_pages:
            raise ValueError("totalPages must match total and size")
        if len(self.records) > self.size:
            raise ValueError("records must not exceed size")
        return self

    @classmethod
    def from_records(cls, records: list[T], *, total: int, page: int, size: int) -> Self:
        """构造契约分页；调用方仍须提供数据库分页得到的记录。"""
        if total < 0 or page < 1 or not 1 <= size <= 200:
            raise ValueError("invalid pagination values")
        total_pages = _total_pages(total, size)
        return cls.model_validate(
            {
                "records": records,
                "total": total,
                "totalPages": total_pages,
                "page": page,
                "size": size,
            }
        )
