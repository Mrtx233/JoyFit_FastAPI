"""论坛可信本人写入和计数同事务；先串行写锁，再重验会话、权限与目标。"""

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.core.security import AuthenticatedUser, authenticate_user
from app.core.transactions import transaction
from app.models import ForumComment, ForumLike, ForumPost
from app.repositories import forum as repository
from app.repositories.public_forum import visible_post
from app.schemas.common import Page, PageParams
from app.schemas.forum import (
    CommentCreate,
    LikeState,
    LikeStatus,
    LikeStatuses,
    OwnLike,
    PostCreate,
)
from app.schemas.public_forum import Comment, PostDetail


def read_posts(session: Session, user_id: int, params: PageParams) -> Page[PostDetail]:
    rows, total = repository.own_posts(session, user_id, params)
    return Page[PostDetail].from_records(
        [PostDetail.model_validate(row, by_name=True) for row in rows],
        total=total,
        page=params.page,
        size=params.size,
    )


def read_comments(session: Session, user_id: int, params: PageParams) -> Page[Comment]:
    rows, total = repository.own_comments(session, user_id, params)
    return Page[Comment].from_records(
        [Comment.model_validate(row, by_name=True) for row in rows],
        total=total,
        page=params.page,
        size=params.size,
    )


def read_likes(session: Session, user_id: int, params: PageParams) -> Page[OwnLike]:
    rows, total = repository.own_likes(session, user_id, params)
    return Page[OwnLike].from_records(
        [OwnLike.model_validate(row, by_name=True) for row in rows],
        total=total,
        page=params.page,
        size=params.size,
    )


def read_like_status(session: Session, user_id: int, ids: list[int]) -> LikeStatuses:
    liked = repository.visible_liked_ids(session, user_id, ids)
    return LikeStatuses(
        records=[
            LikeStatus.model_validate({"postId": item, "liked": item in liked}) for item in ids
        ]
    )


def _writer(session: Session, token: str, settings: Settings, permission: str) -> AuthenticatedUser:
    principal = authenticate_user(session, token, settings)
    if permission not in principal.permissions:
        raise ApiError(403)
    return principal


def _visible_post(session: Session, post_id: int) -> ForumPost:
    post = session.get(ForumPost, post_id)
    if post is None or post.status != 1:
        raise ApiError(404)
    return post


def create_post(
    session: Session, token: str, settings: Settings, payload: PostCreate
) -> PostDetail:
    with transaction(session, immediate=True):
        principal = _writer(session, token, settings, "profile:post:create")
        post = ForumPost(
            user_id=principal.user_id,
            title=payload.title,
            content=payload.content,
            status=1,
            like_count=0,
            comment_count=0,
        )
        session.add(post)
        session.flush()
        result = PostDetail.model_validate(visible_post(session, post.post_id), by_name=True)
    return result


def create_comment(
    session: Session, token: str, settings: Settings, post_id: int, payload: CommentCreate
) -> Comment:
    with transaction(session, immediate=True):
        principal = _writer(session, token, settings, "profile:comment:create")
        post = _visible_post(session, post_id)
        if payload.parent_id is not None:
            parent = session.get(ForumComment, payload.parent_id)
            if parent is None or parent.status != 1:
                raise ApiError(404)
            if parent.post_id != post_id:
                raise ApiError(400)
        if post.comment_count != repository.actual_comment_count(session, post_id):
            raise ApiError(409)
        comment = ForumComment(
            post_id=post_id,
            user_id=principal.user_id,
            parent_id=payload.parent_id,
            content=payload.content,
            status=1,
        )
        session.add(comment)
        post.comment_count += 1
        session.flush()
        result = Comment.model_validate(
            {
                "commentId": comment.comment_id,
                "postId": comment.post_id,
                "userId": comment.user_id,
                "authorNickname": (
                    principal.user.real_name
                    if principal.user.real_name and principal.user.real_name.strip(" ")
                    else principal.user.username
                ),
                "parentId": comment.parent_id,
                "content": comment.content,
                "createdAt": comment.created_at,
                "status": comment.status,
            }
        )
    return result


def set_like(
    session: Session, token: str, settings: Settings, post_id: int, liked: bool
) -> LikeState:
    with transaction(session, immediate=True):
        principal = _writer(session, token, settings, "profile:like:write")
        post = _visible_post(session, post_id)
        if post.like_count != repository.actual_like_count(session, post_id):
            raise ApiError(409)
        existing = repository.like_for_user(session, post_id, principal.user_id)
        if liked and existing is None:
            session.add(ForumLike(post_id=post_id, user_id=principal.user_id))
            post.like_count += 1
        elif not liked and existing is not None:
            session.delete(existing)
            post.like_count -= 1
        session.flush()
        result = LikeState.model_validate(
            {"postId": post_id, "liked": liked, "likeCount": post.like_count}
        )
    return result
