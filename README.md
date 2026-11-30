# JoyFit · Vue + FastAPI + SQLite 重构

本仓库用于逐步重构 JoyFit。当前完成步骤 **18：会员/教练工作台、个人资料及七天课表**。109个登记后端操作、公共六模块、认证/论坛和会员/教练个人业务已接通；最终461项前端门禁、受影响后端584项及步骤18真实浏览器流程通过。店长、管理员工作台与完整回归继续按19—21逐步验收提交。三种真实旧来源完整dry-run仍被脏数据阻断，未全量导入运行库。

## 路径与工作方式

- 新项目：`D:\C_code\JoyFit_FastAPI`。
- 旧项目：`D:\C_code\JoyFit_ml`，只读。
- 初始分支：`codex/fastapi-rebuild`；后续继续已有分支和历史。
- 按 00—22 顺序推进，每步实现、验收、写中文日志、独立本地提交；默认一轮一步。
- 执行前阅读 [AGENTS.md](AGENTS.md)，检查日志、当前分支及工作区；本地提交不自动推送或部署。

## 技术与范围

已建立 Vue 3 + TypeScript + Vite + Vue Router + Pinia + Element Plus + Axios 前端，以及 FastAPI + Pydantic 2 后端骨架。SQLAlchemy 2、Alembic、SQLite已覆盖20张业务表及会话吊销/数据批次/上传归属三张安全基础设施表，正式版本0003，版本表另计；设计与字段映射见[数据库设计](docs/数据库设计.md)。依赖说明见 [后端](backend/README.md) 与 [前端](frontend/README.md)，直接及传递依赖分别通过 `backend/uv.lock` 和唯一的 `frontend/package-lock.json` 固定。

第一版覆盖游客六大模块、四角色入口、资料和头像、收藏、论坛、店长本店业务及排课、管理员账号和八类主数据。单角色编号固定为管理员 1、店长 2、会员 3、教练 4。活动报名、课程预约、支付、签到、消息推送和教练专属课表不在第一版。

## 当前文件

| 位置 | 用途 |
| --- | --- |
| [AGENTS.md](AGENTS.md) | 路径、技术栈、安全/数据规则与逐步交付约定 |
| [.gitignore](.gitignore) | 排除本地秘密、运行数据、依赖及构建/测试产物 |
| [.editorconfig](.editorconfig) | UTF-8、换行和缩进规范 |
| [.gitattributes](.gitattributes) | 固定文本 LF 检出规则，避免本机 autocrlf 覆盖工程规范 |
| [旧项目阅读与迁移基线](docs/旧项目阅读与迁移基线.md) | 源提交、真实业务、20表/20 Mapper、SQL/CSV/图片和测试证据边界 |
| [功能迁移矩阵](docs/功能迁移矩阵.md) | 106个旧HTTP映射及页面、关键修复、数据域的逐项迁移去向 |
| [API契约](docs/API_CONTRACT.md) | 新方法/路径、字段、分页、可空规则、合成请求/响应示例 |
| [权限矩阵](docs/权限矩阵.md) | 固定四角色、24权限、逐方法/对象归属及本人授权并集 |
| [架构决策](docs/架构决策.md) | SQLite事务、日期、会话、数值、图片、迁移及验证策略 |
| [契约核对资料](docs/contracts/) | 旧/新端点JSON、可组合合成示例和静态验收报告 |
| [开发总日志](docs/development/开发总日志.md) | 各步实际状态与验收入口 |
| [步骤 00 日志](docs/development/logs/STEP_00.md) | 仓库初始化顺序、实际检查与问题处理 |
| [步骤 01 日志](docs/development/logs/STEP_01.md) | 当前源码复核、契约差异、静态验收和未验证范围 |
| [步骤 02 日志](docs/development/logs/STEP_02.md) | 实际依赖、骨架、安全配置及真实服务/前端验收 |
| [步骤 03 日志](docs/development/logs/STEP_03.md) | SQLite模型、约束、索引、正式迁移与真实文件库验收 |
| [步骤 04 日志](docs/development/logs/STEP_04.md) / [数据迁移说明](docs/数据迁移说明.md) | 环境口令种子、严格SQL/CSV预检、隔离导入及真实旧数据阻断 |
| [数据工具](scripts/Invoke-DataTool.ps1) | init-catalog、init-demo、默认dry-run的import-legacy |
| [数据库设计](docs/数据库设计.md) | 旧字段映射、精度/时区策略、约束索引及迁移注意事项 |
| [后端](backend/) / [前端](frontend/) | 109个后端操作、前端权威会话与路由基础；业务页面和完整浏览器流程仍按阶段交付 |
| [步骤16日志](docs/development/logs/STEP_16.md) | 路由/请求/会话竞态与通用组件、真实浏览器模块级联调 |
| [步骤17日志](docs/development/logs/STEP_17.md) | 公共六模块、实际登录注册、地图降级、收藏和论坛的真实浏览器验收 |
| [开发安装](scripts/Install-Dev.ps1) | 项目内uv与前后端锁定安装 |
| [后端检查](scripts/Test-Backend.ps1) / [真实服务冒烟](scripts/Test-Step02.ps1) | 格式/静态/类型/测试，以及独立端口和异地cwd的真实HTTP验证 |
| [后续日志模板](docs/development/日志模板.md) | 后续每步必须填写的日志字段 |
| [步骤 00 核验脚本](scripts/Test-Step00.ps1) | 只读检查独立仓库、UTF-8/LF 和忽略/保留边界 |

