"""用户动作和课程收藏；资源对唯一，保留受引用目标历史。"""

from sqlalchemy import ForeignKey, Index, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, datetime_check, integer_check


class ActionFavorite(CreatedAtMixin, Base):
    __tablename__ = "y_user_action_favorite"
    __table_args__ = (
        integer_check("favorite_id", 1),
        integer_check("user_id", 1),
        integer_check("action_id", 1),
        datetime_check("created_at"),
        UniqueConstraint("user_id", "action_id", name="uq_y_user_action_favorite_pair"),
        Index("ix_y_user_action_favorite_page", "user_id", "created_at", "favorite_id"),
        Index("ix_y_user_action_favorite_action", "action_id"),
        {"sqlite_autoincrement": True},
    )
    favorite_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("sys_user.user_id", ondelete="RESTRICT"))
    action_id: Mapped[int] = mapped_column(ForeignKey("t_action.action_id", ondelete="RESTRICT"))


class CourseFavorite(CreatedAtMixin, Base):
    __tablename__ = "y_user_course_favorite"
    __table_args__ = (
        integer_check("favorite_id", 1),
        integer_check("user_id", 1),
        integer_check("course_id", 1),
        datetime_check("created_at"),
        UniqueConstraint("user_id", "course_id", name="uq_y_user_course_favorite_pair"),
        Index("ix_y_user_course_favorite_page", "user_id", "created_at", "favorite_id"),
        Index("ix_y_user_course_favorite_course", "course_id"),
        {"sqlite_autoincrement": True},
    )
    favorite_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("sys_user.user_id", ondelete="RESTRICT"))
    course_id: Mapped[int] = mapped_column(ForeignKey("t_course.course_id", ondelete="RESTRICT"))
