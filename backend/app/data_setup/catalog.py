"""四角色与24项精确权限的首次目录初始化，不恢复后续撤销的授权。"""

import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import literal, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.data_setup import SeedError
from app.db.engine import create_sqlite_engine
from app.db.health import database_is_ready
from app.models import Base, DataBatch, Permission, Role, RolePermission
from app.models.base import utc_now

CATALOG_KEY = "catalog:v1"
DEMO_KEY = "demo:v1"
CATALOG_TABLES = frozenset({"sys_role", "sys_permission", "sys_role_permission"})
ROLES = ((1, "ADMIN", "管理员"), (2, "MANAGER", "店长"), (3, "USER", "会员"), (4, "COACH", "教练"))
PERMISSIONS = (
    ("admin:select", "管理员读取"),
    ("manager:select", "本店读取"),
    ("member:select", "会员教练本人读取"),
    ("profile:all", "本人通用读取"),
    ("admin:content:create", "管理员新增主数据"),
    ("admin:content:delete", "管理员删除主数据"),
    ("admin:content:update", "管理员修改主数据"),
    ("admin:users:assign-store", "管理员绑定转店"),
    ("admin:users:create", "管理员新增账号"),
    ("admin:users:deactivate", "管理员停用账号"),
    ("admin:users:update", "管理员修改账号档案"),
    ("manager:membership:update", "本店会员期限维护"),
    ("manager:schedule:create", "本店新增排课"),
    ("manager:schedule:delete", "本店删除排课"),
    ("manager:schedule:update", "本店修改排课"),
    ("manager:self:update", "店长本人凭据修改"),
    ("manager:store:update", "本店信息维护"),
    ("member:self:update", "会员教练本人凭据修改"),
    ("profile:comment:create", "本人发表评论"),
    ("profile:favorite:write", "本人维护收藏"),
    ("profile:like:write", "本人维护点赞"),
    ("profile:post:create", "本人发布帖子"),
    ("profile:update", "本人资料与凭据修改"),
    ("profile:upload", "本人上传图片"),
)
SHARED_PERMISSIONS = frozenset(code for code, _ in PERMISSIONS if code.startswith("profile:"))
DEFAULT_GRANTS = {
    1: SHARED_PERMISSIONS | {code for code, _ in PERMISSIONS if code.startswith("admin:")},
    2: SHARED_PERMISSIONS | {code for code, _ in PERMISSIONS if code.startswith("manager:")},
    3: SHARED_PERMISSIONS | {"member:select", "member:self:update"},
    4: SHARED_PERMISSIONS | {"member:select", "member:self:update"},
}
CATALOG_DIGEST = hashlib.sha256(
    json.dumps(
        {
            "roles": ROLES,
            "permissions": PERMISSIONS,
            "grants": {key: sorted(value) for key, value in DEFAULT_GRANTS.items()},
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
).hexdigest()
CATALOG_COUNTS = {"roles": 4, "permissions": 24, "role_permissions": 47, "batches": 1}


@contextmanager
def seed_session(database_path: Path) -> Iterator[Session]:
    """只打开正式迁移完成的库，首条 SQL 前取得 IMMEDIATE 写事务。"""
    engine = create_sqlite_engine(database_path)
    try:
        if not database_is_ready(engine, database_path):
            raise SeedError("数据库未就绪，请先对目标文件执行正式迁移")
        with (
            Session(
                bind=engine.execution_options(sqlite_begin_mode="IMMEDIATE"),
                autoflush=False,
                expire_on_commit=False,
            ) as session,
            session.begin(),
        ):
            yield session
    except SQLAlchemyError:
        raise SeedError("种子初始化失败，事务已回滚；请检查数据库状态") from None
    finally:
        engine.dispose()


def known_batches(session: Session) -> dict[str, DataBatch]:
    batches = {batch.batch_key: batch for batch in session.scalars(select(DataBatch))}
    for key, batch in batches.items():
        if (key, batch.kind) not in {(CATALOG_KEY, "catalog"), (DEMO_KEY, "demo")}:
            raise SeedError("目标库包含其他数据批次，禁止混入初始化种子")
    catalog = batches.get(CATALOG_KEY)
    if catalog is not None and catalog.source_digest != CATALOG_DIGEST:
        raise SeedError("基础目录批次版本不一致，禁止自动重建授权")
    if DEMO_KEY in batches and catalog is None:
        raise SeedError("演示批次缺少基础目录标记，禁止推断或修复现有数据")
    return batches


def require_empty(session: Session, *, keep_catalog: bool = False) -> None:
    for table in Base.metadata.sorted_tables:
        if table.name == "sys_data_batch" or (keep_catalog and table.name in CATALOG_TABLES):
            continue
        if session.execute(select(literal(1)).select_from(table).limit(1)).first() is not None:
            raise SeedError("目标库已有未归属本批次的业务数据，禁止覆盖或合并种子")


def add_batch(
    session: Session, *, kind: str, key: str, digest: str, counts: dict[str, int]
) -> None:
    session.add(
        DataBatch(
            kind=kind,
            batch_key=key,
            mode=None,
            source_digest=digest,
            manifest_json=json.dumps(
                {"version": 1, "counts": counts}, ensure_ascii=False, sort_keys=True
            ),
            created_at=utc_now(),
        )
    )
    session.flush()


def populate_catalog(session: Session) -> dict[str, int]:
    session.add_all(
        Role(id=role_id, role_code=code, role_name=name) for role_id, code, name in ROLES
    )
    session.flush()
    permissions = {
        code: Permission(permission_code=code, permission_name=name) for code, name in PERMISSIONS
    }
    session.add_all(permissions.values())
    session.flush()
    session.add_all(
        RolePermission(role_id=role_id, permission_id=permissions[code].id)
        for role_id, codes in DEFAULT_GRANTS.items()
        for code in sorted(codes)
    )
    session.flush()
    add_batch(
        session, kind="catalog", key=CATALOG_KEY, digest=CATALOG_DIGEST, counts=CATALOG_COUNTS
    )
    return CATALOG_COUNTS.copy()


def init_catalog(database_path: Path) -> dict[str, int]:
    """首次建立目录；成功批次重跑为零变更，绝不补回撤销的权限。"""
    with seed_session(database_path) as session:
        if CATALOG_KEY in known_batches(session):
            return dict.fromkeys(CATALOG_COUNTS, 0)
        require_empty(session)
        return populate_catalog(session)
