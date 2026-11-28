# 步骤09：真实图片上传、兼容读取与持久配额

日期时间：2026-11-28 17:51，Asia/Shanghai。
项目路径：`/Users/malyu/Downloads/PythonCode/JoyFit_FastAPI`。
当前分支：`codex/fastapi-rebuild`。
父提交：`c36f31b2648569653c666a4e37ba3eef1b4e3ea3`。

## 目标与前置状态

用户授权先完成步骤08暂存审阅与提交，再继续步骤09。已读取AGENTS、开发总日志、STEP_07/08、功能迁移矩阵、API/权限契约、架构决策及日志模板，核对仓库根目录、分支、作者及未提交改动。步骤08经独立只读审阅与完整625项回归、Ruff/mypy复核后独立本地提交；步骤09从该提交开始，未跟踪`.idea/`保留，未读取或修改。没有切换分支、重复初始化、推送或修改旧项目。

本步仅实现图片上传/读取、上传归属及配额，并接通步骤08本人头像新绑定。不实现公共六模块或前端工作台。沿用Python3.12.10与`/private/tmp/joyfit-step07-locked-env`中现有uv.lock锁定环境；不新增依赖，不改锁或默认授权。

## 实际改动

| 文件 | 实现与原因 |
| --- | --- |
| `backend/app/services/image_storage.py` | 有界读取、Pillow真实PNG/JPEG验证与重编码、元数据清理、EXIF方向归一化、透明度保留；安全兼容读取；跨进程有界锁、实际目录计量、临时文件fsync及原子发布/失败清理。 |
| `backend/app/services/uploads.py`、`app/repositories/uploads.py` | 文件锁内用独立BEGIN IMMEDIATE重验Token/账号/当前专用权限，查询持久UTC日计量、扫描真实占用，记录归属、发布并提交；结果未知时核对而不盲删或重放。本人新头像绑定复核持久上传人。 |
| `backend/app/models/uploads.py`、`models/__init__.py`、`migrations/versions/0003_uploaded_images.py` | 正式新增sys_uploaded_image及用户/UTC时间索引、类型/ID/尺寸/像素/字节/时间CHECK、用户RESTRICT外键；保留原20业务表与既有数据。 |
| `backend/app/api/uploads.py`、`schemas/uploads.py`、`core/upload_body.py`、`app/main.py` | 单文件multipart上传、线程池执行、表单临时资源关闭和磁盘错误映射；解析前有界总请求限制；规范/旧别名GET/HEAD、真实MIME/长度、nosniff、ETag/304/404；真实OpenAPI。 |
| `backend/app/core/config.py`、`backend/.env.example` | 配置化UTC日配额、目录字节/文件数量及锁等待，默认值沿用冻结契约。 |
| `backend/app/services/profile.py` | 将新头像绑定接入归属服务；原字段权限、null清空、当前已有绑定兼容和账号事务保持受测。 |
| `backend/tests/test_uploads.py`、`test_image_storage.py`、`test_upload_migrations.py`、`test_upload_transactions.py` | 新增167项真实文件SQLite、图片、磁盘、HTTP、独立进程、故障及崩溃边界验收。 |
| `backend/tests/test_app.py`、`test_authorization.py`、`test_db_migrations.py`、`test_data_batch.py` | 更新真实OpenAPI及新表/版本期望；撤除已被真实图片路由取代的GET空占位，授权测试使用真实PNG并继续检查POST受保护。 |
| `scripts/verify_step09.py` | 可复现真实Uvicorn/HTTPX、生产BCrypt cost12与完整进程重启验收；生成随机合成凭据、隔离正式迁移库，按Popen句柄及临时目录清理，仅输出脱敏摘要。 |
| `backend/README.md`、API/权限/数据库设计、功能迁移矩阵、总日志、本日志及JSON摘要 | 同步实际实现、接口/迁移、配置、验收和平台/前端限制。 |

## 接口、数据与兼容性

