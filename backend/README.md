# JoyFit 后端（步骤15）

当前已实现应用工厂、安全配置、健康检查、SQLite持久层、正式Alembic、显式数据工具、认证与持久会话失效、细粒度授权、本人资料/凭据/门店查询、真实图片上传/兼容读取/持久配额、公共六模块的16个匿名GET，以及本人收藏8操作和论坛读写8操作，并接通店长本店信息、人员/计数及会员期限5操作、排课/本人课表6操作和管理员49操作（账号/统计9项、八类主数据40项）。109个登记端点均已实现并与实际OpenAPI核对；公共内容按契约过滤、稳定分页、字典升序和详情可见性返回，携带过期或畸形Bearer仍按游客读取。正式版本为0003，共23张业务/基础设施表、219个约束、34个显式索引；旧20张业务表不变，新增基础设施为sys_token_revocation、sys_data_batch和sys_uploaded_image，Alembic版本表与SQLite内部表另计。课程时长调整及教练/课程/分类变更均保护未来正常排期；前端与完整浏览器流程留后续步骤；真实旧来源导入仍被严格预检阻断。

## 安装与启动

在项目根目录执行 `./scripts/Install-Dev.ps1`，或使用项目内固定的 uv 工具手动安装。以下备用命令均在 `backend` 目录执行：

