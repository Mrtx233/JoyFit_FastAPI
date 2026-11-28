# 步骤12：论坛本人历史、发帖评论与幂等点赞

日期时间：2026-11-29 04:15，Asia/Shanghai。
项目路径：`/Users/malyu/Downloads/PythonCode/JoyFit_FastAPI`。
当前分支：`codex/fastapi-rebuild`。
父提交：`66c6d23a9cb9d78de24f4a0a9d44d030618a22d6`。

## 目标与前置状态

用户明确授权连续完成12、13、14、15，并逐步验收、分别本地提交。本步只实现12，提交后再进入13。已读取工程约定、总日志、STEP_10/11、API/权限契约、迁移矩阵及日志模板，核对仓库根/分支/父提交；开始时已跟踪工作区干净，IDE文件按已有规则忽略并保留。未切换分支、修改旧项目或推送。

复用现有锁定Python3.12.10环境、0003正式迁移和步骤10公共论坛查询；无模型、迁移、依赖或默认运行库改动。

## 实际改动

- `backend/app/api/forum.py`、`app/main.py`：新增8个普通def数据库操作，精确权限依赖、读写Session分离，拒绝额外/重复query及无body操作的非空body。
- `schemas/forum.py`：显式camelCase白名单输入/输出、严格parentId、200项CSV状态、文本字符/UTF-8边界；复用公开安全帖子/评论输出。
- `repositories/forum.py`：可信本人过滤、ID倒序SQL分页、一次IN状态查询、真实关系计数；只投影公开昵称、不读个人档案，不自行提交。
- `services/forum.py`：全新Session首语句BEGIN IMMEDIATE，锁内复验会话/精确权限/目标；发帖默认公开，父评论可见同帖、深度不限；点赞唯一幂等，关系与计数整体提交/回滚，不一致409拒绝。
- `tests/test_forum.py`、`test_forum_transactions.py`、`test_app.py`：新增219项本人/权限/输入/深层回复/安全分页/双连接并发/故障回滚/锁内重验验收，更新实际OpenAPI登记。
- `scripts/verify_step12.py`：复用已验收隔离服务工具，正式Alembic临时库、随机合成凭据、BCrypt cost12、真实HTTP和完整服务重启，只输出脱敏摘要。
- 后端README、API/权限契约、迁移矩阵、总日志、本日志和[脱敏摘要](../checks/step12-verification.json)：同步实际范围与未验证边界。

## 接口、数据与兼容性

新增GET `/api/me/forum/posts`、`comments`、`likes`、`like-status`，POST `/api/forum/posts`、`/api/forum/posts/{postId}/comments`，PUT/DELETE `/api/forum/posts/{postId}/like`。前两历史要求Rprofile，后两要求Rlegacy；写权限分别为profile:post:create/comment:create/like:write，彼此及读取不隐含授权。作者仅取可信会话。历史包含本人的隐藏记录；状态对非公开/未知帖false，按请求顺序返回。

文本trim后非空、标题最长255字符、正文20000字符且UTF-8不超过65535字节，拒绝NUL/无效UTF-8。父评论非空须真实可见且同帖，错帖400、不可见404；保留parentId平铺任意深度。点赞PUT与DELETE均要求公开父帖，隐藏/不存在404；重复成功不改关系ID/时间或计数。计数基于真实点赞关系和status=1评论，污染409整体拒绝，不静默修复。

所有写入锁内重验当前Token/版本/吊销/账号/权限及目标，故障回滚计数与关系，busy耗尽503，不自动重放。无旧POST toggle适配层。沿用23表、219约束、34显式索引；49/109个HTTP登记操作已实现，剩余60个。默认运行库未触及，真实旧来源脏数据导入阻断仍存在。

## 验证

以下python为`/private/tmp/joyfit-step07-locked-env/bin/python`，除注明外cwd为backend；测试使用合成数据和正式Alembic独立临时文件SQLite，非运行库。

| 命令或操作 | 数据/环境 | 实际结果 | 证据位置 |
| --- | --- | --- | --- |
| `python -m pytest -q tests/test_forum.py tests/test_forum_transactions.py tests/test_app.py` | HTTP/TestClient、正式文件库、至少两独立Session/连接、故障注入 | 232通过，1既有警告，19.57秒；新增论坛219项 | 终端及脱敏摘要 |
| `python -m pytest -q` | 完整后端及受影响认证/资料/上传/收藏/公开/数据工具回归 | **1511通过、0失败、0跳过**，3既有警告，109.32秒 | 同上 |
| `python -m ruff check app tests migrations run.py ../scripts/verify_step12.py`及`ruff format --check` | backend统一配置 | 静态通过，108文件格式通过 | 终端 |
| `python -m mypy`及`python -m mypy ../scripts/verify_step12.py` | strict/Pydantic插件 | 后端103源文件、脚本1源文件通过 | 终端 |
| `python -m compileall -q app tests migrations run.py` | Python3.12.10 | 通过 | 终端 |
| `UV_PROJECT_ENVIRONMENT=/private/tmp/joyfit-step07-locked-env UV_CACHE_DIR=/private/tmp/joyfit-step07-uv-cache /private/tmp/joyfit-step07-review-env/bin/uv lock --check --offline --python /Library/Frameworks/Python.framework/Versions/3.12/bin/python3` | 原锁离线核验 | 40包通过，无锁变更 | 终端 |
| `python scripts/verify_step12.py`（根目录） | 真实Uvicorn/HTTPX、正式文件SQLite、随机凭据/生产cost12、完整进程重启 | 匿名401/作者注入400、可信作者、六层回复、幂等点赞取消及计数、本人隔离/有界状态、重启后持久性通过 | 脱敏输出及摘要 |
| 独立源码复核、暂存完整差异与`git diff --cached --check` | 明确本步清单 | 无阻塞问题；敏感/运行产物不入库 | 终端 |

3项既有警告为Starlette的HTTPX TestClient弃用提示及两项故意伪造JWT夹具密钥长度提示；无新警告。未验收前端、浏览器、外部地图或Windows。

## 问题与处理

普通沙箱禁止本机端口绑定，真实脚本首次失败；精确隔离脚本经工具授权后完整通过，只清理自身Popen句柄和临时数据。实现过程复核冻结契约，明确DELETE点赞与收藏取消不同：必须公开父帖，隐藏/缺失404；最终源码及测试一致，未修改冻结业务规则。

## 遗留事项与影响

论坛前端纯文本展示、深层回复导航及账号世代隔离留17/18/21。本步服务端八操作已验收，不代表浏览器全链路完成。店长、排课和管理员仍待13—15，按用户授权继续逐步提交；Windows及旧来源脏数据为既有边界。

## 回滚方式

使用新的revert提交，不重置历史。无本步数据库迁移；已产生论坛关系/计数不得为撤销接口而删除，业务数据恢复须另走一致性备份及明确恢复流程。此次测试均临时库，无运行数据回滚。

## 下一步

第12步独立提交后立即进入13：本店信息、当前人员分页/计数及会员期限。随后依次完成14和15，各步独立验收提交，不跨步编码。
