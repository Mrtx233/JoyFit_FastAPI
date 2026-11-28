# 步骤11：本人动作与课程收藏幂等操作

日期时间：2026-11-29 03:00，Asia/Shanghai。
项目路径：`/Users/malyu/Downloads/PythonCode/JoyFit_FastAPI`。
当前分支：`codex/fastapi-rebuild`。
父提交：`a8906915c68ca120ddbff222353f4bc3c067a81c`。

## 目标与前置状态

用户确认继续下一阶段，按步骤索引仅实现步骤11的本人动作/课程收藏，验收后独立本地提交并停止。开始时步骤10已提交，已跟踪文件干净，7个未跟踪文件均为`.idea/`本机IDE配置。此前已向用户逐项说明并建议忽略，用户同意；本轮在根.gitignore加入`/.idea/`，保留原文件，不纳入提交。已核对根目录、分支及最近提交，读取AGENTS、总日志、STEP_09/10、API/权限契约、功能迁移矩阵及日志模板。未切换分支、修改旧项目、推送或部署。

复用Python3.12.10及`/private/tmp/joyfit-step07-locked-env`现有uv.lock环境；不增依赖、不改锁、模型或正式迁移。不跨步实现论坛写入或前端。

## 实际改动

| 文件 | 实现与原因 |
| --- | --- |
| `backend/app/api/favorites.py`、`app/main.py` | 接入8个收藏HTTP操作，普通def数据库路由、请求级Session；Rlegacy读及精确收藏写码分离；静态status先注册；拒绝额外/重复query及非空body，声明真实400/401/403和专项404/409/503。 |
| `backend/app/schemas/favorites.py` | 关系+安全动作/课程、单项及有界状态读取Schema；显式camelCase，严格CSV范围/去重和请求顺序，复用已验收的严格路径/分页参数。 |
| `backend/app/repositories/favorites.py` | 始终按可信user_id过滤，JOIN目标、favoriteId倒序SQL分页及一次IN查询状态；只在不存在时新增，按本人+目标删除；repository不提交。 |
| `backend/app/services/favorites.py` | 读取安全Schema；写操作使用全新Session的首语句BEGIN IMMEDIATE，锁内重建会话、精确权限并重查目标；重复PUT保留关系ID/时间，DELETE缺失成功，flush/输出构建/提交属于同一事务。 |
| `backend/tests/test_favorites.py`、`test_app.py` | 新增165项HTTP验收，更新实际OpenAPI的8个操作；四角色、本人隔离、精确授权、历史状态、安全字段、SQL分页/无写入和输入边界。 |
| `backend/tests/test_favorite_transactions.py` | 新增45项正式文件库、锁内复核、失败回滚、两个独立连接/Session并发与有界busy503验收。 |
| `scripts/verify_step11.py` | 真实Uvicorn/HTTPX、正式临时Alembic库、随机合成凭据/BCrypt cost12、8操作及完整服务重启持久性；只输出脱敏摘要，清理自身Popen句柄及临时数据。 |
| `.gitignore`、后端README、API/权限契约、迁移矩阵、总日志、本日志及JSON摘要 | 忽略本机IDE配置，回填收藏实际状态/迁移与验收边界；不把前端收藏联动标记完成。 |

## 接口、数据与兼容性

- 新增`GET /api/me/action-favorites`及`course-favorites`、各自`GET /status`、各自`PUT/DELETE /{actionId或courseId}`共8操作。仅接受可信会话本人身份；无客户端userId，无旧POST切换兼容入口。
- 读取要求Rlegacy：profile:all，或MANAGER且manager:select，或USER/COACH且member:select；admin:select不授权收藏读取。写入只需有效会话及profile:favorite:write，不附加读码。四角色均可独立授权；初验后撤权/停用/版本变化/吊销/到期仍在写锁内重新拒绝。
- 收藏列表为关系字段及契约安全Action/Course嵌套目标，favoriteId DESC，默认page=1/size=10、size最多200，真实COUNT/LIMIT/OFFSET。超大合法越界页在提交OFFSET前返回空记录；无N+1，不读取或返回整份个人档案。
- 状态ids必填，CSV最多3999字符、1—200个数值不重复正整数，ASCII十进制且1至9223372036854775807；不允许空项/空白/布尔/小数/全角数字。返回保持请求顺序，未知目标false，只查本人的关系。列表/状态/写请求均拒绝未声明或重复query和任何非空body；路径ID用同一数值边界，输入错误400并同步OpenAPI。
- PUT动作目标必须存在，不存在404；课程和所属分类均须启用，否则409（包括已收藏目标再次PUT）。分类停用也视为不能新增收藏，与步骤10公共课程可见性一致；该细节已显式补入契约。有效重复PUT不新增、不更新favoriteId/createdAt，不消耗重复插入序列；用户/目标唯一约束提供数据库最终保护。
- DELETE只按本人+合法目标ID取消，不要求目标仍存在或启用，关系已缺失/目标未知仍200、favorited:false；不误删其他人关系。历史停用课程或停用分类下收藏保留在本人列表及真实状态中，可继续取消；不修改公共课程可见性、不虚构状态字段。
- 每次写入在独立BEGIN IMMEDIATE内重新检查Token/账号/权限/目标，成功整体提交，SQL或提交前故障整体回滚；不自动重放提交结果未知的操作。忙等待有界，耗尽映射503，不盲目重试。两个独立连接的同向重复写及相反顺序写已验收。
- 沿用0003及原23张业务/安全/基础设施表、219约束、34显式索引；没有本步迁移。109个登记HTTP操作已实现41个，剩余68个。默认运行库和旧来源未访问/修改，既有真实脏数据导入阻断仍保留。

