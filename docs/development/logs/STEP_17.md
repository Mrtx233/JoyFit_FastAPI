# 步骤17：公共六模块、真实登录注册、地图降级与论坛互动

日期时间：2026-11-29 13:46，Asia/Shanghai。
项目路径：`/Users/malyu/Downloads/PythonCode/JoyFit_FastAPI`。
当前分支：`codex/fastapi-rebuild`。
父提交：`51eef15b440b5aa0f2b2112e3f85dc941d1661cc`。

## 目标与前置状态

按用户标注的“下一步17”继续，只完成17。开始时16已提交、工作区干净；核对仓库根目录、分支、最近提交、AGENTS、总日志、STEP_15/16、功能迁移矩阵、API/权限契约和日志模板。实际需求以这些已冻结契约及旧源码为依据，不引入未登记接口。三个并行分工分别实现公共内容、论坛和隔离真实浏览器验收；根代理负责认证、路由布局、独立审阅集成、文档及提交。

旧前端实际位置`/Users/malyu/Downloads/JavaSSM/JoyFit_ml/JoyFit_Vue_new`，旧HEAD仍为8706dd0、已有49条工作区状态；只读复核登录注册、首页六导航及公共模块和地图机制，未写旧项目。仅复制真实存在的`public/images/training-floor.jpg`作为品牌示意图（290749字节、与源SHA256相同），不盲目下载旧外链或迁移上传运行数据。

## 实际改动

- `views/AuthView.vue`、`composables/authValidation.ts`及测试：真实用户名/密码登录和固定普通会员注册，姓名可空、手机号/Unicode字符数/UTF-8 72字节约束、密码不trim、同步防重复、离页abort、换号及晚到响应隔离。注册成功不自动登录，表单不接收角色/状态/期限。`api/auth.ts`明确白名单投影及可选signal；`session.login`返回本次明确接受的快照，取消后不接受晚到身份，旧调用兼容。
- `router`、`layouts/AppLayout.vue`及现有状态页：六模块导航和登录注册/我的入口、列表与详情路由，首页改为品牌标语，真实健康页保留`/health`；安全返回地址只允许已知内部列表/合法ID详情及本人角色入口。既有四角色入口仍为16的权威身份页，未提前实现18—20工作台。
- `types/public.ts`、`api/public.ts`、`components/public`、`views/public`：12个非论坛公共GET，标语首页、门店/动作/课程/活动列表详情、小字典、服务端分页和筛选、纯文本/缺图/空态/错误重试。门店保留停业信息，活动展示原字符串状态及日期，无报名、预约或支付假成功。
- `StoreMap`、`mapLoader`及安全`.env.example`：可选浏览器公开Key、固定提供方loader、脚本及SDK分别有界超时、失败/无配置/无坐标降级、销毁与晚到实例隔离；加载中容器可布局，未在隐藏零尺寸容器初始化。无Key不发外部地图请求；真实Key/外部服务未验收。
- `api/favorites.ts`、`FavoriteButton`：动作/课程公共详情按精确读权限并集读取本人状态、独立写码幂等PUT/DELETE，原账号/目标/权限绑定；无读取权限时不假装已知状态。个人收藏列表留18。
- `types/forum.ts`、`api/forum.ts`、`views/forum`、`components/forum`：公开摘要、正文详情、平铺评论和点赞昵称分别服务端分页；精确权限发帖/评论/任意深度回复/幂等点赞取消。所有文本插值转义，作者只由后端会话决定。没有单评论GET，不造端点；跨页父引用明确保留ID，本页可锚点定位，深层评论通过全局分页可达。
- 12个新增测试文件及受影响测试更新，当前28文件377项（原203、新增174）；新增真实路由表、认证字段投影、Unicode、异步/换号、公共API/组件、地图超时、收藏、深层评论与纯文本回归。
- `scripts/verify_step17.py`/`verify_step17_browser.mjs`：正式Alembic临时文件库、随机cost12凭据、六域各12记录、十二级跨页评论、合成本地PNG和实际表单浏览器流程；凭据仅经stdin传递，输出白名单脱敏摘要，精准关闭本次进程。
- 更新根/前端README、API/权限状态说明、功能迁移矩阵、总日志、本日志及[脱敏摘要](../checks/step17-verification.json)。

## 接口、数据与兼容性

后端仍109登记操作、正式0003，无后端/迁移/模型/依赖锁改变、无默认运行库或真实旧数据导入。内部字段和JSON契约未改，未增加旧POST切换适配层；公共GET显式不发送Bearer，写操作默认绑定当前会话，401/403和错误脱敏沿用16。原`/`工程健康入口迁至`/health`，首页现为原业务品牌入口；这是本步有意路由变化，文档与测试已同步。

注册helper仅发送用户名、密码、确认密码、手机号和可选姓名；登录仅发送用户名/密码。输入密码不做trim，登录不新增最短长度限制。跨标签事件尚未派发时，capture同步收敛换代也会阻止旧认证表单、旧收藏及论坛操作发送；实际写入前再次检查原上下文，非幂等写入不自动重放。

## 验证

沿用16锁定环境：Python3.12.10、Node24.22.3、npm11.13.0、Chrome158.0.8127.38。系统Node24.11.1/npm11.6.2不满足既有engines，未使用其安装或绕过检查；本步无安装/升级。下表npm命令在frontend执行，PATH首位为兼容Node，实际通过`node ../runtime/tools/frontend-npm/node_modules/npm/bin/npm-cli.js`调用。浏览器与组件Mock分别记载。

