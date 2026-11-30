# 步骤18：会员与教练工作台、个人资料及七天课表

日期时间：2026-11-30 18:25，Asia/Shanghai。
项目路径：`/Users/malyu/Downloads/PythonCode/JoyFit_FastAPI`（同一独立重构仓库的本机路径）。
当前分支：`codex/fastapi-rebuild`。
父提交：`940a7283811fb7b0d7018ebdaae6c2bd5d8995bd`。
状态：步骤18实现与最终门禁、真实浏览器及截图验收完成；按用户连续要求，本步独立提交后进入19。

## 目标与前置状态

恢复用户明确保留的步骤18未提交改动：profile/schedule/favorites API、上海日期工具、会员及教练入口。开始时最近提交为17，5个已跟踪前端文件修改及personal/API/日期工具未跟踪文件全部保留；未切分支、未重复初始化、未改旧项目。此前曾通过的前端门禁不作为本轮证据。本轮按18验收提交后再进入19、20、21的顺序推进，未跨步骤编码。

## 实际改动

- `frontend/src/api/profile.ts`及测试：本人安全档案/当前门店、PATCH允许字段及显式null清空、密码专用三字段和重新登录响应；验证user/profile归属，只投影安全字段。
- `api/favorites.ts`及测试：本人动作/课程收藏的真实分页、嵌套安全目标、ID/页数/非负total校验；取消使用幂等DELETE，删除末页后重取并有界回退。
- `api/schedule.ts`与`useShanghaiDate.ts`及测试：当前门店七天分页、只正常排期；上海日期/真实时长/跨午夜自动换窗口、焦点及页面可见恢复补齐日期、清理定时器。
- `api/personalHistory.ts`及测试：本人帖子、评论、点赞及门店历史服务端分页，按资源区分读取权限及当前账号，保留隐藏记录和未绑定标记。
- `views/personal`：会员/教练独立入口复用个人工作台；资料/头像/手机号/密码、只读会员等级/开卡及到期日、动作/课程收藏、所属门店和历史。课表与历史拆为业务组件，样式提为scoped资源，主工作台按业务拆分。无教练专属课表、预约、报名、收费或签到。
- 修复初始化时提前引用收藏分页对象的挂载失败；三个写入口均绑定发起代数、账号、表单/分类/分页、精确权限及最终发送门。切页签、换号、撤权、刷新资料和卸载隔离旧结果；刷新更换头像表单键，上传等待中禁保存。手机号/密码权限独立于完整档案读取，403保留登录。
- 路由接入`/user`及`/coach`，用户名/密码变化后显示凭据更新重登提示。
- `scripts/verify_step18.py`和`verify_step18_browser.mjs`：正式Alembic临时库、随机cost12合成凭据、11项/类收藏与36条七天课表夹具、真实DOM资料/头像/收藏分页/历史四类/改名改密/旧会话失效及教练入口流程；凭据只经stdin，不输出请求/Token/个人资料。最终真实浏览器10类检查与四张桌面/手机截图通过。

## 接口、数据与兼容性

后端、正式0003迁移、109登记操作和两端锁均不变；不新增旧POST切换接口。PATCH只传发生变化的允许字段，null与未传区分；密码保留空格并检验字符及UTF-8 72字节上限。本人等级、开卡及到期日只读，不能修改角色/状态。课表仅当前店，显示上海时间和服务端有效时长；分页中没有某日记录仅说明当前页，不伪报全天无课。论坛历史的公开链接可能因隐藏返回404，未绑定门店标记不回退旧店。默认runtime数据库未使用，真实旧数据全量导入仍未通过严格预检。

## 验证

沿用锁定环境：Python3.12.10、Node24.22.3、npm11.13.0；未安装或升级依赖。前端npm由兼容Node运行`../runtime/tools/frontend-npm/node_modules/npm/bin/npm-cli.js`，不使用系统低版本npm安装。

