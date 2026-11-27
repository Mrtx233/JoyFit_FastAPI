# 步骤04：实现可复现种子与旧数据迁移工具

验收记录：2026-11-27 16:48:51，Asia/Shanghai。
项目：D:/C_code/JoyFit_FastAPI。
分支：codex/fastapi-rebuild。
父提交：bd82ecdf3573b7f9e54139e4af922ff5fa70f387。

## 目标与前置状态

用户指定步骤04，只完成本步后独立提交并停止。开始时工作区干净，步骤03正式21表/0001已提交；依照AGENTS复核附件步骤04、总日志、最近两步、API/权限矩阵、数据库设计及旧源。旧根D:/C_code/JoyFit_ml仅只读，HEAD仍8706dd000d746414b1ecb05ebcc77cb9d6e3acce；原3个未跟踪设计参考保留。两份依赖锁不改，不增加依赖、HTTP端点或前端业务。

## 实际改动

| 位置 | 内容与原因 |
| --- | --- |
| backend/app/data_setup/catalog.py、demo.py、__init__.py | 4固定角色、24精确权限/47授权；7账号、2店及人员关系、六公共模块、收藏、三级评论/点赞、七天14排课；IMMEDIATE单事务及持久批次，重跑零变更 |
| backend/app/data_migration/sql_parser.py、sources.py、__init__.py | 受限词法/语法INSERT解析；固定互斥三种来源；csv模块+newline=''固定DDL列序，整套加载、SHA256、不执行旧脚本 |
| backend/app/data_migration/workflow.py | 显式来源时区、精确比例、casefold、FK/唯一/日期/状态/循环/计数/排期预检；真实临时SQLite；显式演示手机号整组NULL及映射；只复制存在图片；全新库隔离导入与批次 |
| backend/app/data_tools.py、scripts/Invoke-DataTool.ps1 | 可从异地cwd运行的本地CLI；口令只读环境；旧导入默认dry-run，显式execute/target/partial确认；私有报告及目标护栏 |
| backend/app/models/data_batch.py、models/__init__.py、0002_data_batch.py | 与业务写入同事务的catalog/demo/legacy-import标记、来源校验和和脱敏manifest；严格摘要/日历检查。保留0001静态历史DDL |
| backend/tests/test_demo_seed.py、test_legacy_sources.py、test_legacy_import.py、test_data_tools_cli.py、test_data_batch.py | 真实文件SQLite的种子、解析正负、严格导入、边界/失败回滚、$2a$及0002升级保留验收；既有迁移测试新增head批次表 |
| 数据迁移说明、数据库设计、根/后端README、迁移矩阵、总日志及本日志 | 同步操作方法、数据局限、权限保留和下一步；不提前标业务API完成 |
| docs/development/checks/step04-verification.json | 从真实私有报告提取计数、问题码、来源校验和、真实种子和门禁的脱敏摘要 |

## 接口、数据与兼容性

- 无新增HTTP接口，仍仅2健康端点；登录/授权/论坛计数服务/排课并发等按后续步骤实现，散列校验不冒充登录成功。
- 0002新增sys_data_batch，合计22业务/安全/批次表，其中旧业务仍20张。catalog:v1/demo:v1标记与数据原子写入；旧导入以来源摘要登记。已有业务/旧导入库不能运行demo或目录补授权。已成功种子重跑不改密码、内容、撤权和排期日期。
- demo显式环境口令至少6字符、UTF-8不超过72字节，空格不trim；生产每账号独立BCrypt salt/cost12。以首次上海日期生成七天演示；新库业务键稳定，随机盐/审计时间非逐字节确定。
- 三模式文件固定互斥，base-full先读完补充文件；SQL只解析字面INSERT，白名单DDL/SET/事务/过程不执行，未知命令/CALL等拒绝。CSV无表头/多行/空文件按逻辑记录处理；可空字段空串→NULL逐项报告，必填空值仍拒绝，文字NULL不推测为NULL。
- 保留PK、门店历史、BCrypt原文；不迁移旧JWT/吊销，auth_version从1。旧审计显式解释来源时区转UTC，生日/到期日不偏移；未知profile.create_time保留NULL。课程时长/120分钟回退明确记为新快照，不能伪称旧历史时长。
- 默认严格；sanitize-demo必须显式声明demo来源，只将重复手机号整组置NULL，不修未知孤儿/身份/计数。映射仅修改已有行非敏感允许字段，不插删、不能改PK/密码/Token；映射本身留本地私有目录。
- 旧三来源均仅4码/8授权，原样保留，不执行V004或套演示24/47扩权；缺新权限报告警告，后续07须设计明确权限升级。
- 图片旧localhost别名转相对路径，仅复制存在且SHA256重验的文件到目标伴随assets目录。缺失仅报告，不假造图片或声称读取回退已实现；外链不下载。路径/清单指纹、canonical漂移、内容变化会拒绝。
- 目标全新、CLI只允许runtime/imports，独占预约，不覆盖运行库；业务+批次单事务，FK始终开启、事务内延迟检查、FK/计数及完整性核验。失败业务全回滚，失败目标/资源保留供检查；结果不自动选用为运行库。

## 验证

均为本步实际执行，不沿用旧应用测试声明。