| 命令或操作 | 数据/环境 | 实际结果 | 证据位置 |
| --- | --- | --- | --- |
| 认证/受影响基础专项 | Vitest、VTU、实际Pinia、Mock传输 | 首轮7文件125项通过，四角色/晚到/取消/重复提交/Unicode等 | 终端 |
| 公共专项及修复后定向回归 | Mock HTTP、实际Vue组件/SDK桩 | 6文件66项通过；最终地图与收藏边界16项通过 | 并行验证记录 |
| 论坛专项 | Mock HTTP、VTU、深层父ID/纯文本/竞态 | 2文件46项通过，授权文件ESLint零警告 | 同上 |
| 完整`npm run test` | 修复认证helper投影前 | 27文件375通过，4.43秒；随后新增2项helper回归、受影响3文件29项通过 | 终端 |
| **最终`npm run test`** | 全前端、非真实SQLite/服务 | **28文件377通过、0失败**，4.49秒 | 终端及摘要 |
| 最终`npm run lint/typecheck/format:check/build` | 全前端、生产Vite | 全通过；1761模块，主JS273.31kB、主CSS368.31kB，构建309ms，无大包警告 | 同上 |
| Python Ruff/format、strict mypy、compileall；Node --check、脚本Prettier | backend cwd的锁定Python、兼容Node | 两脚本静态通过；未以根cwd误报当失败业务结果 | 并行验证记录及摘要 |
| 下列准确真实浏览器命令 | 正式Alembic临时SQLite、真实Uvicorn/Vite/Chrome，无网络Mock | **通过**：六域每域12条真实首/次页、筛选空态、详情、实际注册不自动登录/新账号及四角色实际登录/重载GETme/403、收藏取消、发帖纯文本、十二级跨页回复、点赞取消和昵称、双标签退出；pageErrors=0 | runtime脱敏摘要及入库摘要 |
| 四张截图及页面宽度 | 桌面1366×900、手机390×844 | 四图已目视检查，无横向溢出或观察到的重叠；原品牌图和导航保留 | 截图在忽略runtime/checks/step17 |

```sh
PYTHONPATH=backend /private/tmp/joyfit-step07-locked-env/bin/python scripts/verify_step17.py --node /Users/malyu/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --playwright-module /Users/malyu/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright/index.mjs --browser-executable '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' --artifacts-dir runtime/checks/step17
```

真实注册/登录使用DOM表单，`loginFormVerified/registerFormVerified=true`。地图仅实测无Key的真实零外部请求降级，SDK失败/超时为Mock；不声称外部地图联网成功。本步未重跑后端全套，因后端未改；真实服务仍使用正式模型/迁移及当前接口。步骤21全角色业务E2E尚未完成。

## 问题与处理

- 初次typecheck发现API筛选白名单的never推断、VTU `get().exists()`类型、论坛`it.each`数组展开及unused夹具变量；按真实类型/夹具修复，未放宽strict。异步validate使网络发送落在后续微任务，修正测试立即断言时序并继续断言只发送一次；失败测试清理挂载组件，不通过改业务断言迁就测试。
- 独立审阅复现capture同步换号可让旧收藏/论坛点击误发给同样有权限的新账号；增加发起generation、捕获后及真正发送前检查，并有对应回归。地图补SDK永久pending超时与初始化容器可布局回归。标题移除按UTF-16提前截断emoji的HTML maxlength，改用契约Unicode码点校验。
- 根路由专项一项误把标准URL编码后的中文query与原文本逐字相等，改为断言规范编码结果；jsdom缺scrollTo仅在路由测试桩补齐。首次全套375项通过后format检查发现论坛列表一处格式，定向Prettier后通过；最终377项和全套门禁均通过。文档收尾后前端README有一处格式差异，定向格式化并复查通过。
- 只读审阅指出Auth helper直接透传结构类型变量的额外字段；当前UI已固定字段且后端拒绝extra，不是可利用提权，但仍补显式投影和两项真实helper/Mock传输回归。
- 普通沙箱真实验收在服务/代理启动阶段失败，准确命令授权后运行；首轮浏览器并发等待器拒绝导致Node退出，给等待Promise加安全拒绝处理以保留固定失败阶段。select包裹label精确定位不稳，改源码已有ID，未放宽实际query断言。
- 深回复夹具最初使用未来秒级评论时间，真实新回复按时间排序可能入前页；改为过去1小时后全流程通过，未改业务排序。脚本最初在根cwd使用backend静态配置产生路径/导入分类误报，恢复backend cwd后通过。
- 提交前核对67文件明确清单、完整暂存差异、UTF-8/LF/链接/JSON及敏感探针，排除runtime/依赖/构建产物/凭据，核验两端锁与源品牌图哈希；`git diff --cached --check`通过后独立本地提交。

## 遗留事项与影响

18会员/教练资料、头像、收藏列表和跨午夜七天课表；19店长；20管理员；21完整业务回归；22 Windows与正式同源托管/备份恢复均未完成。真实旧数据全量导入仍被严格预检阻断；外部地图Key/服务、Windows未验。本步未重新npm audit，16/02记录的开发依赖链历史风险仍保留。未加入预约、报名、支付、签到、推送或教练专属课表。

## 回滚方式

用新revert提交撤销本步代码、文档及复制品牌资产，保留历史与运行数据。无数据库迁移，临时验收库自动清理，不删除默认运行目录或旧项目。代码回退后首页恢复16工程健康页；已注册的真实运行账号不能靠Git回退删除，须按业务停用与会话失效流程另行处理。

## 下一步

17验收独立提交后停止。下一步18：会员/教练工作台、本人资料/头像、收藏列表、所属门店与七天课表；复用本步公共详情和互动，以及16提交/上传/会话边界，补跨午夜上海业务日期刷新。
