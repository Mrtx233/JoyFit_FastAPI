# 步骤08：本人资料、账号与凭据变更

日期时间：2026-11-28 15:05，Asia/Shanghai。
项目路径：`/Users/malyu/Downloads/PythonCode/JoyFit_FastAPI`。
当前分支：`codex/fastapi-rebuild`。
父提交：`9474b56cda7ce5641de47e37496e0af50187a638`。

## 目标与前置状态

用户确认第08步计划并授权开始。本轮只实现本人资料、账号/密码、本人当前门店和关联历史，验收并独立本地提交后停止。开始时步骤00—07已提交，已跟踪工作区干净；未跟踪`.idea/`保留，未读取或修改。已读取AGENTS、总日志、STEP_06/07、API/权限契约、迁移矩阵及日志模板。沿用当前分支与有效作者配置，不修改旧项目。

本机Python3.12.10；复用步骤07在`/private/tmp/joyfit-step07-locked-env`按现有uv.lock恢复的依赖。若临时环境失效，按STEP_07恢复uv0.13.10并显式使用实际Python3.12.10同步锁定环境。默认运行库、依赖清单、锁、模型与迁移均未修改。

## 实际改动

| 文件 | 实现与原因 |
| --- | --- |
| `backend/app/schemas/profile.py` | 分离安全读取、PATCH及改密Schema；camelCase、额外字段拒绝、未传/null/空白区别、严格标量/生日/数值精度/文本字节校验；Decimal输出为JSON数字。密码保留空格且UTF-8最多72字节。 |
| `backend/app/repositories/profile.py` | 本人档案、最新门店权威省名JOIN、关系历史按id DESC真实分页；最新null不回退；越界/超大页码提前返回空页，避免OFFSET溢出。无commit。 |
| `backend/app/services/profile.py` | 资料/密码在独立BEGIN IMMEDIATE写事务中重建身份、实时复核字段权限；账号与档案原子更新，冲突409；首次写档案字段才建立普通档案并填UTC审计，不伪造会员期限；改名/改密递增auth_version使全部旧Token失效。 |
| `backend/app/api/me.py`、`db/session.py`、`core/security.py` | 接入五个本人端点；读取依契约分权，写Session与鉴权读取Session分离。提取不使用请求缓存的身份重建及权限检查供锁内复核。 |
| `backend/app/services/auth.py` | 提供可复用BCrypt安全校验函数，登录行为不变，坏散列仍安全拒绝。 |
| `backend/tests/test_me.py`、`test_profile_transactions.py`、`test_app.py` | 新增131项HTTP/Schema/持久会话/回滚测试和11项事务复核/双连接竞争/失败原子性测试；更新真实OpenAPI操作清单。 |
| `docs/API_CONTRACT.md`、`权限矩阵.md`、`功能迁移矩阵.md`、总日志、本日志和脱敏验证摘要 | 记录实际完成范围、接口/字段/头像依赖边界、验收与下一步。 |

## 接口、数据与兼容性

- 新增`GET /api/me/profile`、`PATCH /api/me/profile`、`PUT /api/me/password`、`GET /api/me/store`、`GET /api/me/store-relations`，复用已完成的`GET /api/me`。身份从会话取得，不接受其他人ID作为操作目标。生产共12个HTTP操作（11条路径），109个契约登记端点尚余97个。
- 资料读为Rmeprofile、当前店读为Rlegacy、历史读为Rprofile。仅phone更新可用Wself；提交其他允许字段（即使为null或同值）必须有Wprofile。账号/档案/会员受保护字段及内部snake_case别名400拒绝，失败不部分写入。
- 未传不改，可空字段null或trim后空白清空；username显式null/空白拒绝。空PATCH400，同值合法字段200。身高/体重最多2位小数、生日不晚于上海今日（复用项目SHANGHAI固定+08:00，避免Windows缺IANA数据库）；普通审计UTC，会员开卡时间保留+08:00。只修改账号字段不创建空档案。
- 用户名实际显示值变化（含大小写变化）原子递增auth_version并返回reauthRequired:true；同一trim后的显示值不递增。密码校验旧值/确认值，成功统一递增版本且不回传Token。普通资料/手机号变化不额外使会话失效。用户名casefold和手机号冲突409。
- 写请求先初验，再用新的Session在首条SQL前取得BEGIN IMMEDIATE，锁内重新decode Token并检查到期、账号状态/角色/版本、持久吊销和当前精确权限。变更、撤权或吊销发生于初验之后时仍拒绝。repository不提交，service整体提交/回滚，无盲目重试。
- 头像是步骤08/09交界：本步支持null清空、未传保留、本人已有规范本地绑定且真实文件存在时同值保存。任意外链/路径400；无上传归属证明的新本地绑定403；本人原绑定缺图/符号链接404。公开文件可读不等于可绑定。步骤09上传服务及持久归属记录尚未实现，新头像绑定待其接入；本步不伪造上传或新增信任来源。
- 当前门店按最大关联id；最新null或无关联返回null，保留停业门店展示，省名来自省份权威表而非冗余列。历史只读本人，id DESC，分页records/total/totalPages/page/size，超大合法页码为空页。
- 无表结构、迁移、默认角色/授权、种子或旧路径适配变化；新接口均沿用步骤01映射。原无界all聚合的收藏/论坛部分仍留步骤11/12，不将其标记为完整迁移。

