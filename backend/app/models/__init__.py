"""注册20张业务表及会话、数据批次、上传归属表，供Alembic和持久层使用。"""

from app.models.accounts import Permission, Role, RolePermission, TokenRevocation, User, UserProfile
from app.models.base import Base
from app.models.community import ForumComment, ForumLike, ForumPost
from app.models.content import Action, ActionCategory, ActivityEvent, Course, CourseCategory, Slogan
from app.models.data_batch import DataBatch
from app.models.favorites import ActionFavorite, CourseFavorite
from app.models.scheduling import StoreCourseSchedule
from app.models.stores import Province, Store, UserStore
from app.models.uploads import UploadedImage

__all__ = [
    "Action",
    "ActionCategory",
    "ActionFavorite",
    "ActivityEvent",
    "Base",
    "Course",
    "CourseCategory",
    "CourseFavorite",
    "DataBatch",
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
    "UploadedImage",
    "User",
    "UserProfile",
    "UserStore",
]
