# JoyFit 新接口契约（步骤 01 冻结版）

编制：2026-11-27（Asia/Shanghai）。旧源码基线：`D:\C_code\JoyFit_ml`，提交 `8706dd000d746414b1ecb05ebcc77cb9d6e3acce`。本文件定义新接口唯一规范；契约本身不代表已实现或已通过验收。步骤15完成109/109个登记HTTP操作，实际验收范围见[STEP_15](development/logs/STEP_15.md)；步骤16接通前端权威会话/请求和受限路由基础，见[STEP_16](development/logs/STEP_16.md)；步骤17完成公共六模块、实际登录注册/收藏/论坛和地图降级，见[STEP_17](development/logs/STEP_17.md)，角色工作台仍留18—20。权限码及角色默认授予见同目录权限契约，架构/数据实现见架构文档。后续改变须同步功能迁移矩阵、逐端点映射和当步日志，不能通过旧页面需求默改。

## 1. 事实来源与边界

本契约根据旧 `JoyFit/src/main/java/com/joyfit/controller/` 全部 9 个 Controller 的 106 个显式 HTTP 映射、`domain/` 实体与 DTO/VO、`utils/InputValidator.java`、`service/ContentQueryService.java`、`service/impl/SysUserServiceImpl.java`、排课/用户门店/账号 Mapper 及 `JoyFit_Sql/schema.sql` 复核。完整逐端点迁移为 [legacy-endpoints.json](contracts/legacy-endpoints.json)。旧说明文档和界面按钮不构成额外实现证据。

第一版覆盖游客六模块、会员本人能力、教练独立入口与本人资料、店长本店维护、管理员安全账号与八类主数据。没有活动报名、预约、支付、续费收费、签到、教练专属课表或消息推送 API。活动的文字状态是展示信息，不能制造报名成功。各业务端点的实现及运行验收仍按后续对应步骤完成。

## 2. 全局 HTTP 与 JSON

- 根路径 `/api`，JSON UTF-8；内部 Python/数据库为 `snake_case`，Pydantic 显式 alias 输出 `camelCase`。输入只收本文字段，禁止通过 `populate_by_name` 意外开放另一套外部字段名；额外字段、错误类型、非法 query/body/path 均 400。
- 成功统一 HTTP 200：`{"code":200,"message":"操作成功","data":...,"timestamp":"2026-11-27T04:00:00Z"}`。无内容写操作 `data:null`；不使用 201/204。响应中 `code` 与实际 HTTP 状态相同。
- 失败统一 `{"code":400,"message":"请求参数无效","data":null,"timestamp":"...Z"}`。输入错误可在 `data` 放安全的 `errors:[{field,message}]`，不得回显输入值、密码、Token、SQL、堆栈或完整个人资料。错误字段以外部 camelCase 表示。
- 所有 API 的 JSON 失败均采用 envelope，包括未知 `/api/...` 的 404、方法不支持的 405 和校验错误 400；不得残留 FastAPI 默认 422/`detail` 响应。真实 OpenAPI 也应声明 400。二进制图片成功 GET/HEAD 与 HTTP 缓存条件响应为明确例外，见图片章节。
- `page` 默认 1、`size` 默认 10，`page>=1`、`1<=size<=200`；超界拒绝 400，不静默夹取。分页 `data={records:[],total:0,totalPages:0,page:1,size:10}`；`totalPages=ceil(total/size)`，空数据为 0，越过末页返回空 `records`。数据库分页且始终包含 ID 次序消除同值不稳定。
- 可增长集合全部分页；省份、动作分类、课程分类是唯一按数组返回的小型业务字典。标语也分页，不把“当前数据少”当永久无界接口理由。批量状态最多 200 个 ID，不替代列表分页。
- 未声明的排序参数不接受；本文件固定排序。查询字符串中 `all` 仅用于明确声明的状态筛选。数字 ID 必须正整数，不接受布尔值、浮点数或字符串 JSON ID；JSON 数值必须有限，拒绝 NaN/Infinity。
- 响应可空字段显式 `null`；不存在可见对象 404。本人未建档的 GET profile 返回 `data:null`，由写服务按授权字段创建；本人没有门店 GET store 返回 null、课表空页；店长无当前门店的本店业务统一 403。

### 2.1 错误语义

| HTTP/code | 适用情形 |
| --- | --- |
| 400 | 字段/类型/长度/跨字段校验、空 PATCH、非法筛选、同帖父评论校验失败 |
| 401 | 无 Token、签名/算法/claims 错误、过期、已吊销、凭据版本变化、账号停用；刷新已消费固定401；登录失败统一信息 |
| 403 | 有效身份但缺功能权限、角色不合、对象跨本人/本店、店长未绑定当前门店 |
| 404 | 资源不存在、公开资源不可见；收藏/点赞幂等删除的关系缺失不是 404 |
| 405 | 路由存在但 HTTP 方法不支持，统一 envelope，并保留 Allow 头 |
| 409 | 用户名规范键/手机号重复、受引用资源不能删除、排课冲突、未来排期保护、自停用/最后启用管理员保护 |
| 413 | 图片文件超过 5 MiB 或请求体上限 |
| 415 | 非 PNG/JPEG、解码/类型不符、非法图片内容 |
| 429 | 登录/注册/上传等限流，返回 Retry-After；限流规则须配置化并有测试 |
| 500 | 未预期错误，仅安全提示与服务端关联记录 |
| 503 | 数据库有界忙等待耗尽、迁移未就绪等可恢复不可用；不盲重放未知提交结果 |
| 507 | 上传持久配额不足或磁盘空间不足，失败不得留下部分绑定 |

各列表下文“失败”列只列专项错误；受保护端点同时可能 401/403，path/query/body 同时可能 400，存储相关端点同时可能 500/503。不额外开放调试字段。认证身份在对象定位之前验证，已知跨店/跨本人 ID 返回 403；对公开不可见对象返回 404。

### 2.2 缺失、null、空白与字段权限

创建 Schema、更新 Schema、读取 Schema 独立。PATCH：缺失不改；可空字段 `null` 清空；不可空字段 `null` 为 400；可空文本 trim 后空白归 null，必填文本 trim 后须非空；密码保留原空格且从不 trim。使用 `model_fields_set`/`exclude_unset=True`，不得用 `exclude_none=True` 破坏清空。空对象、只传只读字段或 batch 中无修改项 400；传了合法字段即是有效请求，同值幂等更新可 200。

