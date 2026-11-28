"""本人收藏的关系、目标、安全状态及有界CSV查询。"""

from datetime import datetime

from pydantic import Field, field_validator

from app.schemas.common import ApiModel
from app.schemas.public_content import MAX_DATABASE_ID, Action, Course


class FavoriteAction(ApiModel):
    favorite_id: int = Field(alias="favoriteId")
    user_id: int = Field(alias="userId")
    action_id: int = Field(alias="actionId")
    created_at: datetime = Field(alias="createdAt")
    action: Action


class FavoriteCourse(ApiModel):
    favorite_id: int = Field(alias="favoriteId")
    user_id: int = Field(alias="userId")
    course_id: int = Field(alias="courseId")
    created_at: datetime = Field(alias="createdAt")
    course: Course


class FavoriteStatusQuery(ApiModel):
    ids: str = Field(
        min_length=1,
        max_length=3999,
        description="逗号分隔1至200个不重复正整数，最大9223372036854775807，按请求顺序返回",
    )

    @field_validator("ids")
    @classmethod
    def validate_ids(cls, value: str) -> str:
        values = value.split(",")
        if not 1 <= len(values) <= 200:
            raise ValueError("必须提供1至200个ID")
        parsed: set[int] = set()
        for item in values:
            if not item.isascii() or not item.isdecimal():
                raise ValueError("ID必须为ASCII十进制正整数")
            identifier = int(item)
            if not 1 <= identifier <= MAX_DATABASE_ID or identifier in parsed:
                raise ValueError("ID超出范围或重复")
            parsed.add(identifier)
        return value

    @property
    def parsed_ids(self) -> list[int]:
        return [int(item) for item in self.ids.split(",")]


class ActionFavoriteState(ApiModel):
    action_id: int = Field(alias="actionId")
    favorited: bool


class CourseFavoriteState(ApiModel):
    course_id: int = Field(alias="courseId")
    favorited: bool


class ActionFavoriteStates(ApiModel):
    records: list[ActionFavoriteState]


class CourseFavoriteStates(ApiModel):
    records: list[CourseFavoriteState]
