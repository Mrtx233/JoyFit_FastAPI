# 步骤07：实现并审核细粒度权限及本人/本店归属

日期时间：2026-11-28 11:22，Asia/Shanghai。
项目路径：`/Users/malyu/Downloads/PythonCode/JoyFit_FastAPI`。
当前分支：`codex/fastapi-rebuild`。
父提交：`dff422925466db25905be41bb1a58e5361193f4e`。

## 目标与前置状态

步骤00—06已提交。本轮按用户要求完成步骤07审核、必要修复、验收与独立本地提交，不进入步骤08。开始时已有步骤07安全依赖、`GET /api/me`、测试和文档的未提交初稿；另有未跟踪 `.idea/`，未读取、修改或暂存。核对了 AGENTS、总日志、最近两步日志、迁移矩阵及 API/权限契约，保留原分支与有效 Git 作者配置。

初稿仅记录全局依赖下的手工文件库验证，缺少 pytest/Alembic/Ruff/mypy/uv。审核期间在 `/private/tmp` 建立隔离环境，使用项目指定 uv 0.13.10、现有 `backend/uv.lock` 和实际 Python 3.12.10 恢复精确依赖；未修改清单或锁文件。旧项目与默认运行库未修改。

## 实际改动

| 文件 | 实现与原因 |
| --- | --- |
| `backend/app/core/security.py` | 严格 Bearer、每请求当前用户/状态/凭据版本/持久吊销/实时权限、角色与精确权限、六项矩阵读取/写入规则、本人和当前本店会员归属。游客白名单按 HTTP 方法和已匹配路由的声明模板精确比较，防止新静态路由误命中公开动态详情模板。 |
| `backend/app/repositories/authorization.py` | 角色权限查询及 `UserStore.id` 最大的一条当前关联；最新空门店不回退历史，授权采用账号当前角色。 |
| `backend/app/api/me.py`、`schemas/security.py`、`main.py` | 接入默认认证守卫及 `GET /api/me` 安全 bootstrap；仅返回 SafeUser 和当前权限。 |
| `backend/app/api/auth.py`、`services/auth.py` | 复用 Bearer/权限查询；为配置读取补充明确类型，认证协议保持不变。 |
| `backend/tests/test_authorization.py` | 52项正式授权用例，使用 Alembic 迁移后的真实临时文件 SQLite 和正式应用工厂；测试专用路由均在测试内注册。覆盖四角色、权限撤销/误授、读写独立、本人/跨店/转店/空绑定、ID边界、停用/版本/吊销、跨实例持久失效和数据库故障脱敏。 |
| `backend/tests/test_api_errors.py`、`test_app.py`、`test_auth.py` | 错误探针显式隔离默认守卫，更新7条实际路由的 OpenAPI 断言，修复既有认证测试的故障注入目标、BCrypt夹具、包装异常、未迁移测试库、数据库路径及返回类型。 |
| `backend/app/core/errors.py`、`rate_limit.py`、`transactions.py`、`schemas/auth.py`、`schemas/common.py`、`schemas/health.py`、`session_maintenance.py`、`backend/tests/test_transactions.py` | 补齐受影响后端门禁发现的既有格式/导入、显式 Envelope 导出、DML结果类型和上下文写法；不增加步骤08业务能力，不改变数据库结构。 |
| `docs/API_CONTRACT.md`、`权限矩阵.md`、`功能迁移矩阵.md`、总日志、本日志和脱敏检查摘要 | 同步实际实现、审核修复、锁定环境验证及剩余边界。 |

## 接口、数据与兼容性

- 新增 `GET /api/me`，按冻结契约返回 `Me { user: SafeUser, permissions: string[] }`，不接受目标用户ID，不含档案、密码散列、内部版本或Token。
- 生产应用目前有5条业务端点（认证4条、本人bootstrap1条）和2条健康端点；109个登记端点中的其余102个仍按计划逐步实现。
- 角色不是超级权限，读码不隐含写码，专用写码也不额外要求读码。角色专用本人码不能通过误授跨越角色边界。权限变化下一请求生效，缓存只存在于单次请求。
- 默认守卫按 method + 已匹配路由模板公开登记游客入口，刷新/注销保留自己的验证及幂等退出语义。新增路由默认需要有效会话；仍须按业务矩阵绑定功能码和对象约束。框架未匹配路径仍为404/405，CORS预检沿用中间件。
- 无迁移、模型、权限目录、默认授予、依赖锁或运行数据变化。当前门店仍按最大关联ID，最新null代表未绑定，历史关联角色不用于授权。
- 鉴权查询会触发 Session autobegin。后续写服务必须使用新的 Session，在首条SQL前取得 `BEGIN IMMEDIATE`，在写事务内重查账号、权限、门店和目标对象，不能复用鉴权事务。步骤08/15须原子递增 `auth_version` 处理凭据、角色和停用变更。

## 验证

若两处临时环境均被清理，先恢复uv0.13.10：本轮使用 `python3 -m venv --system-site-packages /private/tmp/joyfit-step07-review-env`，再执行 `/private/tmp/joyfit-step07-review-env/bin/python -m pip install --disable-pip-version-check --no-cache-dir --retries 0 --timeout 30 uv==0.13.10`；随后运行下表锁定同步命令。

以下命令均为本轮实际运行；后端工作目录为 `backend/`。测试使用合成数据、独立临时文件库及正式 Alembic 迁移，没有使用默认 `runtime/` 库。

