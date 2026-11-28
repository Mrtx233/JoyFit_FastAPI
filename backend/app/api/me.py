"""本人会话 bootstrap 端点。"""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.security import AuthenticatedUser, get_current_user
from app.schemas.common import Envelope
from app.schemas.security import Me

router = APIRouter(prefix="/api/me", tags=["me"])
CurrentUser = Annotated[AuthenticatedUser, Depends(get_current_user)]


@router.get("", response_model=Envelope[Me])
def get_me(current_user: CurrentUser) -> Envelope[Me]:
    data = Me(user=current_user.user, permissions=sorted(current_user.permissions))
    return Envelope(code=200, message="操作成功", data=data)
