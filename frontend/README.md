# JoyFit 前端（步骤19）

当前已完成公共首页标语、门店、动作、课程、社区、活动六模块，真实登录注册、详情收藏和论坛发帖/评论/回复/点赞；沿用六导航、橙/深色品牌和原本地品牌图片。`/`为品牌首页，原工程健康页移到`/health`；`/login`、`/register`为真实表单，注册不自动登录，`/session`提供权威恢复/重试/退出。列表和详情路径为`/stores /actions /courses /activities /forum`及对应详情；所有增长列表读取后端当前页，不全量切片。

`/user`和`/coach`已接入个人资料、头像、收藏、所属门店和七天课表；`/manager`接入本店信息、人员/统计、会员期限、排课和本人安全，按业务面板拆分。`/admin`的业务工作台留步骤20，完整跨角色业务E2E留21；未加入预约/报名/支付。

店长门店由后端按最新关联确定，页面不提供跨店或省份编辑。人员与排课使用真实后端分页；会员期限只写开卡时间/到期日，排课时长与结束时间以服务端快照为准。读写权限独立检查，上传只取得图片引用，另行保存才绑定门店；手机号/密码入口只修改本人。具体结果与验证边界见[STEP_19](../docs/development/logs/STEP_19.md)。

## 环境与依赖

2026-11-27（Asia/Shanghai）实际核验：Node `v24.16.0`、npm `11.13.0`。仅使用 npm；所有直接依赖精确版本写入 package.json，传递依赖由唯一 package-lock.json 锁定。`.npmrc` 开启 save-exact 与 engine-strict。

| 选定依赖                        | 精确版本               | 兼容核验                                                                                         |
| ------------------------------- | ---------------------- | ------------------------------------------------------------------------------------------------ |
| Vue / Router / Pinia            | 3.5.46 / 4.6.5 / 4.1.0 | Router 4 要求 Vue ^3.5.0，Pinia 要求 Vue ^3.5.11；本组合满足                                     |
| Element Plus / Axios            | 2.14.8 / 1.21.1        | Element Plus 要求 Vue ^3.3.7                                                                     |
| Vite / plugin-vue               | 8.4.0 / 6.0.11         | Vite 要求 Node ^20.19.0 或 >=22.12.0，插件包含 Vite 8 支持；本机满足                             |
| TypeScript / vue-tsc            | 6.0.3 / 3.3.14         | vue-tsc 要求 TS >=5.0.0；刻意不选查询时的 TS 7.0.2，因 typescript-eslint 的范围为 >=4.8.4 <6.1.0 |
| Vitest / Vue Test Utils / jsdom | 5.1.2 / 2.6.0 / 31.0.1 | Vitest 支持 Vite 8 与 Node 24；jsdom 要求 Node ^24.15.0，本机满足                                |
| ESLint / typescript-eslint      | 10.15.0 / 8.74.0       | TS 6.0.3 在支持范围；eslint-plugin-vue 10.12.1 支持 ESLint 10                                    |
| Prettier                        | 3.10.1                 | eslint-config-prettier 10.1.8 关闭冲突格式规则                                                   |

版本事实来自维护者发布的 npm 官方元数据：`https://registry.npmjs.org/<包名>/<版本>` 中的 engines/peerDependencies；Vite 官方要求另核对 `https://vite.dev/guide/`（Node 20.19+、22.12+，部分模板要求更高）。这里记录本次实际选定版本，不承诺其永远为最新版。Router 4 为本步选择，不为追新升级 Router 主版本。包内 `engines` 进一步固定本次验证的 Node 24.15+ 与 npm 11.13+ 系列。

## 依赖审计与已知限制

2026-11-27（Asia/Shanghai）执行 `npm audit --json`，实际结果为 5 项 moderate、0 项 high/critical；5 项是受影响的依赖包，不代表 5 条独立公告。`npm audit --omit=dev --json` 实测为 0 项漏洞。风险链全部标记为开发依赖：`@vue/test-utils@2.6.0 → js-beautify@2.0.3 → editorconfig@3.0.2 / glob@13.0.7 → minimatch@10.2.6`。

