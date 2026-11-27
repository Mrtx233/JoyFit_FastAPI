# JoyFit 后端骨架（步骤02）

当前只有应用工厂、配置、lifespan、日志入口和两个健康接口；没有业务账号、正式数据库模型或迁移。分层目录只预留边界，不生成空壳业务类。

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

## 当前接口

| 接口 | 当前真实状态 |
| --- | --- |
| `GET /api/health/live` | 200，`data.status=ok`，仅证明HTTP存活 |
| `GET /api/health/ready` | 503，`data.status=notReady`；步骤03尚未提供必要迁移，不能假就绪 |

两个接口使用 `code/message/data/timestamp`，timestamp 为 UTC Z。不返回数据库路径、配置或诊断细节。未知路径404、错误方法405已采用安全envelope并保留Allow；完整业务校验、异常及OpenAPI基础按步骤05扩展。当前OpenAPI只有这两个健康路由，不挂空成功业务接口。

开发优先通过Vite代理同源访问。确需跨域时，将 `JOYFIT_CORS_ORIGINS` 设置为精确来源JSON数组，例如 `["https://ui.example.invalid"]`，不带路径/尾斜线/凭据，不允许 `*`。允许方法包含PATCH、PUT、DELETE和HEAD，允许Authorization/Content-Type；默认不启用CORS。

## 固定质量命令

以下在 `backend` 目录运行；也可从任意目录运行 `scripts/Test-Backend.ps1`，该脚本遇到任一失败立即退出。

```powershell
& .venv/Scripts/python.exe -m ruff format app tests run.py
& .venv/Scripts/python.exe -m ruff format --check app tests run.py
& .venv/Scripts/python.exe -m ruff check app tests run.py
& .venv/Scripts/python.exe -m mypy
& .venv/Scripts/python.exe -m pytest -q
```

测试显式注入合成测试密钥、独立临时运行目录；不会依赖本地 `.env`、真实账户或业务库。测试包括应用工厂/lifespan、503门槛、无数据库副作用、CORS PATCH、启动子进程拒绝弱密钥及三个cwd的路径一致性。

## 实测依赖与依据

2026-11-27核验：Python 3.12.9、uv 0.13.10（项目内隔离工具）。本工程选择Python 3.12系列，`.python-version`记录本机实测补丁版；`pyproject.toml`的直接依赖精确固定，`uv.lock`锁定运行/开发全部传递依赖及分发哈希。`sync --locked`拒绝清单与锁不一致。不要手改lock或用未锁定的pip替换项目安装。构建后端Hatchling也固定版本。

| 依赖 | 选用版本 | 当前用途 |
| --- | --- | --- |
| FastAPI / Uvicorn | 0.165.0 / 0.54.0 | 应用工厂、ASGI服务 |
| Pydantic / pydantic-settings | 2.14.4 / 2.16.3 | schema、安全环境配置 |
| SQLAlchemy / Alembic | 2.1.9 / 1.20.1 | 已锁定；正式持久层留步骤03 |
| PyJWT / BCrypt | 2.15.1 / 5.0.0 | 已锁定；认证及Java兼容实测留步骤06 |
| Pillow / python-multipart | 13.0.0 / 0.0.34 | 已锁定；真实上传留步骤09 |
| pytest / HTTPX | 9.2.0 / 0.29.0 | 工厂/HTTP测试 |
| Ruff / mypy | 0.17.6 / 2.4.1 | 格式/静态/严格类型检查 |

版本来自当日PyPI官方元数据并已实际解析安装，不声称未来持续最新。上述包的Requires-Python都接受3.12；实际测试结果见STEP_02日志。当前Starlette对TestClient使用HTTPX给出弃用提示；保留提示并记录，测试仍实际执行，后续升级测试传输需单独回归。

官方机制依据：[uv项目锁定](https://docs.astral.sh/uv/concepts/projects/sync/)、[uv固定安装](https://docs.astral.sh/uv/getting-started/installation/)、[FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/)、[Pydantic settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/)。具体包版本还可在 `https://pypi.org/pypi/<包名>/<版本>/json` 核对。
