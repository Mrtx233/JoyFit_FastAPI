"""会话身份 bootstrap 输出。"""

from app.schemas.auth import SafeUser
from app.schemas.common import ApiModel


class Me(ApiModel):
    user: SafeUser
    permissions: list[str]