只读 ID、关联归属、审计时间、计数、派生字段、权限与凭据版本禁止从输入赋值。个人 PATCH 不允许 `roleId/status/level/joinTime/expireDate`。所有字段权限按提交字段集合校验；混合提交不能借一个低权限字段越权。

### 2.3 通用标量与时间

| 类型/字段 | 冻结规则 |
| --- | --- |
| username | trim 后 1—64 个 Unicode 字符；保留显示值，另存 Python Unicode casefold 规范键并唯一；不宣称 SQLite NOCASE 等价旧 MySQL 排序规则 |
| password | 新密码至少 6 个 Unicode 字符且 UTF-8 不超过 72 字节；不 trim；确认值必须完全一致；BCrypt `$2a$` 兼容须步骤 06 真实测试；登录不得新套最短长度规则使合法旧散列无法验证，但仍拒绝超过72字节 |
| phone | 可空；非空必须 `^1[3-9]\d{9}$`，唯一；注册必填；店长电话 storePhone 是独立文本非此手机号规则 |
| gender / level | gender 为 0/1/2 或 null；level 为 0—99 或 null，只管理员维护 |
| 身高/体重 | heightCm >0 且 <=300，weightKg >0 且 <=999.99，最多2位小数或null；内部比例整数×100，拒绝超精度400，不依赖SQLite DECIMAL舍入 |
| 经纬度 | 经度[-180,180]、纬度[-90,90]，最多6位小数或null，内部比例整数×1e6；JSON仍为number；一对坐标需同时给有效数或同时清空 |
| 枚举 | roleId=1/2/3/4；普通数字状态=0/1；storeType=1/2；difficulty=1/2/3或null；applicableStoreType=1/2/3或null |
| 普通文本 | name、realName、city、district、businessHours、classroomName 最长64；title/location/address/URL/applicableEquipment/tags最长255；storePhone最长20；prize/scale最长100 |
| TEXT 文本 | intro/storeIntroduction/actionSteps/attentionPoints/scheduleInfo/课程description/活动description/论坛content，最多20000字符且UTF-8最多65535字节；纯文本展示并转义，不信任HTML |
| 特例 | sloganContent 最长255（旧validator的20000宽于DDL，明确修复）；课程分类description最长500；activity.status为1—32非空展示字符串，不虚构固定业务枚举 |
| 日期 | birthday/expireDate/eventDate/courseDate为 `YYYY-MM-DD`；birthday不得晚于Asia/Shanghai今日 |
| 业务datetime | joinTime及排课startTime/endTime对外明确 `+08:00`；joinTime保留旧开卡/入职时间精度。startTime必须与courseDate一致且是允许时段 |
| 审计/会话datetime | createdAt/updatedAt/createTime、expiresAt和timestamp统一UTC ISO8601 `Z`；旧无时区DATETIME导入先按已确认Asia/Shanghai解释再转换，不把原字符串直接标Z |

## 3. 读取 Schema（data 的形状）

以下 `?` 表示字段值可为 null，不表示读取时随意缺键。`Page<T>` 指第2节统一分页。所有字段名均是 JSON 名。

| Schema | 字段 |
| --- | --- |
| SafeUser | userId, roleId, username, realName?, phone?, status；不含password、usernameKey、authVersion或散列 |
| Profile | profileId,userId,level?,gender?,birthday?,heightCm?,weightKg?,avatarUrl?,intro?,createTime?,joinTime?,expireDate? |
| Me | user:SafeUser, permissions:string[]；无profile或档案摘要，完整档案须GET/me/profile功能授权，不内嵌历史/收藏/论坛列表 |
| AuthSession | token（仅认证成功响应）, tokenType:"Bearer", expiresAt, user:SafeUser, permissions:string[]；Token不落日志 |
| ReauthProfile | user:SafeUser, profile:Profile?, reauthRequired:boolean；用户名变化true，否则false |
| Slogan | sloganId,sloganName,sloganContent,sloganImageUrl?,status |
| Activity | eventId,title,eventDate,location,status,description,tags?,prize?,scale?,createdAt,updatedAt |
| Province | provinceId,provinceName,centerLng?,centerLat? |
| Store | storeId,storeName,storeType,provinceId,provinceName,city?,district?,address?,storePhone?,storeImageUrl?,storeIntroduction?,businessHours?,isOperating,storeLng?,storeLat?；provinceName从省份权威派生 |
| StoreRelation | id,userId,roleId,storeId?,createdAt；storeId=null为明确未绑定标记（新版设计），不得回退前一条非空历史；roleId仅历史展示，授权始终取当前sys_user角色 |
| ActionCategory | categoryId,categoryName,categoryImageUrl?；无status |
| Action | actionId,actionName,categoryId,actionDifficulty?,actionImageUrl?,actionSteps?,attentionPoints?,applicableEquipment?,applicableStoreType?；无status |
| CourseCategory | categoryId,categoryName,categoryUrl?,description?,status |
| Course | courseId,courseName,categoryId,courseDifficulty?,durationMinutes?,maxParticipants?,scheduleInfo?,description?,status；没有courseImageUrl |
| Schedule | scheduleId,storeId,courseId,courseName,coachId?,coachName?,courseDate,startTime,endTime,durationMinutes,classroomName?,status,createdAt,updatedAt；endTime/durationMinutes为服务器有效时长快照只读字段 |
| FavoriteAction | favoriteId,userId,actionId,createdAt,action:Action；关系与目标在一个分页项提供，替代旧双数组 |
| FavoriteCourse | favoriteId,userId,courseId,createdAt,course:Course；停用目标保留历史并以status呈现，不当成仍可排课 |
| PostSummary | postId,userId,authorNickname,title,excerpt（最多200字符）,likeCount,commentCount,createdAt,status；无完整comments/likeUserNicknames |
| PostDetail | postId,userId,authorNickname,title,content,likeCount,commentCount,createdAt,status |
| Comment | commentId,postId,userId,authorNickname,parentId?,content,createdAt,status；平铺任意深度，不递归截断 |
| PostLike | likeId,postId,userId,authorNickname,createdAt；只披露公开昵称/业务ID，不含手机号或档案 |
| OwnLike | likeId,postId,userId,createdAt,postTitle?；不把完整帖子再无界嵌套 |
| AdminUser | user:SafeUser,profile:Profile?,currentStore:Store?；不内嵌全部历史 |
| StorePerson | userId,roleId,username,realName?,phone?,status,level?,avatarUrl?,joinTime?,expireDate?；只给本店人员业务所需字段，无生日/身高/体重/密码 |
| UploadImage | imageId,url,contentType,width,height,size；url为同源 `/uploads/avatar/<imageId>`，不是服务器绝对路径 |

