# JoyFit 后端基础（步骤04）

当前包含应用工厂、配置、两个健康接口、SQLite持久层、正式Alembic，以及步骤04显式数据工具。数据库含旧20张业务表、sys_token_revocation和sys_data_batch，正式版本0002，版本表另计。清洁种子/严格旧导入工具已实现，登录等业务HTTP接口尚未实现；真实旧来源被严格预检阻断。

## 安装与启动

在项目根目录执行 `./scripts/Install-Dev.ps1`，或使用项目内固定的 uv 工具手动安装。以下备用命令均在 `backend` 目录执行：

```powershell
& ../runtime/tools/uv/.venv/Scripts/uv.exe sync --locked
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

将生成值仅写入本地 `backend/.env` 的 `JOYFIT_JWT_SECRET`，再从任意目录执行项目的 `scripts/Start-Backend.ps1`。此脚本在前台启动单 Uvicorn worker，Ctrl+C 停止。不要把密钥粘贴到日志、命令行参数、提交或前端环境文件。示例密钥为空，缺失、太短、明显重复或已知示例密钥会明确拒绝启动。检查无法证明任意字符串的熵，必须使用安全随机生成流程。

环境变量优先于固定定位的 `backend/.env`。开发默认绑定 `127.0.0.1:8000`，通过 `JOYFIT_HOST`/`JOYFIT_PORT` 改动。端口冲突应选择新端口，不结束无关进程。生产同源托管在步骤22实现，当前不是部署脚本。

`JOYFIT_RUNTIME_DIR` 相对路径以项目根目录为基准，默认 `runtime`，不是 cwd；显式绝对路径按配置解析，运维须确保其属于获准的私有持久目录。lifespan 只创建 data、uploads/avatar、logs、backups 目录，不创建空数据库。默认数据库位置为 `runtime/data/joyfit.db`。控制台应用日志使用 UTC，不打印配置值或磁盘路径。

## 显式迁移与数据库检查

配置好同一套本地环境后，从项目根目录显式运行迁移；脚本也支持从其他目录通过其绝对路径执行：

```powershell
./scripts/Migrate-Database.ps1
```

迁移通过 Alembic 创建或升级目标 SQLite 文件并初始化 WAL，不使用 `create_all`，不写入角色、权限、账号或演示业务种子。应用启动及健康探针不会代替迁移。目标只由 `JOYFIT_RUNTIME_DIR` / 固定定位的 `backend/.env` 决定，执行前确认使用的是预期运行目录。

以下在 `backend` 目录执行，可查看版本和检查模型差异；`check` 无差异才以 0 退出：

```powershell
& .venv/Scripts/python.exe -X utf8 -m alembic -c alembic.ini current
& .venv/Scripts/python.exe -X utf8 -m alembic -c alembic.ini check
```

每个连接启用并验证 `foreign_keys=ON`、`busy_timeout=5000`；正式迁移初始化 WAL，普通连接只核验而不修复非 WAL 数据库。驱动关闭自动 BEGIN，由 SQLAlchemy 的单一 begin 事件控制事务；默认 DEFERRED，后续受控写工作单元须在首条 SQL 之前选择 IMMEDIATE。Session 不跨请求共享，依赖关闭会回滚未提交事务，repository 不提交。

降级会删除业务结构及其中数据，只能对独立临时测试库执行隔离验收；不要在现有运行库尝试 `downgrade base`。正式运行数据的备份、恢复及版本回退流程在步骤22交付。

## 当前接口

步骤04数据工具入口为app.data_tools，PowerShell包装为scripts/Invoke-DataTool.ps1；支持init-catalog、init-demo、默认dry-run的import-legacy。种子显式读取进程环境JOYFIT_DEMO_PASSWORD，首次4角色/24权限/47授权，重跑不覆盖密码或补撤权；旧导入只写新隔离库，不执行MySQL脚本。用法、空字段策略、来源时区、旧源冲突、权限保留和资源切换边界见[数据迁移说明](../docs/数据迁移说明.md)。后端当前质量结果见[STEP_04](../docs/development/logs/STEP_04.md)。

| 接口 | 当前真实状态 |
| --- | --- |
| `GET /api/health/live` | 200，`data.status=ok`，仅证明HTTP存活 |
| `GET /api/health/ready` | 缺库、迁移或连接完整性未就绪时 503 / `notReady`；显式迁移成功且检查通过时 200 / `ready` |

两个接口使用 `code/message/data/timestamp`，timestamp 为 UTC Z。不返回数据库路径、配置或诊断细节。未知路径404、错误方法405已采用安全envelope并保留Allow；完整业务校验、异常及OpenAPI基础按步骤05扩展。当前OpenAPI只有这两个健康路由，不挂空成功业务接口。

开发优先通过Vite代理同源访问。确需跨域时，将 `JOYFIT_CORS_ORIGINS` 设置为精确来源JSON数组，例如 `["https://ui.example.invalid"]`，不带路径/尾斜线/凭据，不允许 `*`。允许方法包含PATCH、PUT、DELETE和HEAD，允许Authorization/Content-Type；默认不启用CORS。

## 固定质量命令

以下在 `backend` 目录运行；也可从任意目录运行 `scripts/Test-Backend.ps1`，该脚本遇到任一失败立即退出。

```powershell
& .venv/Scripts/python.exe -m ruff format app tests migrations run.py
& .venv/Scripts/python.exe -m ruff format --check app tests migrations run.py
& .venv/Scripts/python.exe -m ruff check app tests migrations run.py
& .venv/Scripts/python.exe -m mypy
& .venv/Scripts/python.exe -m pytest -q
```

测试显式注入合成测试密钥、独立临时运行目录和真实临时文件 SQLite；不会依赖本地 `.env`、真实账户或运行业务库。验收覆盖应用工厂/lifespan、缺库503与迁移后200、探针无建库副作用、连接 PRAGMA、正式迁移及隔离降级回升、模型约束、请求 Session 回滚、CORS PATCH、弱密钥拒绝及不同 cwd 的路径一致性。各项实际执行结果及边界以对应步骤日志为准。

## 实测依赖与依据

2026-11-27核验：Python 3.12.9、uv 0.13.10（项目内隔离工具）。本工程选择Python 3.12系列，`.python-version`记录本机实测补丁版；`pyproject.toml`的直接依赖精确固定，`uv.lock`锁定运行/开发全部传递依赖及分发哈希。`sync --locked`拒绝清单与锁不一致。不要手改lock或用未锁定的pip替换项目安装。构建后端Hatchling也固定版本。

| 依赖 | 选用版本 | 当前用途 |
| --- | --- | --- |
| FastAPI / Uvicorn | 0.165.0 / 0.54.0 | 应用工厂、ASGI服务 |
| Pydantic / pydantic-settings | 2.14.4 / 2.16.3 | schema、安全环境配置 |
| SQLAlchemy / Alembic | 2.1.9 / 1.20.1 | 已锁定；步骤03实现模型、连接与正式迁移 |
| PyJWT / BCrypt | 2.15.1 / 5.0.0 | 步骤04实测演示散列及旧$2a$原值导入校验；JWT/认证HTTP留06 |
| Pillow / python-multipart | 13.0.0 / 0.0.34 | 已锁定；真实上传留步骤09 |
| pytest / HTTPX | 9.2.0 / 0.29.0 | 工厂/HTTP测试 |
| Ruff / mypy | 0.17.6 / 2.4.1 | 格式/静态/严格类型检查 |

版本来自当日PyPI官方元数据并已实际解析安装，不声称未来持续最新。上述包的Requires-Python都接受3.12；实际测试结果见STEP_02日志。当前Starlette对TestClient使用HTTPX给出弃用提示；保留提示并记录，测试仍实际执行，后续升级测试传输需单独回归。

官方机制依据：[uv项目锁定](https://docs.astral.sh/uv/concepts/projects/sync/)、[uv固定安装](https://docs.astral.sh/uv/getting-started/installation/)、[FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/)、[Pydantic settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/)。具体包版本还可在 `https://pypi.org/pypi/<包名>/<版本>/json` 核对。
