# 步骤16：前端路由、权威会话、同源请求与通用组件

日期时间：2026-11-29 12:47，Asia/Shanghai（初稿记录12:29，本次恢复验收至12:47）。
项目路径：`/Users/malyu/Downloads/PythonCode/JoyFit_FastAPI`。
当前分支：`codex/fastapi-rebuild`。
父提交：`a8ee8217115c667400cee8ad6f795f711f6c2e1a`。

## 目标与前置状态

用户明确继续16；15已独立提交。本次恢复时已有52个本步文件的未提交实现、测试及文档，逐项保留并复核，未覆盖或丢弃。已核对根目录、分支、最近提交、AGENTS、总日志、STEP_14/15、功能迁移矩阵、API/权限契约、架构决策及日志模板。前端此前仅有步骤02/03真实健康页和10项测试；后端109个登记操作已完成。本轮只完成16，未提前编写17登录注册/六模块或18—20业务工作台。

前序实现记录已只读复核旧前端实际位置`/Users/malyu/Downloads/JavaSSM/JoyFit_ml/JoyFit_Vue_new`，旧HEAD仍为8706dd0，旧工作区存在既有修改/删除/未跟踪资产；依据当前session/http/guard/latest/upload源码及本项目更严格的规则迁移，未写旧项目。本次两项并行审阅分别核对会话/HTTP和路由/通用交互，并在明确文件范围修复已复现问题；根代理负责会话页面集成、真实浏览器并发回归、文档与最终验收。

## 实际改动

- `frontend/src/types/session.ts`、`api/auth.ts`、`stores/session.ts`：安全读取Schema、固定四角色、服务器权威身份、最小缓存、跨标签同步、会话代次、到期计时、bootstrap/刷新single-flight、登录/注销及当前会话清理。
- `api/http.ts`：同源路径/无Basic认证覆盖、同步绑定发起会话、envelope/状态校验、旧成功/401隔离、403保留会话、脱敏错误与取消/失效错误类型；保留PATCH的未传/null和密码空格。不自动重放写请求。
- `router`、`App.vue`、`layouts/AppLayout.vue`、`PermissionGate`、`SessionView/WorkspaceView/ForbiddenView/NotFoundView`：真实会话恢复与重试、四角色受限入口、角色+精确权限、内部安全返回地址、换号即时隐藏旧受限内容、退出未确认提示；保持橙色/深色品牌。
- `composables/useLatestRequest/useSubmitLock/usePagedQuery/useImageUpload`及`PageState/AppPagination/SafeImage/ImageUploadField`：请求代数/取消、先锁再异步校验、原表单/账号与上传等待、后端分页/末页回退、PNG/JPEG预检/慢上传隔离、KeepAlive失活与卸载清理、缺图回退。
- `api/uploads.ts`及类型：真实FormData唯一file、AbortSignal和同源安全图片结果校验；上传只取得引用，不冒充资料保存。
- `main.ts`、健康API/页面：先安装Pinia并启动跨标签同步，再挂载路由；公开健康不发送Bearer，ready明确接受503；健康页保留真实值并更新阶段说明。
- 16个`*.spec.ts`共203项（相对步骤15新增193项；本次恢复再补13项）覆盖会话、Axios、路由、权限、通用组件、异步提交/分页/上传/KeepAlive，保留原健康10项。
- `scripts/verify_step16.py`、`verify_step16_browser.mjs`：正式Alembic临时库、随机BCrypt cost12凭据、真实Uvicorn/Vite代理/Chrome；仅stdin传递凭据，仅输出脱敏摘要，准确进程句柄清理。
- 根/前端README、API状态说明、权限及迁移矩阵、总日志、本日志和[脱敏摘要](../checks/step16-verification.json)：同步真实状态、用法、命令与未完成边界。

## 接口、数据与兼容性

无后端源码、模型、迁移、权限码或接口语义变化；仍109个登记操作、0003和既有两端依赖锁，未触及默认运行库。API契约首段此前停留13的54/109，现仅校正实现状态；JSON契约映射未改。前端`/`保留健康检查（另有`/health`），`/session`提供真实会话状态/重试/退出，`/admin /manager /user /coach`为当前可信身份入口；不注册空/login或/register页面，其表单留17。

