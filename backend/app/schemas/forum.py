"""论坛创建输入、本人的点赞历史和有界状态；公开输出复用读取Schema。"""

from datetime import datetime
from typing import Annotated, Any

from pydantic import Field, field_validator

from app.schemas.common import ApiModel
from app.schemas.favorites import FavoriteStatusQuery
from app.schemas.public_content import MAX_DATABASE_ID


def _required_text(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    value = value.strip()
    if "\x00" in value:
        raise ValueError("文本不能包含空字符")
    try:
        encoded = value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("文本必须是有效UTF-8") from None
    if len(encoded) > 65535:
        raise ValueError("文本UTF-8字节数超出限制")
    return value


class PostCreate(ApiModel):
    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=20000)

    @field_validator("title", "content", mode="before")
    @classmethod
    def normalize_text(cls, value: Any) -> Any:
        return _required_text(value)


class CommentCreate(ApiModel):
    content: str = Field(min_length=1, max_length=20000)
    parent_id: Annotated[int, Field(strict=True, ge=1, le=MAX_DATABASE_ID)] | None = Field(
        default=None, alias="parentId"
    )

    @field_validator("content", mode="before")
    @classmethod
    def normalize_text(cls, value: Any) -> Any:
        return _required_text(value)


class LikeStatusQuery(ApiModel):
    post_ids: str = Field(
        alias="postIds",
        min_length=1,
        max_length=3999,
        description="逗号分隔1至200个不重复正整数，按请求顺序返回，最大9223372036854775807",
    )

    @field_validator("post_ids")
    @classmethod
    def validate_post_ids(cls, value: str) -> str:
        return FavoriteStatusQuery.validate_ids(value)

    @property
    def parsed_ids(self) -> list[int]:
        return [int(item) for item in self.post_ids.split(",")]


class LikeStatus(ApiModel):
    post_id: int = Field(alias="postId")
    liked: bool


class LikeStatuses(ApiModel):
    records: list[LikeStatus]


class LikeState(LikeStatus):
    like_count: int = Field(alias="likeCount", ge=0)


class OwnLike(ApiModel):
    like_id: int = Field(alias="likeId")
    post_id: int = Field(alias="postId")
    user_id: int = Field(alias="userId")
    created_at: datetime = Field(alias="createdAt")
    post_title: str | None = Field(alias="postTitle")