旧昵称显示规则保持现有可理解显示（非空realName优先，否则username）；不从用户输入拼HTML。历史停用作者保留显示，不删除帖子/评论/点赞。相关目标物理删除受引用保护，故收藏项不靠静默丢关系解决孤儿。

## 4. 权限表达式及会话

角色固定 `ADMIN=1/MANAGER=2/USER=3/COACH=4`。角色约束和功能权限必须都满足；管理员没有隐式超级权限。方法写权限不自动要求旧类的select，也不自动授予select。以下缩写用于端点表：

- `A`：当前有效会话，仅认证。`P`：A且`profile:all`。`Rmeprofile`：A且[`profile:all` 或（roleId=1且`admin:select`）]，仅本人完整档案（旧管理员安全账号档案列表包含本人）；不扩到其他个人历史。
- `R`：A且[`profile:all` 或（roleId=2且`manager:select`）或（roleId=3/4且`member:select`）]。仅用于旧重复存在的收藏、当前门店、本人点赞读取；七天课表另见下一项。
- `S`：A且roleId=3/4且`member:select`，本人当前门店课表；旧profile读取没有课表入口，不扩张profile:all；店长从manager排课读取。
- `U`：A且[`profile:update` 或（roleId=2且`manager:self:update`）或（roleId=3/4且`member:self:update`）]，仅本人手机号字段及密码。其他本人字段须`profile:update`。
- `M(code)`：A且roleId=2且持有该功能权限，并由服务端当前最大门店关联ID推导本店；管理员路由同理 `D(code)` 为roleId=1加指定权限。
- `W(code)`：A且持有指定profile写权限并校验本人；不额外要求`profile:all`。游客不能写。

有效Token要求固定算法白名单、签名、必要claims、UTC过期时间、持久吊销不存在、当前账号启用及当前凭据版本相同；不能只信JWT内角色/权限。每个请求查当前功能权限及归属，写入在同一串行写事务内重读，不让鉴权读取提前打开业务事务。不得在响应暴露内部authVersion。

### 4.1 认证端点（步骤06）

| 方法与路径 | 输入 | 200 data | 权限/专项失败 | 示例（第12节） |
| --- | --- | --- | --- | --- |
| POST /api/auth/register | Register：username,password,confirmPassword,phone必填；realName可空；禁止roleId/会员字段 | SafeUser；角色固定USER=3，不自动伪造门店/付费会员期限，不自动登录 | 匿名；400确认值/字段，409用户名或手机号占用，429 | E053 |
| POST /api/auth/login | username,password必填；不接受角色/客户端userId | AuthSession | 匿名；401统一账号或密码错误（含停用），429 | E050 |
| POST /api/auth/refresh | 无body；Authorization Bearer当前有效Token | AuthSession，换新token和expiresAt | A；原子消费旧Token并持久吊销，竞争请求仅一项成功；其他竞争旧Token固定返回401（已吊销） | E052 |
| POST /api/auth/logout | 无body；Authorization Bearer | null | 专用认证：签名/算法/claims/时效/当前凭据版本合法；已吊销的同一Token重复注销200；过期、伪造、凭据版本已变化401 | E051 |

不引入独立长效refresh-token：刷新是有效当前Token换新Token。刷新、注销、用户名/密码变更、停用必须跨进程重启仍使旧会话失效；刷新失败不得先签发可用Token却未原子消费旧Token。用户名/密码变化使该用户全部旧会话失效，前端收到reauthRequired后清本次会话并重新登录；403不清登录。

## 5. 本人能力（步骤08/11/12/14）

所有`/api/me`身份从可信会话读取，不接受userId用于代入他人。静态`status`路由先于动态目标ID注册。列表默认主键倒序，另有明确排序时从其约定。

| 方法与路径 | Query/body | 200 data | 权限、排序与专项失败 | 示例（第12节） |
| --- | --- | --- | --- | --- |
| GET /api/me | 无 | Me | A；会话恢复bootstrap，不替代下面需功能权限的列表 | E086 |
| GET /api/me/profile | 无 | Profile或null | Rmeprofile；只本人 | E100 |
| PATCH /api/me/profile | username,realName,phone,gender,birthday,heightCm,weightKg,avatarUrl,intro的非空修改集合；均可选，username不可null，其他可null | ReauthProfile | phone-only为U；含任何其他字段须W(profile:update)；409用户名/手机号重复；avatarUrl绑定规则见图片节 | E101 |
| PUT /api/me/password | oldPassword,newPassword,confirmNewPassword必填，不可null | {reauthRequired:true} | U；400确认值/复杂度/旧密码不符；成功吊销全部旧会话，不回传Token | E099 |
| GET /api/me/store | 无 | Store或null | R；当前最新关联id，不按createdAt猜最新 | E102 |
| GET /api/me/store-relations | page,size | Page<StoreRelation> | P；id DESC；保留旧profile/stores历史读取能力，不把历史当当前授权 | E104 |
| GET /api/me/store-course-schedules | page,size，fromDate默认上海今日，toDate默认fromDate+6天；闭日期区间最多7天 | Page<Schedule> | S；只当前店正常status=1；courseDate/startTime/scheduleId ASC，无店空页 | E103 |
| GET /api/me/action-favorites | page,size | Page<FavoriteAction> | R；favoriteId DESC | E087 |
| GET /api/me/course-favorites | page,size | Page<FavoriteCourse> | R；favoriteId DESC | E091 |
| GET /api/me/action-favorites/status | ids必传，以逗号分隔1—200个不重复正整数 | {records:[{actionId,favorited:boolean}]}，与请求顺序相同 | R；不暴露他人关系，未知目标返回false | E088 |
| GET /api/me/course-favorites/status | ids，同上 | {records:[{courseId,favorited:boolean}]} | R；同上 | E092 |
| PUT /api/me/action-favorites/{actionId} | 无body | {actionId,favorited:true} | W(profile:favorite:write)；关系已存在仍200；目标不存在404 | E090 |
| DELETE /api/me/action-favorites/{actionId} | 无body | {actionId,favorited:false} | W(profile:favorite:write)；关系不存在仍200，目标ID格式仍需合法 | E089 |
| PUT /api/me/course-favorites/{courseId} | 无body | {courseId,favorited:true} | W(profile:favorite:write)；重复200；目标不存在404、课程或分类停用409 | E094 |
| DELETE /api/me/course-favorites/{courseId} | 无body | {courseId,favorited:false} | W(profile:favorite:write)；重复200 | E093 |
| GET /api/me/forum/posts | page,size | Page<PostDetail> | P；postId DESC；本人内容含状态，不授予修改/审核能力 | E098 |
| GET /api/me/forum/comments | page,size | Page<Comment> | P；commentId DESC | E095 |
| GET /api/me/forum/likes | page,size | Page<OwnLike> | R；likeId DESC | E097 |
| GET /api/me/forum/like-status | postIds必传，逗号分隔1—200不重复正整数 | {records:[{postId,liked:boolean}]}，请求顺序 | R；未知/不可公开帖false | E096 |

