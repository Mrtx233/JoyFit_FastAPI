# 步骤14：本店排课、本人课表与SQLite并发防冲突

日期时间：2026-11-29 10:31，Asia/Shanghai。
项目路径：`/Users/malyu/Downloads/PythonCode/JoyFit_FastAPI`。
当前分支：`codex/fastapi-rebuild`。
父提交：`4b5c834862e77eb70da11cce786584dba7805d56`。

## 目标与前置状态

用户授权连续完成12—15，逐步验收并独立提交，15后停止。恢复时先核对AGENTS、总日志、STEP_12/13、功能矩阵和API/权限契约及实际Git状态：12与13已提交，14已有main挂载修改及排课API/Schema/service/repository、并发测试和真实服务验收草稿。保留并审阅这些改动，补全HTTP及受影响验收；未切换分支、重做12/13、写旧项目、推送或部署。未提前编码15。

## 实际改动

- `app/api/scheduling.py`、`app/main.py`：六个普通def操作，manager角色与精确权限、本人课表独立S规则；读写Session分离、严格query/body/path。
- `schemas/scheduling.py`：显式camelCase输入/输出、上海日期窗口与五时段、只读结束/有效时长快照；PATCH合并前保留未传及null清空。
- `repositories/scheduling.py`：本店、日期、状态数据库分页及稳定排序；全局教练和本店非空教室跨午夜半开区间冲突，另检本店同课同开始。
- `services/scheduling.py`：独立IMMEDIATE事务先加锁再重验会话/角色/权限/当前本店/目标资源；新排期快照及默认120分钟，历史排期仅改教室/教练/状态保留原时长；取消不占用，恢复完整复核；真实删除。
- `tests/test_scheduling.py`、`test_scheduling_concurrency.py`：新增204项HTTP和70项真实文件库事务/双连接验收；`test_app.py`、`test_manager.py`同步真实OpenAPI登记。
- `scripts/verify_step14.py`：隔离正式Alembic文件库、随机合成cost12账号、真实Uvicorn六操作及完整进程重启。
- API/权限契约、迁移矩阵、总日志、README及本日志/脱敏摘要同步当前范围。

## 接口、数据与兼容性

GET/POST `/api/manager/store-course-schedules`，GET/PATCH/DELETE `/api/manager/store-course-schedules/{scheduleId}`，GET `/api/me/store-course-schedules`。店长只当前最新门店，无店403、跨店403、未知404；写码不附加select。本人课表仅USER/COACH加member:select，最新null无店返回空页，不扩大profile:all。列表稳定courseDate/startTime/scheduleId ASC；店长闭区间最多31天，会员最多7天，默认上海今日起7天，每次请求重新求今日。

开始只允许08/10/14/16/20整点、明确+08:00并与courseDate一致；课程及分类启用，教练为当前本店启用COACH。有效时长为课程值或默认120，服务器计算结束并存快照，允许跨日。区间[start,end)相邻可共用，取消不占用；PATCH排除自身，恢复也检查，单独改日期不平移保留时间。故障整体回滚，busy503有界，不自动重放写入。

沿用0003、23表/219约束/34显式索引，不改模型、迁移、依赖或运行库。已实现60/109登记操作；剩余49个均属步骤15管理员业务。主数据时长修改的未来正常排期整体重算及教练/课程/分类保护在步骤15实现，本步没有虚报。

## 验证

环境为`/private/tmp/joyfit-step07-locked-env/bin/python`，Python3.12.10及现有uv.lock；除真实服务外，pytest为TestClient/合成数据和正式Alembic独立临时文件SQLite，非运行库。

| 命令或操作 | 环境 | 实际结果 | 证据位置 |
| --- | --- | --- | --- |
| `python -m pytest -q tests/test_scheduling_concurrency.py tests/test_app.py` | 恢复首轮 | 82通过/1失败；唯一失败为原OpenAPI登记缺六操作，后已同步 | 终端 |
| `python -m pytest -q tests/test_scheduling.py tests/test_app.py` | 最终HTTP专项 | 217通过，1既有警告，23.33秒；新增204项 | 终端 |
| `python -m pytest -q tests/test_manager.py::test_manager_openapi_exact_operations_safe_outputs_and_real_400_contract` | 受影响登记回归 | 1通过，1.83秒 | 终端 |
| `python -m pytest -q --tb=short` | 最终完整后端 | **1979通过、0失败、0跳过**，3既有警告，167.45秒 | 终端及脱敏摘要 |
| `python -m ruff check app tests migrations run.py ../scripts/verify_step14.py`及`ruff format --check` | backend配置 | 静态通过、121文件格式通过 | 终端 |
| `python -m mypy`及脚本mypy | strict/Pydantic插件 | 116后端源文件及1脚本通过 | 终端 |
| `python -m compileall -q backend/app backend/tests backend/migrations backend/run.py` | 根目录 | 通过 | 终端 |
| `uv lock --check --offline --python /Library/Frameworks/Python.framework/Versions/3.12/bin/python3` | 原锁/原隔离cache | 40包通过，无依赖变更 | 终端 |
| `PYTHONPATH=backend python scripts/verify_step14.py` | 真实Uvicorn/HTTPX/正式文件库/进程完整重启 | 六操作、角色归属、快照、冲突取消恢复、会员过滤及持久性通过 | 脱敏摘要 |

## 问题与处理

恢复首轮test_app及后续全量test_manager的精确路径集合仍是旧阶段登记；按新增真实六操作更新。HTTP新增首轮8失败来自测试假定无ORDER BY查询返回主键序，改为集合核对后专项完整通过。第一轮全量缓存上述修改前测试，1954通过/9失败；均为测试断言，未发现部分业务写入或为过测修改业务规则。普通沙箱启动隔离真实服务失败，经准确脚本工具授权后通过。第二轮1978通过/1失败仍缓存店长旧路径集合；修正后最终完整1979通过。3项既有警告为Starlette TestClient弃用及两项故意伪造JWT密钥长度提示。

## 遗留事项与影响

本店排课及本人课表服务端已实现；前端跨午夜刷新、排期编辑及真实浏览器流程留18/19/21。未来正常排期随管理员主数据变化的保护紧接15。Windows、真实旧源脏数据导入及外部地图的既有未验证边界保留。

## 回滚方式

代码以新revert提交撤销，不重置共享历史。无本步迁移，不删除排课、人员或图片；运行数据恢复需另行一致性备份与显式恢复流程。此次测试只用临时库。

## 下一步

14验收独立提交后进入15：管理员账号/批改/停用/转店/统计、八类主数据、未来排期保护与时长原子重算；15验收提交后停止。