## 开发安装和启动

步骤02于2026-11-27实测环境为Windows、PowerShell 7.6.9、Python 3.12.9、Node 24.16.0、npm 11.13.0、Git 2.54.0.windows.1、uv 0.13.10。选择Python 3.12系列和满足所选Vite要求的Node 24；不要仅凭系统自带版本跳过兼容性检查。

在项目根目录执行（脚本也支持从其他cwd用绝对路径执行）：

```powershell
./scripts/Install-Dev.ps1
Copy-Item backend/.env.example backend/.env
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

将生成值仅填入本地 `backend/.env` 的 `JOYFIT_JWT_SECRET`，不提交、不放前端、不打印到项目日志。缺失/弱密钥会明确拒绝启动。前端 `.env.example` 含可选配置，默认无需复制即可用同源代理。

配置好环境后，显式建立数据库结构：

~~~powershell
./scripts/Migrate-Database.ps1
~~~

迁移目标由固定定位的 `backend/.env` 或 `JOYFIT_RUNTIME_DIR` 决定，相对运行路径以项目根为基准。命令只执行 Alembic 升级，不生成演示账号或导入旧数据；重复执行不会重建已迁移结构。步骤04另提供显式数据工具：先按[数据迁移说明](docs/数据迁移说明.md)从本地环境提供演示密码，再运行init-demo；默认不写运行库。应用启动及健康探针均不执行迁移。

分别在两个PowerShell终端前台启动：

```powershell
./scripts/Start-Backend.ps1
./scripts/Start-Frontend.ps1
```

默认访问 `http://127.0.0.1:5173` 浏览公共首页，`/login`与`/register`提供认证表单，`/health`保留服务检查；后端默认8000。健康页面从真实 `/api/health/live` 和 `/api/health/ready` 读取结果：live为HTTP 200/ok；数据库未迁移或核验失败时ready为HTTP 503/notReady，正式迁移及完整性核验通过后为HTTP 200/ready。Ctrl+C停止各自服务。端口可分别通过后端 `JOYFIT_PORT`、前端 `JOYFIT_FRONTEND_PORT` 修改；代理目标使用前端服务端变量 `JOYFIT_BACKEND_PROXY_TARGET`。生产客户端保持同源相对路径，没有硬编码开发主机。

默认运行目录为根 `runtime/`，从代码位置定位，不随cwd漂移；应用启动只创建目录，数据库仅由显式迁移创建。`.env`、依赖、数据库、日志、上传及构建产物均不提交。正式同源托管和后台运维交付在步骤22。

## 当前验收和复核

步骤 00 验收独立仓库、Git 先于文件创建、忽略/保留及UTF-8/LF规则。步骤 01 只读复核旧提交 `8706dd000d746414b1ecb05ebcc77cb9d6e3acce` 的源码和数据资产，核对106个旧HTTP映射及109个新版待实现端点、24权限和全量迁移去向。合成示例和旧测试声明数量均不是运行通过证明。

步骤17当前验收：前端28文件377项、lint/typecheck/format/build及验收脚本静态通过；正式Alembic临时SQLite、真实Uvicorn/Vite/Chrome无Mock验证六模块分页筛选、实际注册/四角色登录、收藏、深层论坛互动和双标签退出，pageErrors=0。地图仅验证无Key降级及Mock失败/超时，外部服务未验证；详见[STEP_17](docs/development/logs/STEP_17.md)。

以下为步骤04的历史验收：当时已建立四类演示账号，7个散列通过真实BCrypt校验，尚未实现登录HTTP或完整业务流程。后端386通过、1跳过（Windows无创建符号链接权限）、1项HTTPX弃用提示；前端10测试及格式/静态/类型/构建通过。三种旧来源完整dry-run均严格拒绝：重复手机号、base-full/CSV论坛作者孤儿、计数不一致及10条课程难度4。旧数据未导入运行库，CSV不当作完整快照；未运行旧应用/旧测试或外部地图。命令、清洁demo与安全边界见[STEP_04](docs/development/logs/STEP_04.md)。

可在 PowerShell 7 中复核工程基线（无需安装前后端依赖）：

```powershell
& 'D:\C_code\JoyFit_FastAPI\scripts\Test-Step00.ps1'
```

脚本按自身位置解析项目根目录，支持从其他工作目录执行；仅检测虚拟路径字符串，不创建 `.env`、数据库或其他敏感运行文件。

安装后执行本步质量检查与真实HTTP冒烟：

```powershell
./scripts/Test-Backend.ps1
npm --prefix frontend run format:check
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend test
npm --prefix frontend run build
./scripts/Test-Step02.ps1
```

HTTP冒烟默认独立端口18000/15173，从带中文和空格的异地cwd启动真实Uvicorn与Vite，检查健康、三代理前缀404和无数据库副作用；正常/异常均按PID与项目命令身份核实后清理本次服务。`-KeepRunning`仅供本次浏览器联调，报告位于忽略的runtime目录，联调结束必须按报告逐一核对PID/identity后停止。脚本不自动结束已占用端口的进程。浏览器与Mock组件测试证据分别记录，不把HTTP请求冒充浏览器验收。

## 下一步

步骤19：店长本店信息、人员、会员期限及排课工作台；随后20管理员与21完整回归，逐步独立验收提交。旧源冲突继续严格处理，不自动演示清洗或补回撤权。
