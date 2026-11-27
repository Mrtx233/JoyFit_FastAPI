# 步骤 02：建立前后端工程骨架和环境配置

验收记录时间：2026-11-27 14:53:28，Asia/Shanghai。
项目路径：`D:\C_code\JoyFit_FastAPI`。
当前分支：`codex/fastapi-rebuild`。
父提交：`9ee7d385a11aa7cabe9cba65578bdcf88facde05`。

## 目标与前置状态

用户明确执行步骤02，建立可启动骨架、稳定依赖锁和安全环境配置；本轮不进入步骤03。起点工作区干净，HEAD为步骤01契约提交。已复核AGENTS、总日志、最近两步日志、迁移矩阵、API/权限/架构契约和附件步骤02详细要求。旧项目只读，不复制数据、图片或旧密钥；不推送、不部署。

本机实际版本为 Python 3.12.9、Node v24.16.0、npm 11.13.0、Git 2.54.0.windows.1、PowerShell 7.6.9。PATH没有uv，故在忽略的 `runtime/tools/uv/.venv` 隔离安装固定uv 0.13.10，不修改全局Git信任或身份。选择Python 3.12系列，直接依赖的Requires-Python均兼容本机；前端所选Vite 8.4.0要求Node ^20.19.0或>=22.12.0，本机满足。选TypeScript 6.0.3以符合typescript-eslint的<6.1.0范围，没有盲选查询时主版本更高的TypeScript。依赖来源为PyPI/npm官方元数据，版本及理由详见两端README。

## 实际改动

| 位置 | 实际内容 |
| --- | --- |
| `backend/pyproject.toml`、`.python-version`、`uv.lock` | 精确直接依赖、运行/开发传递锁及分发哈希、固定构建后端、Python系列与实测补丁版；uv解析40个包含项目自身 |
| `backend/app/main.py`、`__main__.py`、`backend/run.py` | 可注入配置的应用工厂、lifespan、复用的安全启动入口；导入不启动服务或创建数据库 |
| `backend/app/core/` | 根目录/固定dotenv定位、SecretStr及弱密钥拒绝、显式CORS来源/端口校验、UTC控制台日志、runtime目录创建 |
| `backend/app/api/health.py`、`schemas/health.py` | live200、ready503/notReady及envelope；不伪造正式迁移 |
| `backend/app/db`、`models`、`repositories`、`services` | 只建立分层边界说明，无空壳业务类或假成功业务路由 |
| `backend/tests/` | 29项工厂、lifespan、配置、子进程启动拒绝/脱敏、CORS PATCH和多cwd路径测试 |
| `frontend/` | Vue3/TS/Vite/Router/Pinia/Element Plus/Axios；明确标记步骤02的真实健康页面、唯一package-lock及10项Mock/组件测试 |
| 两端 `.env.example`、README | 安全示例、版本/质量命令、默认端口与可配置代理、审计遗留及阶段限制 |
| `scripts/Install-Dev.ps1` | 项目内uv和npm ci锁定安装；缓存定位runtime并恢复调用方环境 |
| `scripts/Start-Backend.ps1`、`Start-Frontend.ps1` | 从脚本位置解析项目根的前台开发启动，Ctrl+C停止，不冒充生产后台交付 |
| `scripts/Test-Backend.ps1`、`Test-Step02.ps1` | 固定后端门禁、真实HTTP/三代理/异地cwd验收；按PID、创建时间、可执行文件、命令和监听归属核验本次服务 |
| `tests/e2e/README.md` | 当前骨架浏览器证据和后续完整业务E2E的区别 |
| `docs/development/checks/step02-verification.json` | 从本轮真实服务/浏览器/审计报告摘取的脱敏摘要，含两份锁的SHA-256；不含PID、私有路径或密钥 |
| 根README、迁移矩阵、开发总日志及本日志 | 当前实际阶段、安装启动入口、证据和下一步 |

## 接口、数据与兼容性

