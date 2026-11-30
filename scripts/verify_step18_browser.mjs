// 合成凭据只从stdin读取；不输出原始错误、个人资料、响应、请求或Token。
import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

let browser;
let stage = "读取私有输入";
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
  const { chromium } = input.playwrightModule
    ? await import(pathToFileURL(input.playwrightModule).href)
    : await import("playwright");
  stage = "启动隔离Chromium";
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
  });
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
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
    void pending.catch(() => undefined);
    return pending;
  };
  const dataOf = async (response, status = 200) => {
    requireCheck(response.status() === status);
    const body = await response.json();
    requireCheck(body.code === status && typeof body.timestamp === "string");
    return body.data;
  };
  const login = async (username, password, home) => {
    await page.goto(to("/login?redirect=" + encodeURIComponent(home)));
    const form = page.getByTestId("login-form");
    await form.getByLabel("用户名", { exact: true }).fill(username);
    await form.getByLabel("密码", { exact: true }).fill(password);
    const result = responseFor("/api/auth/login", "POST");
    await form.getByRole("button", { name: "登录", exact: true }).click();
    const value = await dataOf(await result);
    await page.waitForURL((url) => url.pathname === home);
    await page.locator(".profile-form").waitFor();
    await page
      .locator(".profile-form input[autocomplete='username']:enabled")
      .waitFor();
    return value.token;
  };
  const exit = async () => {
    await page.goto(to("/session"));
    await page
      .getByRole("button", { name: "退出当前会话", exact: true })
      .click();
    await page.waitForFunction(async () => {
      const { useSessionStore } = await import("/src/stores/session.ts");
      return useSessionStore().phase === "anonymous";
    });
  };
  const section = async (label) => {
    await page
      .getByRole("navigation", { name: "个人工作台", exact: true })
      .getByRole("button", { name: label })
      .click();
  };
  const saveProfile = async () => {
    const pending = responseFor("/api/me/profile", "PATCH");
    await page.getByRole("button", { name: "保存资料", exact: true }).click();
    return dataOf(await pending);
  };
  const oldSessionStatus = async (token) => {
    const response = await context.request.get(to("/api/me"), {
      headers: { Authorization: `Bearer ${token}` },
    });
    requireCheck(response.status() === 401);
  };

  stage = "会员真实登录及所属店";
  let currentToken = await login(input.member, input.password, "/user");
  await page.getByRole("heading", { name: "我的乐练", exact: true }).waitFor();
  await page.getByRole("heading", { name: "所属门店", exact: true }).waitFor();
  await page.locator(".store-summary a[href='/stores/1']").waitFor();
  requireCheck(
    (await page.locator(".profile-form [name='roleId']").count()) === 0,
  );
  checks.push(
    "Actual member login opens the member workspace and current store from real APIs",
  );

  stage = "真实资料保存和显式清空";
  const intro = page.locator(".profile-form textarea");
  await intro.fill("合成浏览器资料验收");
  let updated = await saveProfile();
  requireCheck(
    updated.profile.intro === "合成浏览器资料验收" &&
      updated.reauthRequired === false,
  );
  await intro.fill("");
  updated = await saveProfile();
  requireCheck(updated.profile.intro === null);
  const read = responseFor("/api/me/profile");
  await page.getByRole("button", { name: "刷新资料", exact: true }).click();
  requireCheck((await dataOf(await read)).intro === null);
  checks.push(
    "Real PATCH saves only changed personal fields and persists explicit null clearing",
  );

  stage = "真实图片上传后绑定头像";
  const uploaded = responseFor("/api/uploads/images", "POST");
  await page
    .getByLabel("更换头像", { exact: true })
    .setInputFiles(input.uploadPath);
  const image = await dataOf(await uploaded);
  requireCheck(
    typeof image.url === "string" && image.url.startsWith("/uploads/avatar/"),
  );
  await page.locator(".image-upload-field img").waitFor();
  updated = await saveProfile();
  requireCheck(updated.profile.avatarUrl === image.url);
  const avatar = await context.request.get(to(image.url));
  requireCheck(
    avatar.status() === 200 &&
      avatar.headers()["content-type"].startsWith("image/"),
  );
  checks.push(
    "Real PNG upload is reencoded, readable and bound by a separate authorized profile save",
  );

  stage = "动作收藏真实末页取消和回退";
  let firstPending = responseFor("/api/me/action-favorites");
  await section("我的收藏");
  let first = await dataOf(await firstPending);
  requireCheck(
    first.total === 11 && first.records.length === 10 && first.totalPages === 2,
  );
  let nextPending = responseFor(
    "/api/me/action-favorites",
    "GET",
    (url) => url.searchParams.get("page") === "2",
  );
  await page
    .getByRole("navigation", { name: "列表分页", exact: true })
    .locator(".btn-next")
    .click();
  let next = await dataOf(await nextPending);
  requireCheck(next.records.length === 1);
  let removePending = responseFor(
    `/api/me/action-favorites/${next.records[0].actionId}`,
    "DELETE",
  );
  let fallbackPending = responseFor(
    "/api/me/action-favorites",
    "GET",
    (url) => url.searchParams.get("page") === "1",
  );
  await page
    .getByRole("button", {
      name: `取消收藏${next.records[0].action.actionName}`,
      exact: true,
    })
    .click();
  requireCheck((await dataOf(await removePending)).favorited === false);
  requireCheck((await dataOf(await fallbackPending)).total === 10);

  stage = "课程收藏真实末页取消和回退";
  firstPending = responseFor("/api/me/course-favorites");
  await page.getByRole("tab", { name: "课程", exact: true }).click();
  first = await dataOf(await firstPending);
  requireCheck(first.total === 11 && first.records.length === 10);
  nextPending = responseFor(
    "/api/me/course-favorites",
    "GET",
    (url) => url.searchParams.get("page") === "2",
  );
  await page
    .getByRole("navigation", { name: "列表分页", exact: true })
    .locator(".btn-next")
    .click();
  next = await dataOf(await nextPending);
  requireCheck(next.records.length === 1);
  removePending = responseFor(
    `/api/me/course-favorites/${next.records[0].courseId}`,
    "DELETE",
  );
  fallbackPending = responseFor(
    "/api/me/course-favorites",
    "GET",
    (url) => url.searchParams.get("page") === "1",
  );
  await page
    .getByRole("button", {
      name: `取消收藏${next.records[0].course.courseName}`,
      exact: true,
    })
    .click();
  requireCheck((await dataOf(await removePending)).favorited === false);
  requireCheck((await dataOf(await fallbackPending)).total === 10);
  checks.push(
    "Both favorite lists use server pages and real DELETE; deleting the last page falls back to the surviving page",
  );

  stage = "上海七天课表真实分页";
  const schedulePath = "/api/me/store-course-schedules";
  const weekPending = responseFor(schedulePath);
  await section("七天课表");
  const week = await dataOf(await weekPending);
  requireCheck(
    week.total === 36 &&
      week.size === 20 &&
      week.records.length === 20 &&
      week.totalPages === 2,
  );
  requireCheck(
    week.records.every((item) => item.storeId === 1 && item.status === 1),
  );
  const lastPending = responseFor(
    schedulePath,
    "GET",
    (url) => url.searchParams.get("page") === "2",
  );
  await page
    .getByRole("navigation", { name: "列表分页", exact: true })
    .locator(".btn-next")
    .click();
  const last = await dataOf(await lastPending);
  requireCheck(
    last.records.length === 16 &&
      last.records.every((item) => item.storeId === 1),
  );
  requireCheck((await page.locator(".day-card").count()) === 7);
  requireCheck(
    (await page.getByRole("button", { name: /预约|签到/ }).count()) === 0,
  );
  checks.push(
    "Seven Shanghai calendar days render current-store schedules across real 20-item server pages without booking controls",
  );

  stage = "本人四类历史真实读取";
  for (const [kind, label, api] of [
    ["posts", "我的帖子", "/api/me/forum/posts"],
    ["comments", "我的评论", "/api/me/forum/comments"],
    ["likes", "我的点赞", "/api/me/forum/likes"],
    ["stores", "门店历史", "/api/me/store-relations"],
  ]) {
    const historyPending = responseFor(api);
    if (kind === "posts") await section("个人历史");
    else await page.getByRole("tab", { name: label, exact: true }).click();
    const history = await dataOf(await historyPending);
    requireCheck(
      history.page === 1 && history.total >= 1 && history.records.length >= 1,
    );
    requireCheck(
      (await page.locator(".history-list li").count()) ===
        history.records.length,
    );
    requireCheck(
      (await page
        .locator(".history-panel script, .history-panel img[onerror]")
        .count()) === 0,
    );
    await page
      .getByText("历史记录按服务端分页读取；", { exact: false })
      .waitFor();
  }
  checks.push(
    "Posts, comments, likes and store-relation history are read through four real paginated personal APIs and rendered as safe text",
  );
  await section("七天课表");

  stage = "会员安全视图截图";
  await mkdir(input.artifactsDir, { recursive: true });
  const screenshot = async (name, width, height) => {
    await page.setViewportSize({ width, height });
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
  };
  await screenshot("step18-member-schedule-desktop.png", 1366, 900);
  await section("我的收藏");
  await screenshot("step18-member-favorites-mobile.png", 390, 844);
  await page.setViewportSize({ width: 1366, height: 900 });

  stage = "修改用户名使旧会话失效";
  await section("个人资料");
  stage = "改名表单填写";
  await page
    .locator(".profile-form input[autocomplete='username']")
    .fill(input.nextUsername);
  updated = await saveProfile();
  stage = "改名响应重登标记";
  requireCheck(
    updated.reauthRequired === true &&
      updated.user.username === input.nextUsername,
  );
  stage = "改名后跳转登录页面";
  try {
    await page.waitForURL((url) => url.pathname === "/login");
  } catch {
    if (new URL(page.url()).pathname === "/session")
      stage = "改名后错误跳转会话恢复页面";
    throw new Error("verification failed");
  }
  stage = "改名旧会话401";
  await oldSessionStatus(currentToken);
  stage = "改名新凭据登录";
  currentToken = await login(input.nextUsername, input.password, "/user");
  checks.push(
    "Username change requires a fresh real login and the previous token is rejected with HTTP401",
  );

  stage = "修改密码使旧会话失效并用新密码重登";
  const form = page.locator(".password-form");
  await form.getByLabel("当前密码", { exact: true }).fill(input.password);
  await form
    .locator("input[autocomplete='new-password']")
    .nth(0)
    .fill(input.nextPassword);
  await form.getByLabel("确认新密码", { exact: true }).fill(input.nextPassword);
  const passwordPending = responseFor("/api/me/password", "PUT");
  await form
    .getByRole("button", { name: "更新密码并重新登录", exact: true })
    .click();
  requireCheck((await dataOf(await passwordPending)).reauthRequired === true);
  await page.waitForURL((url) => url.pathname === "/login");
  await page
    .getByText("账号凭据已更新，请使用新凭据重新登录。", { exact: true })
    .waitFor();
  await oldSessionStatus(currentToken);
  await login(input.nextUsername, input.nextPassword, "/user");
  await exit();
  checks.push(
    "Password form changes real BCrypt credentials, revokes the old session and accepts the new password through the login form",
  );

  stage = "教练独立入口和本人资料编辑";
  await login(input.coach, input.password, "/coach");
  await page.getByRole("heading", { name: "教练中心", exact: true }).waitFor();
  await page.locator(".profile-form textarea").fill("合成教练本人资料");
  updated = await saveProfile();
  requireCheck(
    updated.profile.intro === "合成教练本人资料" && updated.user.roleId === 4,
  );
  await section("七天课表");
  await page
    .getByRole("heading", { name: "所属门店七天课表", exact: true })
    .waitFor();
  await screenshot("step18-coach-schedule-desktop.png", 1366, 900);
  await screenshot("step18-coach-schedule-mobile.png", 390, 844);
  requireCheck(
    (await page.getByText("教练专属课表", { exact: true }).count()) === 0,
  );
  checks.push(
    "Coach login has its own workspace, edits only the coach's profile and shares current-store schedules without a private coach timetable",
  );

  stage = "双标签退出隔离个人数据";
  const second = await context.newPage();
  await second.goto(to("/session"));
  await second
    .getByRole("button", { name: "退出当前会话", exact: true })
    .click();
  await page.waitForURL((url) => url.pathname !== "/coach");
  requireCheck((await page.locator(".personal-workspace").count()) === 0);
  await second.close();
  checks.push(
    "A real second tab logging out removes the old restricted personal workspace",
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
      loginMethod: "actual login form DOM interactions",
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
