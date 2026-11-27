# 模型层

步骤03建立正式模型、约束和索引；导入app.models注册20张业务表及sys_token_revocation，Base位于base.py。正式建表由Alembic迁移完成，模型导入和应用启动均不调用create_all。逐表字段、比例整数、时间、外键、索引和导入规则见docs/数据库设计.md。