本地缓存只含schema版本、Token和expiresAt，不把缓存角色/权限当授权。恢复必须GET/me；核验中或403/503失败时受限内容关闭但保留可重试凭据，401只清仍匹配的会话。snapshot同时绑定generation和Token，检查时同步读取实际localStorage，覆盖事件到达前窗口；存储不可用时只用当前页内存并提示。刷新是现有Token一次性消费，客户端同代合并；无长效refresh-token或非幂等请求自动重试。

所有请求在调用阶段同步固定会话，公开认证失败不清现有身份；错误对象不保存Axios config/response/request或底层异常。注销401视为已不可用而正常结束；其他失败仍清匹配的本地会话并报告服务端吊销未确认，不清新账号。路由/PermissionGate只改善界面，后端仍检查角色、精确权限及归属。

提交锁在首个await前取得，异步validate独立，完成后由工具核对原会话/表单/上传状态再调用真正task；task立即发送带signal的请求。上传从hook结果到组件emit前再次核对账号、formKey、active、disabled和结果identity，busy即时同步并在卸载时释放。分页回退固定请求时上下文；KeepAlive失活会中止/清理，激活不自动重放写入。Vue插值展示文本，不用v-html展示业务内容。

## 验证

系统Node24.11.1/npm11.6.2低于既有engines；使用运行时提供的Node24.22.3及忽略目录`runtime/tools/frontend-npm`固定npm11.13.0。无全局安装、engine豁免、依赖升级或锁修改。下表npm在frontend运行，PATH首位为兼容Node，通过`node ../runtime/tools/frontend-npm/node_modules/npm/bin/npm-cli.js`执行。

| 命令或操作 | 数据/环境 | 实际结果 | 证据位置 |
| --- | --- | --- | --- |
| 固定npm11.13.0隔离安装；`npm ci --cache /private/tmp/joyfit-step16-npm-cache --no-audit` | 兼容Node、原package-lock | 成功安装272包，锁与HEAD逐字节相同 | 终端及摘要 |
| 首轮完整`npm run test`及lint/typecheck/format/build | Vitest/jsdom、Vue Test Utils、Mock HTTP及真实Axios本地adapter | 14文件173通过；全部门禁通过，随后补充最终接收/失活回归 | 终端 |
| 恢复首轮`npm run test/lint/typecheck/format:check/build` | 既有190项草稿、Mock/本地adapter | 16文件190通过，2.49秒；全部门禁通过 | 终端 |
| 本次修复后`npm run test` | 同上；非真实SQLite/服务 | **16文件203通过、0失败**，2.58秒，含原10项 | 终端及摘要 |
| 最终`npm run lint`、`typecheck`、`format:check` | 全前端 | 全通过，ESLint max-warnings=0 | 同上 |
| 最终`npm run build` | 生产Vite | 1690模块、JS234.30kB/CSS366.06kB，279ms，无大包警告 | 同上 |
| `ruff check/format --check ../scripts/verify_step16.py`、脚本strict mypy、compileall、Node --check | backend cwd，Python3.12.10锁定环境/兼容Node | 全通过，Python脚本1文件 | 同上 |
| `python scripts/verify_step16.py --node … --playwright-module … --browser-executable … --artifacts-dir runtime/checks/step16` | 正式Alembic临时文件SQLite、随机cost12凭据、真实Uvicorn/Vite/Playwright Chrome158.0.8127.38，**无网络Mock** | **通过**：健康200、匿名守卫、四角色重载GET/me、路由/HTTP403保留身份、双标签换号、缓存伪造不提权、真实canvas PNG上传/读取、刷新及注销旧Token401、刷新/重复退出并发后原Token与刷新Token均401、pageerror=0 | runtime脱敏摘要及入库摘要 |
| 两张截图人工查看 | 1366×900健康页、390×844会话页 | 橙/深色品牌保留，文字/导航/按钮无裁切或重叠，无横向溢出 | 截图位于忽略runtime/checks/step16；摘要入库 |

真实浏览器通过模块API调用store.login，不是用户登录表单测试，`loginFormVerified=false`；203单元/组件测试也不冒充真实端到端业务。未重复上步完整后端2459项，因本步未改后端；本步真实服务使用其正式文件库与当前业务接口。

本机最终真实浏览器命令（cwd为项目根目录）：