| 公告                                                                       | 锁定版本与影响                                                                                  | 维护者公布的修复版本 |
| -------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------- | -------------------- |
| `GHSA-3g3m-2fjr-6pw4`，`https://github.com/advisories/GHSA-3g3m-2fjr-6pw4` | glob 13.0.7 落入受影响范围，取消遍历后可能仍继续访问文件树                                      | glob 14.0.2          |
| `GHSA-g3hv-75wg-m249`，`https://github.com/advisories/GHSA-g3hv-75wg-m249` | 两个嵌套 minimatch 均为 10.2.6，特定模式可能放大 CPU/内存消耗；根级 minimatch 11.0.9 不在此范围 | minimatch 11.0.1     |

同日查询 npm 官方元数据确认：js-beautify 2.0.3 仍要求 glob `^13.0.6` 和 editorconfig `^3.0.2`，editorconfig 3.0.2 要求 minimatch `~10.2.4`，glob 13.0.7 要求 minimatch `^10.2.2`。现有范围内没有安全修复；查询时可用的 glob 14.0.6、editorconfig 4.0.1 和 minimatch 11.0.9 均需要越过上述传递依赖主版本。保留该开发测试链的已知风险，未使用 `audit fix --force`、跨主版本 override 或未经验证的降版冒充修复。生产审计为零不消除开发环境中的风险，待上游提供兼容更新后应重新审计和回归。

## 安装与命令

在本目录运行：

```powershell
npm ci
# 如需改开发端口/代理，可复制安全示例；默认配置已可直接运行。
Copy-Item .env.example .env
npm run dev
```

| 命令                 | 用途                                                |
| -------------------- | --------------------------------------------------- |
| npm run dev          | 默认 127.0.0.1:5173，端口被占用时报错，不静默换端口 |
| npm run format       | 对前端受支持文件应用格式                            |
| npm run format:check | 只检查格式，不修改文件                              |
| npm run lint         | ESLint，任何警告视为失败                            |
| npm run typecheck    | vue-tsc 严格类型检查                                |
| npm run test         | Vitest 一次性运行；当前为 HTTP Mock 与 Vue 组件测试 |
| npm run test:watch   | 本地测试监听                                        |
| npm run build        | 先类型检查，再构建生产静态包至 dist                 |
| npm run preview      | 本地预览 dist；不是本版生产托管方案                 |

## 配置及健康状态

- 浏览器默认请求同源相对路径 `/api`，可用 `VITE_API_BASE_PATH` 配置同源绝对路径，拒绝外部 URL。生产包不写入开发代理目标或 localhost。VITE_ 变量会进入浏览器，禁止写任何密钥。
- 开发服务器通过不带 VITE_ 的 `JOYFIT_FRONTEND_HOST`、`JOYFIT_FRONTEND_PORT`、`JOYFIT_BACKEND_PROXY_TARGET` 配置，默认 127.0.0.1:5173 → 127.0.0.1:8000。代理覆盖 `/api`、`/avatar`、`/uploads/avatar`；同源请求无需默认打开跨域。
- 页面进入与“重新检查”按钮实际读取 `/api/health/live` 和 `/api/health/ready`，请求有 10 秒超时。不会发送模拟值，也不会为了 HTTP 503 清会话或显示虚假正常。会话能力见下节，健康读取明确使用public模式，不发送Bearer。
- live 正确结构是 HTTP 200、code=200、data.status=ok；步骤 03 的 ready 在缺库、必要迁移或连接完整性未就绪时返回 HTTP 503、code=503、data.status=notReady，显式迁移且检查通过后返回 HTTP 200、code=200、data.status=ready。所有响应要求安全 message 与 UTC Z timestamp。
- ready 的预期 503 是可显示的“尚未就绪”，网络失败或响应结构错误单独显示“检查失败”；两项读取分别落状态，检查期间禁用重复点击。
- 健康端点的完整规范仍以 `../docs/API_CONTRACT.md` 为准。Vitest的Mock/本地Axios adapter结果与真实浏览器联调分别记录，实际命令与结果见[STEP_16](../docs/development/logs/STEP_16.md)；16历史模块级登录调用不代表表单验收；17另有实际注册/登录表单和公共业务流程证据。
- 依赖目录、构建产物和本地 .env 由仓库根忽略规则排除；package-lock.json、源码与安全示例必须入库。