```powershell
& ../runtime/tools/uv/.venv/Scripts/uv.exe sync --locked
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

将生成值仅写入本地 `backend/.env` 的 `JOYFIT_JWT_SECRET`，再从任意目录执行项目的 `scripts/Start-Backend.ps1`。此脚本在前台启动单 Uvicorn worker，Ctrl+C 停止。不要把密钥粘贴到日志、命令行参数、提交或前端环境文件。示例密钥为空，缺失、太短、明显重复或已知示例密钥会明确拒绝启动。检查无法证明任意字符串的熵，必须使用安全随机生成流程。

环境变量优先于固定定位的 `backend/.env`。开发默认绑定 `127.0.0.1:8000`，通过 `JOYFIT_HOST`/`JOYFIT_PORT` 改动。端口冲突应选择新端口，不结束无关进程。生产同源托管在步骤22实现，当前不是部署脚本。

`JOYFIT_RUNTIME_DIR` 相对路径以项目根目录为基准，默认 `runtime`，不是 cwd；显式绝对路径按配置解析，运维须确保其属于获准的私有持久目录。lifespan 只创建 data、uploads/avatar、logs、backups 目录，不创建空数据库。默认数据库位置为 `runtime/data/joyfit.db`。控制台应用日志使用 UTC，不打印配置值或磁盘路径。

## 显式迁移与数据库检查

配置好同一套本地环境后，从项目根目录显式运行迁移；脚本也支持从其他目录通过其绝对路径执行：

```powershell
./scripts/Migrate-Database.ps1
```

迁移通过 Alembic 创建或升级目标 SQLite 文件并初始化 WAL，不使用 `create_all`，不写入角色、权限、账号或演示业务种子。应用启动及健康探针不会代替迁移。目标只由 `JOYFIT_RUNTIME_DIR` / 固定定位的 `backend/.env` 决定，执行前确认使用的是预期运行目录。

以下在 `backend` 目录执行，可查看版本和检查模型差异；`check` 无差异才以 0 退出：

```powershell
& .venv/Scripts/python.exe -X utf8 -m alembic -c alembic.ini current
& .venv/Scripts/python.exe -X utf8 -m alembic -c alembic.ini check
```

每个连接启用并验证 `foreign_keys=ON`、`busy_timeout=5000`；正式迁移初始化 WAL，普通连接只核验而不修复非 WAL 数据库。驱动关闭自动 BEGIN，由 SQLAlchemy 的单一 begin 事件控制事务；默认 DEFERRED，后续受控写工作单元须在首条 SQL 之前选择 IMMEDIATE。Session 不跨请求共享，依赖关闭会回滚未提交事务，repository 不提交。

降级会删除相应结构及数据，只能对独立临时测试库执行隔离验收；不要在现有运行库尝试 `downgrade base`。0003降至0002会删除上传归属和每日计量，即使图片仍在，也会丢失绑定授权证明和日配额历史；不得以直接降级生产库作为代码回退。正式运行数据的备份、恢复及版本回退流程在步骤22交付。

## 当前接口

数据工具入口为`app.data_tools`，PowerShell包装为`scripts/Invoke-DataTool.ps1`；支持`init-catalog`、`init-demo`、默认dry-run的`import-legacy`。种子显式读取进程环境`JOYFIT_DEMO_PASSWORD`，首次4角色/24权限/47授权，重跑不覆盖密码或补撤权；旧导入只写新隔离库，不执行MySQL脚本。用法、空字段策略、来源时区、旧源冲突、权限保留和资源切换边界见[数据迁移说明](../docs/数据迁移说明.md)。接口唯一规范为[API契约](../docs/API_CONTRACT.md)；当前步骤的实际质量结果与限制见[STEP_15](../docs/development/logs/STEP_15.md)。

| 接口 | 当前真实状态 |
| --- | --- |
| `GET /api/health/live` | 200，`data.status=ok`，仅证明HTTP存活 |
| `GET /api/health/ready` | 缺库、迁移或连接完整性未就绪时 503 / `notReady`；显式迁移成功且检查通过时 200 / `ready` |
| `POST /api/auth/register`、`/login`、`/refresh`、`/logout` | 注册/登录；刷新原子消费旧Token，注销持久吊销，账号状态/凭据版本/权限实时查询 |
| `GET /api/me` | 安全会话bootstrap；完整档案另行授权，不聚合无界业务列表 |
| `GET/PATCH /api/me/profile`、`PUT /api/me/password` | 本人资料、字段授权、未传/null区分；改名/改密使全部旧会话跨重启失效 |
| `GET /api/me/store`、`GET /api/me/store-relations` | 本人当前门店及稳定分页历史；当前按最大关联id，最新null不回退旧店 |
| `GET /api/me/action-favorites`、`GET /api/me/course-favorites` | 本人关系与安全目标合并分页，favoriteId倒序；保留停用课程及分类下的历史收藏 |
| `GET /api/me/action-favorites/status`、`GET /api/me/course-favorites/status` | 必传ids，逗号分隔1—200个不重复正整数；按请求顺序返回本人状态，未知目标false |
| `PUT/DELETE /api/me/action-favorites/{actionId}`、`PUT/DELETE /api/me/course-favorites/{courseId}` | 明确添加/取消，重复200；只操作本人，旧POST切换不保留；课程/分类停用时不能添加但可取消 |
| `GET /api/me/forum/posts`、`comments`、`likes`、`like-status` | 本人历史真实分页及200项有界状态；帖子/评论含本人隐藏历史，状态仅公开目标 |
| `POST /api/forum/posts`、`POST /api/forum/posts/{postId}/comments`、`PUT/DELETE /api/forum/posts/{postId}/like` | 可信作者、任意深度同帖回复及幂等点赞；关系/计数同事务，隐藏或缺失父帖404 |
| `GET/PATCH /api/manager/store`、`GET /api/manager/store/users`、`GET /api/manager/store/user-counts` | MANAGER精确授权，仅当前本店；人员/计数同口径，白名单门店更新 |
| `PUT /api/manager/members/{userId}/membership` | 当前本店USER，仅joinTime/expireDate，两键必传可null，禁止改等级/凭据 |
| `GET/POST /api/manager/store-course-schedules`、`GET/PATCH/DELETE /api/manager/store-course-schedules/{scheduleId}`、`GET /api/me/store-course-schedules` | 本店五操作及本人七天课表；上海时间、五时段/时长快照、半开区间冲突与取消恢复 |
| `GET/POST /api/admin/users`、`GET/PATCH/DELETE /api/admin/users/{userId}`、`PATCH /api/admin/users/batch` | 安全账号/档案、1—500项原子批改；停用保留历史、禁止自停用及最后管理员保护，改名/角色/状态递增会话版本 |
| `PUT /api/admin/users/{userId}/store`、`GET /api/admin/users/role-counts`、`GET /api/admin/statistics` | 最新门店/幂等追加关系、同过滤四角色统计及八类资源真实计数 |
| `/api/admin/{slogans,activities,store-provinces,stores,action-categories,actions,course-categories,courses}`及各详情路径 | 八个封闭资源各5操作，独立安全Schema/精确权限/SQL分页/外键409；未来排期及时长原子重算 |
| `POST /api/uploads/images` | 登录且具有`profile:upload`；唯一multipart文件字段`file`；上传成功返回图片信息，不自动绑定资料 |
| `GET/HEAD /uploads/avatar/{imageId}`、`GET/HEAD /avatar/{imageId}` | 两路径公开读取同一目录；真实PNG/JPEG、正确Content-Type/长度、ETag及条件304；缺图/非法标识404 |
| `GET /api/index/slogans`、`/provinces`、`/stores`、`/stores/{storeId}` | 标语只返回启用项；省份按ID升序；门店支持省份/类型筛选并保留停业展示，缺失详情404 |
| `GET /api/index/action-categories`、`/actions`、`/actions/{actionId}` | 分类按ID升序；动作支持分类/难度/字面关键字筛选和稳定分页，缺失详情404 |
| `GET /api/index/course-categories`、`/courses`、`/courses/{courseId}` | 只返回启用分类及其启用课程，支持分类/难度筛选；停用分类下课程详情404 |
| `GET /api/index/activities`、`/activities/{eventId}` | 按创建时间倒序分页并如实展示文字状态、往期活动；不提供报名接口 |
| `GET /api/index/forum/posts`、`/forum/posts/{postId}`、`/forum/posts/{postId}/comments`、`/forum/posts/{postId}/likes` | 帖子摘要/详情、评论及点赞分页；评论任意深度平铺保留parentId；隐藏父帖及子资源404 |

公共列表使用数据库分页及固定稳定排序，统一返回`records/total/totalPages/page/size`；省份和分类为ID升序字典数组。未知/重复查询参数、非法ID及分页值统一400；公共GET不依赖登录，过期或畸形Bearer仍按游客读取。帖子列表只返回最多200字符excerpt，不包含全文、档案或无界评论/点赞数组；活动展示状态不构成报名功能。

8个收藏操作均要求有效会话，身份只从可信Token和当前数据库读取，不接受userId或请求体。读取使用`Rlegacy`：具有`profile:all`，或MANAGER具有`manager:select`，或USER/COACH具有`member:select`；写入独立要求`profile:favorite:write`，有写码不意味着能读，有读码也不意味着能写。PUT/DELETE在独立`BEGIN IMMEDIATE`事务取得写锁后重新检查当前会话与权限；重复添加保留原关系ID和创建时间，重复取消不影响他人关系。收藏列表保留停用课程，status也如实返回已有关系；添加课程要求课程及分类均启用，否则409，不存在目标404。取消只要求合法目标ID，目标或关系不存在仍返回未收藏。查询ID限定ASCII十进制正整数且不超过SQLite有符号64位上限，重复ID、重复/额外query或非空body均400。

JSON接口统一使用`code/message/data/timestamp`，HTTP状态与code一致，timestamp为UTC Z；不返回物理路径、配置或诊断细节。输入错误统一400，真实OpenAPI不再声明默认422；未知路径404、错误方法405也采用安全envelope并保留Allow。图片成功GET/HEAD和304是二进制/缓存响应例外，HEAD与304不返回响应体；缺图不会被替换成成功图片或SPA页面，前端占位图将在对应前端步骤接入。

开发优先通过Vite代理同源访问。确需跨域时，将 `JOYFIT_CORS_ORIGINS` 设置为精确来源JSON数组，例如 `["https://ui.example.invalid"]`，不带路径/尾斜线/凭据，不允许 `*`。允许方法包含PATCH、PUT、DELETE和HEAD，允许Authorization/Content-Type；默认不启用CORS。

## 图片存储与持久配额

原文件与Pillow重编码结果均不超过5 MiB（5,242,880字节），最长边4096，总像素不超过16,000,000。请求总大小另允许64 KiB的multipart封装开销，超过5 MiB+64 KiB在表单解析前返回413；该开销不放宽文件限制。实际格式由解码内容决定，不信任扩展名或声明MIME。仅接收单帧PNG/JPEG，尺寸超限400，伪图片/损坏/其他格式415，字节超限413。重编码应用JPEG方向并去除原始EXIF、文本和ICC等元数据，生成随机服务端文件名；同步解码与磁盘操作在线程池中执行。

| 配置 | 默认值与含义 |
| --- | --- |
| `JOYFIT_UPLOAD_DAILY_LIMIT` | 每账号UTC自然日50张成功上传，超限429并返回距次日的`Retry-After`秒数 |
| `JOYFIT_UPLOAD_MAX_BYTES` | 实际图片目录总量1 GiB（1,073,741,824字节），超限507 |
| `JOYFIT_UPLOAD_MAX_FILES` | 实际图片目录20000个文件，超限507 |
| `JOYFIT_UPLOAD_LOCK_TIMEOUT_SECONDS` | 跨进程存储锁最多等待5秒，耗尽503 |

上传人、真实类型、尺寸、重编码字节数和UTC创建时间持久保存在`sys_uploaded_image`，日计量按用户及`[UTC当天, UTC次日)`查询，服务重启不清零。跨进程文件锁覆盖配额检查、写入和失败清理；锁文件为`runtime/uploads/.image-storage.lock`，不是公开图片。锁内再取得独立`BEGIN IMMEDIATE`事务并复核当前账号/Token/权限，然后扫描`runtime/uploads/avatar`的实际字节和文件数。迁移图片和崩溃残留也计入目录配额，不仅统计数据库中的新上传。

临时图片先写入并fsync，再在同一目录原子发布；提交前失败清理本次文件，磁盘空间/配额耗尽返回507。Unix额外fsync父目录；Windows没有便携的目录fsync接口，使用文件fsync及同卷`os.replace`，本轮macOS验收不能替代Windows断电持久性验证。提交结果未知时先核对持久记录，无法核对则保留文件并安全记录，不盲目重试或删除已提交图片。进程在文件发布与数据库提交之间崩溃可能留下孤立文件；它仍计入实际目录配额，但没有归属证明就不能新绑定，须在维护窗口核对。

静态读取兼容旧安全文件名，只允许真实PNG/JPEG，不列目录，不跟随符号链接，不暴露临时文件或锁文件；旧图读取保持原始字节。上传成功只取得图片结果，本人新头像绑定还须`profile:update`、当前账号的持久上传归属和真实文件存在。已有规范绑定可按兼容规则保留，显式null可清空；公开可读不构成新绑定授权。系统不会自动删除未引用图片，也不自动下载旧外链。

## 固定质量命令

以下在 `backend` 目录运行；也可从任意目录运行 `scripts/Test-Backend.ps1`，该脚本遇到任一失败立即退出。

```powershell
& .venv/Scripts/python.exe -m ruff format app tests migrations run.py
& .venv/Scripts/python.exe -m ruff format --check app tests migrations run.py
& .venv/Scripts/python.exe -m ruff check app tests migrations run.py
& .venv/Scripts/python.exe -m mypy
& .venv/Scripts/python.exe -m pytest -q
& .venv/Scripts/python.exe ../scripts/verify_step10.py
& .venv/Scripts/python.exe ../scripts/verify_step11.py
& .venv/Scripts/python.exe ../scripts/verify_step15.py
```

测试显式注入合成测试密钥、独立临时运行目录和真实临时文件SQLite，不依赖本地`.env`、真实账户或运行业务库。除工厂、连接PRAGMA、迁移和模型约束外，还包含认证持久失效、字段授权、上传真实字节/重编码/路径、独立进程配额竞争、失败回滚及崩溃残留；步骤10的`../scripts/verify_step10.py`通过真实Uvicorn/HTTPX覆盖16个公共GET。步骤11新增收藏HTTP及事务/并发测试；真实服务验收命令为`../scripts/verify_step11.py`，检查本人收藏读取、幂等添加/取消、有界状态、权限和持久结果，实际结果以STEP_11记录为准。真实服务和浏览器验证分别记录；步骤12真实验收脚本为`../scripts/verify_step12.py`，覆盖可信作者、深层回复、点赞计数和完整进程重启；结果见STEP_12。步骤13真实验收脚本为`../scripts/verify_step13.py`，核验本店/人员计数/图片绑定/会员期限与完整进程重启，实际结果见STEP_13。本步未做业务前端或浏览器验证。各项实际执行结果与未验证边界以对应步骤日志为准，不从测试文件数量推断验收结果。

## 实测依赖与依据

步骤02于2026-11-27核验Python 3.12.9、uv 0.13.10；步骤07—11在本机Python 3.12.10按现有锁恢复环境，精确命令见步骤日志。本工程选择Python 3.12系列；`pyproject.toml`的直接依赖精确固定，`uv.lock`锁定运行/开发全部传递依赖及分发哈希。`sync --locked`拒绝清单与锁不一致。不要手改lock或用未锁定的pip替换项目安装。构建后端Hatchling也固定版本。

| 依赖 | 选用版本 | 当前用途 |
| --- | --- | --- |
| FastAPI / Uvicorn | 0.165.0 / 0.54.0 | 应用工厂、ASGI服务 |
| Pydantic / pydantic-settings | 2.14.4 / 2.16.3 | schema、安全环境配置 |
| SQLAlchemy / Alembic | 2.1.9 / 1.20.1 | SQLite模型、请求Session、显式事务及正式0001—0003迁移 |
| PyJWT / BCrypt | 2.15.1 / 5.0.0 | 固定算法Token、持久会话失效、密码及旧$2a$格式校验 |
| Pillow / python-multipart | 13.0.0 / 0.0.34 | 真实图片解码/重编码、有界multipart上传 |
| pytest / HTTPX | 9.2.0 / 0.29.0 | 工厂/HTTP测试 |
| Ruff / mypy | 0.17.6 / 2.4.1 | 格式/静态/严格类型检查 |

版本来自初次核验当日的PyPI官方元数据并已实际解析安装，不声称未来持续最新。上述包的Requires-Python都接受3.12；历史依赖核验见STEP_02，当前环境与测试结果见STEP_15日志。真实服务脚本使用锁定Python 3.12.10、FastAPI 0.165.0、Pydantic 2.14.4、SQLAlchemy 2.1.9、HTTPX 0.29.0等。当前Starlette对TestClient使用HTTPX给出弃用提示；保留提示并记录，测试仍实际执行，后续升级测试传输需单独回归。

官方机制依据：[uv项目锁定](https://docs.astral.sh/uv/concepts/projects/sync/)、[uv固定安装](https://docs.astral.sh/uv/getting-started/installation/)、[FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/)、[Pydantic settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/)。具体包版本还可在 `https://pypi.org/pypi/<包名>/<版本>/json` 核对。

步骤14排课验收命令为`PYTHONPATH=backend python scripts/verify_step14.py`（根目录）：真实临时Alembic文件库、本店排课五操作及会员课表、有效时长/结束快照、冲突/取消/恢复及完整进程重启；单元验收另覆盖独立双连接和有界busy503。实际结果见STEP_14。步骤15已完成课程主数据变更的未来排期保护。

步骤15真实验收命令为`PYTHONPATH=backend python scripts/verify_step15.py`（根目录）：隔离正式Alembic文件库、随机cost12凭据、管理员9操作及八资源40操作、原子批改回滚、真实引用409、未来课程时长重算/冲突回滚和教练转店/停用保护、完整进程重启后持久会话失效。后端专项覆盖双独立连接、锁内复验及busy503；PATCH文档移除省略字段的内部占位默认值。无模型/迁移/依赖锁变化，前端/浏览器/Windows未验收；完整命令与结果见[STEP_15](../docs/development/logs/STEP_15.md)。