## 验证

以下python为`/private/tmp/joyfit-step07-locked-env/bin/python`，除注明外cwd为backend。使用合成数据、正式Alembic独立临时文件SQLite；真实HTTP另列，未使用真实凭据/个人资料。摘要见[step11-verification.json](../checks/step11-verification.json)。

| 命令或操作 | 数据/环境 | 实际结果 | 证据位置 |
| --- | --- | --- | --- |
| `python -m pytest -q tests/test_favorites.py tests/test_app.py` | 正式文件库+生产TestClient应用、真实SQL及字段白名单 | 178通过，1项既有警告，13.45秒；其中新增HTTP165项 | 本轮终端及JSON摘要 |
| `python -m pytest -q tests/test_favorites.py` | 最终HTTP测试文件 | 165通过，1项既有警告，12.60秒 | 同上 |
| `python -m pytest -q tests/test_favorite_transactions.py` | 正式文件库、两独立连接、故障注入/有界锁 | 45通过，1项既有警告，3.64秒 | 同上 |
| `python -m pytest -q` | 全后端，含认证/资料/上传/公共/种子/导入/迁移回归 | **1292通过、0失败、0跳过**，3项既有警告，81.46秒 | 同上 |
| `python -m ruff check app tests migrations run.py ../scripts/verify_step11.py`及`ruff format --check` | 锁定Ruff、backend配置 | 静态通过，102文件格式通过 | 本轮终端 |
| `python -m mypy`及`python -m mypy ../scripts/verify_step11.py` | strict/Pydantic插件 | 后端97源文件、脚本1源文件通过 | 本轮终端 |
| `python -m compileall -q app tests migrations run.py` | Python3.12.10 | 通过 | 本轮终端 |
| `UV_PROJECT_ENVIRONMENT=/private/tmp/joyfit-step07-locked-env UV_CACHE_DIR=/private/tmp/joyfit-step07-uv-cache /private/tmp/joyfit-step07-review-env/bin/uv lock --check --offline --python /Library/Frameworks/Python.framework/Versions/3.12/bin/python3` | 原依赖锁，不安装新包 | 40包通过，无锁改动 | 本轮终端 |
| `python scripts/verify_step11.py`（项目根） | 真Uvicorn/HTTPX、正式Alembic临时SQLite、BCrypt cost12随机合成账号、完整进程重启 | 四角色8操作、401/403、严格参数/本人隔离、分页/状态、重复PUT/DELETE、停用课程历史及409、即时撤权/读写独立；重启后ID/UTC创建时间及关系保持通过 | 脱敏脚本输出及JSON摘要 |
| 独立只读审阅 | 收藏源实现/事务/Schema/路由及契约 | 无剩余阻塞问题 | 本轮审阅记录 |
| `git check-ignore -v .idea/misc.xml` | 原本机文件保留 | 命中根/.idea/规则，无需删除或提交IDE配置 | 本轮终端 |
| 暂存明确文件、完整差异、敏感/产物检查及`git diff --cached --check` | 仅本步文件 | 17文件审阅通过；UTF-8/LF、索引一致、敏感模式/产物、链接/JSON及16条旧映射核验通过 | 本轮终端 |

3项既有警告为Starlette的HTTPX TestClient弃用提示和两项故意伪造JWT夹具的密钥长度提示；未改依赖消警告。未运行前端、浏览器、外部地图或Windows。

## 问题与处理

- 事务测试首轮41通过/4失败，测试夹具把Permission主键误写为permission_id，实际主键为id；只修正测试夹具后45项完整通过，未为测试放宽业务权限。
- 真实服务首次在普通沙箱被禁止绑定本机端口；精确隔离脚本命令经工具授权后通过，始终只用临时库与准确Popen句柄。未按端口或进程名全局结束服务。
- 首轮全范围格式检查发现真实脚本按根目录默认88列格式化，与backend的100列配置不一致；从backend cwd统一格式后102文件检查通过。业务测试无失败，完整1292项及真实HTTP均通过。

## 遗留事项与影响

- 收藏前端按钮/当前页有界状态、账号世代及慢请求隔离留步骤17/18；本步只有服务端和真实HTTP证据，未声称浏览器流程完成。
- 论坛发帖/评论/点赞与计数同事务留步骤12；本人课表/店长/管理员仍按对应步骤，不因复用写事务而提前实现。
- 现有Course响应只呈现课程自身status，停用分类下的历史收藏仍忠实保留categoryId与课程状态；公共课程双启用筛选不变。前端不能把历史收藏当仍可排课/预约成功，第一版仍没有预约。
- Windows交付、外部地图和真实旧来源脏数据冲突为已有验证边界，本轮未扩大结论。

## 回滚方式

代码使用新的revert提交，不重置共享历史；撤销忽略规则只会让本机IDE文件重新显示为未跟踪，不删除原文件。无本步数据库迁移，不能为回退收藏接口降级0003或删除库/图片。真实运行中已提交的收藏关系继续保留；若需恢复业务数据另用一致性备份与明确恢复流程。此次验证均临时库，无默认运行数据回滚需求。

## 下一步

步骤12：实现论坛帖子、评论、点赞及计数一致性，继续沿用可信本人身份、独立写事务内复验、幂等和真实双连接验收。步骤11独立提交后停止，不自动进入步骤12。
