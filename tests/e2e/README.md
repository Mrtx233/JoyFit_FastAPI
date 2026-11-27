# 真实端到端验收

步骤02仅验证骨架真实健康接口，不代表登录、权限或业务流程通过。后续Playwright业务测试在步骤21统一覆盖，使用隔离的数据与服务，不以Mock接口冒充真实联调。

本步真实HTTP入口为根 `scripts/Test-Step02.ps1`。本轮还用预装Playwright 1.62.1驱动真实Chrome无头浏览器，无网络拦截：验证页面显示200/ok与503/notReady、点击“重新检查”产生新真实请求、无pageerror，以及1366px/390px视口布局。该临时验收脚本、截图和浏览器原始报告放入被忽略的 `runtime/step02-smoke/`；脱敏摘要及工具版本记入 `docs/development/logs/STEP_02.md`。桌面自动化工具初始化失败，浏览器通过证据来自实际Playwright/Chrome；完整业务端到端仍留步骤21。
