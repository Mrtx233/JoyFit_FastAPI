# 步骤15：管理员账号、转店、统计与八类主数据

日期时间：2026-11-29 12:01，Asia/Shanghai。
项目路径：`/Users/malyu/Downloads/PythonCode/JoyFit_FastAPI`。
当前分支：`codex/fastapi-rebuild`。
父提交：`4f5d1121a674b9ef8428c0fc1fed29f1adf87ba5`。

## 目标与前置状态

用户本轮明确要求继续完成15。恢复时先核对仓库根目录、分支、状态、最近提交，并读取AGENTS、总日志、STEP_13/14、功能迁移矩阵、API/权限契约及日志模板。14已验收提交，15已有17个文件的未提交实现/测试草稿（core/errors、main、test_app三处已跟踪修改及14个新增文件）；保留并逐项审阅，在现有成果上继续，不重建工程、不切换分支、不跨步骤编码。全部写入当前Mac项目根目录；旧Windows路径为历史基线，未写旧项目、远程仓库或部署。并行审阅仅限本步。

## 实际改动

- `backend/app/api/admin_users.py`及对应schemas/services/repositories：安全账号/档案创建、读取和单条/1—500条原子批改，停用、幂等绑定/转店、角色统计及八资源真实计数，共9个操作。
- `backend/app/api/admin_content.py`及对应schemas/services/repositories：8个封闭资源各5操作，共40个；每个绑定具体输入/输出/查询Schema和独立权限，不提供任意表名入口。统一显式camelCase、严格标量/路径/query、未传/null语义及SQL分页/稳定排序。
- `services/schedule_guards.py`、`repositories/schedule_guards.py`：课程/分类停用、课程转入停用分类、教练停用/降权/转店的未来正常排期保护；课程时长同事务重算全部未来正常快照并检查相互及其他冲突，异常全部回滚。
- `app/core/errors.py`：允许服务端固定业务409提示，不拼接请求值或底层异常；`main.py`挂载两路由，`test_app.py`登记49个新增操作。
- `tests/test_admin_users.py`、`test_admin_content.py`、`test_admin_concurrency.py`：HTTP、正式Alembic文件SQLite、故障回滚、独立连接竞争、busy503、锁内重验及真实OpenAPI。恢复草稿含480项测试；审阅新增2项PATCH文档回归，本步最终482项。
- `scripts/verify_step15.py`：隔离临时正式Alembic库、随机合成BCrypt cost12凭据、真实Uvicorn/HTTPX、账号/八资源/未来排期及完整进程重启，只输出脱敏摘要。
- README、API/权限契约、47条旧管理员接口迁移映射、总日志、本日志及[脱敏摘要](../checks/step15-verification.json)同步真实实现证据和遗留边界。

## 接口、数据与兼容性

新增49个管理员操作后，109个已冻结登记操作全部有后端实现，实际OpenAPI逐方法/路径与登记完全一致；这不等于前端或整体迁移完成。全部管理员操作要求当前ADMIN及对应精确权限，写码不附加select。写事务首条语句IMMEDIATE，再重验Token、角色、状态、版本、持久吊销和当前权限；鉴权与写Session分离，busy有界503，不自动重放非幂等写入。

账号创建显式初始密码、创建空档案及UTC审计；密码不trim、UTF-8不超72字节。PATCH/batch不接受密码、内部版本/规范键或门店绑定；启用转停用额外需deactivate，DELETE仅专用停用码。禁止自停用；最后启用管理员按整批最终状态核算，合法用户名/手机号交换同事务完成。用户名/角色/状态真实变化递增auth_version，恢复启用不复活旧会话。跨ADMIN角色边界追加最新NULL门店标记，历史全保留，降权后须另授权绑定。当前门店始终先取最大关系ID，同店绑定幂等；人员分页和角色统计同过滤口径，安全输出无散列/凭据版本/Token。

八资源分别为标语、活动、省份、门店、动作分类、动作、课程分类、课程；主数据删除执行真实RESTRICT外键，不能级联清空收藏、人员历史或排期。省份权威名读取/同步；内容图片新绑定核验操作者上传归属，账号头像核验目标账号归属和真实可读性，外链不下载。PATCH文档不暴露内部占位默认值，创建默认值及未传/null/约束仍保持原行为。

未来指startTime严格晚于当前时刻的正常排期；课程时长变更在同事务预计算全部新结束/时长快照并检查跨午夜、教练、教室及同课相互冲突。过去、已开始、恰好开始及取消排期快照不改。冲突409明确提示先调整/取消，不自动取消或迁移。

沿用0003、23张业务/安全/基础设施表、219约束、34显式索引；无模型、Alembic迁移或依赖锁变化，未触及默认运行库，无真实旧数据导入。

## 验证

除注明外cwd=backend，python为`/private/tmp/joyfit-step07-locked-env/bin/python`（Python3.12.10、既有uv.lock），测试显式合成数据/密钥及正式Alembic临时文件SQLite，不使用运行库。完整回归在两项OpenAPI修正前已收集，因此保留其真实2459数量；修正后按受影响范围分别复验，不虚报为同一次2461全量运行。

