# 步骤06：实现认证与持久会话失效

日期时间：2026-11-28 10:00，Asia/Shanghai。
项目路径：`/Users/malyu/Downloads/PythonCode/JoyFit_FastAPI`。
当前分支：`codex/fastapi-rebuild`。
父提交：`abeaac49e2404afd6853f33bdffc732306c2d664`。

## 目标与前置状态

步骤00—05已经提交。按步骤06实现注册、登录、Token刷新和注销，并在刷新/注销时验证账号状态、凭据版本和持久吊销状态。开始时工作区已有未提交的认证实现；本步在审阅后补充回滚、畸形凭据和清理失败测试，并完成验证与文档。另有未跟踪 `.idea/` 目录，本步骤未读取、修改或暂存。

## 实际改动

| 文件 | 实现与原因 |
| --- | --- |
| `backend/app/api/auth.py` | 注册、登录、刷新和注销四个同步 HTTP 路由；严格解析 Bearer；使用统一响应和错误处理。 |
| `backend/app/schemas/auth.py` | 注册/登录输入校验、安全用户输出和认证会话输出；拒绝额外字段，保留密码空格并限制 UTF-8 字节数。 |
| `backend/app/services/auth.py` | 固定 HS256、issuer/audience/claims 校验、BCrypt、用户名 casefold 查找、当前数据库权限读取、SHA-256 Token 摘要、refresh 一次性原子消费及 logout 幂等。 |
| `backend/app/core/rate_limit.py` | 有界、线程安全的进程内固定窗口限流；不持久化原始客户端地址。 |
| `backend/app/core/config.py`、`backend/.env.example` | 增加 Token 时效、issuer/audience、登录/注册限流配置；值有边界校验。 |
| `backend/app/main.py` | 接入认证路由及每应用实例的限流器。 |
| `backend/app/session_maintenance.py` | 添加显式清理过期吊销摘要的命令；应用启动不会重建或清理吊销表。 |
| `backend/tests/test_auth.py` | 覆盖固定角色注册、输入/重复冲突、BCrypt边界、`$2a$`格式、统一登录错误、refresh/logout、真实双Session竞争、回滚、Bearer/claims错误、限流和显式清理。 |
| `docs/development/checks/step06-verification.json` | 记录实际临时文件库手工验证、环境和自动化门禁限制。 |
| `docs/功能迁移矩阵.md`、`docs/development/开发总日志.md`、本日志 | 同步步骤进度、实现证据、剩余限制和下一步。 |

注册固定创建 `USER=3`，检查用户名和手机号唯一性；返回安全用户而不自动登录。按契约不创建空的付费会员资料或门店关系；注册姓名保存在账号字段，个人资料查询允许尚无资料时返回 `null`。登录统一处理不存在、密码错误和停用账号，不返回密码散列。Token 包含固定算法下的 `sub/userId/jti/iat/exp/iss/aud/authVersion`，登录返回当时从数据库读取的权限集合；之后每个受保护业务路由仍需步骤07的当前权限依赖。

刷新使用 `BEGIN IMMEDIATE`，在同一事务内重读用户/权限并唯一插入旧 Token 摘要，提交后才返回新 Token；失败回滚不留下吊销记录。退出为独立验证分支，未过期、账号启用且凭据版本有效的同一已吊销 Token 可重复返回成功。吊销清理命令只删除到期摘要。

## 接口、数据与兼容性

- 新增 `POST /api/auth/register`、`POST /api/auth/login`、`POST /api/auth/refresh`、`POST /api/auth/logout`；请求和响应按现有 `API_CONTRACT.md`，错误 HTTP 状态和 envelope code 一致。OpenAPI由 FastAPI 路由及公共处理器生成。
- 本步无数据库迁移、模型结构、种子或依赖锁变化；使用步骤03已有的 `auth_version` 和 `sys_token_revocation`。旧签名 Token 不迁移到新密钥环境。
- Token 有效期默认24小时；算法固定为 HS256，密钥继续使用强随机环境配置。refresh 不是独立长效 refresh-token 产品。
- 登录/注册限流以进程内存实现，适用于约定的单 Uvicorn worker；多 worker 不共享限流计数。需要多 worker 时必须替换为有持久共享语义的限流实现。
- 通用受保护请求依赖、本人/本店归属尚未实现，属于步骤07。用户名、密码、角色和停用服务要在步骤08/15原子递增 `auth_version`，才能使旧 Token 失效；本步已实现 Token 版本检查，但尚无这些资料/后台变更路由。