- `GET /api/health/live`为200、`data.status=ok`；`GET /api/health/ready`为503、`data.status=notReady`。均符合`code/message/data/timestamp`，时间UTC Z，无绝对路径/配置泄露。ready本步以正式迁移尚不存在为明确门槛，未执行SELECT 1或create_all伪就绪。
- 仅两个健康路由进入OpenAPI。未知路径404、错误方法405已采用安全envelope并保留Allow；骨架输入异常使用400。完整业务校验、异常和OpenAPI公共基础留步骤05，不挂空业务端点。
- 后端默认127.0.0.1:8000、前端默认127.0.0.1:5173；端口及开发代理可配置。Axios默认同源/api，生产包未包含开发后端主机；Vite覆盖/api、/avatar、/uploads/avatar。图片尚未实现，但缺失别名请求正确代理为404，不被SPA回退吞掉。
- `.env`固定定位backend目录，runtime相对路径固定以项目根解析。lifespan只建data、uploads/avatar、logs、backups目录，不生成joyfit.db。运行数据、依赖、工具、日志、截图及本地配置均被忽略。
- 生产无JWT默认密钥；缺失、短串、常见占位值、重复长串会拒绝正常启动。测试显式注入合成夹具，隔离JOYFIT环境及dotenv，不提供可登录账号。实际密钥必须由至少32安全随机字节生成；校验不能证明任意长字符串的熵。
- 没有执行正式SQLite迁移、导入旧SQL/CSV/图片或认证。109个新版端点中仅两个健康端点有本阶段实现，其他107个及全部业务域仍未实现；旧106映射的业务状态未被提前改成完成。

## 验证

以下都是本轮实际执行结果。最终锁定重装后再次执行门禁；不是沿用旧项目测试或步骤01静态报告。

| 实际命令或操作 | 数据/环境 | 实际结果 | 证据 |
| --- | --- | --- | --- |
| Python/Node/npm/Git/PowerShell/uv版本命令；PyPI和npm元数据查询 | 本机及官方包元数据 | 版本如上；选中依赖安装解析成功 | 两端README、两份锁、终端 |
| `uv lock`、`uv sync --locked`、`uv lock --check --project .../backend` | 项目隔离虚拟环境，PyPI分发及哈希 | 40包解析/安装成功；锁与清单一致 | `backend/uv.lock`、终端 |
| 从`D:\C_code`执行绝对路径`Install-Dev.ps1` | 异地cwd，项目内缓存/venv | 后端重建并按锁安装；npm ci安装272包、审计273包，命令退出0 | 脚本、终端；未将安装成功等同于无审计风险 |
| `scripts/Test-Backend.ps1` | pytest TestClient+显式测试配置/临时目录及独立启动子进程，无业务SQLite | Ruff格式19文件通过；lint通过；mypy严格检查15源文件通过；pytest **29通过、0失败** | 后端测试、脱敏摘要 |
| 后端三cwd子进程、缺/弱密钥和畸形CORS子进程 | 根、backend、临时目录；候选值只用于测试 | 路径完全一致；异常启动退出2，无密钥/候选值回显，无lifespan副作用 | `test_config.py` |
| `npm --prefix frontend run format:check/lint/typecheck/test/build` | 锁定重装后的前端；HTTP Mock/Vue Test Utils单独标记 | 全退出0；**2文件10测试通过**；构建1676模块，JS217.38kB、CSS364.90kB，无大包警告 | 前端测试、终端及摘要 |
| 从异地cwd执行`Test-Step02.ps1 -KeepRunning` | 真实Uvicorn与Vite；独立18000/15173端口，cwd含中文与空格 | 直连/代理live200、ready503；三前缀缺失资源404；相对runtime无漂移，无数据库文件 | 忽略的`runtime/step02-smoke/20261127T0644479769755Z/`及摘要 |
| 预装Playwright 1.62.1驱动Chrome 158.0.8127.88无头浏览器 | 真实前端到真实后端，**无HTTP Mock/网络拦截** | 页面显示200/ok、503/notReady和未实现业务说明；刷新增加两次真实健康请求；0 pageerror；1366×960及390×844截图检查、手机无横向溢出 | 同次runtime的`browser.json`和两张PNG；入库摘要 |
| 浏览器验收后按PID/创建时间/executable/命令核对并逐一停止 | 本次launcher/监听子链与Vite | 本次进程停止，18000/15173无监听 | 终端及摘要 |
| 锁定重装后执行默认`Test-Step02.ps1`，不保留服务 | 另一批真实服务、异地cwd | 再次通过全部HTTP/路径断言；finally自动清理，端口关闭 | 忽略的`runtime/step02-smoke/20261127T0651033000064Z/`、终端 |
| `npm audit --json`及`npm audit --omit=dev --json` | 当前锁，分别完整/生产依赖 | 完整审计退出1：**5 moderate、0 high/critical**；生产审计退出0：**0漏洞** | 前端README、摘要；原始JSON在runtime/checks忽略目录 |
| `scripts/Test-Step00.ps1`及所有PS脚本Parser.ParseFile | 工程治理与脚本静态语法 | 10基础文件UTF8/LF、42忽略+18保留探针通过；6个PS脚本解析0错误 | 原核验脚本、终端 |
| 全部Git可见文本/JSON/Markdown及两份锁交叉检查 | 当前76文件，含本步工程与历史治理文档 | UTF8无BOM/LF/末换行、JSON、相对链接通过；40个后端锁包/299项前端跨平台锁登记、直接依赖/来源/哈希一致；仅一份npm锁；生产资源开发主机扫描通过 | 终端、脱敏摘要锁哈希 |
| 旧库`git --no-optional-locks ... rev-parse HEAD/status --short` | 旧项目只读 | 源HEAD仍为`8706dd000d746414b1ecb05ebcc77cb9d6e3acce`，无tracked改动、原3个未跟踪设计参考保留 | 终端；未修改旧库 |