| 命令/操作 | 环境与范围 | 结果 | 证据 |
| --- | --- | --- | --- |
| scripts/Test-Backend.ps1 | Python3.12.9/SQLite3.45.3，Ruff51文件、mypy47文件、全后端 | 386 passed、1 skipped、1 HTTPX弃用提示；格式/静态/类型通过 | 终端及step04-verification.json |
| 五个新增测试文件 | 正式迁移临时SQLite、真实BCrypt、受限SQL/CSV正负夹具 | 194通过、1跳过；具体分组见摘要 | tests/test_demo_seed.py等 |
| npm --prefix frontend run format:check/lint/typecheck/test/build | 未改前端，真实本地构建 | 2文件10测试通过，全部质量门禁通过 | 终端；未新增浏览器验收 |
| runtime/verify-step04.py | 新隔离demo库；真实PowerShell包装从D:/C_code异地cwd运行，非Mock | 首次4/24/47、7账号2店；7个生产cost12散列checkpw通过；换环境口令重跑0、人工改密码保留、撤权后46不恢复、2批次、FK/integrity正常 | runtime/reports/step04-demo-verification.json（忽略）；脱敏摘要入库 |
| import-legacy --mode base-full --source-timezone Asia/Shanghai | 精确3SQL/49,760记录、16,278用户；临时SQLite完整dry-run | valid=false，59错误、626警告；未创建旧数据导入库 | runtime/reports/step04-base-full-strict-final.json |
| import-legacy --mode snapshot --source-timezone Asia/Shanghai | 单SQL/1,734记录、262用户；完整dry-run | valid=false，16错误、9警告 | runtime/reports/step04-snapshot-strict-final.json |
| import-legacy --mode csv --source-timezone Asia/Shanghai | 固定20CSV/938逻辑记录、4用户；动作434条含多行 | valid=false、completeSnapshot=false，59错误、7警告 | runtime/reports/step04-csv-strict-final.json |
| snapshot + --source-kind demo --policy sanitize-demo | 操作人显式演示清洗预检 | 3账号手机号整组NULL；仍11错误/9警告，未导入 | runtime/reports/step04-snapshot-sanitize-final.json |
| 独立合成旧导入、故障/重复/partial/字段映射/图片测试 | 新文件库、真实$2a$即时散列、两连接种子竞争 | PK/hash/历史/父后子前保留；旧吊销排除；失败整体回滚；既存文件拒绝，完整性通过 | test_legacy_import.py、test_demo_seed.py |
| 旧git status/HEAD、两份锁SHA256 | 新旧仓库只读核对 | 旧tracked无变更、3参考未跟踪不变；uv.lock/package-lock摘要与父步一致 | 脱敏摘要 |
| scripts/Test-Step00.ps1、26文件字节/JSON/链接及敏感材料检查、git diff --check | 本步明确文件清单及忽略规则 | UTF-8无BOM/NUL、LF及末换行、JSON/本地链接通过；无完整BCrypt材料；42忽略/18保留探针通过，默认运行库不存在 | 终端；运行验收库、私有报告和脚本均被忽略 |

## 问题与处理

- 真实旧三来源均有用户1/2/3重复手机号。base-full/CSV的post1—5作者缺失；snapshot没有该源孤儿，但post7评论计数5对实际4。base-full/CSV存量论坛点赞/评论计数也不匹配。缺行失败会产生派生FK问题，错误数不等于独立脏行数。
- 三种来源相同10课程difficulty=4，违反新契约1/2/3，严格报告约束和字段；不擅自压为3。显式演示手机号清洗不会掩盖这些错误。
- 独立审阅发现批次摘要NUL、日期CHECK不一致、校验后计划报告篡改、图片链接漂移等边界，均修复并回归。大指数整数先作64位边界判断，避免展开超大整数。
- 受限SQL初版可能忽略未知语句，现改明确惰性白名单，UPDATE/DELETE/CALL/sql_mode等均拒绝；113个解析/来源测试通过。
- 工具审批偶发超时及sandbox setup refresh错误，先只读检查部分写入再用获准准确路径继续，未盲目重复修改；最终无遗留工具阻塞。

## 遗留事项与影响

真实旧数据**全量导入未成功且被准确阻断**；需有源证据的映射/完整备份或确认契约变更后重跑，不能丢行/虚构账号。清洁demo可继续后续开发。旧导入写权限升级留07；认证HTTP留06；缺图读取回退留09；正式停服/备份/切换留22。没有浏览器或旧应用/旧MySQL/外部地图新验收。

唯一skip为当前Windows账户无创建符号链接权限，运行时canonical检查已实现，普通穿越/越界/内容变化用例实际通过；不将skip写成通过。HTTPX弃用提示保留；依赖锁未变，本步未重新网络审计，步骤02的5项moderate开发链风险/生产0属于历史审计结果。

## 回滚方式

代码用新的revert提交回退，不reset或改旧项目。0002降级仅删批次表但会丢来源/幂等证明，不得对已用业务库盲目降级后重跑；先一致性备份并制定版本回退。隔离库/资源与默认运行库分离，不自动删除；默认runtime/data/joyfit.db未创建。失败目标保留，确认后人工处置；不要直接复制活动WAL主文件替代一致性备份。

## 下一步

步骤05：统一响应、输入校验、异常映射和事务工作单元。已有正式模型、清洁演示种子、严格来源报告和隔离导入能力。保持新旧权限边界、时区、源冲突和单SQLite写事务约定。本轮提交步骤04后停止，不自动进入05。
