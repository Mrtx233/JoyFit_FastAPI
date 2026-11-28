"""公开论坛的扁平读取Schema；仅包含契约允许的公开信息。"""

from datetime import datetime

from pydantic import Field

from app.schemas.common import ApiModel


class PostSummary(ApiModel):
    post_id: int = Field(alias="postId")
    user_id: int = Field(alias="userId")
    author_nickname: str = Field(alias="authorNickname")
    title: str
    excerpt: str = Field(max_length=200)
    like_count: int = Field(alias="likeCount")
    comment_count: int = Field(alias="commentCount")
    created_at: datetime = Field(alias="createdAt")
    status: int


class PostDetail(ApiModel):
    post_id: int = Field(alias="postId")
    user_id: int = Field(alias="userId")
    author_nickname: str = Field(alias="authorNickname")
    title: str
    content: str
    like_count: int = Field(alias="likeCount")
    comment_count: int = Field(alias="commentCount")
    created_at: datetime = Field(alias="createdAt")
    status: int


class Comment(ApiModel):
    comment_id: int = Field(alias="commentId")
    post_id: int = Field(alias="postId")
    user_id: int = Field(alias="userId")
    author_nickname: str = Field(alias="authorNickname")
    parent_id: int | None = Field(alias="parentId")
    content: str
    created_at: datetime = Field(alias="createdAt")
    status: int


class PostLike(ApiModel):
    like_id: int = Field(alias="likeId")
    post_id: int = Field(alias="postId")
    user_id: int = Field(alias="userId")
    author_nickname: str = Field(alias="authorNickname")
    created_at: datetime = Field(alias="createdAt")
