# 步骤 03：建立 SQLite 模型、约束和 Alembic 迁移

验收记录时间：2026-11-27 15:49:41，Asia/Shanghai。
项目路径：`D:/C_code/JoyFit_FastAPI`。
当前分支：`codex/fastapi-rebuild`。
父提交：`ee45c3cde96126d73ae8ecc085f65a6f1b09d9c3`。

## 目标与前置状态

用户指定执行步骤03。本步起点为步骤02提交，工作区干净；已复核AGENTS、总日志、最近两步日志、迁移矩阵、API/权限/架构契约和附件步骤03要求。旧项目 `D:/C_code/JoyFit_ml` 只读，源HEAD仍为 `8706dd000d746414b1ecb05ebcc77cb9d6e3acce`。逐项核对 `JoyFit_Sql/schema.sql` 和 V001—V004，不将旧MySQL脚本或历史测试当作SQLite通过证据。

只完成正式持久层、必要连接/Session及健康集成；不进入步骤04，不自动迁移默认运行库，不写种子、不导入旧数据、不实现认证权限或排课业务，不推送、不部署。本机本轮实际使用Python 3.12.9内置SQLite 3.45.3，沿用步骤02锁定环境，未调整依赖版本。

## 实际改动

| 位置 | 实际内容 |
| --- | --- |
| `backend/app/models/base.py` 与 `__init__.py` | 统一metadata/命名、整数/文本/日期CHECK、UTC和上海当地时间适配、与Decimal context无关的比例整数转换；导入即完整登记21表但不连接或建库 |
| `models/accounts.py` | 权限、固定四角色、角色权限、账号、唯一档案、Token摘要吊销；新增username_key/auth_version及唯一/格式/精度约束 |
| `models/stores.py`、`content.py` | 门店/省份/历史关联、八类主数据；六个坐标/身高体重物理列以比例整数明确映射，保留旧冗余列 |
| `models/favorites.py`、`community.py`、`scheduling.py` | 两类收藏/点赞唯一、同帖父评论复合FK；排期时长/结束快照CHECK、有效场次部分唯一与冲突候选索引 |
| `backend/app/db/engine.py` | 文件URI与rw/rwc分离；QueuePool；每连接FK、5000ms busy_timeout、WAL核验；单一BEGIN事件与首SQL前选择IMMEDIATE的基础能力 |
| `db/session.py`、`migrations.py`、`health.py` | 请求级独立Session；路径无关正式Alembic入口；必要版本/表列/PRAGMA/外键完整性检查，HTTP只接收布尔状态 |
| `backend/alembic.ini`、`migrations/env.py`、模板及 `versions/0001_initial_schema.py` | 冻结静态21表DDL；迁移不依赖届时最新模型，在线单事务、render_as_batch；版本为0001，升级/逆序降级 |
| `scripts/Migrate-Database.ps1` | 从脚本位置定位项目/venv，显式执行upgrade head，目标由配置决定，无业务种子 |
| `backend/app/main.py`、`api/health.py`、`tests/test_app.py` | 应用工厂装配engine/Session并在退出时dispose；启动不建库；ready真实503到200，缺表/列/版本/孤儿/坏文件及配置异常安全503 |
| `backend/tests/test_db_migrations.py`、`test_db_constraints.py` | 155项真实文件SQLite/适配层/迁移回归，详细边界见下文 |
| `backend/pyproject.toml`、`scripts/Test-Backend.ps1` | migrations纳入严格mypy与Ruff格式/静态门禁；依赖及两份锁不变 |
| `scripts/Test-Step02.ps1` | 修复服务探测单次超时未继续等待、Windows CIM初始可执行路径为空时登记不完整清理凭据的竞态；保持有界等待与严格进程身份核验 |
| 前端三处阶段文字、两端及根README | 同步步骤03、显式迁移及ready条件；无页面布局或业务逻辑改造 |
| `docs/数据库设计.md`、迁移矩阵、总日志及本日志 | 完整旧列/模型/约束/33索引表，记录数据库能力与尚未实现业务的边界 |
| `docs/development/checks/step03-verification.json` | 从本次隔离库读取的脱敏结构/PRAGMA清单、真实门禁摘要、迁移及锁SHA-256，不含私有路径、凭据、PID或个人资料 |

## 接口、数据与兼容性