头像清空允许null；不能在个人资料接口修改会员等级/期限/角色/状态，不能把phone/password路径合并误解为店长有重置他人凭据权限。步骤09已接通持久上传归属：本人新上传且真实存在的规范本地图可绑定；他人上传或无归属证明的新绑定403，非法URL400、已获绑定授权但缺图404。本人当前已有绑定可保留兼容迁移图片，仍须通过安全路径和真实图片检查。教练本人能力沿用相同授权表达式，前端独立教练入口不构成新增教练专属课表。

步骤11已实现上述8个动作/课程收藏操作：读取使用R，写入使用独立的profile:favorite:write，不隐含读权限；身份只取会话。收藏列表按favoriteId DESC真实分页，目标与关系同项返回；课程或分类停用后保留历史，状态接口仍返回真实关系，DELETE仍可清理。PUT在独立BEGIN IMMEDIATE内重验当前会话、权限及目标，即使已收藏，停用课程/分类仍409；有效重复PUT不改favoriteId/createdAt，DELETE未知合法目标仍200。

收藏8操作均无body，任何非空请求体返回400；未声明或重复query同样400。列表page/size默认1/10，size最多200，使用严格ASCII十进制整数；状态ids为必填CSV，最多3999字符、1—200个数值不重复正整数，ID不超过9223372036854775807，无空格/空项，保持请求顺序；未知目标false。路径ID遵循相同数值边界。真实OpenAPI包含400/401/403及写锁503、目标404/课程409；不新增旧POST切换接口。

## 6. 游客六模块（步骤10；论坛写步骤12）

所有公共GET匿名可访问，不因携带过期或格式错误的Authorization而把公共页面强制变成登录页；可选择不发送Token。只对游客开放下表GET，不由路径前缀推断其他方法公开。分页默认page=1、size=10，page>=1、1<=size<=200；分页及筛选数字只接受ASCII十进制正整数，路径及筛选ID不超过SQLite有符号64位上限。重复同名query键、未声明query均返回400。分类、省份数组按ID ASC，其余固定如下。公共查询不接受用户传入任意SQL排序。

| 方法与路径 | Query | 200 data | 可见性、排序、失败 | 示例（第12节） |
| --- | --- | --- | --- | --- |
| GET /api/index/slogans | page,size | Page<Slogan> | 仅status=1，sloganId ASC | E073 |
| GET /api/index/provinces | 无 | Province[] | provinceId ASC | E072 |
| GET /api/index/stores | page,size，provinceId可选，storeType可选1/2 | Page<Store> | storeId ASC；保留isOperating展示关店信息，不把停业说成营业；provinceId从旧必填放宽以支持全部店 | E074 |
| GET /api/index/stores/{storeId} | 无 | Store | 不存在404 | E075 |
| GET /api/index/action-categories | 无 | ActionCategory[] | categoryId ASC；不存在status筛选 | E060 |
| GET /api/index/actions | page,size，categoryId?,actionDifficulty?,keyword?（trim后1—64字符） | Page<Action> | actionId ASC；keyword对actionName/applicableEquipment作字面子串匹配，参数绑定并转义LIKE通配符；ASCII不区分大小写，不承诺Unicode排序等价；合法但无匹配为空页 | E061 |
| GET /api/index/actions/{actionId} | 无 | Action | 不存在404 | E062 |
| GET /api/index/course-categories | 无 | CourseCategory[] | status=1，categoryId ASC | E065 |
| GET /api/index/courses | page,size，categoryId?,courseDifficulty? | Page<Course> | course及其分类均status=1，courseId ASC | E066 |
| GET /api/index/courses/{courseId} | 无 | Course | 课程/分类停用或不存在404 | E067 |
| GET /api/index/activities | page,size | Page<Activity> | createdAt DESC,eventId DESC；文字状态原样安全显示，过期/取消不能渲染报名成功 | E063 |
| GET /api/index/activities/{eventId} | 无 | Activity | 不存在404；无报名端点 | E064 |
| GET /api/index/forum/posts | page,size | Page<PostSummary> | status=1，createdAt DESC,postId DESC；遵循需求保留旧公共列表路径 | E068 |
| GET /api/index/forum/posts/{postId} | 无 | PostDetail | 仅status=1，否则404 | E069 |
| GET /api/index/forum/posts/{postId}/comments | page,size | Page<Comment> | 可见帖的status=1评论，createdAt ASC,commentId ASC；任意深度平铺，保留parentId | E070 |
| GET /api/index/forum/posts/{postId}/likes | page,size | Page<PostLike> | 可见帖点赞昵称，likeId ASC；不返回完整个人档案 | E071 |

评论翻页跨父子时保留parentId，前端按需定位引用，不因父评论不在本页而丢弃子孙；每条记录仍在全局分页结果中可到达。列表不再嵌套无界评论/点赞昵称，详情也通过独立分页拉取。

步骤10服务端实现并经真实Uvicorn/HTTPX验收了上述16个GET。论坛列表excerpt是正文前200个Unicode字符，完整正文仅在详情读取；评论任意深度按parentId平铺，跨页仍保留父引用。帖子、评论及点赞只投影公开列，昵称取账号realName或username，不读取/返回密码散列、手机号或整份个人资料。论坛子列表在同一请求快照先验证父帖公开，不存在或隐藏统一404。论坛写入已于步骤12接通；步骤17完成公共列表/详情/评论/昵称分页、真实发帖回复和幂等点赞浏览器流程，任意层级以parentId平铺且跨页可达。完整角色业务回归仍留21，未增加单条评论GET。

