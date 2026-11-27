# 数据库层

SQLite 模型、连接策略、请求级 Session 和 Alembic 在步骤03实现。步骤02不会创建数据库或业务表，ready 返回503。数据库最终位置由 Settings.database_path 锚定 runtime/data/joyfit.db。
