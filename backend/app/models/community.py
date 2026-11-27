"""论坛帖子、任意深度平铺评论与唯一点赞；计数由服务事务维护。"""

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, datetime_check, integer_check, text_check


class ForumPost(CreatedAtMixin, Base):
    __tablename__ = "t_forum_post"
    __table_args__ = (
        integer_check("post_id", 1),
        integer_check("user_id", 1),
        text_check("title", 255),
        text_check("content", 20000, byte_limit=65535),
        integer_check("like_count", 0),
        integer_check("comment_count", 0),
        datetime_check("created_at"),
        integer_check("status", allowed=(0, 1)),
        Index("ix_t_forum_post_public_page", "status", "created_at", "post_id"),
        Index("ix_t_forum_post_user_page", "user_id", "created_at", "post_id"),
        {"sqlite_autoincrement": True},
    )
    post_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("sys_user.user_id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(255))
    content: Mapped[str] = mapped_column(Text)
    like_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    comment_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    status: Mapped[int] = mapped_column(Integer, default=1, server_default="1")


class ForumComment(CreatedAtMixin, Base):
    __tablename__ = "t_forum_comment"
    __table_args__ = (
        integer_check("comment_id", 1),
        integer_check("post_id", 1),
        integer_check("user_id", 1),
        integer_check("parent_id", 1, nullable=True),
        CheckConstraint("parent_id IS NULL OR parent_id <> comment_id", name="parent_not_self"),
        text_check("content", 20000, byte_limit=65535),
        datetime_check("created_at"),
        integer_check("status", allowed=(0, 1)),
        UniqueConstraint("post_id", "comment_id", name="uq_t_forum_comment_post_comment"),
        ForeignKeyConstraint(
            ["post_id", "parent_id"],
            ["t_forum_comment.post_id", "t_forum_comment.comment_id"],
            name="fk_t_forum_comment_same_post_parent",
            ondelete="RESTRICT",
        ),
        Index("ix_t_forum_comment_post_page", "post_id", "status", "created_at", "comment_id"),
        Index("ix_t_forum_comment_user_page", "user_id", "created_at", "comment_id"),
        Index("ix_t_forum_comment_parent", "post_id", "parent_id"),
        {"sqlite_autoincrement": True},
    )
    comment_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("t_forum_post.post_id", ondelete="RESTRICT"))
    user_id: Mapped[int] = mapped_column(ForeignKey("sys_user.user_id", ondelete="RESTRICT"))
    parent_id: Mapped[int | None] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    status: Mapped[int] = mapped_column(Integer, default=1, server_default="1")


class ForumLike(CreatedAtMixin, Base):
    __tablename__ = "t_forum_like"
    __table_args__ = (
        integer_check("like_id", 1),
        integer_check("post_id", 1),
        integer_check("user_id", 1),
        datetime_check("created_at"),
        UniqueConstraint("post_id", "user_id", name="uq_t_forum_like_post_user"),
        Index("ix_t_forum_like_user_page", "user_id", "created_at", "like_id"),
        Index("ix_t_forum_like_post_page", "post_id", "created_at", "like_id"),
        {"sqlite_autoincrement": True},
    )
    like_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("t_forum_post.post_id", ondelete="RESTRICT"))
    user_id: Mapped[int] = mapped_column(ForeignKey("sys_user.user_id", ondelete="RESTRICT"))