- `POST /api/uploads/images`只接受一个名为file的multipart文件。四角色均需有效登录和`profile:upload`；不隐含本人读取/修改权限，锁内重新检查账号启用、凭据版本、Token时效/持久吊销及当前权限。无文件、重复/额外字段400。上传只返回imageId/url/contentType/width/height/size，不自动修改头像。
- 输入文件和重编码结果均最多5,242,880字节；总请求最多再加65,536字节multipart开销，逐块有界预读，不信Content-Length。超限413；边长>4096或像素>16,000,000为400；伪造/损坏/非PNG/JPEG/动画415。真实内容决定格式，不依赖客户端MIME或扩展名；随机32位hex加.png/.jpg作为新ID。
- Pillow完整加载、验证并重新创建无原元数据的图像；清除EXIF/ICC/文本等，JPEG方向归一化，PNG透明度保留。同步解码、锁与文件操作在线程池内执行。原图不发布，未引用图片不自动删除，外链不下载。
- `GET/HEAD /uploads/avatar/{imageId}`与`/avatar/{imageId}`公开读取同一目录；兼容安全旧basename，真实解码确认PNG/JPEG后返回原字节、真实MIME/长度和nosniff。缺图/非法标识/目录/FIFO/符号链接/未知内容404，错误不泄露路径，不返回成功占位或SPA。ETag条件支持304，无body；HEAD无body。前端受控缺图占位留后续前端步骤。
- 新头像绑定须`profile:update`和本账号持久上传记录，并验证文件真实可读；他人上传/无记录新绑定403。本人已有规范绑定可兼容迁移图，缺图404；非法URL400，null清空仍可用。不新增旧POST上传适配层；原`POST /upload`迁移映射保留。
- 默认每用户UTC自然日50张成功上传，429含距次日的Retry-After。目录实际1GiB/20000文件，507；锁最多等待5秒，耗尽503。配置见.env.example。用户计量来自已提交sys_uploaded_image，删除文件或清空头像不恢复日额度；目录扫描还包括旧文件和崩溃残留，不依赖内存计数或只统计新上传。
- 文件锁位于uploads/.image-storage.lock，不在公开目录；锁后才取得独立SQLite写事务。临时文件落盘后同目录原子发布、提交元数据；普通失败回滚并清自身文件。提交结果未知先核对，无法核对保留文件并安全记录；文件发布后进程崩溃会留下无归属孤图，仍占目录配额，不能新绑定，需维护窗口核对。
- 正式0003新增基础设施表，不更改0001/0002或既有业务行。当前23张业务/安全/基础设施表、219约束、34显式索引，Alembic及SQLite内部表另计；原业务表仍20张。109个登记HTTP操作中已实现17个，其余92个待后续步骤。默认运行库未创建/迁移，旧来源未导入。

## 验证

以下python为`/private/tmp/joyfit-step07-locked-env/bin/python`，除注明外cwd为backend。全部账号/凭据为合成、临时或随机生成；未访问默认runtime或真实个人数据。完整摘要见[step09-verification.json](../checks/step09-verification.json)。

| 命令或操作 | 数据/环境 | 实际结果 | 证据位置 |
| --- | --- | --- | --- |
| `python -m pytest -q tests/test_uploads.py tests/test_image_storage.py tests/test_upload_migrations.py tests/test_upload_transactions.py` | 真实PNG/JPEG/目录，正式Alembic临时文件SQLite、生产应用TestClient、独立spawn进程 | 新增167项通过、无跳过，1项既有警告，12.09秒 | JSON摘要及本轮终端 |
| `python -m pytest -q` | 全后端及受影响授权/本人/种子/导入/迁移回归 | **792通过、0失败、0跳过**，3项既有警告，38.17秒 | 同上 |
| `python -m ruff check app tests migrations run.py ../scripts/verify_step09.py`与`ruff format --check` | 锁定Ruff0.17.6 | 静态通过，86文件格式通过 | 本轮终端 |
| `python -m mypy`及`python -m mypy ../scripts/verify_step09.py` | strict及Pydantic插件 | 后端81源文件、验收脚本1源文件通过 | 本轮终端 |
| `python -m compileall -q app tests migrations run.py` | Python3.12.10 | 通过 | 本轮终端 |
| `UV_PROJECT_ENVIRONMENT=/private/tmp/joyfit-step07-locked-env UV_CACHE_DIR=/private/tmp/joyfit-step07-uv-cache /private/tmp/joyfit-step07-review-env/bin/uv lock --check --offline --python /Library/Frameworks/Python.framework/Versions/3.12/bin/python3` | 现有精确依赖锁 | 40包核验通过，无锁改动 | 本轮终端 |
| `python scripts/verify_step09.py`（项目根） | 真Uvicorn子进程、真实本机HTTPX、正式临时Alembic库，生产BCrypt cost12，完整停止后重启 | PNG/JPEG、元数据清理、匿名401/伪图415、chunked413、双别名GET/HEAD/304/缺图404、本人/他人绑定、重启后头像/归属/日配额429和目录507通过；进程/临时数据清理 | 脱敏脚本输出及JSON摘要 |
| 独立只读审阅 | 上传锁/写事务顺序、持久归属、故障清理及提交未知结果 | 无剩余阻塞问题；存储fsync失败清理已修复并有测试 | 本轮审阅及正式测试 |
| 暂存清单、完整差异、敏感信息/产物和`git diff --cached --check` | 仅本步骤明确文件，保留.idea/ | 提交前复核 | 本轮终端 |