| 方法与路径 | Body | 200 data | 权限/专项失败 | 示例（第12节） |
| --- | --- | --- | --- | --- |
| POST /api/forum/posts | title,content必填，禁止userId/status/计数 | PostDetail | W(profile:post:create)；400文本；同事务写默认status=1与审计 | E054 |
| POST /api/forum/posts/{postId}/comments | content必填，parentId可省或null；postId仅取path | Comment | W(profile:comment:create)；父评论必须存在/可见且同帖，错帖400、不可见对象404；计数同事务 | E055 |
| PUT /api/forum/posts/{postId}/like | 无body | {postId,liked:true,likeCount} | W(profile:like:write)；公开帖404；已点赞200且不再加计数 | E057 |
| DELETE /api/forum/posts/{postId}/like | 无body | {postId,liked:false,likeCount} | W(profile:like:write)；已无关系200且不减负；公开帖不存在404 | E056 |

步骤12已实现论坛8操作：本人帖子/评论含隐藏历史，点赞状态仅公开目标；写入锁内复验可信作者、精确权限及可见目标。评论允许任意深度同帖父引用，评论/点赞关系与计数同事务；不一致409整体拒绝，不静默修复。PUT/DELETE点赞均要求公开父帖，重复不改变计数。正式文件库双连接及真实服务完整重启验收见[STEP_12](development/logs/STEP_12.md)。

不提供旧POST“切换收藏/点赞”别名：客户端明确提交期望状态，网络重试不会翻转第二次。点赞唯一关系、评论/点赞计数须数据库约束及同事务保证；不信前端计数。

## 7. 店长本店业务（步骤13/14）

当前门店先取`y_user_store.id`最大记录；最新store_id=null表示明确未绑定，不回退到历史非空门店。所有路径都不允许客户端决定storeId。对象已知不属本店403。列表只选当前最新门店为本店的人，历史曾来过本店不算当前成员。

| 方法与路径 | Query/body | 200 data | 权限/专项失败 | 示例（第12节） |
| --- | --- | --- | --- | --- |
| GET /api/manager/store | 无 | Store | M(manager:select)；无店403 | E077 |
| PATCH /api/manager/store | StorePatch除provinceId以外允许字段，见第9节 | Store | M(manager:store:update)；不能改storeId/provinceName/省份归属 | E078 |
| GET /api/manager/store/users | page,size，roleId可选3/4，status为字符串0/1/all，默认1 | Page<StorePerson> | M(manager:select)；userId ASC，默认启用会员/教练 | E085 |
| GET /api/manager/store/user-counts | status=0/1/all字符串，默认1 | {total,members,coaches} | M(manager:select)；与同过滤列表一致，默认仅启用；不统计店长为会员 | E084 |
| PUT /api/manager/members/{userId}/membership | joinTime,expireDate两个键必传，均可null；仅这两个键 | {userId,joinTime,expireDate} | M(manager:membership:update)；目标必须当前本店USER=3，越店/角色403；不含level，不重置凭据 | E076 |
| GET /api/manager/store-course-schedules | page,size，fromDate默认今日，toDate默认+6，最多31天；status=0/1/all默认all | Page<Schedule> | M(manager:select)；courseDate/startTime/scheduleId ASC，本店 | E079 |
| GET /api/manager/store-course-schedules/{scheduleId} | 无 | Schedule | M(manager:select)；可信编辑详情；404/跨店403 | E082 |
| POST /api/manager/store-course-schedules | ScheduleCreate | Schedule | M(manager:schedule:create)；400规则，404课程/教练不存在，403非本店教练，409冲突/停用资源 | E080 |
| PATCH /api/manager/store-course-schedules/{scheduleId} | SchedulePatch | Schedule | M(manager:schedule:update)；同上，排除自身后校验 | E083 |
| DELETE /api/manager/store-course-schedules/{scheduleId} | 无 | null | M(manager:schedule:delete)；本店真实排期删除（旧功能），不存在404；不影响任何预约表（本版没有预约） | E081 |

步骤13已实现本节前5个店长操作：角色与精确权限分离，可信当前门店及当前人员按最大关联id确定，最新null不回退；人员列表/计数口径一致。写锁内重验会话、本店和会员目标，白名单PATCH保留未传/清空语义；真实文件库及服务重启验收见[STEP_13](development/logs/STEP_13.md)。步骤14已接入其余5个店长排课操作及本人课表，正式文件库双连接竞争、历史快照和真实服务重启验收见[STEP_14](development/logs/STEP_14.md)。

会员期限：若两者均非null，expireDate不得早于joinTime在上海的日期；允许清空，不自动收费/续费。管理员同字段规则。

### 7.1 排课字段及并发约束

ScheduleCreate必填courseId/courseDate/startTime；coachId/classroomName可省略为null，status可省略默认1。SchedulePatch只允许courseId/coachId/courseDate/startTime/classroomName/status，至少一项；coachId/classroomName可显式null，其余不可null。storeId/scheduleId/endTime/durationMinutes/审计字段均只读。

startTime格式例`2026-12-01T08:00:00+08:00`，必须上海offset、courseDate一致、仅08:00/10:00/14:00/16:00/20:00开始，秒和微秒0；结束时间按课程有效durationMinutes（null按120分钟）计算，不按前端两小时格子猜测。courseId必须启用且其分类启用；coachId非null时必须是启用COACH且最新门店本店。

冲突区间为`[startTime,endTime)`，首尾相接允许：同一教练跨店重叠、同店同非空教室重叠、同店同课程同一开始时间拒绝409；classroomName空不代表某个真实公共教室，不参与教室条件；status=0取消不占冲突。编辑恢复status=1也完整复核。时长可跨午夜，冲突不能只查courseDate相等。PATCH先保留未传字段再校验完整对象；单独改courseDate导致与保留的startTime日期不一致时400，不自动平移时间。

有效时长/endTime在SQLite排期保存只读快照：历史已开始/过去排期不随课程主数据修改漂移。旧数据按已确认旧课程时长或默认120建立快照并在导入报告说明，不能声称还原未知历史课程版本。修改课程时长时同一写事务预计算全部未来正常排期的新快照并完整检查相互及其他冲突；冲突409整体回滚，无冲突原子更新；已开始/过去不改。停用课程、停用其分类、停用/降权/转店教练若有受影响未来正常排期，409提示先调整/取消；不自动跨店迁移或取消。