| 命令或操作 | 数据/环境 | 实际结果 | 证据位置 |
| --- | --- | --- | --- |
| `UV_PROJECT_ENVIRONMENT=/private/tmp/joyfit-step07-locked-env UV_CACHE_DIR=/private/tmp/joyfit-step07-uv-cache /private/tmp/joyfit-step07-review-env/bin/uv sync --locked --project backend --python /Library/Frameworks/Python.framework/Versions/3.12/bin/python3`（项目根） | Python3.12.10、uv0.13.10、现有uv.lock；纯临时隔离环境 | 解析40包，安装39个项目及运行/开发包；清单/锁未变化 | [step07-verification.json](../checks/step07-verification.json) |
| 同上环境变量和 uv，`lock --check --offline --project backend --python /Library/Frameworks/Python.framework/Versions/3.12/bin/python3`（项目根） | 现有锁与本轮实际Python | 通过，40包 | 同上 |
| `/private/tmp/joyfit-step07-locked-env/bin/python -m pytest -q tests/test_authorization.py` | 正式工厂+TestClient；Alembic真实文件SQLite；生产守卫和权限依赖 | **52通过**，1项第三方弃用警告 | `backend/tests/test_authorization.py`、同上摘要 |
| `/private/tmp/joyfit-step07-locked-env/bin/python -m pytest -q tests/test_auth.py` | 同锁定环境、真实文件库、双独立Session刷新竞争及故障注入 | **25通过**，3项警告 | `backend/tests/test_auth.py`、同上摘要 |
| `/private/tmp/joyfit-step07-locked-env/bin/python -m pytest -q` | 全后端，含步骤05/06补验、迁移/约束/种子/导入/认证/授权；旧源码测试由合成来源夹具隔离 | **483通过、0失败、0跳过**，3项警告，13.71秒 | 同上摘要、本轮终端 |
| `/private/tmp/joyfit-step07-locked-env/bin/python -m ruff check app tests migrations run.py` | 全后端 | 通过 | 本轮终端 |
| `/private/tmp/joyfit-step07-locked-env/bin/python -m ruff format --check app tests migrations run.py` | 全后端 | 68文件符合格式 | 本轮终端 |
| `/private/tmp/joyfit-step07-locked-env/bin/python -m mypy` | 项目strict配置及Pydantic插件 | 64源文件通过 | 本轮终端 |
| `/private/tmp/joyfit-step07-locked-env/bin/python -m compileall -q app tests migrations run.py` | 同上 | 通过 | 本轮终端 |
| 独立审阅+生产守卫HTTP探针 | 同层静态`/api/index/stores/export`与动态详情测试路由 | 匿名静态401、动态详情200、动态POST401；正式52项中亦有回归 | 本轮审阅及测试 |
| `git diff --cached --stat`、`git diff --cached`、`git diff --cached --check` | 本步明确暂存清单，排除`.idea/`和运行产物 | 25文件完整差异及边界/敏感标记审阅通过，暂存diff检查通过 | 本轮终端 |

3项警告是 Starlette 对现有 HTTPX TestClient 的弃用提示，以及两项刻意构造错误算法/错误签名Token的测试密钥长度提示；不代表生产使用弱密钥。未改锁或引入未锁定 `httpx2`。自动测试中的BCrypt加速夹具实际cost4，仍断言生产调用cost12并覆盖 `$2a$` 格式；不称其为生产成本基准或真实Java进程互操作测试。没有运行真实Uvicorn/Vite或浏览器，本步HTTP为TestClient。

## 问题与处理

1. 发现初稿用实际URL的任意动态段匹配游客模板，会将未登记的`GET /api/index/stores/export`公开。改为使用已匹配路由的声明模板精确匹配，并用静态和动态端点同时注册的HTTP用例复核。
2. 授权测试探针返回裸字典而成功断言要求envelope；统一测试响应。旧错误映射探针需显式隔离新守卫，OpenAPI路径断言更新为当前实际7条及逐operation的400/无422。
3. 注册故障注入曾监听与HTTP应用不同的engine；改为监听实际engine，保留失败后无残留账号断言。正式完整测试首轮479通过、4失败，均为既有认证夹具/断言问题；修复 `$2a$` 盐成本参数、SQLAlchemy包装异常、限流测试未迁移数据库和creator engine的路径读取后，模块25项及完整483项通过。失败均在隔离临时库，回滚断言复核通过，无运行库部分写入。
4. 恢复环境后Ruff/mypy暴露前两步未执行的格式/显式导出/返回类型问题；在本轮受影响验收内补齐。未增加无关业务功能。
5. `uv lock --check --offline` 首次因仓库固定Python3.12.9而本机仅3.12.10失败；显式指定与sync相同的实际解释器后通过，不修改`.python-version`或锁。网络安装首次被沙箱限制，按工具授权流程安装到准确临时路径成功。

## 遗留事项与影响

- 步骤08—20须为真实业务逐项接入角色、精确权限及归属校验；本步测试专用端点不算已实现业务。写事务内复核、PATCH混合字段授权及变更凭据版本由对应步骤落实。
- 步骤05/06当时缺工具的历史记录保留；本轮已在锁定环境完成全后端补验，其结果以本日志为准。隔离工具环境位于`/private/tmp`，后续若被清理须先恢复uv0.13.10，再运行锁定同步命令。
- 登录限流仍是单worker进程内实现；真实旧数据导入冲突、图片/业务前端/浏览器/外部地图验证保留原计划，不将合成测试视为旧源成功导入。

## 回滚方式

本步为源码、测试、格式/类型修复和文档，无结构迁移或运行库写入。代码回退用新的 revert 提交；无须恢复 SQLite 数据，不重置历史或删除目录。

## 下一步

步骤08：实现本人档案、账号及密码变更，按实际字段集合判定 `Wprofile`/`Wself`，区分未传与显式null，处理唯一约束、账号/档案原子事务以及 `auth_version` 递增。本轮提交后停止，不自动开始下一步。
