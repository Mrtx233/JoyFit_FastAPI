# 数据库层

步骤03已实现 SQLite 连接、请求级 Session、迁移入口和只读就绪检查。模型位于 `app/models`，覆盖旧20张业务表与 `sys_token_revocation`；Alembic 版本表另计，业务种子与旧数据导入在步骤04完成。

- `engine.py`：路径解析为绝对路径后使用 SQLite 文件 URI；普通连接以 `mode=rw` 打开已有文件，显式迁移才允许建库。每连接启用并核验外键及5000毫秒忙等待，迁移初始化 WAL，普通连接不自动修复日志模式。
- `session.py`：每个请求/工作单元独立 Session，不跨请求共享；关闭回滚未提交事务，repository 不自动提交。
- `migrations.py` 与 `backend/migrations`：从项目路径定位 Alembic，正式版本升级不依赖 cwd、不使用启动时 `create_all`、不混入业务种子。
- `health.py`：只检查已有数据库、必要迁移版本、表/列、连接 PRAGMA 和外键完整性；不创建、迁移或修复数据库，失败只向 HTTP 层返回未就绪。

事务只由 SQLAlchemy begin 事件控制，驱动不另行自动 BEGIN。默认读事务使用 DEFERRED；后续写服务在任何业务 SQL 前通过受控工作单元选择 IMMEDIATE，并在锁内重读授权及目标状态。不得把鉴权后已经 autobegin 的 Session 再盲目 BEGIN。

默认文件为 `Settings.database_path` 锚定的 `runtime/data/joyfit.db`。在项目根目录显式运行 `./scripts/Migrate-Database.ps1`，随后可按 `backend/README.md` 执行 Alembic current/check。缺库或必要迁移未就绪时 ready 为503，迁移且完整性检查通过后为200。隔离降级回升仅使用独立临时文件库；现有运行库不得用破坏性降级代替备份恢复。