## 验证

所有测试使用合成账号/凭据、正式Alembic迁移后的独立临时文件SQLite，未访问默认runtime库。以下Python为`/private/tmp/joyfit-step07-locked-env/bin/python`，测试/静态命令工作目录为`backend/`；临时服务脚本从项目根执行并显式指定PYTHONPATH。

| 命令或操作 | 数据/环境 | 实际结果 | 证据位置 |
| --- | --- | --- | --- |
| `python -m pytest -q tests/test_me.py tests/test_profile_transactions.py` | 真实文件SQLite、生产应用/TestClient；HTTP初验后另一连接提交撤权/停用/版本/吊销；双独立Session并发屏障 | **142通过**（131本人+11事务），1项警告，10.49秒 | [step08-verification.json](../checks/step08-verification.json) |
| `python -m pytest -q` | 完整后端；包含既有483项及本步142项 | **625通过、0失败、0跳过**，3项警告，23.60秒 | 同上、本轮终端 |
| `python -m ruff check app tests migrations run.py`及`python -m ruff format --check app tests migrations run.py` | 锁定Ruff0.17.6，全后端 | lint通过，73文件格式通过 | 本轮终端 |
| `python -m mypy` | strict配置及Pydantic插件 | 69源文件通过 | 本轮终端 |
| `python -m compileall -q app tests migrations run.py` | 锁定Python3.12.10 | 通过 | 本轮终端 |
| `PYTHONPATH=backend /private/tmp/joyfit-step07-locked-env/bin/python /private/tmp/joyfit-step08-service-smoke.py`（项目根） | 真Uvicorn子进程、HTTPX、本机随机端口；临时Alembic文件库；现场强随机密钥/凭据；生产BCrypt cost12 | 通过五接口、初始无档案/门店、保存资料、改名后两旧会话失效、改密失效、停止并重启真实进程后旧会话仍401、新凭据登录与资料持久化；按Popen句柄清理服务，临时库清理 | 同上摘要、本轮终端；脚本位于临时目录，不是交付运行资产 |
| 独立只读审核及边界烟测 | 锁定依赖、临时Alembic文件SQLite | 首SQL为BEGIN IMMEDIATE、输出阶段异常回滚、头像已有/新绑/缺图/清空、HTTP初验后撤权/吊销均按约定拒绝 | 本轮独立审核与正式事务测试 |
| `git diff --cached --stat`、完整暂存差异、`git diff --cached --check`及敏感信息/产物检查 | 本步明确清单 | 提交前复核 | 本轮终端 |

最后一轮静态检查发现新测试的冻结时钟返回类型需与datetime子类一致，已修正并单独复跑两个UTC跨日参数用例通过；测试逻辑未放宽。TestClient相关测试保留既有第三方HTTPX弃用警告；完整回归另有两项故意构造错误算法/签名Token的测试密钥长度提示。没有为消警告改变依赖锁。单元/集成测试BCrypt cost4加速但断言生产请求cost12；真实服务验收使用cost12，不把格式兼容测试称为Java进程互操作。浏览器与业务前端未在本步实现或验收。

## 问题与处理

- 本轮新增测试最初一项误用不存在的测试配置属性，修正夹具后通过；无生产库写入。
- 原新增140项及完整623项首轮通过后，追加合法超大page边界暴露OFFSET整数溢出（test_me为128通过/1失败）。在仓储count后提前识别超出结果集的offset，不向SQLite提交超大整数；随后重新运行新增与完整门禁，结果见摘要。异常发生在只读临时库，无部分写入。
- 初次真实服务烟测被沙箱阻止绑定本机端口；使用工具对准确脚本授权后完成。仅启动/停止本脚本持有的Uvicorn子进程，不按端口或进程名全局结束服务。
- 最终兼容性复核将生日计算从ZoneInfo改为项目既有SHANGHAI常量，并新增UTC15时/16时的上海跨日测试；最新新增142项/完整625项通过。上传归属尚未在步骤09建立，本步对新头像绑定拒绝访问，不因公开读取路径而推定授权；下一步须用持久归属证明接通该入口。

## 遗留事项与影响

- 步骤09实现真实图片解码/重编码、持久归属、跨进程配额与安全发布/读取，并把新头像绑定校验接入本步；现有已绑定图片保持兼容，外链未自动下载。
- 后续管理员/店长变更与会员期限维护继续使用同样事务复核和auth_version规则，相关写路由不属于本步。前端第18步处理reauthRequired、旧会话响应隔离和异步上传绑定。
- 旧来源导入冲突与完整浏览器回归沿原计划，未宣称真实旧数据全量导入成功。

## 回滚方式

代码采用新的revert提交，不重置共享历史。本步无数据库迁移；真实运行后资料、密码及auth_version属于用户数据，代码回退不会恢复旧凭据或旧资料，若需数据恢复应另依一致性备份与显式切换流程。验收仅使用临时库，没有运行数据回滚需求。

## 下一步

步骤09：图片校验、存储/读取、上传归属和持久配额；覆盖真实PNG/JPEG、大小/尺寸/像素、重编码、路径/符号链接、失败清理、缺图读取及跨进程/重启配额，再接入本人新头像绑定。本轮提交后停止。
