# 步骤05：统一响应、输入校验、异常映射与事务基础

日期时间：2026-11-27 23:53:48，Asia/Shanghai。
项目路径：D:/C_code/JoyFit_FastAPI。
当前分支：codex/fastapi-rebuild。
父提交：f29b47b33d7f0a79b9c25d1808fa8b032be29245。

## 目标与前置状态

按既定步骤实现 API 公共 Schema、错误响应/输入错误/OpenAPI 约定以及 SQLAlchemy 事务工作单元。步骤00—04均已有提交；开始时分支正确、工作区干净。此前步骤03/04的 Alembic、真实迁移及 pytest 证据只引用历史日志，不视为本步已运行结果。本步不修改旧项目、运行库、业务模型或依赖锁。

## 实际改动

| 文件 | 实现与原因 |
| --- | --- |
| `backend/app/schemas/common.py` | 增加统一 `ApiModel`（显式 camelCase alias、拒绝额外字段）、UTC `Envelope`、安全校验错误项、`PageParams` 和带稳定分页字段/范围校验的泛型 `Page`。字段名输入不自动接受 snake_case。 |
| `backend/app/schemas/health.py` | 使用公共 `Envelope`，健康端点的 JSON 形状保持不变。 |
| `backend/app/core/errors.py` | 集中处理冻结状态码；错误细节不回显输入值、HTTPException detail、SQL 或异常消息。校验错误只返回外部字段名和安全提示；保留 `Allow`/`Retry-After`/`WWW-Authenticate` 白名单头；完整性冲突 409、SQLite busy/locked 503、SQLite 存储满 507、其他数据库/未预期错误安全 500。 |
| `backend/app/core/openapi.py` | 为每个 `/api` 操作补充 400 envelope schema，并从操作响应中移除 FastAPI 默认 422。 |
| `backend/app/core/transactions.py` | 增加外层工作单元上下文：成功统一提交、异常整体回滚；检测已 autobegin 的 Session 并拒绝盲目开启新事务；IMMEDIATE 模式通过首次取连接的 execution option 在首条业务 SQL 前获取锁。 |
| `backend/app/main.py` | 注册公共异常处理器和 OpenAPI 生成器，保留原应用工厂、健康路由及 CORS。 |
| `backend/tests/test_api_errors.py`、`test_transactions.py` | 新增 400/400 OpenAPI/错误安全性、框架状态头、数据库异常、分页 alias，以及事务提交/回滚、Session 状态与 IMMEDIATE 顺序的自动化测试。 |
| `docs/功能迁移矩阵.md`、`docs/development/开发总日志.md`、本日志、脱敏检查摘要 | 同步实际能力、验证限制与步骤06下一步。 |

## 接口、数据与兼容性

- 不新增业务 HTTP 路由，也不修改端点契约或数据库迁移。生产应用目前仍仅有两个健康端点；业务路由与业务 Service 尚未开始。
- 成功 envelope 字段继续为 `code/message/data/timestamp`；时间默认为 UTC。分页输出 `records/total/totalPages/page/size`，空结果 `totalPages=0`，请求分页范围为 `page>=1`、`1<=size<=200`。
- FastAPI 输入校验统一 HTTP/code 400；错误 body 使用 envelope 和安全字段错误清单。未知路由 404、方法不支持 405 保持 HTTP 与 body code 一致，405 保留 `Allow`。`HTTPException.detail` 不再输出给客户端。
- 对 `/api` OpenAPI 操作补充 400，并移除自动 422 响应。二进制图片响应例外留待步骤09。
- SQLAlchemy 完整性冲突映射 409；SQLite busy/locked 映射 503；SQLite disk full 映射 507；异常响应不披露底层 SQL、参数或物理路径。业务异常使用 `ApiError` 和冻结状态码。
- 事务层不创建数据库、不运行迁移、不自动重放事务。请求 Session 若已因锁外鉴权查询启动事务，工作单元明确拒绝复用；业务写服务后续应使用新 Session 并在锁内复核权限/对象。

## 验证

