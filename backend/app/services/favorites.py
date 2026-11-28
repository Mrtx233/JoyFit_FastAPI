"""本人收藏：安全读取与独立串行写事务内的幂等目标状态。"""

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import authenticate_user
from app.core.transactions import transaction
from app.repositories import favorites as repository
from app.schemas.common import Page, PageParams
from app.schemas.favorites import (
    ActionFavoriteState,
    ActionFavoriteStates,
    CourseFavoriteState,
    CourseFavoriteStates,
    FavoriteAction,
    FavoriteCourse,
)
from app.schemas.public_content import Action, Course


def read_action_favorites(
    session: Session, user_id: int, params: PageParams
) -> Page[FavoriteAction]:
    rows, total = repository.action_favorites(session, user_id, params)
    return Page[FavoriteAction].from_records(
        [
            FavoriteAction.model_validate(
                {
                    "favoriteId": relation.favorite_id,
                    "userId": relation.user_id,
                    "actionId": relation.action_id,
                    "createdAt": relation.created_at,
                    "action": Action.model_validate(target, from_attributes=True, by_name=True),
                }
            )
            for relation, target in rows
        ],
        total=total,
        page=params.page,
        size=params.size,
    )


def read_course_favorites(
    session: Session, user_id: int, params: PageParams
) -> Page[FavoriteCourse]:
    rows, total = repository.course_favorites(session, user_id, params)
    return Page[FavoriteCourse].from_records(
        [
            FavoriteCourse.model_validate(
                {
                    "favoriteId": relation.favorite_id,
                    "userId": relation.user_id,
                    "courseId": relation.course_id,
                    "createdAt": relation.created_at,
                    "course": Course.model_validate(target, from_attributes=True, by_name=True),
                }
            )
            for relation, target in rows
        ],
        total=total,
        page=params.page,
        size=params.size,
    )


def read_action_status(session: Session, user_id: int, ids: list[int]) -> ActionFavoriteStates:
    favorites = repository.favorited_action_ids(session, user_id, ids)
    return ActionFavoriteStates(
        records=[
            ActionFavoriteState.model_validate(
                {"actionId": target, "favorited": target in favorites}
            )
            for target in ids
        ]
    )


def read_course_status(session: Session, user_id: int, ids: list[int]) -> CourseFavoriteStates:
    favorites = repository.favorited_course_ids(session, user_id, ids)
    return CourseFavoriteStates(
        records=[
            CourseFavoriteState.model_validate(
                {"courseId": target, "favorited": target in favorites}
            )
            for target in ids
        ]
    )


def _writer(session: Session, token: str, settings: Settings) -> int:
    principal = authenticate_user(session, token, settings)
    if "profile:favorite:write" not in principal.permissions:
        raise ApiError(403)
    return principal.user_id


def set_action_favorite(
    session: Session, token: str, settings: Settings, action_id: int, favorited: bool
) -> ActionFavoriteState:
    with transaction(session, immediate=True):
        user_id = _writer(session, token, settings)
        if favorited:
            if not repository.action_exists(session, action_id):
                raise ApiError(404)
            repository.add_action_favorite(session, user_id, action_id)
        else:
            repository.remove_action_favorite(session, user_id, action_id)
        session.flush()
        result = ActionFavoriteState.model_validate({"actionId": action_id, "favorited": favorited})
    return result


def set_course_favorite(
    session: Session, token: str, settings: Settings, course_id: int, favorited: bool
) -> CourseFavoriteState:
    with transaction(session, immediate=True):
        user_id = _writer(session, token, settings)
        if favorited:
            status = repository.course_status(session, course_id)
            if status is None:
                raise ApiError(404)
            if status != (1, 1):
                raise ApiError(409)
            repository.add_course_favorite(session, user_id, course_id)
        else:
            repository.remove_course_favorite(session, user_id, course_id)
        session.flush()
        result = CourseFavoriteState.model_validate({"courseId": course_id, "favorited": favorited})
    return result
