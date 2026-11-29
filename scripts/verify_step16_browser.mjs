// 凭据只从stdin读取；不转发控制台、请求、响应、堆栈或原始错误。
import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

let browser;
let stage = "读取私有浏览器输入";
let pageErrors = 0;
const checks = [];
const screenshots = [];
const requireCheck = (condition) => {
  if (!condition) throw new Error("verification failed");
};
process.once("SIGTERM", () => {
  void (async () => {
    await browser?.close().catch(() => undefined);
    process.exit(1);
  })();
});

try {
  let privateInput = "";
  for await (const chunk of process.stdin) privateInput += chunk;
  const input = JSON.parse(privateInput);
  const base = new URL(input.baseUrl);
  requireCheck(base.protocol === "http:" && base.hostname === "127.0.0.1");
  stage = "启动隔离Chromium";
  const { chromium } = input.playwrightModule
    ? await import(pathToFileURL(input.playwrightModule).href)
    : await import("playwright");
  browser = await chromium.launch({
    headless: true,
    ...(input.browserExecutable
      ? { executablePath: input.browserExecutable }
      : {}),
  });
  const context = await browser.newContext({
    viewport: { width: 1366, height: 900 },
    locale: "zh-CN",
    timezoneId: "Asia/Shanghai",
  });
  context.on("page", (page) => {
    page.on("pageerror", () => {
      pageErrors += 1;
    });
  });
  const page = await context.newPage();
  page.setDefaultTimeout(15_000);
  const to = (path) => new URL(path, input.baseUrl).href;
  const identity = (target) =>
    target.evaluate(async () => {
      const { useSessionStore } = await import("/src/stores/session.ts");
      const store = useSessionStore();
      return {
        role: store.user?.roleId ?? null,
        phase: store.phase,
        authenticated: store.authenticated,
      };
    });
  const login = (target, role) =>
    target.evaluate(
      async ({ username, password }) => {
        const { useSessionStore } = await import("/src/stores/session.ts");
        const store = useSessionStore();
        await store.login({ username, password });
        return { role: store.user?.roleId, authenticated: store.authenticated };
      },
      { username: input.accounts[String(role)], password: input.password },
    );
  const waitRole = (target, role) =>
    target.waitForFunction(async (expected) => {
      const { useSessionStore } = await import("/src/stores/session.ts");
      const store = useSessionStore();
      return store.phase === "authenticated" && store.user?.roleId === expected;
    }, role);
  let verifiedMe = 0;
  page.on("response", (response) => {
    if (
      new URL(response.url()).pathname === "/api/me" &&
      response.status() === 200
    )
      verifiedMe += 1;
  });

  stage = "真实健康接口及匿名受限路由";
  await page.goto(to("/"));
  await page.waitForFunction(
    () => document.querySelectorAll('[data-state="healthy"]').length === 2,
  );
  await page.goto(to("/admin"));
  await page.waitForURL((url) => url.pathname === "/session");
  requireCheck((await page.locator("#workspace-heading").count()) === 0);
  checks.push(
    "Real live/ready 200 through Vite proxy and anonymous admin recovery",
  );

  stage = "四角色模块登录路由与权威会话恢复";
  const homes = { 1: "/admin", 2: "/manager", 3: "/user", 4: "/coach" };
  const labels = {
    1: "管理员入口",
    2: "店长入口",
    3: "会员入口",
    4: "教练入口",
  };
  for (const role of [1, 2, 3, 4]) {
    const logged = await login(page, role);
    requireCheck(logged.role === role && logged.authenticated);
    await page.goto(to(homes[role]));
    await page.locator("#workspace-heading").waitFor();
    requireCheck(
      (await page.locator("#workspace-heading").textContent()).trim() ===
        labels[role],
    );
    const previous = verifiedMe;
    await page.reload();
    await page.locator("#workspace-heading").waitFor();
    requireCheck(verifiedMe > previous);
    const state = await identity(page);
    requireCheck(state.role === role && state.authenticated);
    await page.goto(to(role === 1 ? "/user" : "/admin"));
    await page.waitForURL((url) => url.pathname === "/forbidden");
    requireCheck((await identity(page)).role === role);
    const forbidden = await page.evaluate(
      async (path) => {
        const { requestData, ApiError } = await import("/src/api/http.ts");
        const { useSessionStore } = await import("/src/stores/session.ts");
        let status = 0;
        try {
          await requestData({ url: path, method: "GET" });
        } catch (error) {
          status = error instanceof ApiError ? error.status : -1;
        }
        return { status, authenticated: useSessionStore().authenticated };
      },
      role === 1 ? "/manager/store" : "/admin/statistics",
    );
    requireCheck(forbidden.status === 403 && forbidden.authenticated);
  }
  checks.push(
    "Four role entries, reload GET /api/me authority and route/HTTP403 preserve login",
  );

  stage = "双标签共享存储与旧受限页面隐藏";
  await login(page, 1);
  await page.goto(to("/admin"));
  await page.locator("#workspace-heading").waitFor();
  const second = await context.newPage();
  await second.goto(to("/session"));
  await waitRole(second, 1);
  await login(second, 3);
  await waitRole(page, 3);
  await page.waitForURL((url) => url.pathname !== "/admin");
  requireCheck((await page.locator("#workspace-heading").count()) === 0);
  requireCheck((await identity(page)).role === 3);
  checks.push(
    "Two real tabs share storage and remove stale restricted content after account switch",
  );

  stage = "篡改缓存身份不能提高权限";
  await page.evaluate(async () => {
    const { SESSION_STORAGE_KEY } = await import("/src/stores/session.ts");
    const cached = JSON.parse(localStorage.getItem(SESSION_STORAGE_KEY));
    localStorage.setItem(
      SESSION_STORAGE_KEY,
      JSON.stringify({
        ...cached,
        roleId: 1,
        permissions: ["admin:select"],
        user: { userId: 1, roleId: 1 },
      }),
    );
  });
  await page.goto(to("/admin"));
  await page.waitForURL((url) => url.pathname === "/forbidden");
  requireCheck((await identity(page)).role === 3);
  checks.push(
    "Forged cached role/permissions cannot replace GET /api/me authority",
  );

  stage = "真实PNG上传与代理读取";
  const uploaded = await page.evaluate(async () => {
    const { uploadImage } = await import("/src/api/uploads.ts");
    const canvas = document.createElement("canvas");
    canvas.width = 2;
    canvas.height = 2;
    const brush = canvas.getContext("2d");
    brush.fillStyle = "#ff6b35";
    brush.fillRect(0, 0, 2, 2);
    const blob = await new Promise((resolve) =>
      canvas.toBlob(resolve, "image/png"),
    );
    const image = await uploadImage(
      new File([blob], "synthetic.png", { type: "image/png" }),
    );
    const response = await fetch(image.url);
    return {
      status: response.status,
      type: response.headers.get("content-type"),
      width: image.width,
      height: image.height,
    };
  });
  requireCheck(
    uploaded.status === 200 &&
      uploaded.type === "image/png" &&
      uploaded.width === 2 &&
      uploaded.height === 2,
  );
  checks.push(
    "Actual canvas PNG upload with module API and same-origin binary read",
  );

  stage = "桌面与移动页面尺寸";
  await mkdir(input.artifactsDir, { recursive: true });
  for (const [name, width, height, path] of [
    ["step16-desktop.png", 1366, 900, "/"],
    ["step16-mobile.png", 390, 844, "/session"],
  ]) {
    await page.setViewportSize({ width, height });
    await page.goto(to(path));
    if (path === "/")
      await page.waitForFunction(
        () => document.querySelectorAll('[data-state="healthy"]').length === 2,
      );
    else await waitRole(page, 3);
    const overflow = await page.evaluate(
      () =>
        Math.max(
          document.documentElement.scrollWidth,
          document.body.scrollWidth,
        ) >
        innerWidth + 1,
    );
    requireCheck(!overflow);
    await page.screenshot({ path: join(input.artifactsDir, name) });
    screenshots.push({ name, width, height, horizontalOverflow: false });
  }
  checks.push("1366x900 and 390x844 screenshots with no horizontal overflow");

  stage = "原子刷新和注销真实旧会话失效";
  const refreshed = await page.evaluate(async () => {
    const { useSessionStore } = await import("/src/stores/session.ts");
    const store = useSessionStore();
    const old = store.capture().token;
    await store.refresh();
    const response = await fetch("/api/me", {
      headers: { Authorization: `Bearer ${old}` },
    });
    return {
      oldStatus: response.status,
      changed: store.capture().token !== old,
      authenticated: store.authenticated,
    };
  });
  requireCheck(
    refreshed.oldStatus === 401 && refreshed.changed && refreshed.authenticated,
  );
  const loggedOut = await page.evaluate(async () => {
    const { useSessionStore } = await import("/src/stores/session.ts");
    const store = useSessionStore();
    const old = store.capture().token;
    await store.logout();
    const response = await fetch("/api/me", {
      headers: { Authorization: `Bearer ${old}` },
    });
    return {
      oldStatus: response.status,
      anonymous: store.phase === "anonymous" && store.capture().token === null,
    };
  });
  requireCheck(loggedOut.oldStatus === 401 && loggedOut.anonymous);
  checks.push(
    "Atomic refresh and logout make previous actual bearer sessions return HTTP401",
  );

  stage = "刷新与退出并发不会复活会话";
  await login(page, 3);
  const concurrentExit = await page.evaluate(async () => {
    const { useSessionStore } = await import("/src/stores/session.ts");
    const store = useSessionStore();
    const old = store.capture().token;
    let rotated = null;
    const rotating = store.refresh().then(() => {
      rotated = store.capture().token;
    });
    const ending = store.logout();
    await Promise.all([rotating, ending, store.logout()]);
    const statuses = await Promise.all(
      [old, rotated].map(async (token) => {
        const response = await fetch("/api/me", {
          headers: { Authorization: `Bearer ${token}` },
        });
        return response.status;
      }),
    );
    return {
      rotated: typeof rotated === "string" && rotated !== old,
      statuses,
      anonymous: store.phase === "anonymous" && store.capture().token === null,
    };
  });
  requireCheck(
    concurrentExit.rotated &&
      concurrentExit.anonymous &&
      concurrentExit.statuses.every((status) => status === 401),
  );
  checks.push(
    "Concurrent refresh and duplicate logout revoke the rotated session without reviving login",
  );
  requireCheck(pageErrors === 0);
  const browserVersion = browser.version();
  await context.close();
  await browser.close();
  browser = undefined;
  process.stdout.write(
    JSON.stringify({
      result: "passed",
      pageErrors,
      checks,
      screenshots,
      networkMock: false,
      loginMethod: "real store module API; step17 login form not exercised",
      browserVersion,
      nodeVersion: process.version,
    }),
  );
} catch {
  await browser?.close().catch(() => undefined);
  process.stdout.write(
    JSON.stringify({ result: "failed", stage, pageErrors, networkMock: false }),
  );
  process.exitCode = 1;
}