## 验证

| 命令或操作 | 使用的数据/环境 | 实际结果 | 证据位置 |
| --- | --- | --- | --- |
| `python3 -m compileall -q backend/app backend/tests` | 主机 Python 3.12.10，语法编译 | 通过 | 本轮终端 |
| `PYTHONPATH=backend python3 - <<'PY' ... PY` 认证 HTTP 手工烟测 | 当前全局 FastAPI 0.136.3、Pydantic 2.13.4、SQLAlchemy 2.0.50、bcrypt 5.0.0、PyJWT 2.13.0；真实临时文件 SQLite、同一认证路由及错误处理器；测试应用显式装配，临时库由模型元数据建表 | 注册/冲突/登录错误/权限返回/注册写入失败回滚/refresh旧Token一次消费/严格Bearer/重复注销/重建应用后持久吊销均通过 | [step06-verification.json](../checks/step06-verification.json) |
| `PYTHONPATH=backend python3 - <<'PY' ... PY` BCrypt兼容烟测 | 已知测试口令生成 `$2a$` 格式哈希；临时文件 SQLite + TestClient 登录 | 通过；响应不泄露散列或内部版本 | [step06-verification.json](../checks/step06-verification.json) |
| `PYTHONPATH=backend python3 - <<'PY' ... PY` 双连接刷新烟测 | 真实临时文件 SQLite、两个独立 SQLAlchemy Session、并发屏障；另注入吊销插入失败 | 写入失败回滚无残留；竞争刷新仅一个成功，另一个401 | [step06-verification.json](../checks/step06-verification.json) |
| `python3 -m pytest -q tests/test_auth.py`（工作目录 `backend/`） | 当前 Python环境 | 未运行：`No module named pytest` | 当前终端；自动化用例留在 `backend/tests/test_auth.py` |
| Ruff、mypy | 当前主机 | 未运行：命令不存在 | 环境探测及[验证摘要](../checks/step06-verification.json) |
| `git diff --check` | 本步骤暂存内容 | 提交前复核 | 当前终端 |

手工验证未运行 Alembic；临时库由 `Base.metadata.create_all` 建表，不能作为迁移验收证据。全局依赖版本不同于 `uv.lock`。测试文件中的 BCrypt cost 为4以缩短测试时间，只验证功能与 `$2a$` 格式兼容，不代表生产成本基准；生产代码仍使用 cost 12。步骤06的pytest、Ruff、mypy和锁定依赖环境门禁未通过也未宣称通过。

## 问题与处理

- 清理过期吊销的原测试含恒真占位断言，已替换为对不存在数据库文件抛出 `FileNotFoundError` 的实际断言。
- 补充注册写入故障回滚、伪造签名/`sub`不匹配、畸形Bearer、停用/凭据版本过期后的刷新与注销拒绝用例。
- 当前主机缺少 pytest、Ruff、mypy、Alembic 和 uv。用真实临时文件 SQLite及同一HTTP路由进行手工集成/双Session烟测，明确不替代锁定环境下的pytest和Alembic验收。

## 遗留事项与影响

- 步骤07接入可复用当前用户认证依赖、角色边界、数据库实时权限与对象归属；当前四个认证路由已校验自己要求的Token状态，尚无其他受保护业务路由。
- 步骤08/15必须在用户名、密码、角色、停用状态变化时与业务更新同事务递增 `auth_version`。
- 恢复项目锁定环境后，需运行完整后端 pytest/Ruff/mypy；当前环境未验证 Alembic-backed 测试，也未运行正式 pytest 中的 `$2a$` 与并发用例。
- 限流器在本进程内有界；项目保持单 worker 前提，多 worker 部署前需调整设计。
- 真实旧数据导入仍受步骤04记录的手机号、课程难度、作者孤儿及计数冲突阻断；本步不改动旧项目或运行数据。

## 回滚方式

本步为应用代码、测试和开发文档，无结构迁移或持久业务数据写入。回退使用新的 revert 提交；无需数据库恢复。环境密钥保持本地配置，不写入日志或仓库。

## 下一步

步骤07：实现复用认证、精确权限码和本人/本店对象归属依赖。用当前数据库状态判定账号、角色和权限，不信任Token中的权限快照；增加四角色、游客及跨店拒绝测试。