写业务在任何查询前获取`BEGIN IMMEDIATE`，再在事务内重读会话状态/权限/本店并执行校验+写入。默认单worker不能代替跨连接安全；后续须真实文件库、至少两个独立Session/连接争抢重叠排期验收。SQLite busy耗尽503，不能盲重试未知是否已提交的非幂等POST。

## 8. 管理员账号、转店及统计（步骤15）

所有管理员端点均roleId=1并检查表内权限，不能借管理员身份绕过某个已撤销权限。静态`users/batch`和`users/role-counts`在动态`users/{userId}`前注册。列表均安全Schema；不输出散列或凭据版本。

| 方法与路径 | Query/body | 200 data | 权限/专项失败 | 示例（第12节） |
| --- | --- | --- | --- | --- |
| GET /api/admin/users | page,size，roleId?1—4，storeId?，status字符串0/1/all默认all | Page<AdminUser> | D(admin:select)；userId ASC；storeId只当前关联，不把历史当本店 | E042 |
| GET /api/admin/users/role-counts | storeId?，status=0/1/all默认all | {total,records:[{roleId,count}]}，固定含1—4零值 | D(admin:select)；统计与列表同过滤 | E045 |
| GET /api/admin/users/{userId} | 无 | AdminUser | D(admin:select)；404 | E047 |
| POST /api/admin/users | AdminUserCreate | AdminUser | D(admin:users:create)；409用户名/手机号；账号+档案同事务 | E043 |
| PATCH /api/admin/users/{userId} | AdminUserPatch | AdminUser | D(admin:users:update)；status从1到0另需admin:users:deactivate；409唯一/当前管理员自停用/最后管理员/未来排期保护；禁改密码 | E048 |
| PATCH /api/admin/users/batch | {items:[{userId,user?:UserPatch,profile?:AdminProfilePatch}]}，1—500项、userId不重复 | {updatedCount,records:AdminUser[]}，按输入顺序 | D(admin:users:update)；任一status从1到0另需admin:users:deactivate；每项有有效修改、整批原子；404/409一项失败全部回滚 | E044 |
| DELETE /api/admin/users/{userId} | 无 | null | D(admin:users:deactivate)；语义为停用并保留全部历史；已停用200；自身/最后启用管理员/有未来教练排期409 | E046 |
| PUT /api/admin/users/{userId}/store | {storeId}正整数且不可null | {userId,storeId,relationId} | D(admin:users:assign-store)；目标门店存在，用户role2/3/4；ADMIN不可绑定400；同店重复幂等200且不造重复历史，转店追加关系保留旧行，未来教练排期409 | E049 |
| GET /api/admin/statistics | 无 | {userTotal,roleCounts:[{roleId,count}],resourceCounts:{slogans,activities,storeProvinces,stores,actionCategories,actions,courseCategories,courses}} | D(admin:select)；人员全状态，八类主数据全状态精确计数；旧8个count合并 | E031 |

AdminUserCreate为`{user:{username,password,roleId,realName?,phone?,status?},profile?:{...}}`，username/password/roleId必填，status默认1，其余可空，profile省略也创建一对一空档案并填createTime。profile允许level/gender/birthday/heightCm/weightKg/avatarUrl/intro/joinTime/expireDate，不允许profileId/userId/createTime。初始密码显式输入，不能用演示默认密码替代。

AdminUserPatch为`{user?:{username?,roleId?,realName?,phone?,status?},profile?:{...同上可更新字段...}}`；外层/内层不能是null、空外层或全空内层400；每项至少提交一个白名单字段。username/roleId/status不可null，其余依字段可空。不能通过PATCH或batch设置password；没有未经确认的管理员重置密码API。管理员变更他人username/role/status同样刷新其凭据版本/会话状态，不允许在反序列化时吞掉字段。

status从1变0时，同一事务递增内部auth_version并停用；随后从0恢复1也不能使停用前旧Token复活。已停用的重复DELETE不重复制造业务变化。单条PATCH或batch的1到0变化除update外还需deactivate权限；0到1仅update，后端按数据库现状与整批最终状态判断，不能信客户端旧状态。

禁止当前管理员停用自己（无论DELETE、单条PATCH或batch）。禁止任何操作导致最后一名启用ADMIN被停用/降权；串行写事务内按整批最终状态判断，不能逐项查旧状态而竞态放过。角色变更时重校关联与未来排期。跨ADMIN角色边界（升/降）同事务追加最新未绑定标记（y_user_store.store_id允许NULL，新版设计），原历史全部保留；先取MAX(id)再判断null，不能过滤null后复活旧店。ADMIN降为2/3/4后仍无店，必须另走有assign-store权限的绑定操作，角色PATCH不隐含绑定授权。

步骤15已实现上表9操作。账号档案同事务；批改按最终状态检查最后管理员、重复唯一键及停用双权限，允许合法用户名/手机号交换；跨ADMIN空门店标记和当前关联保留历史。旧会话跨进程重启失效、写锁内复验、失败全回滚及独立连接并发已验收，详见[STEP_15](development/logs/STEP_15.md)。

## 9. 管理员八类主数据（步骤15）

统一：列表query为page,size以及表明的筛选；详情无query；创建用Create字段，PATCH用同一白名单的部分字段且至少一项，绝不接收ID/审计字段。200分别为`Page<T>`、`T`、`T`、`T`、`null`。权限依次为D(admin:select)、D(admin:select)、D(admin:content:create)、D(admin:content:update)、D(admin:content:delete)。读取不存在404，关联不存在400/404，受引用删除409；所有数字布尔状态明确0/1。