- 21张业务/安全表为旧20张业务表加 `sys_token_revocation`；`alembic_version`、`sqlite_sequence`另计。20个数字PK实际为 `INTEGER PRIMARY KEY AUTOINCREMENT`，吊销表保留SHA-256小写hex文本PK。旧表/主键/全部列均有映射，新增列仅账号规范键/凭据版本、排期时长/结束快照；六个比例物理列明确更名。
- 实际数据库包含21个PK、10个UNIQUE、147个CHECK、23个FK，共201个约束，不含NOT NULL。另有33个显式索引，含排期1个部分唯一索引，不重复计入10个UNIQUE。所有FK均为RESTRICT，无CASCADE。
- username显示值trim后保留Unicode及大小写，以Python casefold生成唯一username_key；数据库无法自行证明任意raw SQL规范键公式，Core/导入必须同样计算。手机号空白归NULL、非空唯一，NULL可多行；SQLite NOCASE不被误称等价旧MySQL排序。auth_version从1开始，后续凭据/身份事务维护，不代表本步已实现旧会话失效。
- 身高/体重使用x100，坐标x1e6；拒绝额外有效小数、bool、NaN/Infinity，不舍入，真实INTEGER范围CHECK兜底。不依赖VARCHAR长度或DECIMAL声明自动约束。所有可空、枚举、文本长度/字节数、坐标成对规则见数据库设计。
- 审计/吊销为UTC，排课/开卡当地时间为+08:00，生日/到期为date。旧DATETIME须步骤04明确来源时区后转换。updated_at由SQLAlchemy onupdate明确维护，raw UPDATE必须自己赋值；不是数据库触发器。未知旧create_time保留NULL，收紧非空的旧审计列必须严格预检，不能用当前时间伪造历史。
- 保留门店关联历史和可空的最新未绑定标记；当前门店必须先取最大id再解释store_id。province_name旧冗余列保留可追溯，但未来输出须JOIN省份并由写服务同步。账号删除语义仍是停用；最后管理员、自停用、未来排期保护留后续锁内业务服务。
- 评论同帖父引用由复合FK保证，支持任意深度；循环/状态规则留导入及服务。排课仅允许五个开始时段，时长/结束快照在数据库一致，跨行区间冲突、当前本店教练/角色、计数一致性及幂等接口并未实现。
- 应用只检查已有文件，不在启动或探针自动create_all/迁移。缺库、非WAL、必要版本/表列不符或外键违规返回HTTP 503/notReady；显式迁移核验后200/ready。live仍200/ok，无新增业务端点，109个端点中仍仅2个健康端点实现。响应不泄露路径、SQL、异常或密钥。
- 每请求独立Session，关闭时回滚未提交工作，不自动commit。驱动自动BEGIN关闭，SQLAlchemy事件唯一控制事务；IMMEDIATE必须在首条SQL前选择，不能在鉴权autobegin后再BEGIN。完整工作单元、异常映射及有界忙策略在步骤05实现，本步不盲目重试。

## 验证

以下均为本轮执行。临时文件库与默认运行库隔离；前端Mock、真实SQLite、真实HTTP及未执行浏览器分别记录。

| 实际命令或操作 | 数据/环境 | 实际结果 | 证据 |
| --- | --- | --- | --- |
| `./scripts/Test-Backend.ps1` | 固定venv，真实临时SQLite文件、TestClient及启动子进程 | 最终Ruff格式36文件、lint通过；mypy严格32源文件通过；pytest **192通过、0失败、1弃用警告** | 后端测试、终端及脱敏摘要 |
| `pytest tests/test_db_migrations.py tests/test_db_constraints.py -q` | 正式Alembic创建的文件库及独立连接/Session | 最终155通过：21表/INTEGER PK、CHECK/唯一/FK/RESTRICT、Unicode、精度、微秒/年界限、排期溢出、索引前缀/EXPLAIN | 两个新增测试文件 |
| 正式upgrade/replay/downgrade/upgrade；故障注入 | 独立临时库；禁止create_all；已有数据及5层/循环评论两场景 | 重放保留数据/结构；降级回升可用；在完整升级或降级后注入异常，DDL、版本及原回复关系整体回滚；FK始终开启 | `test_db_migrations.py` |
| 双连接与另一engine的PRAGMA；Session/请求关闭 | QueuePool，真实文件库 | foreign_keys=1、busy_timeout=5000、journal_mode=wal，孤儿拒绝；Session隔离/无自动commit/未提交回滚通过；普通rw缺库不创建、非WAL不修复 | 两个新增测试文件 |
| 原始DDL逐列映射及冻结迁移与metadata语义核对；`alembic check` | 旧项目只读；独立库0001 | 旧21表无缺列，六比例列有明确映射；静态字段/约束/索引一致；check输出No new upgrade operations detected | 数据库设计、迁移及终端；check本身不替代CHECK语义核对 |
| `npm --prefix frontend run format:check/lint/typecheck/test/build` | 既有锁；HTTP Mock/Vue Test Utils | 全退出0，2文件10测试通过，生产构建成功；只更新阶段文字 | 前端测试/终端；本步未新跑浏览器 |
| `Test-Step02.ps1 -KeepRunning`，随后异地cwd执行绝对路径 `Migrate-Database.ps1` 两次及Alembic current/check | 真实Uvicorn+Vite、独立18000/15173、随机临时密钥、项目内隔离runtime、中文空格cwd | 迁移前直连/代理ready503，无库；迁移后两端200/ready；0001/head、无漂移；三代理404/路径检查通过，无种子 | 忽略的 `runtime/step02-smoke/20261127T0747544388997Z/step03-smoke.json`；脱敏入库摘要 |
| 迁移验收后逐一核对PID/创建时间/executable/项目命令并停止 | 仅本次服务进程 | 最终清理通过，18000/15173无监听；未全局杀进程 | 终端 |
| 正式隔离库结构/索引/外键/PRAGMA及空表计数读取 | 本次真实迁移库，非metadata推断 | 21表/33索引/201约束、0001、无外键违规、无种子；SHA-256入摘要 | `checks/step03-verification.json` |
| `Test-Step00.ps1`、7个PS脚本Parser.ParseFile、`uv lock --check --project backend` | 项目治理/本地锁 | 10基础文件UTF8/LF、42忽略及18保留探针通过；PS语法零错误；40包锁检查通过 | 脚本/终端 |
| 全部Git可见文本、JSON与Markdown链接；暂存差异/敏感产物核查 | 本步及既有受控文件 | UTF-8无BOM、LF/末换行、JSON和本地链接通过；仅明确本步文件暂存，无数据库/sidecar/秘密/构建产物 | 终端及Git差异 |
| 两份锁SHA-256与父提交比对；旧库只读HEAD/status | 无依赖版本变动；旧库未写入 | 两锁哈希不变；旧HEAD不变、无tracked变化、原3个untracked设计参考保留 | 脱敏摘要/终端 |