## 会话、路由与请求边界

- Pinia `useSessionStore`是身份/权限的唯一真相；持久缓存仅含版本、Token和UTC到期时间，不保存可作授权依据的用户/角色/权限。恢复时必须通过真实`GET /api/me`，核验中和403/503失败时关闭受限内容；网络故障保留可重试凭据，401才清仍匹配的会话。
- `capture/isCurrent/clearIfCurrent`绑定会话代次与Token，检查时同步收敛实际localStorage，覆盖storage事件尚未到达的窗口。跨标签换号、到期和权限/角色变化后不让旧受限内容继续留屏。存储被浏览器拒绝时只使用当前页内存，并明确提示无法跨页保存。
- Axios在请求调用阶段同步绑定原会话；禁止外部URL、Basic认证和任意baseURL覆盖。响应先校验会话，再校验`code/message/data/timestamp`。旧成功/旧401/旧注销不能污染新账号，403保留登录；错误对象不包含原始Axios配置/响应、Token或密码，不自动重放写请求。
- `requestData<T>({url:'/...',method,signal,sessionMode})`返回envelope.data；默认session模式，登录/注册和公共读取显式public。健康ready是唯一显式接收503/notReady的调用，其他503仍是错误。PATCH的undefined由JSON自然省略，显式null保持清空语义。
- login/refresh只接收服务器安全Schema；bootstrap及同代刷新single-flight，不引入独立refresh-token或后台自动重试。注销成功/401正常结束；网络或其他失败仍只清匹配的本地会话并抛错，界面明确“本地退出，服务端注销未确认”，提示只绑定本次实际清理后的快照。退出会等待同会话已在途刷新并吊销该次明确的新Token；期间同会话新刷新拒绝409、重复退出合并，真正换号不受旧退出影响。
- 路由先await权威bootstrap，再检查角色和精确权限；返回地址仅允许已注册内部目的地。`PermissionGate`显式支持角色及权限all/any，不给ADMIN通配授权；所有后端功能和对象归属校验仍由后端执行。

## 通用交互使用约定

`useLatestRequest`绑定会话和本次请求代数，取消旧请求并忽略其成功、错误和finally；卸载/KeepAlive失活会中止，重新激活不自动重放写操作。`usePagedQuery`只接受后端分页结构，筛选/size变化回第1页，删除末页后有界回退，不抓全量再切片。分页读取在缓存面板重新激活时由业务页面显式刷新。

所有异步校验放入独立validate参数，真正task应立即发出带signal的请求；保存前即时上锁，校验后由工具再次检查原账号/表单/上传状态：

```ts
const upload = useImageUpload({ formKey, active })
const save = useSubmitLock(formKey, upload.uploading)
await save.run(
  (signal) => requestData({ method: 'PATCH', url: '/me/profile', data: patch, signal }),
  { validate: (signal) => validateForm(signal) },
)
```

`useImageUpload`、`ImageUploadField`使用唯一FormData文件字段，不手写multipart Content-Type；客户端只预检PNG/JPEG和5 MiB，真实解码/重编码、像素和持久配额由后端负责。hook返回和组件绑定前均再次检查原会话与当前图片identity；结果须仍属于原账号、字段、活动表单和上传代数，上传未结束不能保存；上传成功只取得图片引用，不等于资料已保存。关闭/失活/卸载清理请求和父busy状态。`SafeImage`对缺图显示明确占位，不伪造上传成功；文本通过Vue插值转义，禁止v-html显示后端业务文本。