| 命令或操作 | 数据/环境 | 实际结果 | 证据位置 |
| --- | --- | --- | --- |
| `python -m pytest -q tests/test_admin_users.py tests/test_admin_content.py tests/test_admin_concurrency.py tests/test_app.py --tb=short` | 恢复首轮专项、正式文件SQLite/TestClient | **493通过**，1既有警告，115.17秒（含test_app13项） | 终端及脱敏摘要 |
| `python -m pytest -q --tb=short` | 完整后端，修正文档前收集 | **2459通过、0失败、0跳过**，3既有警告，309.02秒 | 同上 |
| `python -m pytest -q tests/test_admin_content.py --tb=short` | PATCH主数据文档修正后专项 | **197通过**（含新增OpenAPI1项），1既有警告，68.63秒 | 并行审阅验收结果及摘要 |
| `python -m pytest -q tests/test_admin_users.py::test_actual_openapi_nested_patch_fields_have_no_business_defaults tests/test_admin_users.py::test_actual_openapi_patch_objects_allow_omission_but_never_explicit_null` | 账号PATCH文档修正后真实OpenAPI | **2通过**（含新增1项），1既有警告，1.24秒；最终账号两文件Ruff/格式/strict mypy通过 | 并行审阅验收结果及摘要 |
| `python -m ruff check app tests migrations run.py ../scripts/verify_step15.py`及`ruff format --check` | 最终业务/主数据文档修正后 | 静态通过、134文件格式通过；账号文档修正另作定向复验 | 终端 |
| `python -m mypy`及脚本mypy | strict/Pydantic插件 | 129后端源文件及1脚本通过；账号文档修正另作定向复验 | 终端 |
| `python -m compileall -q app tests migrations run.py ../scripts/verify_step15.py` | backend | 通过 | 终端 |
| `UV_CACHE_DIR=/private/tmp/joyfit-step07-uv-cache /private/tmp/joyfit-step07-review-env/bin/uv lock --check --offline --python /Library/Frameworks/Python.framework/Versions/3.12/bin/python3` | 既有锁/隔离cache | 40包通过，无依赖变化 | 终端 |
| `PYTHONPATH=backend python scripts/verify_step15.py` | 根目录，真实Uvicorn/HTTPX、临时正式文件库、完整进程重启 | **通过**：9账号统计操作、8资源40操作、原子批改/唯一冲突、引用409、未来排期/时长保护、持久失效 | 脱敏摘要 |

提交前已读取暂存统计和完整差异，并核对暂存内容与已审阅工作文件完全一致；24个文件的UTF-8/LF、本地文档链接、JSON/Python语法、符号链接/运行产物和私钥/完整JWT探针通过，`git diff --cached --check`通过；47条旧管理员映射仅更新实现/验收证据，109操作与真实OpenAPI一致、10个PATCH模型不暴露占位默认值。

独立只读审阅另执行账号178项（24.22秒）和主数据/并发302项（88.77秒），均通过；不与主验收相加充当新增测试数量。最终管理员测试集为482项（账号179、主数据197、事务/并发106）；完整回归与两项新增OpenAPI回归按实际执行范围分别记录。

## 问题与处理

- 恢复后完整审阅现有草稿，未覆盖未提交成果。账号/主数据/契约三个独立审阅未发现阻塞性业务缺陷。
- 审阅发现PATCH内部省略占位值被当作OpenAPI业务默认值。只移除PATCH文档default注解，创建默认、运行时字段集合及未传保留/null清空逻辑不变；主数据和账号各补1项真实OpenAPI断言并定向回归。
- 账号新增OpenAPI断言曾两次失败，因测试误认FastAPI会保留创建字段的`default:null`；独立最小应用复核后，改为在创建模型JSON Schema验证null默认，同时保留真实OpenAPI的PATCH断言，最终2项通过。没有修改业务/null规则来迁就断言。
- 真实服务首次普通沙箱运行在“准备隔离环境”阶段失败，脚本按安全约定未输出底层异常；准确脚本授权后真实HTTP/完整重启通过。不把首次失败写成业务通过或凭猜测归因。
- 首次uv锁核验因默认cache超出写范围拒绝，改用既有`/private/tmp/joyfit-step07-uv-cache`离线核验通过，无依赖安装/锁修改。
- 提交前只读检查脚本先因Git中文路径转义、OpenAPI同名StorePatch组件的自动重命名而解析失败；改用NUL分隔路径及真实$ref解析后通过，不涉及业务文件变更。
- 3项既有警告是Starlette TestClient/HTTPX弃用和2个故意伪造JWT夹具密钥长度提示，保留真实警告，未调整生产密码/JWT规则。

## 遗留事项与影响

本步仅后端。前端路由/会话/请求组件与工作台分别留16—20，真实浏览器完整业务验收留21，Windows交付/同源托管/备份恢复留22。外部地图、Windows及真实旧脏数据全量导入仍未验证/被阻断；未引入预约、报名、支付、签到或假成功API。PATCH文档修正后未重复整套2459项，已按受影响模型/真实OpenAPI定向验收并保留精确结果。

## 回滚方式

代码通过新revert提交撤销，不reset或改旧历史。本步无迁移；代码回退不会撤销已新增账号、档案、停用状态、门店历史或课程快照变化。运行数据须另作SQLite一致性备份与恢复到新位置验证后显式切换，不删除现有目录/历史记录。此次验收只用临时库。

## 下一步

15验收独立提交后停止。下一步16：前端路由、会话、请求层和通用组件；可基于109个真实后端登记操作推进，保留旧会话隔离、乱序保护、403不清登录及上传表单/账号归属约束。
