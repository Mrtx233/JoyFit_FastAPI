# 步骤19：店长本店信息、人员、会员期限与排课工作台

日期时间：2026-11-30 19:40，Asia/Shanghai。
项目路径：`/Users/malyu/Downloads/PythonCode/JoyFit_FastAPI`（同一独立重构仓库的本机路径）。
当前分支：`codex/fastapi-rebuild`。
父提交：`394b293a46df0c92742850d6e5ff960d55865623`。
状态：步骤19已完成实现、受影响验收及真实浏览器验收；本步独立提交后停止。

## 目标与前置状态

用户指定接入店长本店信息、人员、会员期限和排课页面，并补真实浏览器验收。开始核对到HEAD为步骤18的指定提交，分支未变；实际工作区已有router修改和manager API、SelfCredentials、manager视图及步骤19脚本草稿，本轮全部保留后复核完善，未把草稿当作运行证据。已读AGENTS、总日志、17/18日志、功能矩阵、API/权限契约与架构决策；不修改旧项目，不重复初始化，不跨入步骤20。

## 实际改动

- `/manager`加载拆分的店长工作台：本店信息、本店人员、本店课表、本人安全；复用原品牌、个人工作台布局及会话/分页/上传工具，增加真实业务路由回归。
- `api/manager.ts`与测试：本店白名单PATCH、安全人员及计数投影、角色/状态分页、仅两个日期字段的会员期限PUT；保留未传/null、拒绝错误目标及损坏响应。`api/managerSchedule.ts`与测试接通列表/详情/创建/PATCH/DELETE，不发送storeId及只读时长；验证明确时区、真实日期和起止时长一致性。
- `ManagerStorePanel`：读取、只读资料完整展示、独立写码指定字段模式、空值清空、坐标成对校验、上传后独立保存；表单刷新换代，上传等待禁保存。恢复写权限重读可信资料；门店类型展示与选项复用既有“铁馆/商业私教馆”枚举。
- `ManagerPeoplePanel`：本店USER/COACH服务端分页、启用/停用/全部筛选及同状态人数；最新转店/解绑者不出现在本店。仅USER显示会员期限维护，上海开卡时间/到期日设置及双null清空；无读取码时仍允许已知会员编号按独立写码提交，不提供他人凭据或等级修改。
- `ManagerSchedulePanel`及`ScheduleChoicePicker`：1至31日闭区间和状态分页、真实详情编辑、新增/取消/恢复/删除确认、课程及本店启用教练分页选择。只用五个合法开始时段，时长/结束时间只读，跨日结束显示日期。无读取码仍可按已知编号勾选全部允许PATCH字段，未选不传；教练/教室留空明确null，日期/时段一起校验。样式分为scoped资源，主工作台与业务面板未堆成巨型单文件。
- 行操作、编辑器、指定字段表单、删除确认和选择器均绑定原会话/表单/目标/分页上下文；换号、撤权、切页、筛选、手输编号变化及卸载隔离旧请求、旧DOM和晚到结果。写请求不自动重放；403保留登录，409展示失败与保留输入。
- `SelfCredentialsPanel`只用本人手机号PATCH和密码PUT，保留密码空格/UTF-8边界及凭据变更重登；不会因拥有本人修改码而得到他人修改能力。
- 两个`verify_step19`脚本：正式Alembic临时文件库、随机合成凭据、真实Uvicorn/Vite代理/Chrome，凭据只经stdin；12启用/14全部/2停用本店人员与36条七天课表覆盖分页和历史归属，摘要白名单脱敏，截图及运行资产仅放忽略的runtime目录。同步README、总日志和矩阵。

## 接口、数据与兼容性

后端、109个登记操作、正式迁移和两端依赖锁均不变。门店由服务端最新关联推导，省份归属仍只管理员可改；人员与排课均后端分页。写权限不隐含读权限，手输编号由后端复核本店/角色/资源/冲突；读授权也不隐含写权。会员期限不涉及收费，排课不扩展为预约、签到或教练专属课表。上传仍要求profile:upload，取得URL与有权保存门店是两个操作。默认运行数据库未使用，真实旧数据全量导入仍未完成。

## 验证

沿用锁定环境Python3.12.10、Node24.22.3、npm11.13.0；无依赖安装/升级。前端在frontend目录用兼容Node执行`../runtime/tools/frontend-npm/node_modules/npm/bin/npm-cli.js`。