## 问题与处理

1. 普通沙箱仍存在`setup refresh had errors`环境故障，按工具的准确路径受控执行流程继续；没有扩大项目写入范围或修改全局Git设置。桌面浏览器工具初始化也报同类错误，未产生浏览器通过证据；改用预装Playwright驱动真实Chrome完成上述独立验收。
2. uv不在PATH，以项目内隔离工具固定0.13.10；初次默认缓存跨盘导致hardlink回退copy提示，安装脚本改用项目内缓存和明确copy模式。没有以安装失败或警告冒充成功。
3. 首轮后端Ruff指出格式与旧泛型写法，修正为Python3.12类型参数语法并回归。独立审阅后补充CORS端口/hostname/空白、SettingsError脱敏、pytest环境隔离测试，22项增加至29项。
4. 前端首轮1项测试在mounted后立刻断言DOM禁用状态，未等待Vue更新；加入nextTick后10项全过，未修改产品行为来迎合测试。
5. 独立审阅指出异常清理不能被单个PID失败中断；已逐条收集错误继续清理，并增加创建时间/executable和监听祖先链。实测兼容Windows venv launcher子进程，默认清理与浏览器后的人工精确清理均通过。
6. PowerShell会自动把ISO JSON日期转DateTime，健康冒烟使用原始JSON检查Z格式，避免对DateTime误调用字符串方法。一次临时摘要脚本换行转义导致Python语法失败，读取确认目标不存在后修正生成，未部分覆盖工程文件。

## 遗留事项与影响

- **真实审计遗留**：5项moderate均在Vue Test Utils的开发测试链，涉及glob/minimatch两条公告。当前上游semver范围没有安全修复，跨主版本force/override可能破坏工具链，本步未这样处理；具体链、公告和修复版本见`frontend/README.md`。生产审计0不代表开发风险消失；后续兼容升级后应重新审计和回归。此项已公开记录，不把完整audit写为通过。
- Starlette对TestClient使用HTTPX给出1条弃用警告，未屏蔽；29项测试仍实际通过。后续升级传输时需独立回归。
- ready503是本阶段预期，不是已完成数据库检查；步骤03须用正式数据库及必要迁移版本判断替换该明确阶段门槛。模型、约束/PRAGMA/事务、种子导入、认证权限、上传、所有业务、外部地图、完整业务E2E和生产部署均未在本步验收。
- 本步只提供前台开发入口与隔离HTTP冒烟。生产同源SPA托管、完整后台进程交付、备份恢复在步骤22。旧数据脏数据/缺图风险仍按步骤01记录，未被静默清洗。

## 回滚方式

本步为工程、锁、测试和文档，没有正式数据库或旧数据变更。若需撤销，审阅本提交后新建`git revert <实际步骤02提交>`；运行目录仍是本地忽略状态，代码回退不等于删除或恢复运行数据。先按明确PID/创建时间/executable/命令身份停止本项目服务，不按进程名或端口全局终止，不删除旧项目、不reset历史。

## 下一步

步骤03：建立SQLite正式21张业务/会话表模型、约束与索引、连接策略和Alembic迁移；在真实临时文件库验收后升级ready逻辑。当前没有迁移可执行，不提前create_all。本轮完成中文本地提交后停止，不进入03。
