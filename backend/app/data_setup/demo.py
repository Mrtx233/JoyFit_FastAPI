"""独立清洁演示场景；仅首次生成，不覆盖迁入数据或后续人工更改。"""

import hashlib
from datetime import datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

import bcrypt
from sqlalchemy.orm import Session

from app.data_setup import SeedError
from app.data_setup.catalog import (
    CATALOG_COUNTS,
    CATALOG_KEY,
    DEMO_KEY,
    add_batch,
    known_batches,
    populate_catalog,
    require_empty,
    seed_session,
)
from app.models import (
    Action,
    ActionCategory,
    ActionFavorite,
    ActivityEvent,
    Course,
    CourseCategory,
    CourseFavorite,
    ForumComment,
    ForumLike,
    ForumPost,
    Province,
    Slogan,
    Store,
    StoreCourseSchedule,
    User,
    UserProfile,
    UserStore,
)
from app.models.base import SHANGHAI, utc_now

DEMO_ACCOUNTS = (
    ("joyfit_demo_admin", 1, "演示管理员", None),
    ("joyfit_demo_manager_a", 2, "演示一店店长", 0),
    ("joyfit_demo_manager_b", 2, "演示二店店长", 1),
    ("joyfit_demo_member_a", 3, "演示一店会员", 0),
    ("joyfit_demo_member_b", 3, "演示二店会员", 1),
    ("joyfit_demo_coach_a", 4, "演示一店教练", 0),
    ("joyfit_demo_coach_b", 4, "演示二店教练", 1),
)
DEMO_DIGEST = hashlib.sha256(
    b"JoyFit demo:v1;7 accounts;2 stores;6 public modules;favorites;5 comments;3 likes;14 schedules"
).hexdigest()
DEMO_COUNTS = {
    "users": 7,
    "user_profiles": 7,
    "provinces": 2,
    "stores": 2,
    "user_store_relations": 6,
    "slogans": 2,
    "activities": 2,
    "action_categories": 2,
    "actions": 2,
    "course_categories": 2,
    "courses": 2,
    "action_favorites": 2,
    "course_favorites": 2,
    "forum_posts": 2,
    "forum_comments": 5,
    "forum_likes": 3,
    "schedules": 14,
    "batches": 1,
}


def validate_password(password: str) -> bytes:
    if not isinstance(password, str) or len(password) < 6:
        raise SeedError("演示密码至少需要6个Unicode字符，且UTF-8长度不得超过72字节")
    try:
        encoded = password.encode("utf-8")
    except UnicodeEncodeError:
        raise SeedError("演示密码必须是有效UTF-8文本") from None
    if len(encoded) > 72:
        raise SeedError("演示密码至少需要6个Unicode字符，且UTF-8长度不得超过72字节")
    return encoded


