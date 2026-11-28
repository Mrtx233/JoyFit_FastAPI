"""主数据图片绑定：本地新绑定核验操作者归属，外链只存字符串。"""

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.repositories.uploads import uploaded_image
from app.services.image_storage import read_image


def validate_content_image_binding(
    session: Session,
    actor_id: int,
    existing: str | None,
    value: str | None,
    settings: Settings,
) -> None:
    if value is None or not value.startswith("/uploads/avatar/"):
        return
    image_id = value.removeprefix("/uploads/avatar/")
    if existing != value:
        row = uploaded_image(session, image_id)
        if row is None or row.user_id != actor_id:
            raise ApiError(403)
    read_image(settings.avatar_dir, image_id)