```sh
PYTHONPATH=backend /private/tmp/joyfit-step07-locked-env/bin/python scripts/verify_step16.py --node /Users/malyu/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --playwright-module /Users/malyu/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright/index.mjs --browser-executable '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' --artifacts-dir runtime/checks/step16
```

## 问题与处理

- 首次普通沙箱安装固定npm被网络权限拒绝；确认未安装完成后，按准确命令授权安装，再以原锁npm ci通过。未用系统低版本或关闭engine检查绕过。
- 只读安全审阅用真实Axios adapter复现异步request interceptor的排队换号问题（旧稿可能带新Token）；改为同步拦截器并补调用后立即换号测试。异步校验另与写入分离，避免校验期间换号后提交旧稿。
- 根首轮79项专项有3失败：两项误用Promise对象相等断言（Pinia包装action会产生不同Promise，但共享实际请求），改为验证单次调用并等待双方；另一项是旧健康阶段文字断言，按本步实际说明更新。此前63项受影响专项及190完整通过。
- ESLint拒绝控制字符正则，改等价字符码判断，未放宽校验。一次编辑相对路径重复前缀在读取阶段失败，核对后改正，无部分源码写入。
- 路由初验1项夹具未模拟匿名/同代single-flight；组件初验1项静态input夹具重渲染覆盖草稿、后续1项VTU卸载后emitted记录假设错误，分别改为真实状态/父监听断言。没有为过测放宽业务边界。
- 进一步审阅补齐上传最后await接收门、busy卸载释放、删除分页原上下文及KeepAlive失活，此前新增13项回归；当时完整门禁190项通过。

- 本次恢复审阅实际复现直接消费上传hook时，结果已写入后同步换号/reset/新上传仍可返回旧图片；补原会话和当前图片identity最终校验，新增3项同步回归，上传专项14项通过。
- 本次恢复审阅复现refresh在途时logout先注销旧Token、刷新响应随后使身份复活；改为退出等待本次明确刷新后代，再吊销该Token，同会话新刷新拒绝409、重复退出合并；真正换号不受旧退出影响。新增9项会话回归，session/http/auth专项82项通过。
- 页面原先以发起代次+1推断本地清理，跟随刷新后会漏网络失败提示。改为安全`LogoutUnconfirmedError.clearedSnapshot`（只含清理后的代次和null Token），页面仅在该快照仍当前时提示，新增1项双代次UI回归；错误不保留底层cause/config/旧Token。
- 203项通过后的lint发现新测试`typeof import()`违反既有类型导入规范，改为type-only namespace后lint/typecheck/format/build全部通过；没有改运行逻辑或放宽规则。恢复首次普通沙箱真实验收在服务/代理启动阶段失败，按准确命令授权后通过；最终新增真实浏览器刷新/重复退出并发验收再次通过，不把失败推断为业务成功。
- 提交前检查52个文件的UTF-8/LF、局部写入范围/无符号链接、文档链接、JSON/脚本语法、私钥及完整JWT探针，核对两端锁与后端无改动；只暂存本步清单并审阅完整差异及`git diff --cached --check`。
- 首次暂存被沙箱拒绝创建本项目`.git/index.lock`，读取暂存区确认仍为空，再对准确52文件清单使用工具授权成功暂存；未修改Git身份、分支或全局信任配置。

## 遗留事项与影响

17的登录注册/公共六模块/地图/论坛页面、18—20业务工作台、21完整浏览器业务回归和22 Windows交付/同源托管/备份恢复尚未完成。真实浏览器本轮只验基础模块，Windows及外部地图未验；旧真实脏数据全量导入仍被严格预检阻断。本步未重新npm audit，步骤02记录的开发测试链风险不因此消失。浏览器缓存仍是Bearer凭据，部署需按既定同源和站点脚本安全边界，未新增假支付/报名/预约能力。

## 回滚方式

以新revert提交撤销本步源码/文档，不重置共享历史、不清目录。无数据库迁移或运行数据改动，无须回滚正式结构；临时验收库自动清理。客户端缓存仅属本步schema版本，代码回退后的旧客户端不得把它当角色授权；按各版本会话退出/凭据失效流程处理，不通过删运行库回退。截图和依赖在忽略目录，不提交。

## 下一步

16验收独立提交后停止。下一步17：真实登录注册表单和公共六模块/地图降级/论坛，使用本步会话、请求、分页、提交和上传组件，继续保留旧会话/乱序/表单及文本安全边界。