def populate_demo(session: Session, password: bytes) -> dict[str, int]:
    now = utc_now()
    today = now.astimezone(SHANGHAI).date()
    provinces = [Province(province_name=name) for name in ("上海市", "北京市")]
    session.add_all(provinces)
    session.flush()
    stores = [
        Store(
            store_name=f"JoyFit 演示{index + 1}店",
            store_type=index + 1,
            province_id=province.province_id,
            province_name=province.province_name,
            city=province.province_name,
            address="合成演示地址，仅用于本地测试",
            store_introduction="JoyFit 本地演示门店，数据不代表真实营业地点。",
            business_hours="08:00—22:00",
            is_operating=1,
        )
        for index, province in enumerate(provinces)
    ]
    session.add_all(stores)
    session.flush()
    users: dict[str, User] = {}
    for username, role_id, name, _ in DEMO_ACCOUNTS:
        user = User(
            username=username,
            role_id=role_id,
            real_name=name,
            phone=None,
            password=bcrypt.hashpw(password, bcrypt.gensalt(rounds=12)).decode("ascii"),
            status=1,
            auth_version=1,
        )
        session.add(user)
        users[username] = user
    session.flush()
    for username, role_id, _, store_index in DEMO_ACCOUNTS:
        user = users[username]
        session.add(
            UserProfile(
                user_id=user.user_id,
                level=1 if role_id == 3 else None,
                birthday=None,
                height_cm=Decimal("172.50"),
                weight_kg=Decimal("65.25"),
                intro="合成演示档案，仅用于本地功能验收。",
                create_time=now,
                join_time=(
                    datetime.combine(today - timedelta(days=30), time(9), SHANGHAI)
                    if role_id == 3
                    else None
                ),
                expire_date=today + timedelta(days=365) if role_id == 3 else None,
            )
        )
        if store_index is not None:
            session.add(
                UserStore(
                    user_id=user.user_id,
                    role_id=role_id,
                    store_id=stores[store_index].store_id,
                    created_at=now,
                )
            )
    action_categories = [
        ActionCategory(category_name=name) for name in ("演示力量训练", "演示灵活训练")
    ]
    course_categories = [
        CourseCategory(category_name=name, description="本地演示课程分类", status=1)
        for name in ("演示体能课程", "演示舒展课程")
    ]
    session.add_all(action_categories)
    session.add_all(course_categories)
    session.flush()
    actions = [
        Action(
            action_name=name,
            category_id=action_categories[index].category_id,
            action_difficulty=1,
            action_steps="先热身，再以可控节奏练习；不适时立即停止。",
            attention_points="演示内容，请根据个人情况接受专业指导。",
            applicable_equipment="自重",
            applicable_store_type=3,
        )
        for index, name in enumerate(("演示徒手深蹲", "演示肩部舒展"))
    ]
    courses = [
        Course(
            course_name=name,
            category_id=course_categories[index].category_id,
            course_difficulty=index + 1,
            duration_minutes=(60, 90)[index],
            max_participants=20,
            schedule_info="具体时间以所属门店课表为准",
            description="合成演示课程，不提供预约或支付功能。",
            status=1,
        )
        for index, name in enumerate(("演示基础体能课", "演示舒展训练课"))
    ]
    session.add_all(actions)
    session.add_all(courses)
    session.add_all(
        Slogan(slogan_name=name, slogan_content=content, status=1)
        for name, content in (
            ("演示品牌标语", "JoyFit，让每一次坚持都有力量。"),
            ("演示训练标语", "从适合自己的节奏开始。"),
        )
    )
    session.add_all(
        ActivityEvent(
            title=f"演示门店开放日{index + 1}",
            event_date=today + timedelta(days=7 + index),
            location=store.store_name,
            status="展示中",
            description="合成活动展示，仅供浏览，不含报名、预约或支付。",
            tags="演示,开放日",
            created_at=now,
            updated_at=now,
        )
        for index, store in enumerate(stores)
    )
    session.flush()
    members = [users[f"joyfit_demo_member_{letter}"] for letter in ("a", "b")]
    coaches = [users[f"joyfit_demo_coach_{letter}"] for letter in ("a", "b")]
    for index, member in enumerate(members):
        session.add(
            ActionFavorite(
                user_id=member.user_id, action_id=actions[index].action_id, created_at=now
            )
        )
        session.add(
            CourseFavorite(
                user_id=member.user_id, course_id=courses[index].course_id, created_at=now
            )
        )
    posts = [
        ForumPost(
            user_id=members[0].user_id,
            title="演示：记录训练第一周",
            content="这是一条合成演示帖子，用于验收帖子、深层评论与点赞展示。",
            like_count=2,
            comment_count=4,
            status=1,
            created_at=now,
        ),
        ForumPost(
            user_id=coaches[1].user_id,
            title="演示：热身与恢复交流",
            content="欢迎交流适合自己的训练节奏。此处仅为演示社区内容。",
            like_count=1,
            comment_count=1,
            status=1,
            created_at=now,
        ),
    ]
    session.add_all(posts)
    session.flush()
    parent_id: int | None = None
    for depth in range(3):
        comment = ForumComment(
            post_id=posts[0].post_id,
            user_id=members[depth % 2].user_id,
            parent_id=parent_id,
            content=f"演示层级{depth + 1}回复：循序渐进，注意恢复。",
            status=1,
            created_at=now,
        )
        session.add(comment)
        session.flush()
        parent_id = comment.comment_id
    session.add_all(
        ForumComment(
            post_id=post.post_id,
            user_id=coaches[index].user_id,
            content="演示教练回复：请按自身情况调整。",
            status=1,
            created_at=now,
        )
        for index, post in enumerate(posts)
    )
    session.add_all(
        ForumLike(post_id=post.post_id, user_id=user.user_id, created_at=now)
        for post, user in ((posts[0], members[0]), (posts[0], members[1]), (posts[1], members[0]))
    )
    for offset in range(1, 8):
        for index, store in enumerate(stores):
            course = courses[(offset + index) % 2]
            duration = course.duration_minutes
            assert duration is not None
            start = datetime.combine(
                today + timedelta(days=offset), time((8, 10, 14, 16, 20)[offset % 5]), SHANGHAI
            )
            session.add(
                StoreCourseSchedule(
                    store_id=store.store_id,
                    course_id=course.course_id,
                    coach_id=coaches[index].user_id,
                    course_date=start.date(),
                    start_time=start,
                    end_time=start + timedelta(minutes=duration),
                    duration_minutes=duration,
                    classroom_name=f"演示{index + 1}号教室",
                    status=1,
                    created_at=now,
                    updated_at=now,
                )
            )
    session.flush()
    add_batch(session, kind="demo", key=DEMO_KEY, digest=DEMO_DIGEST, counts=DEMO_COUNTS)
    return DEMO_COUNTS.copy()


def init_demo(database_path: Path, password: str) -> dict[str, int]:
    """显式密码只用于首次建号；重跑完全保留既有密码、授权和业务编辑。"""
    encoded = validate_password(password)
    with seed_session(database_path) as session:
        batches = known_batches(session)
        if DEMO_KEY in batches:
            if batches[DEMO_KEY].source_digest != DEMO_DIGEST:
                raise SeedError("演示批次版本不一致，禁止自动覆盖已有数据")
            return dict.fromkeys(CATALOG_COUNTS | DEMO_COUNTS, 0)
        has_catalog = CATALOG_KEY in batches
        require_empty(session, keep_catalog=has_catalog)
        counts = dict.fromkeys(CATALOG_COUNTS, 0) if has_catalog else populate_catalog(session)
        for key, value in populate_demo(session, encoded).items():
            counts[key] = counts.get(key, 0) + value
        return counts