| 命令或操作 | 数据/环境 | 实际结果 | 证据位置 |
| --- | --- | --- | --- |
| 首轮完整`npm run test` | Vitest/VTU、Mock传输 | 38文件495项通过；随后审阅继续补边界，不当作最终证据 | 终端 |
| API专项 | Mock HTTP | manager28项、managerSchedule17项，共45项通过 | 两API spec |
| Store/People/SelfCredentials与排课/选择器专项 | VTU、真实通用工具及Mock API | Store/People原22项、本人安全11项；排课/选择器最终35项通过 | 对应spec |
| 新增指定字段PATCH期间的完整测试 | 编写中的测试快照 | 572通过/3失败：2个label选择器把select选项算入文本，1个测试试图编辑disabled编号；修正定位及显式上下文变化后专项35通过 | 终端；最终门禁覆盖修复 |
| **完整`npm run test`** | 全前端Mock/组件，非真实服务 | **42文件575项通过，0失败，6.28秒** | 终端与脱敏摘要 |
| `npm run lint/typecheck/format:check/build` | 全前端，生产Vite | 全通过；1804模块，主JS274.77kB，构建390ms | 终端与脱敏摘要 |
| 完整门禁后门店类型标签小修 | Store组件Mock专项 | 新增2项两类型回归后Store13项通过；全typecheck、定向ESLint/Prettier通过，未重复完整575项 | Store spec及摘要 |
| `PYTHONPATH=backend /private/tmp/joyfit-step07-locked-env/bin/python -m pytest -q backend/tests/test_manager.py backend/tests/test_manager_transactions.py backend/tests/test_scheduling.py` | 正式迁移临时文件SQLite、TestClient，非浏览器 | **398项通过，44.82秒**，1项既有Starlette/TestClient弃用警告 | 终端与摘要 |
| `ruff check/format --check`、strict mypy、compileall；Node --check、脚本Prettier | backend cwd配置、锁定Python/Node | 两脚本全部通过 | 终端 |
| 下列准确真实浏览器命令 | 正式Alembic临时SQLite、真实Uvicorn/Vite/Chrome，无网络Mock | **13类检查通过，pageErrors=0**；人员和课表两页ID不重叠，会员设置/清空后真实GET读回，课程/教练实际分页选择，真实写入/409/跨店403/本人改密旧Token401及新密码登录 | runtime/checks/step19摘要及入库脱敏摘要 |
| 六张桌面/手机截图 | 1366×900、390×844；门店、人员、排课和编辑表单 | 已逐图目视检查，无横向溢出或观察到的重叠；移动编辑表单自然纵向滚动 | 忽略的runtime/checks/step19 |

```sh
PYTHONPATH=backend /private/tmp/joyfit-step07-locked-env/bin/python scripts/verify_step19.py --node /Users/malyu/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --playwright-module /Users/malyu/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright/index.mjs --browser-executable '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' --artifacts-dir runtime/checks/step19
```

浏览器主体是实际登录表单和DOM业务操作；跨店403两项直接调用真实前端requestData，以核验HTTP处理及会话代次，而非伪造后端响应。无读取码、同步换号/撤权、跨午夜等边界为组件Mock回归；未在浏览器运行时修改真实授权。最终浏览器在排课/选择器修复后重跑通过；其后仅修正门店类型两处文字枚举，并按上表定向复验。

## 问题与处理

首轮误用不存在的frontend/node_modules/npm入口，未运行测试；改用既有runtime固定npm，未安装或升级。脚本在根目录指定backend配置时出现导入分类误报，改回backend cwd后检查通过，未据误报重排无关源码。普通沙箱真实验收在服务/代理启动阶段失败；使用准确命令授权后首轮和最终真实链路均通过，没有把启动失败当作业务通过。静态门禁曾发现两API测试的import类型写法不符合ESLint，已用明确类型修正。

审阅修复只读店长看不到完整本店资料、恢复写码后空草稿、旧编辑器/删除确认跨分页、旧选择器响应/DOM跨表单、无读码排课更新字段不完整、跨午夜结束时间歧义及错误门店类型用词。保留原草稿与全部历史，所有写入只限本步；没有绕过失败或跳到步骤20。

## 遗留事项与影响

本轮未重跑完整后端套件，完整业务多角色/双连接/浏览器回归仍留21；20管理员工作台、22 Windows/同源交付未实施。真实旧数据严格预检冲突、外部地图服务和Windows运行仍未解决/验证。未重新做依赖审计，不声称历史开发依赖风险消失。独立写权限和极端竞态已有组件/后端测试证据，不把它们等同为真实浏览器动态撤权验收。

## 回滚方式

用新revert撤销本步明确文件，不重置历史；无数据库迁移。验收库只在临时目录，准确Popen句柄结束本脚本进程。真实业务的门店、会员期限、排课或凭据变更不能靠Git回退，须另按业务与备份流程处理；不删除默认runtime或旧项目。

## 下一步

本步验收后独立本地中文提交并停止。下一步20管理员工作台可复用会话、上传、分页和原目标提交边界；其后21完整回归，22交付。
