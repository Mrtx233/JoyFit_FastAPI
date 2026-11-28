# 步骤10：六大公共模块真实查询

日期时间：2026-11-28 23:00，Asia/Shanghai。
项目路径：`/Users/malyu/Downloads/PythonCode/JoyFit_FastAPI`。
当前分支：`codex/fastapi-rebuild`。
父提交：`38622fed192fa4c95fb554341ea19b131576e132`。

## 目标与前置状态

用户指定步骤10，本步只实现标语、门店、动作、课程、论坛和活动六类公共查询，验收后独立本地中文提交并停止。已核对仓库根目录、当前分支、最近提交及工作区，读取AGENTS、总日志、STEP_08/09、功能迁移矩阵、API/权限契约及日志模板。开始时步骤09已提交，已跟踪文件干净；未跟踪`.idea/`保留，未读取、修改或暂存。没有切换分支、重复初始化、推送或修改旧项目。

复用`/private/tmp/joyfit-step07-locked-env`及现有uv.lock，Python3.12.10、FastAPI0.165.0、Pydantic2.14.4、SQLAlchemy2.1.9。本步未修改依赖、锁、模型、迁移或默认运行数据库。

## 实际改动

| 文件 | 实现与原因 |
| --- | --- |
| `backend/app/api/index.py`、`app/main.py` | 注册16个真实公共GET，数据库路由使用普通def和请求级Session；明确输入/输出、重复query拒绝、详情404和统一400 OpenAPI。 |
| `backend/app/schemas/public_content.py`、`public_forum.py` | 分离公共安全读取Schema；显式camelCase、JSON数字坐标、严格十进制分页/ID/筛选参数，拒绝额外字段。论坛摘要、正文、评论和点赞分别定义。 |
| `backend/app/repositories/pagination.py`、`public_content.py` | SQL计数与LIMIT/OFFSET、固定稳定排序、超大越界页提前返回；门店JOIN权威省名，动作字面关键字匹配，课程及分类双启用筛选。 |
| `backend/app/repositories/public_forum.py` | 只投影公开列，SQL截取200字符摘要，真实昵称、隐藏帖子隔离、平铺评论/点赞分页；无账号/档案实体加载、无N+1。 |
| `backend/app/services/public_content.py`、`public_forum.py` | Schema安全输出、真实详情404；论坛父帖可见性和子列表计数/记录使用同一请求事务快照；不提交只读事务。 |
| `backend/tests/test_public_content.py`、`test_public_forum.py` | 新增225项公共主数据及65项论坛测试；正式Alembic临时文件库、分页/筛选/可见性/安全字段、独立连接一致性和数据库无写入验收。 |
| `backend/tests/test_app.py`、`test_authorization.py` | 更新实际OpenAPI操作清单；移除被真实门店读取取代的假GET占位，继续以真实门店200/缺失404和静态export401、写请求401验收默认守卫。 |
| `scripts/verify_step10.py` | 可复现真实Uvicorn/HTTPX验收；独立正式Alembic临时文件库、生产BCrypt cost12合成种子、随机凭据；安全摘要输出及按Popen句柄清理自身进程。 |
| 后端README、API/权限契约、功能迁移矩阵、总日志、本日志和JSON摘要 | 回填实际接口、迁移映射、验证及前端/平台限制，未将计划标为完成。 |

## 接口、数据与兼容性

- 新增16个`GET /api/index`操作：标语；省份；门店列表/详情；动作分类、动作列表/详情；课程分类、课程列表/详情；活动列表/详情；帖子摘要/详情、评论页、点赞页。三个小字典保留数组，其余八类增长列表使用数据库分页。API契约路径不变，没有新增旧前端适配层。
- 公共GET不读取会话，不因过期或畸形Authorization变为401；公开范围仍受逐方法/匹配路由模板白名单限制，不能按index前缀放行写操作。输出统一envelope，分页为records/total/totalPages/page/size，page>=1、size为1—200。
- 路径/筛选ID为1至SQLite有符号64位上限；page允许合法超大正整数，越界先按total返回空records，避免OFFSET溢出。数字仅接受ASCII十进制整数，难度1—3、门店类型1—2；重复/额外query与非法数字400。字典及详情不接受query。
- 标语只读status=1；省份/动作分类真实数组按ID排序，动作无status筛选。门店保留停业状态，权威省名来自Province JOIN，不回传人员隐私；坐标按契约输出JSON数字。动作按分类/难度及trim后1—64字符keyword筛选，对名称和器械作绑定参数的LIKE字面匹配，转义百分号、下划线和转义符；ASCII不区分大小写，不声称Unicode排序等价。
- 课程及所属分类都启用才可见，列表和详情口径相同；隐藏/不存在详情404。活动按createdAt DESC,eventId DESC展示，文字状态包括往期/取消；没有报名或假成功接口。其他主数据列表按ID ASC稳定排序。
- 论坛只读status=1帖子；列表excerpt为正文前200个Unicode字符，不携带完整content或无界评论/点赞。详情、评论、点赞分别读取；评论createdAt ASC,commentId ASC，点赞likeId ASC。评论任意深度平铺parentId，父项隐藏或不在本页不丢弃有效子孙；隐藏或缺失父帖的详情/评论/点赞统一404。
- 论坛只投影昵称等公开字段，昵称用账号realName，空时回退username；停用账号的历史内容仍按资源状态展示，不暴露手机号、密码散列、凭据版本或整份档案。帖子可见性、分页总量和记录在同一请求Session快照读取，无写入/commit。
- 正式数据库仍为0003，23张业务/安全/基础设施表、219约束、34显式索引；无本步迁移。109个登记HTTP操作中已实现33个，剩余76个。默认runtime数据库未创建/修改，旧来源未导入。

