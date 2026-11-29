// 只经stdin传递合成凭据；不输出原始错误、页面内容、请求、响应或Token。
import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

let browser;
let stage = "读取私有浏览器输入";
let pageErrors = 0;
let publicBearer = false;
let externalMapRequests = 0;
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
  context.on("page", (target) => {
    target.on("pageerror", () => {
      pageErrors += 1;
    });
    target.on("request", (request) => {
      const url = new URL(request.url());
      if (
        url.pathname.startsWith("/api/index/") &&
        request.headers().authorization
      )
        publicBearer = true;
      if (url.hostname.endsWith("amap.com")) externalMapRequests += 1;
    });
  });
  const page = await context.newPage();
  page.setDefaultTimeout(15_000);
  const to = (path) => new URL(path, input.baseUrl).href;
  const responseFor = (path, method = "GET", predicate = () => true) => {
    const pending = page.waitForResponse((response) => {
      const url = new URL(response.url());
      return (
        url.pathname === path &&
        response.request().method() === method &&
        predicate(url)
      );
    });
    // DOM失败时仍处理并发等待的拒绝，保持只有固定阶段的安全错误输出。
    void pending.catch(() => undefined);
    return pending;
  };
  const dataOf = async (response, status = 200) => {
    requireCheck(response.status() === status);
    const value = await response.json();
    requireCheck(value.code === status && typeof value.timestamp === "string");
    return value.data;
  };
  const state = () =>
    page.evaluate(async () => {
      const { useSessionStore } = await import("/src/stores/session.ts");
      const session = useSessionStore();
      return {
        role: session.user?.roleId ?? null,
        authenticated: session.authenticated,
        anonymous:
          session.phase === "anonymous" && session.capture().token === null,
      };
    });
  const waitRole = (role) =>
    page.waitForFunction(async (expected) => {
      const { useSessionStore } = await import("/src/stores/session.ts");
      const session = useSessionStore();
      return (
        session.phase === "authenticated" && session.user?.roleId === expected
      );
    }, role);
  const exit = async () => {
    await page.goto(to("/session"));
    const button = page.getByRole("button", {
      name: "退出当前会话",
      exact: true,
    });
    if (await button.count()) await button.click();
    await page.waitForFunction(async () => {
      const { useSessionStore } = await import("/src/stores/session.ts");
      return useSessionStore().phase === "anonymous";
    });
  };
  const login = async (username, password, home) => {
    await page.goto(to("/login?redirect=" + encodeURIComponent(home)));
    const form = page.getByTestId("login-form");
    await form.getByLabel("用户名", { exact: true }).fill(username);
    await form.getByLabel("密码", { exact: true }).fill(password);
    const result = responseFor("/api/auth/login", "POST");
    await form.getByRole("button", { name: "登录", exact: true }).click();
    await dataOf(await result);
    await page.waitForURL((url) => url.pathname === home);
  };

  for (const [path, api, field] of [
    ["/", "/api/index/slogans", "sloganContent"],
    ["/stores", "/api/index/stores", "storeName"],
    ["/actions", "/api/index/actions", "actionName"],
    ["/courses", "/api/index/courses", "courseName"],
    ["/activities", "/api/index/activities", "title"],
    ["/forum", "/api/index/forum/posts", "title"],
  ]) {
    stage = "六模块真实分页" + path;
    const initial = responseFor(api);
    await page.goto(to(path));
    const first = await dataOf(await initial);
    requireCheck(
      first.total === 12 && first.page === 1 && first.totalPages >= 2,
    );
    requireCheck(
      first.records.length > 0 && first.records.length <= first.size,
    );
    await page
      .getByText(first.records[0][field], { exact: false })
      .first()
      .waitFor();
    const second = responseFor(
      api,
      "GET",
      (url) => url.searchParams.get("page") === "2",
    );
    await page
      .getByRole("navigation", { name: "列表分页", exact: true })
      .locator(".btn-next")
      .click();
    const next = await dataOf(await second);
    requireCheck(
      next.page === 2 && next.total === 12 && next.records.length > 0,
    );
    await page
      .getByText(next.records[0][field], { exact: false })
      .first()
      .waitFor();
  }
  checks.push(
    "Six public modules render real server pages; page two is fetched instead of slicing all records",
  );

  stage = "真实省份类型筛选与空态";
  await page.goto(to("/stores"));
  await page
    .locator('#stores-category option[value="100"]')
    .waitFor({ state: "attached" });
  stage = "真实省份空态筛选";
  const emptyStores = responseFor(
    "/api/index/stores",
    "GET",
    (url) => url.searchParams.get("provinceId") === "100",
  );
  await page.locator("#stores-category").selectOption("100");
  requireCheck((await dataOf(await emptyStores)).total === 0);
  await page.getByText("当前筛选暂无门店", { exact: true }).waitFor();
  stage = "真实省份筛选";
  const selectedProvince = responseFor(
    "/api/index/stores",
    "GET",
    (url) => url.searchParams.get("provinceId") === "1",
  );
  await page.locator("#stores-category").selectOption("1");
  const provincial = await dataOf(await selectedProvince);
  requireCheck(
    provincial.records.length > 0 &&
      provincial.records.every((item) => item.provinceId === 1),
  );
  stage = "真实门店类型筛选";
  const selectedType = responseFor(
    "/api/index/stores",
    "GET",
    (url) => url.searchParams.get("storeType") === "2",
  );
  await page.locator("#store-type").selectOption("2");
  const typed = await dataOf(await selectedType);
  requireCheck(
    typed.records.length > 0 &&
      typed.records.every(
        (item) => item.storeType === 2 && item.provinceId === 1,
      ),
  );

  stage = "真实动作关键词筛选与空态";
  await page.goto(to("/actions"));
  await page.locator("#action-keyword").fill("没有匹配的合成关键字");
  const emptyActions = responseFor("/api/index/actions", "GET", (url) =>
    url.searchParams.has("keyword"),
  );
  await page.getByRole("button", { name: "搜索动作", exact: true }).click();
  requireCheck((await dataOf(await emptyActions)).total === 0);
  await page.getByText("当前筛选暂无内容", { exact: true }).waitFor();
  await page.locator("#action-keyword").fill("合成器材");
  const matchingActions = responseFor(
    "/api/index/actions",
    "GET",
    (url) => url.searchParams.get("keyword") === "合成器材",
  );
  await page.getByRole("button", { name: "搜索动作", exact: true }).click();
  const matched = await dataOf(await matchingActions);
  requireCheck(
    matched.total === 10 &&
      matched.records.every((item) => item.applicableEquipment === "合成器材"),
  );
  checks.push(
    "Real province/type and literal keyword filters query the backend; empty matching sets stay honest",
  );

  stage = "门店地图无配置降级及真实详情";
  await page.goto(to("/stores/1"));
  await page
    .getByRole("heading", { name: "JoyFit 演示1店", exact: true })
    .waitFor();
  await page.getByText("地图未配置", { exact: false }).waitFor();
  await page.getByText("合成演示地址", { exact: false }).waitFor();
  await page.getByText("121.4737", { exact: false }).waitFor();
  requireCheck(externalMapRequests === 0);
  for (const [route, title] of [
    ["/stores/100", "合成分页门店1"],
    ["/actions/100", "合成分页动作1"],
    ["/courses/100", "合成分页课程1"],
    ["/activities/100", "合成分页活动1"],
  ]) {
    await page.goto(to(route));
    await page.getByRole("heading", { name: title, exact: true }).waitFor();
    if (route === "/stores/100")
      await page.getByText("休息中", { exact: false }).waitFor();
    if (route === "/activities/100")
      await page.getByText("已取消", { exact: false }).waitFor();
  }
  requireCheck(
    (await page.getByRole("button", { name: /报名|预约|支付/ }).count()) === 0,
  );
  checks.push(
    "Real public details, closed store and cancelled activity remain informational; map without a key keeps address and coordinates usable",
  );

  stage = "真实注册表单与不自动登录";
  await page.goto(to("/register"));
  const register = page.getByTestId("register-form");
  await register
    .getByLabel("用户名", { exact: true })
    .fill(input.registration.username);
  await register
    .getByLabel("手机号", { exact: true })
    .fill(input.registration.phone);
  await register
    .getByLabel("姓名（可选）", { exact: true })
    .fill("合成注册会员");
  await register.getByLabel("密码", { exact: true }).fill(input.password);
  await register.getByLabel("确认密码", { exact: true }).fill(input.password);
  const registered = responseFor("/api/auth/register", "POST");
  await register.getByRole("button", { name: "注册", exact: true }).click();
  const created = await dataOf(await registered);
  requireCheck(created.roleId === 3 && !Object.hasOwn(created, "password"));
  await page.getByText("注册成功，请登录", { exact: false }).waitFor();
  requireCheck((await state()).anonymous);
  await login(input.registration.username, input.password, "/user");
  await waitRole(3);
  await exit();
  checks.push(
    "Actual registration form creates USER without auto-login; newly registered credentials work through the actual login form",
  );

  stage = "四角色真实登录表单重载及403保留会话";
  const homes = { 1: "/admin", 2: "/manager", 3: "/user", 4: "/coach" };
  let meReads = 0;
  page.on("response", (response) => {
    if (
      new URL(response.url()).pathname === "/api/me" &&
      response.status() === 200
    )
      meReads += 1;
  });
  for (const role of [1, 2, 3, 4]) {
    await login(input.accounts[String(role)], input.password, homes[role]);
    await waitRole(role);
    const before = meReads;
    await page.reload();
    await page.locator("#workspace-heading").waitFor();
    await waitRole(role);
    requireCheck(meReads > before);
    const forbidden = await page.evaluate(
      async (path) => {
        const { requestData, ApiError } = await import("/src/api/http.ts");
        const { useSessionStore } = await import("/src/stores/session.ts");
        let status = 0;
        try {
          await requestData({ url: path, method: "GET" });
        } catch (failure) {
          status = failure instanceof ApiError ? failure.status : -1;
        }
        return { status, authenticated: useSessionStore().authenticated };
      },
      role === 1 ? "/manager/store" : "/admin/statistics",
    );
    requireCheck(forbidden.status === 403 && forbidden.authenticated);
    await exit();
  }
  checks.push(
    "Four actual login forms route by authoritative role, reload GET/me and keep login after real HTTP403",
  );
  await login(input.accounts["3"], input.password, "/user");

  stage = "公共详情真实收藏与取消";
  for (const [kind, segment, field] of [
    ["actions", "action-favorites", "actionId"],
    ["courses", "course-favorites", "courseId"],
  ]) {
    await page.goto(to(`/${kind}/100`));
    const put = responseFor(`/api/me/${segment}/100`, "PUT");
    await page.getByRole("button", { name: "收藏", exact: true }).click();
    const saved = await dataOf(await put);
    requireCheck(saved[field] === 100 && saved.favorited);
    const remove = responseFor(`/api/me/${segment}/100`, "DELETE");
    await page.getByRole("button", { name: "取消收藏", exact: true }).click();
    requireCheck((await dataOf(await remove)).favorited === false);
  }
  checks.push(
    "Action and course detail controls persist explicit PUT/DELETE favorite states through real APIs",
  );

  stage = "真实发帖表单与纯文本正文";
  await page.goto(to("/forum"));
  await page.getByText("分享动态", { exact: true }).click();
  await page.getByLabel("动态标题", { exact: true }).fill("合成浏览器发帖");
  await page
    .getByLabel("动态正文", { exact: true })
    .fill("<script>window.__step17Unsafe=true</script> 合成浏览器正文");
  const posting = responseFor("/api/forum/posts", "POST");
  await page.getByRole("button", { name: "发布动态", exact: true }).click();
  const posted = await dataOf(await posting);
  requireCheck(Number.isSafeInteger(posted.postId) && posted.postId > 0);
  await page.goto(to(`/forum/posts/${posted.postId}`));
  await page.getByText("合成浏览器正文", { exact: false }).waitFor();
  requireCheck(await page.evaluate(() => window.__step17Unsafe !== true));
  checks.push(
    "Actual post form persists a post and renders HTML-looking content as inert text",
  );

  stage = "跨页任意深度评论可达与真实回复";
  await page.goto(to("/forum/posts/100"));
  await page.locator('[data-comment-id="100"]').waitFor();
  const comments = page.getByRole("region", { name: "评论", exact: true });
  stage = "深层评论的真实第二页";
  const nextComments = responseFor(
    "/api/index/forum/posts/100/comments",
    "GET",
    (url) => url.searchParams.get("page") === "2",
  );
  await comments
    .getByRole("navigation", { name: "列表分页", exact: true })
    .locator(".btn-next")
    .click();
  requireCheck((await dataOf(await nextComments)).page === 2);
  stage = "跨页父引用和回复按钮";
  const deep = page.locator('[data-comment-id="110"]');
  await deep.waitFor();
  await deep.getByText("位于其他分页", { exact: false }).waitFor();
  await deep
    .getByRole("button", { name: "回复评论 #110", exact: true })
    .click();
  await page.getByLabel("评论内容", { exact: true }).fill("合成浏览器深层回复");
  stage = "提交绑定原父评论的真实回复";
  const reply = responseFor("/api/forum/posts/100/comments", "POST");
  await page.getByRole("button", { name: "发布评论", exact: true }).click();
  const replied = await dataOf(await reply);
  requireCheck(replied.parentId === 110 && replied.postId === 100);
  stage = "新回复在真实末页可见";
  await page.getByText("合成浏览器深层回复", { exact: true }).waitFor();
  requireCheck((await page.locator("img[onerror]").count()) === 0);
  requireCheck(await page.evaluate(() => window.__step17Unsafe !== true));
  checks.push(
    "Twelve-level comment chain remains reachable across server pages; a reply keeps its original parentId and post target",
  );

  stage = "真实点赞取消与昵称分页";
  const like = responseFor("/api/forum/posts/100/like", "PUT");
  await page.getByRole("button", { name: "点赞", exact: true }).click();
  requireCheck((await dataOf(await like)).liked === true);
  await page
    .getByRole("region", { name: "点赞名单", exact: true })
    .getByText("演示一店会员", { exact: false })
    .waitFor();
  const unlike = responseFor("/api/forum/posts/100/like", "DELETE");
  await page.getByRole("button", { name: "取消点赞", exact: true }).click();
  const unliked = await dataOf(await unlike);
  requireCheck(unliked.liked === false && unliked.likeCount === 0);
  checks.push(
    "Real PUT/DELETE likes update authoritative counts and the separately loaded public nickname page",
  );

  stage = "真实双标签切换即时隔离旧受限页";
  await page.goto(to("/user"));
  const second = await context.newPage();
  await second.goto(to("/session"));
  await second.waitForFunction(async () => {
    const { useSessionStore } = await import("/src/stores/session.ts");
    return useSessionStore().authenticated;
  });
  await second
    .getByRole("button", { name: "退出当前会话", exact: true })
    .click();
  await page.waitForURL((url) => url.pathname !== "/user");
  requireCheck((await page.locator("#workspace-heading").count()) === 0);
  await second.close();
  checks.push(
    "A second real tab logging out removes the first tab's restricted identity view",
  );

  stage = "桌面手机视图与横向溢出检查";
  await mkdir(input.artifactsDir, { recursive: true });
  for (const [name, width, height, route, readyPath] of [
    ["step17-home-desktop.png", 1366, 900, "/", "/api/index/slogans"],
    [
      "step17-forum-desktop.png",
      1366,
      900,
      "/forum/posts/100",
      "/api/index/forum/posts/100",
    ],
    ["step17-stores-mobile.png", 390, 844, "/stores/1", "/api/index/stores/1"],
    ["step17-login-mobile.png", 390, 844, "/login", null],
  ]) {
    await page.setViewportSize({ width, height });
    const ready = readyPath ? responseFor(readyPath) : Promise.resolve();
    await page.goto(to(route));
    await ready;
    await page.waitForLoadState("networkidle");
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
  requireCheck(pageErrors === 0 && !publicBearer && externalMapRequests === 0);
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
      loginMethod: "actual registration and login form DOM interactions",
      browserVersion,
      nodeVersion: process.version,
    }),
  );
} catch {
  await browser?.close().catch(() => undefined);
  process.stdout.write(
    JSON.stringify({
      result: "failed",
      stage,
      pageErrors,
      checks,
      networkMock: false,
    }),
  );
  process.exitCode = 1;
}