`PageState`提供加载、错误重试、空数据状态，保留slot挂载以保留草稿；`AppPagination`仅发出合法page/size变化，增长列表由服务端分页。17公共与论坛页面已消费这些工具；18—20工作台继续复用。组件Mock不等于真实浏览器业务验收。

## 本机步骤16环境与验收

2026-11-29（Asia/Shanghai）系统Node24.11.1/npm11.6.2低于既有engines要求，本步使用已提供的Node24.22.3及忽略目录内固定npm11.13.0，`npm ci`按原锁安装272包；未修改package.json、唯一package-lock.json或全局运行时。两端依赖/运行产物仍忽略。上文2026-11-27审计结果为历史事实，本步没有重新执行npm audit或声称风险已消失。

日常门禁保持`npm run test/lint/typecheck/format:check/build`。真实服务/浏览器验收脚本为根目录`scripts/verify_step16.py`，支持显式`--node`、`--playwright-module`、`--browser-executable`及`--artifacts-dir`；它只使用正式Alembic临时文件库、随机合成凭据和本脚本的进程句柄，不写默认运行库、不打印凭据。详细结果、失败修正与未验证边界以[STEP_16](../docs/development/logs/STEP_16.md)和[脱敏摘要](../docs/development/checks/step16-verification.json)为准。

## 步骤17公共内容与认证验收

377项前端测试、lint/typecheck/format/build通过，原有依赖锁和工具环境沿用，无依赖升级或重新安全审计。新`api/auth.ts`只投影认证允许字段并支持AbortSignal；登录成功仅允许本次明确接受的会话快照继续跳转，离页或跨标签换号后旧结果不能覆盖身份。

门店地图可选`VITE_AMAP_JS_KEY`（浏览器公开Key，会进入客户端包，禁止填服务端私钥）。不配置时无外部地图请求，继续展示地址、电话和有效坐标；加载脚本与SDK有超时/失败降级，真实外部Key/服务未验证。活动仅展示日期/原状态，取消及过期不制造报名成功。

论坛摘要、正文、评论、点赞昵称分别分页。任意深度回复平铺保留parentId，本页父评论可锚点跳转，跨页显示父ID；契约没有单条评论GET，不臆造接口。标题/正文/昵称纯文本转义；发帖、评论、收藏和点赞同时受精确权限、原账号和原目标保护，403保留登录。个人历史、资料、头像与七天课表在18接入。

真实验收脚本`scripts/verify_step17.py`使用正式Alembic临时文件库、六域各12条合成记录和十二级评论链，通过实际注册/登录DOM及真实HTTP完成业务操作，无网络Mock；四张截图与脱敏结果位于忽略`runtime/checks/step17`，入库摘要见[验证摘要](../docs/development/checks/step17-verification.json)。

## 步骤18个人工作台验收

会员`/user`与教练`/coach`已接入资料/头像、手机号/密码、只读会员期限、动作/课程收藏分页、所属门店七天课表和本人论坛/门店历史。课表按上海日期跨午夜刷新，展示服务端有效时长；历史只读取。写入口绑定发起代数、最终权限和原表单/目标，上传最终发送前也阻止同步换号的旧文件；无上传码仍可按资料写权限清除已有头像。凭据更新先完成登录导航再只清原会话，避免根App守卫覆盖导航。

最终35文件461项及lint/typecheck/format/build通过。正式Alembic临时SQLite/Uvicorn/Vite/Chrome十类真实DOM/HTTP流程、桌面与移动四截图通过，pageErrors=0。准确命令、早期失败和修复见[STEP_18](../docs/development/logs/STEP_18.md)。19—21按步骤继续。
