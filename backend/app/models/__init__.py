"""导入此包即注册全部20张业务表及1张会话表，供Alembic和受控持久层使用。"""

from app.models.accounts import Permission, Role, RolePermission, TokenRevocation, User, UserProfile
from app.models.base import Base
from app.models.community import ForumComment, ForumLike, ForumPost
from app.models.content import Action, ActionCategory, ActivityEvent, Course, CourseCategory, Slogan
from app.models.favorites import ActionFavorite, CourseFavorite
from app.models.scheduling import StoreCourseSchedule
from app.models.stores import Province, Store, UserStore

__all__ = [
    "Action",
    "ActionCategory",
    "ActionFavorite",
    "ActivityEvent",
    "Base",
    "Course",
    "CourseCategory",
    "CourseFavorite",
    "ForumComment",
    "ForumLike",
    "ForumPost",
    "Permission",
    "Province",
    "Role",
    "RolePermission",
    "Slogan",
    "Store",
    "StoreCourseSchedule",
    "TokenRevocation",
    "User",
    "UserProfile",
    "UserStore",
]
