# JoyFit 前端工程骨架

当前工程推进至步骤 03，前端继续使用步骤 02 建立的 Vue 3、TypeScript、Vite、Router、Pinia、Element Plus、Axios，以及真实健康接口的可视化读取。步骤 03 增加后端正式 SQLite 迁移和就绪检查；没有登录、注册或业务工作台，页面不以静态数据模拟业务成功。品牌名称、橙色与深色页头来自旧首页，不在本步重新设计业务 UI。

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
- 页面进入与“重新检查”按钮实际读取 `/api/health/live` 和 `/api/health/ready`，请求有 10 秒超时。不会发送模拟值，也不会为了 HTTP 503 清会话或显示虚假正常。当前尚未实现任何会话功能。
- live 正确结构是 HTTP 200、code=200、data.status=ok；步骤 03 的 ready 在缺库、必要迁移或连接完整性未就绪时返回 HTTP 503、code=503、data.status=notReady，显式迁移且检查通过后返回 HTTP 200、code=200、data.status=ready。所有响应要求安全 message 与 UTC Z timestamp。
- ready 的预期 503 是可显示的“尚未就绪”，网络失败或响应结构错误单独显示“检查失败”；两项读取分别落状态，检查期间禁用重复点击。
- 健康端点的完整规范仍以 `../docs/API_CONTRACT.md` 为准。Vitest 的 Mock 结果不是实际运行证据；真实后端、Vite 代理与浏览器验收以对应步骤日志记录为准，步骤 02 的健康页验收不代表业务流程已经实现。
- 依赖目录、构建产物和本地 .env 由仓库根忽略规则排除；package-lock.json、源码与安全示例必须入库。