| 资源与列表 | 详情 | 创建 | 部分更新 | 删除 | 列表筛选/固定排序 | 示例（第12节） |
| --- | --- | --- | --- | --- | --- | --- |
| GET /api/admin/slogans | GET /api/admin/slogans/{sloganId} | POST /api/admin/slogans | PATCH /api/admin/slogans/{sloganId} | DELETE /api/admin/slogans/{sloganId} | status?0/1；sloganId DESC | E026 / E029 / E027 / E030 / E028 |
| GET /api/admin/activities | GET /api/admin/activities/{eventId} | POST /api/admin/activities | PATCH /api/admin/activities/{eventId} | DELETE /api/admin/activities/{eventId} | status?非空字符串；createdAt DESC,eventId DESC | E011 / E014 / E012 / E015 / E013 |
| GET /api/admin/store-provinces | GET /api/admin/store-provinces/{provinceId} | POST /api/admin/store-provinces | PATCH /api/admin/store-provinces/{provinceId} | DELETE /api/admin/store-provinces/{provinceId} | provinceId ASC | E032 / E035 / E033 / E036 / E034 |
| GET /api/admin/stores | GET /api/admin/stores/{storeId} | POST /api/admin/stores | PATCH /api/admin/stores/{storeId} | DELETE /api/admin/stores/{storeId} | provinceId?,storeType?,isOperating?0/1；storeId ASC | E037 / E040 / E038 / E041 / E039 |
| GET /api/admin/action-categories | GET /api/admin/action-categories/{categoryId} | POST /api/admin/action-categories | PATCH /api/admin/action-categories/{categoryId} | DELETE /api/admin/action-categories/{categoryId} | categoryId ASC | E001 / E004 / E002 / E005 / E003 |
| GET /api/admin/actions | GET /api/admin/actions/{actionId} | POST /api/admin/actions | PATCH /api/admin/actions/{actionId} | DELETE /api/admin/actions/{actionId} | categoryId?,actionDifficulty?；actionId DESC | E006 / E009 / E007 / E010 / E008 |
| GET /api/admin/course-categories | GET /api/admin/course-categories/{categoryId} | POST /api/admin/course-categories | PATCH /api/admin/course-categories/{categoryId} | DELETE /api/admin/course-categories/{categoryId} | status?0/1；categoryId ASC | E016 / E019 / E017 / E020 / E018 |
| GET /api/admin/courses | GET /api/admin/courses/{courseId} | POST /api/admin/courses | PATCH /api/admin/courses/{courseId} | DELETE /api/admin/courses/{courseId} | categoryId?,courseDifficulty?,status?0/1；courseId DESC | E021 / E024 / E022 / E025 / E023 |

下表`必填`不可null；其余列允许省略，可空字段标`?`，默认值明确写出。PATCH对应必填字段只是“可省略，传了不可null”。创建省略的可空项入null；状态省略按默认值。

| Create/Patch Schema | 创建必填 | 其余允许字段及默认 | 关联/边界 |
| --- | --- | --- | --- |
| SloganCreate/Patch | sloganName,sloganContent | sloganImageUrl?，status默认1 | sloganContent最大255；图URL规则见图片节 |
| ActivityCreate/Patch | title,eventDate,location,status,description | tags?,prize?,scale? | status为展示字符串最长32；createdAt/updatedAt服务器维护 |
| ProvinceCreate/Patch | provinceName | centerLng?,centerLat? | 坐标成对；删除若被门店引用409 |
| StoreCreate/Patch | storeName,storeType,provinceId | city?,district?,address?,storePhone?,storeImageUrl?,storeIntroduction?,businessHours?,isOperating默认1,storeLng?,storeLat? | provinceName只读、按provinceId派生；店长Patch排除provinceId；删除有人员历史/排期409 |
| ActionCategoryCreate/Patch | categoryName | categoryImageUrl? | 没有status；被动作引用删除409 |
| ActionCreate/Patch | actionName,categoryId | actionDifficulty?,actionImageUrl?,actionSteps?,attentionPoints?,applicableEquipment?,applicableStoreType? | categoryId存在；没有status；被收藏引用删除409 |
| CourseCategoryCreate/Patch | categoryName | categoryUrl?,description?最长500,status默认1 | 被课程引用删除409；停用有未来正常排期的分类409 |
| CourseCreate/Patch | courseName,categoryId | courseDifficulty?,durationMinutes?,maxParticipants?,scheduleInfo?,description?,status默认1 | durationMinutes/maxParticipants为1—10000整数或null；无courseImageUrl；有收藏/排期引用删除409；未来排期保护见7.1 |

所有删除均检查真实外键引用，不通过级联清空收藏/人员历史来伪装成功。停用与物理删除是两个明确业务动作：账号删除永远停用；有status的主数据可PATCH停用；动作和动作分类没有status，不制造字段代替引用保护。修改课程categoryId也检查其未来正常排期的有效性，不能把有未来正常排期的课程转入停用分类绕过停用保护，冲突409整体回滚。省份名称变化在事务中以权威省份更新/派生门店展示，禁止客户端自行提交provinceName。

步骤15已实现八资源40操作，实际OpenAPI与登记一致；PATCH文档不暴露内部省略占位值。图片新绑定验证当前操作者持久上传归属，账号头像则验证目标账号归属；外链仅存字符串不下载。正式文件库及真实HTTP已验收真实外键409、省份权威名称、未来正常排期保护与时长整体重算/冲突回滚；历史、已开始和取消排期快照保持原值。见[STEP_15](development/logs/STEP_15.md)及[脱敏摘要](development/checks/step15-verification.json)。

## 10. 图片、静态读取与健康检查（步骤02/09/22）

| 方法与路径 | 输入 | 200响应 | 权限/错误 | 示例（第12节） |
| --- | --- | --- | --- | --- |
| POST /api/uploads/images | multipart/form-data唯一file必填；不是JSON | envelope<UploadImage> | W(profile:upload)；413大文件，415非PNG/JPEG/解码异常，400尺寸超限，429限流，507持久配额/空间不足 | E105 |
| GET /uploads/avatar/{imageId} | 服务器生成ID或受控旧图片basename；无任意路径 | PNG/JPEG二进制，正确Content-Type/长度；成功不包JSON | 匿名；缺图/非法标识404，不能读取目录/越界路径；前端本地fallback不伪造上传成功 | E108 |
| HEAD /uploads/avatar/{imageId} | 同GET | 同GET头，无响应体 | 匿名；同GET | E109 |
| GET /avatar/{imageId} | 同上；旧读取别名 | 与规范读取相同二进制语义 | 匿名；保留旧资源链接兼容，非额外存储目录 | E106 |
| HEAD /avatar/{imageId} | 同上 | 同GET头，无响应体 | 匿名 | E107 |
| GET /api/health/live | 无 | envelope<{status:"ok"}> | 匿名；只证明进程HTTP存活，不披露绝对路径/配置 | E058 |
| GET /api/health/ready | 无 | envelope<{status:"ready"}> | 匿名；数据库可用、必要迁移就绪、配置安全；不就绪503；步骤02尚无迁移时明确notReady，不能假就绪 | E059 |