覆盖包括精确5MiB输入、JPEG输入小于5MiB但重编码超限、精确4096边与1600万像素、EXIF方向、初验后撤权/停用/版本/吊销、UTC半开日界、重启与删文件不恢复日额度；真实multipart spool在成功/错误/重复字段及ENOSPC/EDQUOT/EIO注入后关闭。两个独立进程分别竞争每日张数、目录字节/数量，均只有一个成功；锁等待超时后可重获。发布/响应构建/提交故障整体回滚，实际提交后抛错保留正确图片与计量；发布后强制退出的孤图被重新扫描计量。

3项警告为既有TestClient弃用提示及两项故意伪造JWT的测试夹具密钥长度提示。本步未改变依赖以消警告，未运行浏览器、真实前端或Windows。

## 问题与处理

- 首轮HTTP39通过/27失败：生成ID的扩展名未含点导致新CHECK拒绝；统一为.png/.jpg后恢复。另两项无/虚报Content-Length超限被BaseHTTPMiddleware任务组包装为500，改为解析前最多5MiB+64KiB的有界预读并回归413；没有生产库部分写入。
- 合并GET/HEAD的OpenAPI自动operationId重复，拆为独立方法注册，消除重复并保留真实二进制响应声明。输出/输入、图片专有错误及400与实际一致。
- 独立审阅发现原子替换后的目录fsync失败可能留孤图，现普通故障清自身目标，并追加真实文件fsync/目录fsync故障测试；进程硬退出的残留仍按明确恢复语义计入配额。
- 首轮完整回归791通过/1失败，原因是步骤07授权测试的图片空成功路由已被真实实现取代，旧假标识不再返回200。移除重复GET占位，使用真实PNG测试匿名200、缺图404和POST401；授权52项及完整792项重新通过，未放宽真实图片校验。
- 首次真实服务被沙箱禁止绑定本机端口；最小绑定探针确认PermissionError后，通过工具对准确验收命令授权，真实服务验收通过。该失败前后仅使用临时目录，无默认运行数据；未按端口或进程名全局结束服务。

## 遗留事项与影响

- 前端图片选择/本地预检/占位、账号/字段/表单世代与慢上传结果隔离留步骤16—20，完整浏览器流程留21。本步只验收服务端绑定授权和真实HTTP；未将前端标记完成。
- Unix文件及目录fsync已在macOS验收。Windows分支实现msvcrt跨进程锁、文件fsync与同卷原子移动，但无便携目录fsync，Windows实测及断电恢复属于后续交付验证限制。
- 崩溃孤图/临时残留没有自动删除机制；按实际占用拒绝新上传，维护窗口核对文件与数据库，不能为释放配额盲删安全计量。旧来源脏数据冲突、外部地图及完整导入仍按既有记录，不属于本步解决范围。

## 回滚方式

代码使用新的revert提交，不重置共享历史。0003降至0002会删除全部上传归属和日计量但不删除图片；禁止直接降级运行库后继续服务，否则丢失绑定授权证明和配额历史。运行数据必须先一致性备份数据库与图片，按明确版本/恢复到新位置核验及显式切换处理；不得仅回退代码或恢复.db而忽略图片/WAL。本次验收仅临时数据，无默认运行库回滚需求。

## 下一步

步骤10：六大公共内容真实查询、分页/筛选/详情。上传和静态读取已可作为图片服务前置能力；本轮按授权完成步骤09独立提交后停止，不自动开始步骤10。