## 验证

以下python为`/private/tmp/joyfit-step07-locked-env/bin/python`，除注明外cwd为backend。测试均使用合成数据、临时正式Alembic文件SQLite或明确的单元边界；无真实凭据/个人资料。摘要见[step10-verification.json](../checks/step10-verification.json)。

| 命令或操作 | 数据/环境 | 实际结果 | 证据位置 |
| --- | --- | --- | --- |
| `python -m pytest -q tests/test_public_content.py` | 正式临时文件库+生产TestClient，实际SQL分页/数据无变化检查 | **225通过**，1项既有警告，13.56秒 | 本轮终端及JSON摘要 |
| `python -m pytest -q tests/test_public_forum.py` | 正式临时文件库+安全投影，独立连接WAL写入竞争、查询/commit计数 | **65通过**，1项既有警告，5.28秒 | 同上 |
| `python -m pytest -q tests/test_authorization.py` | 真实门店读取与既有默认守卫全部边界 | **52通过**，1项既有警告，5.43秒 | 同上 |
| `python -m pytest -q` | 全后端及认证/本人/图片/迁移/数据工具回归 | **1082通过、0失败、0跳过**，3项既有警告，61.59秒 | 同上 |
| `python -m ruff check app tests migrations run.py ../scripts/verify_step10.py`及`ruff format --check` | 现有锁定环境 | lint通过，96文件格式通过 | 本轮终端 |
| `python -m mypy`与`python -m mypy ../scripts/verify_step10.py` | strict/Pydantic插件 | 后端91源文件、脚本1源文件通过 | 本轮终端 |
| `python -m compileall -q app tests migrations run.py` | Python3.12.10 | 通过 | 本轮终端 |
| `UV_PROJECT_ENVIRONMENT=/private/tmp/joyfit-step07-locked-env UV_CACHE_DIR=/private/tmp/joyfit-step07-uv-cache /private/tmp/joyfit-step07-review-env/bin/uv lock --check --offline --python /Library/Frameworks/Python.framework/Versions/3.12/bin/python3` | 原依赖锁，无网络安装 | 40包核验通过，无锁改动 | 本轮终端 |
| `python scripts/verify_step10.py`（项目根） | 真Uvicorn/本机HTTPX、临时正式Alembic SQLite、随机合成账号及BCrypt cost12 | 16个公共GET匿名/过期/畸形Token；八类分页、组合筛选/字面搜索、停业门店、隐藏课程/帖子404、五层评论跨页、安全字段、非法参数400全部通过；自身进程及临时数据清理 | 脱敏脚本输出及JSON摘要 |
| 独立只读审阅与355项相关测试复跑 | 契约/公开数据/SQL快照与授权边界 | 无剩余阻塞问题，指定Ruff/mypy通过，未改实现 | 本轮审阅记录 |
| 暂存清单/完整差异/敏感信息及产物检查、`git diff --cached --check` | 本步骤明确文件，保留.idea/ | 21文件审阅通过；UTF-8/LF、链接、JSON数量、敏感模式/产物与暂存check通过 | 本轮终端 |

3项警告是既有TestClient弃用提示及两项故意伪造JWT夹具触发的密钥长度提示。未用改依赖方式隐藏警告，未运行前端测试、浏览器或Windows。

## 问题与处理

- 首轮公共内容测试221项中174通过/47失败：四类通用分页在运行时残留Page的TypeVar，Pydantic响应再校验时丢失具体alias，导致HTTP500。服务改为运行时绑定实际Schema的Page；补全详情404 OpenAPI声明，扩充后225项及完整1082项通过，没有削弱断言。
- SQLAlchemy2.1变长泛型最初按tuple包裹标注，strict mypy报21项；改为Select/Row的正确变长参数及Sequence类型，后端91文件严格检查通过。
- 既有授权测试门店假GET会遮挡本步真实路由，已移除重复占位；测试静态export仍优先匹配并检查其不被动态白名单误放行。真实门店200/缺失404、POST401及授权52项全部通过。
- 普通沙箱拒绝本机端口绑定，首次真实服务运行未启动；通过工具对准确隔离验收命令授权后成功。没有访问默认runtime或结束无关进程。

## 遗留事项与影响

- 收藏写入/有界本人状态留步骤11，论坛发帖/评论/点赞及计数同事务留12；本步只读现有计数，没有伪造写入或修复运行数据。
- 公共六模块前端、地图失败降级、缺图占位和任意深层评论展示留步骤17；真实浏览器完整联调留21。真实HTTP不能替代浏览器或外部高德服务成功证据。
- 本机macOS、Python3.12.10验证不代表Windows交付验收；无新平台依赖。既有真实旧源脏数据阻断不因本步读取完成而消失。

## 回滚方式

代码使用新的revert提交，不重置历史。本步没有数据库迁移或运行数据写入，回滚不需要降级0003或删除图片/数据库；保留既有数据及步骤09持久归属配额。默认运行库未使用，临时验收库由测试/脚本清理。

## 下一步

步骤11：实现动作/课程收藏幂等操作，继续按精确功能权限及可信本人身份检查，并在独立写事务中复核。步骤10独立提交后停止，本轮不自动开始步骤11。