图片原文件与重编码结果均最大 **5 MiB=5,242,880字节**，流读取先设上限，不先无界读内存再检查。最长边4096，总像素<=16,000,000，完整解码前先检查尺寸与解压炸弹警告；扩展名/声明MIME不能替代真实Pillow解码验证，解码后重新编码PNG/JPEG，剥离元数据。不得保存SVG/HTML/原始未经重编码文件；压缩炸弹、截断、伪扩展名、路径穿越需验收。图片尺寸超限400；不能把全部文件校验失败都伪装服务错误。

步骤09实现补充：请求总大小最多5 MiB+64 KiB（multipart边界与头开销），解析前逐块有界预读，不信任Content-Length；文件本身仍最多5 MiB。multipart只允许一个名为file的文件，缺失/重复/额外字段400。APNG等动画图片415；JPEG方向按EXIF归一化后移除EXIF，保留PNG透明度，输出大小超限413。旧读取兼容受控ASCII basename的.png/.jpg/.jpeg文件，仅内容验证通过时返回原字节和真实MIME；不开放任意路径、隐藏文件、FIFO或符号链接。支持GET/HEAD、ETag条件304与nosniff；缺图真实404，UI占位图留前端步骤。

上传服务生成不透明imageId，不信原文件名；返回同源相对URL。绑定头像时仅允许本项目已存在且可由当前账号使用的上传ID（请求期间前端也绑定账号/表单世代，服务端复核上传归属）；个人avatarUrl可null或规范本地图片URL，不能通过任意外链/路径让服务器抓取。管理员主数据图片可用规范本地URL或显式http/https外链字符串（最大255），不自动下载；迁移旧主机URL先按真实存在资源映射。管理员为他人建档/改档案不能把某个用户的私有上传假认作本人的上传。现有公开图片静态读取不等于允许任意人把他人的新上传绑定为自己头像。

持久上传配额默认每用户UTC每天50张（超限429并给Retry-After）、目录1 GiB/20000文件（超限507），跨进程文件锁或同等可靠机制保护检查与安全发布，重启后不丢计量；文件名不可预测，不跟随任意符号链接。未经明确需求不自动删除未引用图片；原子落盘与失败清理，磁盘/配额失败不能留下“数据库成功/图片缺失”的假状态。旧`/avatar`及`/uploads/avatar`只读别名保留。静态缺图返回404，前端使用受控本地占位图；不返回错误HTML当图片。GET/HEAD可设置安全缓存头并支持304（无body）；图片错误在 `/api` 以外也应安全，不披露物理路径。

计量配置为JOYFIT_UPLOAD_DAILY_LIMIT=50、JOYFIT_UPLOAD_MAX_BYTES=1073741824、JOYFIT_UPLOAD_MAX_FILES=20000；JOYFIT_UPLOAD_LOCK_TIMEOUT_SECONDS=5，有界等待耗尽503。0003的sys_uploaded_image持久保存上传人、UTC时间和输出元数据，日配额只计成功提交且不因删文件而恢复；实际目录扫描包含旧文件及崩溃残留。上传在文件锁和独立BEGIN IMMEDIATE内重验身份/专用权限；普通失败回滚并清理自身文件，提交结果未知先核对、不盲删或重放。崩溃遗留文件无归属不能新绑定，仍占目录配额，待维护窗口核对。Unix发布前fsync文件、发布后fsync目录；Windows使用文件fsync和同卷原子移动，目录fsync无便携API，本轮未实测Windows。

## 11. 迁移规则与验收门槛

1. 逐端点JSON记录旧controller、方法、完整路径、新方法/路径、目标步骤、权限和变化原因，旧106项一项不漏。多个旧入口可合并同一新接口，查询/详情/关系字段仍有明确读取去向；旧`/all`拆为Me与独立分页。
2. 旧`/api/member`、带客户端userId的profile和manager本人入口不制作无实际消费者的兼容层；手机号合并PATCH/me/profile、密码独立PUT，收藏/点赞只留幂等PUT/DELETE。旧POST toggle不复活。
3. 输入/输出/校验与真实OpenAPI一致；HTTP与code一致；401/403区分，403不清会话。extra=forbid、显式null、空PATCH、边界长度、密码72字节、camelCase均有后续契约测试。
4. 全部列表真实数据库分页，固定排序；论坛深层评论可到达；计数与关系在事务中一致；管理员batch一项失败全回滚。无静态假数、空路由、TODO充当成果。
5. 真实SQLite测试约束、外键、唯一、busy、双连接排课；真实服务和浏览器测试另行记录，不能以旧测试数量/截图当本次证据。上传真实解码、持久配额、旧JWT跨重启失效和刷新原子竞争必须验收。
6. 新增只读详情/有界状态/健康检查是明确的新设计，不声称旧版已有；所有功能仍待后续步骤实现。活动报名、课程预约、支付等没有接口，UI不能假成功。

## 12. 逐接口合成请求/响应示例

完整样例见 [api-examples.json](contracts/api-examples.json)。每个端点表最后一列 E001—E109 对应该文件 endpoints 中同名 id；多端点资源行按从左到右的方法顺序列例号。全部是合成资料，未创建可登录账号；示例密码和Token是不可执行占位符。

- schemas 为每种读取Schema提供完整JSON；requests 为创建、修改、清空、批改、排课与论坛提供具体请求；responses 为成功、分页、数组、状态写回及各错误码提供完整envelope。
- endpoints 每项有实际path、pathParameters、query、headers、bodyMode及请求/响应引用；按本文件内部JSON Pointer递归替换 $ref，即得到完整示例。
- bodyMode=none表示不发送请求体，不是发送JSON null；json发送引用后的JSON，multipart使用现场生成的合法PNG；图片成功GET为binary，HEAD无body。
- 分页例子为page=1、size=10、total=1；三类字典为数组；清空见ProfilePatch.intro、SchedulePatch.coachId/classroomName、AdminUserBatch.weightKg，未传字段保持原值。
- responses.Error_400 等涵盖全部错误码；每项errorExample只展示一种可能错误，完整状态仍以第2节和本端点专项约束为准。健康ready未迁移使用Error_503。

具体null清空请求：

~~~http
PATCH /api/me/profile
Content-Type: application/json
Authorization: Bearer <运行时有效Token>

{"intro":null,"heightCm":172.5}
~~~

未传字段保留，intro清空，heightCm改为172.5。完整成功响应在第5节对应例号中可解析取得；示例目录的method/path同时用于防止例号漂移。