| 命令或操作 | 数据/环境 | 实际结果 | 证据位置 |
| --- | --- | --- | --- |
| 本轮首轮个人工作台定向测试 | Vitest/VTU、Mock API | 原7项全部失败：收藏提交scope在setup引用未初始化的actionFavorites；最终个人工作台33项通过 | 本轮终端与组件回归 |
| API/日期定向4文件 | Mock HTTP、真实日期工具 | 24项通过；负数收藏总量及休眠跨日/定时器清理有回归 | 对应spec |
| 个人历史API/组件定向 | Mock HTTP、VTU/真实分页工具 | 17项通过，撤权、换号、晚到、空态及403保持登录 | 对应spec |
| **完整前端test** | 35文件，Vitest jsdom/VTU及Mock API，非真实服务 | **461项通过、0失败，5.35秒** | 终端及验证摘要 |
| lint / typecheck / format:check / build | 全前端，生产Vite | 全通过；1784模块，主JS273.89kB，构建351ms | 本轮终端 |
| `/private/tmp/joyfit-step07-locked-env/bin/python -m pytest -q tests/test_me.py tests/test_favorites.py tests/test_scheduling.py tests/test_uploads.py`（backend cwd） | 正式迁移临时文件SQLite及TestClient；非真实浏览器 | **584项通过**，55.23秒，1项既有Starlette/TestClient弃用警告 | 本轮终端 |
| 脚本Ruff/format、strict mypy、compileall、Node --check和Prettier | 本机锁定Python/Node | 两脚本静态通过 | 并行验证终端 |
| 下列真实浏览器命令 | Alembic临时文件库/随机合成凭据 | **最终通过**：正式Alembic临时SQLite/Uvicorn/Vite/Chrome，10类真实DOM/HTTP检查，pageErrors=0；四截图目视无溢出/重叠。早期权限超时及导航失败过程保留下节 | 忽略runtime/checks/step18及工具结果 |

```sh
PYTHONPATH=backend /private/tmp/joyfit-step07-locked-env/bin/python scripts/verify_step18.py --node /Users/malyu/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node --playwright-module /Users/malyu/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright/index.mjs --browser-executable '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' --artifacts-dir runtime/checks/step18
```

## 问题与处理

未沿用历史绿灯：本轮真实发现setup致命错误并修复，补会话同步收敛窗口及提交最终授权回归。本人手机号/密码的Wself与档案读取拆开，档案503不额外阻止写能力。新增课表组件10项回归，精确复现capture同步撤权后多发一次GET；发送前再检查课表权限后全部通过，覆盖月末/年末午夜回第1页、焦点补齐、撤权在途及换代晚到。脚本初用根目录默认格式配置，复验backend的100列配置发现格式差异，已定向格式化并通过Ruff/format/strict mypy/compileall。原单文件超过一千行，抽离课表/历史及样式，不改品牌和信息层级。上轮真实服务启动的两次自动审查超时；用户继续后准确授权命令成功运行，未把超时当作通过。真实浏览器初次发现改名响应成功但根App守卫将显式登录导航覆盖到/session；改为先完成公开登录导航、finally仅清原会话，补真实App/守卫集成及导航期间换号回归。再审修复无上传码仍可清已有头像（仅profile:update）及上传capture同步换号旧file误发送，6项直接断言零上传调用的测试先红后绿；通用上传/KeepAlive40项通过。最终改名、改密、新凭据实际重登、旧Token401、教练资料及双标签退出均通过。

## 遗留事项与影响

18最终浏览器/桌面与移动截图验收完成，最终35文件461项前端门禁全部通过；后端未改，本步受影响584项已通过，完整后端全套留21。19店长、20管理员、21完整回归尚未实施；22 Windows/同源交付仍后续。外部地图提供方、Windows、真实旧数据完整导入及新安全审计未执行。

## 回滚方式

使用新revert撤销本步明确文件，不重置历史；无数据库迁移。测试库均独立临时目录，准确句柄结束本脚本进程，不删除默认运行数据。真实业务凭据变更不能靠Git撤销，须另走业务流程。

## 下一步

本步独立提交后继续19店长工作台，复用已实现本店/人员/会员期限与排课契约及本步前端边界；验收后独立提交，再进入20与21。
