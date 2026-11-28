# 步骤13：店长本店信息、人员查询与会员期限

日期时间：2026-11-29 04:25，Asia/Shanghai。
项目路径：`/Users/malyu/Downloads/PythonCode/JoyFit_FastAPI`。
当前分支：`codex/fastapi-rebuild`。
父提交：`424b18ec6e1bdc125057a47256227ce04aa04dca`。

## 目标与前置状态

按用户明确授权连续完成12—15、分别提交；12已验收提交，开始13时工作区干净。已读取AGENTS、总日志、STEP_11/12、API/权限契约、功能迁移矩阵及日志模板，核对根目录/分支/父提交。仅实现本步5操作，未提前排课或管理员编码；无分支切换、旧项目写入、远程推送或部署。

## 实际改动

- `backend/app/api/manager.py`、`app/main.py`：接通5个普通def路由，MANAGER角色及精确权限依赖，读写Session分离；严格query/body/path与实际OpenAPI。
- `app/schemas/manager.py`：StorePatch、人员过滤/安全输出、会员期限输入/输出；保留未传/null语义，标量严格、UTF-8/长度/坐标精度与成对校验，上海时间及日期顺序。
- `app/repositories/manager.py`：MAX(UserStore.id)先确定最新关联（含null），JOIN当前账号角色，安全投影/SQL分页/计数共享人员过滤；不自行commit。
- `app/services/manager.py`：仅可信当前本店，独立BEGIN IMMEDIATE后重验身份/角色/权限及双方最新门店；会员只更新两日期、缺档新建UTC审计，故障全部回滚。
- `app/services/content_images.py`：本地新图片绑定核验操作者持久上传归属及真实可读；已有绑定兼容迁移图；http/https外链只保存字符串，不下载。
- `tests/test_manager.py`、`test_manager_transactions.py`、`test_app.py`：194项新增HTTP/正式文件库/事务及双连接验收。
- `scripts/verify_step13.py`：正式临时Alembic库、随机凭据/BCrypt cost12、5操作/图片/期限及完整服务重启，仅输出脱敏摘要。
- 后端README、API/权限契约、矩阵、总日志、本日志及[脱敏摘要](../checks/step13-verification.json)：同步实际实现/验收与遗留边界。

## 接口、数据与兼容性

GET/PATCH `/api/manager/store`、GET `/api/manager/store/users`、GET `/api/manager/store/user-counts`、PUT `/api/manager/members/{userId}/membership`。全部限role2且对应精确码；写权限不附加manager:select。门店仅取会话当前最新关联，最新null不复活旧绑定，无店403。人员仅当前本店USER/COACH、当前角色与status字符串过滤，默认启用；userId ASC数据库分页，计数同口径不含店长。只输出契约安全字段，不含密码/凭据版本/整份档案。

StorePatch不接受provinceId/provinceName/storeId等只读字段；省份名权威JOIN。未传保留，可空文本空白/null清空；经纬度须成对有效或同时null、最多6位小数。新本地图片须当前操作者归属并真实存在，外链不下载，不把公开读取当绑定授权。

会员期限两键必传且可null，joinTime明确+08:00，expireDate纯日期、不早于上海开卡日；目标不存在404、当前角色非USER或不属本店403。无档案创建UTCcreateTime，不修改level、凭据、状态或其他资料。写锁内再读当前身份/权限/本店/目标，不复用鉴权事务；SQL或提交前故障整体回滚，busy耗尽503，不自动重放。

沿用0003、23业务/基础设施表、219约束、34显式索引；无模型/迁移/依赖锁变化，默认运行库未触及。已实现54/109登记操作，剩余55。保留旧重复人员/计数接口的明确迁移映射，不新增旧适配层。

## 验证

python为`/private/tmp/joyfit-step07-locked-env/bin/python`，除注明外cwd=backend；合成数据、正式Alembic临时文件SQLite，真实HTTP另列。

| 命令或操作 | 数据/环境 | 实际结果 | 证据位置 |
| --- | --- | --- | --- |
| `python -m pytest -q tests/test_manager.py tests/test_app.py` | HTTP/TestClient、正式文件SQLite | 174通过、1既有警告、16.79秒；新增HTTP161项 | 终端及摘要 |
| `python -m pytest -q tests/test_manager_transactions.py` | 正式文件库、独立连接/Session、故障注入和锁 | 33通过、1既有警告、3.11秒 | 同上 |
| `python -m pytest -q --tb=short` | 完整后端 | **1705通过、0失败、0跳过**，3既有警告，127.94秒 | 同上 |
| `python -m ruff check app tests migrations run.py ../scripts/verify_step13.py`及`ruff format --check` | backend统一配置 | 静态通过、115文件格式通过 | 终端 |
| `python -m mypy`及`python -m mypy ../scripts/verify_step13.py` | strict/Pydantic插件 | 后端110源文件及脚本1源文件通过 | 终端 |
| `python -m compileall -q app tests migrations run.py` | Python3.12.10 | 通过 | 终端 |
| `UV_PROJECT_ENVIRONMENT=/private/tmp/joyfit-step07-locked-env UV_CACHE_DIR=/private/tmp/joyfit-step07-uv-cache /private/tmp/joyfit-step07-review-env/bin/uv lock --check --offline --python /Library/Frameworks/Python.framework/Versions/3.12/bin/python3` | 原锁离线核验 | 40包通过、无锁改动 | 终端 |
| `python scripts/verify_step13.py`（根） | 真实Uvicorn/HTTPX、临时文件库、随机合成cost12账号、完整进程重启 | 5操作、401/403、门店/人员/计数、归属图片绑定/读取、期限更新/清空、重启持久性通过 | 脱敏输出及摘要 |
| 独立源实现审阅、完整暂存审阅及`git diff --cached --check` | 明确本步文件、敏感及运行产物排除 | 无阻塞问题 | 终端 |

3项既有全量警告为Starlette的HTTPX TestClient弃用提示及故意伪造JWT夹具的两项密钥长度提示。未验收业务前端、浏览器、Windows或外部地图。

## 问题与处理

首轮专项207项中125通过/82失败，测试辅助错误地要求所有400的data均为null；按既有统一契约精确验证errors数组后，仅剩辅助把输入字段名password误当泄露值。修正为400允许安全错误字段名、200仍禁止敏感字段，HTTP174完整通过；不为通过测试改变业务拒绝规则。首轮全量加载修复前辅助产生同源误报，最终完整回归重新运行通过。Ruff/mypy初检的导入格式、端口解析无用表达式和SQLAlchemy2.1泛型标注已修正；最终门禁结果如上。真实服务使用准确隔离脚本工具授权，仅清理自身进程和临时数据。

## 遗留事项与影响

排课及冲突并发留14，管理员账号/八资源留15，按用户授权继续；本步不提供同店重置他人凭据、等级修改、收费续卡或支付。店长前端及浏览器全流程留19/21。旧来源脏数据及Windows验证边界仍保留，不影响本步临时库验收。

## 回滚方式

代码用新的revert提交，不重置共享历史。无本步迁移，不为撤销API降级或删除数据库/图片。已提交门店与期限数据需独立一致性备份及明确恢复流程；测试临时库无需运行数据回滚。

## 下一步

13独立提交后立即进入14：本店排课CRUD、会员七天课表、有效时长快照、真实双连接并发防冲突；14提交后继续15，各步独立验收提交。