## 问题与处理

1. 复核发现SQLite日期函数会把23:59:59.999999舍入进下一日；日期/时间合法性分段验证、微秒独立检查，并拒绝年0000和24时。Decimal转换改用as_tuple精确位移，低context、尾随零及极长超精度输入均有回归。
2. SQLite length/GLOB会在NUL处截断，手机号及SHA-256摘要的尾随后缀可能绕过格式CHECK；模型与初版迁移加入instr(field,char(0))=0，两个原生SQL反例已被真实库拒绝。年9999排期加时长可能使SQLite datetime返回NULL，而CHECK接受NULL。模型及静态迁移显式加入IS NOT NULL；文件库负例10000分钟被拒，合法60分钟仍通过。
3. 有回复的评论表直接DROP会触发同表RESTRICT。初版降级在同一事务先清空parent_id，再逆序删表，FK一直开启。五层与循环回复验证成功降级；故障注入证明原回复关系也能整体恢复。降级仍是破坏性测试操作。
4. readiness对迁移配置错误补充CommandError/RevisionError安全503。首次损坏夹具用DROP带CHECK列及非法角色999，未成功造出目标损坏；改为重命名列及合法角色号的孤儿引用，回归验证真实503，未放宽产品约束。
5. 真实服务首轮单次HTTP探测超时未被继续等待；补捕获OperationCanceledException并保持有界重试。下一轮迁移/200检查通过，但Windows CIM早期登记Vite executable为空导致严格清理拒绝；先按相同创建时间、已知node路径及项目命令核验并仅停止本次Vite，再将进程登记改为等待完整元数据。最终整轮迁移及严格清理通过。
6. 临时摘要脚本曾使用系统未安装的IANA时区数据而退出，确认未产生文件后改为与应用一致的明确+08:00；未为此变更依赖或全局环境。普通沙箱仍有setup refresh环境故障，按准确路径受控执行；没有扩大项目写边界。

## 遗留事项与影响

- 旧数据重复/孤儿、排序规则、审计时区/NULL、历史时长、图片缺失仍须步骤04严格dry-run报告，不在本步静默清洗。没有演示账号或可登录用户，没有迁移旧JWT会话。
- username_key的完整Unicode公式必须经受控写入/导入计算，不能仅凭数据库唯一约束推断公式正确；会话失效、对象归属、最后管理员、计数一致性和排课区间冲突均须后续服务实现。
- `alembic check`不能发现所有CHECK语义变化，需继续审阅静态版本并运行真实约束测试；未来batch改表必须评估自引用和历史FK的复制/校验顺序。readiness检查必要版本/表列/连接及FK，不替代全面迁移一致性审计。
- Starlette TestClient的HTTPX弃用提示仍为1条，未屏蔽。步骤02完整npm审计的5项moderate开发链风险、生产0是前步结果，本步未新跑审计、未改依赖；详情见前端README，不能写为本步新审计通过。
- 本步没有新浏览器验收，只有前端格式/静态/类型/组件/构建回归和真实HTTP；外部地图、全部业务E2E及生产同源/备份恢复仍未验证。

## 回滚方式

代码回退需审阅后新建 `git revert <实际步骤03提交>`，不reset历史。初版 `downgrade base` 会删除全部业务表与数据，仅可在明确隔离的临时测试库使用；它不是运行库的数据回退。运行库应先停止本项目进程、按后续一致性备份/恢复流程处理，代码revert不能恢复数据库或上传。旧库保持只读，本步未对默认运行库执行迁移。

## 下一步

步骤04：基于正式0001结构实现可复现角色权限/演示种子，以及旧SQL/CSV严格预检和隔离导入。保留主键、真实BCrypt及门店历史；显式处理casefold/手机号/孤儿/精度/审计时区与时长快照。本轮在步骤03独立中文本地提交后停止，不自动执行04。