| 命令或操作 | 数据/环境 | 实际结果 | 证据位置 |
| --- | --- | --- | --- |
| `python3 -m compileall -q app tests`（工作目录 `backend/`） | 当前 Python 3.12.10；本地语法编译 | 通过 | 当前终端；无持久文件写入 |
| 独立 FastAPI/Pydantic 错误处理烟测（Python here-document） | FastAPI 0.136.3、Pydantic 2.13.4；临时探针路由，不修改生产路由 | 输入额外字段/范围/路径错误统一400；camelCase 字段、安全 envelope；400 OpenAPI 存在且422消失；冻结的 400/401/403/404/405/409/413/415/429/500/503/507 均 code 对齐；敏感异常/输入值不回显；UTC 时间为 Z。通过 | `docs/development/checks/step05-verification.json` |
| 应用工厂接线烟测（Python here-document） | 项目 `create_app`、真实临时 runtime、测试路由；仅以显式测试 stub 替代因 Alembic 缺失而无法导入的 `app.db.health` | live 200、stub readiness 503、400 输入验证、409 业务错误与 OpenAPI 400/无422通过。只验证工厂接线；ready 实际迁移核验未模拟成真，完整 app/数据库验收未通过本项宣称 | `docs/development/checks/step05-verification.json` |
| 独立 SQLAlchemy 工作单元烟测（同一 Python here-document） | SQLAlchemy 2.0.50；临时文件 SQLite，经项目 engine 真实启用 WAL/FK/busy；临时探针表 | 成功提交、注入异常后整体回滚、已 autobegin Session 被拒绝；事件顺序确认 `BEGIN IMMEDIATE` 在首条业务 SQL 前。通过。未执行 Alembic 迁移；无持久运行库 | `docs/development/checks/step05-verification.json` |
| `git diff --check` | 当前暂存/未暂存改动 | 通过（无空白错误） | 本次终端 |
| `scripts/Test-Backend.ps1` / pytest / Ruff / mypy / `create_app` 集成测试 | 本机没有项目 `.venv`、`pwsh`、`pytest`、`alembic`、`ruff` 或 `mypy`；全局 FastAPI/Pydantic/SQLAlchemy 版本也不等于锁文件版本 | 未运行；项目 app factory 的额外导入验证因缺 `alembic` 停止。不能将历史步骤门禁或独立手动烟测表述为完整项目测试通过。未安装依赖或访问网络 | 当前环境探测；详见脱敏检查摘要 |

## 问题与处理

- 手动烟测发现 Page 工厂用 snake_case 直接实例化会违反契约中不接受字段名双写的设置；改为仅在内部 builder 中通过 `model_validate` 提交 camelCase alias，并回归验证 `totalPages` 输出。
- 应用工厂接线烟测发现健康 Schema 重构时遗漏 `BaseModel` 导入；已补回并重跑工厂烟测和编译检查。
- 独立运行环境缺少项目锁定测试工具和 Alembic，正式 pytest、类型检查和 Ruff 检查无法运行。本步已用当前已安装依赖完成语法检查与边界烟测；未创建/迁移默认数据库，限制如实保留。

## 遗留事项与影响

正式全后端 pytest/Ruff/mypy 仍待恢复项目锁定环境后运行；提交后如门禁发现问题，应在独立后续修复中修正并回归。本步没有真实 Alembic 临时库测试，没有跨连接 busy_timeout 竞争测试（留步骤14/21），没有真实服务或浏览器验收。统一错误能力、公共分页和事务工具已具备；登录、权限、业务事务调用及所有业务 HTTP 均未实现。真实旧来源的导入冲突仍未解决。

## 回滚方式

本步仅为应用代码、测试与文档，无 schema 或运行数据变化。代码回滚使用新的 revert 提交，不 reset 共享历史；数据库版本不变，无需执行数据恢复。

## 下一步

步骤06：实现注册、登录、刷新、注销及跨进程持久会话失效。重跑本步及全后端门禁前，应先在项目锁定环境恢复 `pytest`、`alembic`、Ruff 与 mypy。使用步骤04清洁演示库，避免把旧数据冲突带入认证验收。
