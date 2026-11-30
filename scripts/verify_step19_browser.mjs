// 合成凭据只经stdin传入；不输出错误堆栈、请求、响应、Token或个人资料。
import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

let browser;
let stage = "读取私有输入";
let pageErrors = 0;
const checks = [];
const screenshots = [];
const requireCheck = (value) => {
  if (!value) throw new Error("verification failed");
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
  const fixture = input.fixtures;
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
  const login = async (password) => {
    await page.goto(to("/login?redirect=%2Fmanager"));
    const form = page.getByTestId("login-form");
    await form.getByLabel("用户名", { exact: true }).fill(input.manager);
    await form.getByLabel("密码", { exact: true }).fill(password);
    const pending = responseFor("/api/auth/login", "POST");
    await form.getByRole("button", { name: "登录", exact: true }).click();
    const auth = await dataOf(await pending);
    await page.waitForURL((url) => url.pathname === "/manager");
    await page.getByTestId("manager-store-form").waitFor();
    await page.locator("#manager-store-storeName:enabled").waitFor();
    return auth.token;
  };
  const section = async (label) => {
    await page
      .getByRole("navigation", { name: "店长工作台", exact: true })
      .getByRole("button", { name: label, exact: false })
      .click();
  };
  const saveStore = async () => {
    const pending = responseFor("/api/manager/store", "PATCH");
    await page
      .getByRole("button", { name: "保存本店信息", exact: true })
      .click();
    return dataOf(await pending);
  };
  const peoplePath = "/api/manager/store/users";
  const countsPath = "/api/manager/store/user-counts";
  const schedulesPath = "/api/manager/store-course-schedules";
  const verifyPeople = (data, expectedTotal, expectedStatus, expectedRole) => {
    requireCheck(
      data.total === expectedTotal && data.records.length <= data.size,
    );
    requireCheck(
      data.records.every(
        (person) =>
          !fixture.excludedPeopleIds.includes(person.userId) &&
          (expectedStatus === "all" ||
            person.status === Number(expectedStatus)) &&
          (expectedRole === undefined || person.roleId === expectedRole) &&
          !Object.hasOwn(person, "password") &&
          !Object.hasOwn(person, "authVersion"),
      ),
    );
  };
  const verifyCounts = (actual, expected) => {
    requireCheck(
      actual.total === expected.total &&
        actual.members === expected.members &&
        actual.coaches === expected.coaches,
    );
  };
  const screenshot = async (name, width, height, target) => {
    await page.setViewportSize({ width, height });
    await page.waitForLoadState("networkidle");
    if (target) {
      await page.locator(target).evaluate((element) => {
        element.scrollIntoView({ block: "start" });
      });
    }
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

  stage = "店长真实登录和当前门店";
  const currentToken = await login(input.password);
  await page
    .getByRole("heading", { name: "店长工作台", exact: true })
    .waitFor();
  requireCheck((await page.locator("#manager-store-provinceId").count()) === 0);
  checks.push(
    "Actual manager login opens the current-store workspace and never offers a store or province selector",
  );

  stage = "本店白名单保存和显式null清空";
  await page
    .locator("#manager-store-storeIntroduction")
    .fill("合成店长浏览器验收简介");
  let savedStore = await saveStore();
  requireCheck(
    savedStore.storeId === 1 &&
      savedStore.storeIntroduction === "合成店长浏览器验收简介",
  );
  await page.locator("#manager-store-storeIntroduction").fill("");
  savedStore = await saveStore();
  requireCheck(savedStore.storeIntroduction === null);
  const refreshStore = responseFor("/api/manager/store");
  await page.getByRole("button", { name: "刷新本店信息", exact: true }).click();
  requireCheck((await dataOf(await refreshStore)).storeIntroduction === null);
  checks.push(
    "Current-store PATCH persists an allowed field and explicit null clearing through a fresh GET",
  );

  stage = "真实门店图片上传和独立绑定";
  const uploaded = responseFor("/api/uploads/images", "POST");
  await page
    .getByLabel("上传门店图片", { exact: true })
    .setInputFiles(input.uploadPath);
  const image = await dataOf(await uploaded);
  requireCheck(
    typeof image.url === "string" && image.url.startsWith("/uploads/avatar/"),
  );
  await page.locator(".image-upload-field img").waitFor();
  savedStore = await saveStore();
  requireCheck(savedStore.storeImageUrl === image.url);
  const actualImage = await context.request.get(to(image.url));
  requireCheck(
    actualImage.status() === 200 &&
      actualImage.headers()["content-type"].startsWith("image/"),
  );
  await mkdir(input.artifactsDir, { recursive: true });
  await screenshot("step19-store-desktop.png", 1366, 900);
  checks.push(
    "A real reencoded PNG is uploaded, separately bound to the current store and read from persistent storage",
  );

  stage = "本店人员默认启用口径和真实第二页";
  let peoplePending = responseFor(peoplePath);
  let countsPending = responseFor(countsPath);
  await section("本店人员");
  let people = await dataOf(await peoplePending);
  verifyPeople(people, fixture.activePeople.total, "1");
  verifyCounts(await dataOf(await countsPending), fixture.activePeople);
  requireCheck(
    people.size === 10 &&
      people.records.length === 10 &&
      people.totalPages === 2,
  );
  const firstIds = people.records.map((person) => person.userId);
  peoplePending = responseFor(
    peoplePath,
    "GET",
    (url) => url.searchParams.get("page") === "2",
  );
  await page
    .getByRole("navigation", { name: "列表分页", exact: true })
    .locator(".btn-next")
    .click();
  people = await dataOf(await peoplePending);
  verifyPeople(people, fixture.activePeople.total, "1");
  requireCheck(
    people.records.length === 2 &&
      people.records.every((person) => !firstIds.includes(person.userId)),
  );
  checks.push(
    "Current-store people use real server pages, exclude former and unbound members, and count enabled members and coaches consistently",
  );

  stage = "人员角色和状态筛选口径";
  peoplePending = responseFor(
    peoplePath,
    "GET",
    (url) => url.searchParams.get("roleId") === "3",
  );
  await page.locator("#manager-people-role").selectOption("3");
  people = await dataOf(await peoplePending);
  verifyPeople(people, fixture.activePeople.members, "1", 3);
  requireCheck(people.page === 1 && people.totalPages === 2);
  peoplePending = responseFor(
    peoplePath,
    "GET",
    (url) => url.searchParams.get("roleId") === "4",
  );
  await page.locator("#manager-people-role").selectOption("4");
  people = await dataOf(await peoplePending);
  verifyPeople(people, fixture.activePeople.coaches, "1", 4);
  peoplePending = responseFor(
    peoplePath,
    "GET",
    (url) => !url.searchParams.has("roleId"),
  );
  await page.locator("#manager-people-role").selectOption("");
  await dataOf(await peoplePending);
  peoplePending = responseFor(
    peoplePath,
    "GET",
    (url) => url.searchParams.get("status") === "all",
  );
  countsPending = responseFor(
    countsPath,
    "GET",
    (url) => url.searchParams.get("status") === "all",
  );
  await page.locator("#manager-people-status").selectOption("all");
  people = await dataOf(await peoplePending);
  verifyPeople(people, fixture.allPeople.total, "all");
  verifyCounts(await dataOf(await countsPending), fixture.allPeople);
  peoplePending = responseFor(
    peoplePath,
    "GET",
    (url) => url.searchParams.get("status") === "0",
  );
  countsPending = responseFor(
    countsPath,
    "GET",
    (url) => url.searchParams.get("status") === "0",
  );
  await page.locator("#manager-people-status").selectOption("0");
  people = await dataOf(await peoplePending);
  verifyPeople(people, fixture.inactivePeople.total, "0");
  verifyCounts(await dataOf(await countsPending), fixture.inactivePeople);
  peoplePending = responseFor(
    peoplePath,
    "GET",
    (url) => url.searchParams.get("status") === "1",
  );
  countsPending = responseFor(
    countsPath,
    "GET",
    (url) => url.searchParams.get("status") === "1",
  );
  await page.locator("#manager-people-status").selectOption("1");
  people = await dataOf(await peoplePending);
  await dataOf(await countsPending);
  verifyPeople(people, fixture.activePeople.total, "1");
  checks.push(
    "Role and account-status filters reset server pagination and status totals stay consistent with the corresponding list",
  );

  stage = "本店会员期限设置和双null清空";
  const personRow = page.getByTestId(`manager-person-${fixture.memberId}`);
  await personRow.getByRole("button", { name: /维护会员期限/ }).click();
  const membershipForm = page.getByTestId("manager-membership-form");
  await membershipForm
    .locator("#manager-membership-join")
    .fill(fixture.joinTime.slice(0, 16));
  await membershipForm
    .locator("#manager-membership-expire")
    .fill(fixture.expireDate);
  let membershipPending = responseFor(
    `/api/manager/members/${fixture.memberId}/membership`,
    "PUT",
  );
  let membershipPeoplePending = responseFor(peoplePath);
  await membershipForm
    .getByRole("button", { name: "保存会员期限", exact: true })
    .click();
  let membership = await dataOf(await membershipPending);
  requireCheck(
    membership.userId === fixture.memberId &&
      membership.expireDate === fixture.expireDate &&
      Date.parse(membership.joinTime) === Date.parse(fixture.joinTime),
  );
  let persistedMember = (
    await dataOf(await membershipPeoplePending)
  ).records.find((person) => person.userId === fixture.memberId);
  requireCheck(
    persistedMember?.expireDate === fixture.expireDate &&
      Date.parse(persistedMember.joinTime) === Date.parse(fixture.joinTime),
  );
  await personRow.getByRole("button", { name: /维护会员期限/ }).click();
  await membershipForm
    .getByRole("button", { name: "清空开卡及到期日期", exact: true })
    .click();
  membershipPending = responseFor(
    `/api/manager/members/${fixture.memberId}/membership`,
    "PUT",
  );
  membershipPeoplePending = responseFor(peoplePath);
  await membershipForm
    .getByRole("button", { name: "保存会员期限", exact: true })
    .click();
  membership = await dataOf(await membershipPending);
  requireCheck(membership.joinTime === null && membership.expireDate === null);
  persistedMember = (await dataOf(await membershipPeoplePending)).records.find(
    (person) => person.userId === fixture.memberId,
  );
  requireCheck(
    persistedMember?.joinTime === null && persistedMember.expireDate === null,
  );
  await screenshot(
    "step19-people-mobile.png",
    390,
    844,
    "#manager-people-heading",
  );
  await page.setViewportSize({ width: 1366, height: 900 });
  checks.push(
    "The real current-store membership form sets and explicitly clears both dates without credential or role controls",
  );

  stage = "本店课表真实七天分页";
  let schedulesPending = responseFor(schedulesPath);
  await section("本店课表");
  let schedules = await dataOf(await schedulesPending);
  requireCheck(
    schedules.total === fixture.schedulesInSevenDays &&
      schedules.size === 20 &&
      schedules.records.length === 20 &&
      schedules.totalPages === 2 &&
      schedules.records.every((item) => item.storeId === 1),
  );
  const firstScheduleIds = schedules.records.map((item) => item.scheduleId);
  schedulesPending = responseFor(
    schedulesPath,
    "GET",
    (url) => url.searchParams.get("page") === "2",
  );
  await page
    .getByRole("navigation", { name: "列表分页", exact: true })
    .locator(".btn-next")
    .click();
  schedules = await dataOf(await schedulesPending);
  requireCheck(
    schedules.records.length === 16 &&
      schedules.records.every(
        (item) =>
          item.storeId === 1 && !firstScheduleIds.includes(item.scheduleId),
      ),
  );
  schedulesPending = responseFor(
    schedulesPath,
    "GET",
    (url) => url.searchParams.get("page") === "1",
  );
  await page
    .getByRole("navigation", { name: "列表分页", exact: true })
    .locator(".btn-prev")
    .click();
  requireCheck((await dataOf(await schedulesPending)).page === 1);
  checks.push(
    "Current-store schedules use real 20-item pages and never include another store's schedules",
  );

  stage = "真实新增和编辑排课";
  await page.getByRole("button", { name: "新增排课", exact: true }).click();
  const editor = page.getByTestId("schedule-editor");
  const courseChoicesPending = responseFor("/api/index/courses");
  const coursePicker = editor.locator(".schedule-choice-picker").nth(0);
  await coursePicker.locator("summary").click();
  requireCheck((await dataOf(await courseChoicesPending)).records.length > 0);
  await coursePicker.getByRole("button", { name: /#1 ·/ }).click();
  const coachChoicesPending = responseFor(peoplePath);
  const coachPicker = editor.locator(".schedule-choice-picker").nth(1);
  await coachPicker.locator("summary").click();
  verifyPeople(
    await dataOf(await coachChoicesPending),
    fixture.activePeople.coaches,
    "1",
    4,
  );
  await coachPicker
    .getByRole("button", { name: new RegExp(`#${fixture.coachId} ·`) })
    .click();
  requireCheck(
    (await editor.getByLabel("课程编号", { exact: true }).inputValue()) ===
      "1" &&
      (await editor.getByLabel("教练编号", { exact: true }).inputValue()) ===
        String(fixture.coachId),
  );
  const fillSchedule = async () => {
    await editor
      .getByLabel("排课日期", { exact: true })
      .fill(fixture.scheduleDate);
    await editor.locator("select").first().selectOption("08:00");
    await editor.getByLabel("课程编号", { exact: true }).fill("1");
    await editor
      .getByLabel("教练编号", { exact: true })
      .fill(String(fixture.coachId));
    await editor.getByLabel("教室", { exact: true }).fill("合成验收专用教室");
  };
  stage = "新增排课填写";
  await fillSchedule();
  let writePending = responseFor(schedulesPath, "POST");
  stage = "新增排课提交";
  await editor.getByRole("button", { name: "保存排课", exact: true }).click();
  let schedule = await dataOf(await writePending);
  stage = "新增排课响应快照";
  const scheduleId = schedule.scheduleId;
  requireCheck(
    schedule.storeId === 1 &&
      schedule.coachId === fixture.coachId &&
      schedule.courseId === 1 &&
      schedule.durationMinutes === 60 &&
      Date.parse(schedule.endTime) - Date.parse(schedule.startTime) === 3600000,
  );
  const detailPending = responseFor(`${schedulesPath}/${scheduleId}`);
  stage = "新增后读取编辑详情";
  await page
    .getByRole("button", { name: `编辑排课${scheduleId}`, exact: true })
    .click();
  requireCheck((await dataOf(await detailPending)).scheduleId === scheduleId);
  stage = "编辑排课填写";
  await screenshot(
    "step19-schedule-editor-desktop.png",
    1366,
    900,
    '[data-testid="schedule-editor"]',
  );
  await screenshot(
    "step19-schedule-editor-mobile.png",
    390,
    844,
    '[data-testid="schedule-editor"]',
  );
  await page.setViewportSize({ width: 1366, height: 900 });
  await editor.locator("select").first().selectOption("10:00");
  writePending = responseFor(`${schedulesPath}/${scheduleId}`, "PATCH");
  stage = "编辑排课提交";
  await editor.getByRole("button", { name: "保存排课", exact: true }).click();
  schedule = await dataOf(await writePending);
  requireCheck(
    schedule.startTime.includes("T10:00:00") &&
      schedule.scheduleId === scheduleId,
  );
  checks.push(
    "Real POST and detail-backed PATCH persist a schedule with the server's duration and end-time snapshot",
  );

  stage = "真实重复排课409并保留登录";
  await page.getByRole("button", { name: "新增排课", exact: true }).click();
  await fillSchedule();
  await editor.locator("select").first().selectOption("10:00");
  writePending = responseFor(schedulesPath, "POST");
  await editor.getByRole("button", { name: "保存排课", exact: true }).click();
  await dataOf(await writePending, 409);
  await page.locator(".manager-schedule-panel [role='alert']").waitFor();
  requireCheck(new URL(page.url()).pathname === "/manager");
  await editor.getByRole("button", { name: "取消编辑", exact: true }).click();
  checks.push(
    "A conflicting real schedule returns HTTP409 and the interface displays the failure while retaining the session",
  );

  stage = "排课取消恢复和真实删除";
  for (const [name, status] of [
    ["取消排课", 0],
    ["恢复排课", 1],
  ]) {
    writePending = responseFor(`${schedulesPath}/${scheduleId}`, "PATCH");
    await page
      .getByRole("button", { name: `${name}${scheduleId}`, exact: true })
      .click();
    requireCheck((await dataOf(await writePending)).status === status);
  }
  writePending = responseFor(`${schedulesPath}/${scheduleId}`, "DELETE");
  await page
    .getByRole("button", { name: `删除排课${scheduleId}`, exact: true })
    .click();
  await page
    .getByRole("alertdialog", { name: "删除排课确认", exact: true })
    .getByRole("button", { name: `确认删除排课${scheduleId}`, exact: true })
    .click();
  requireCheck((await dataOf(await writePending)) === null);
  await page
    .getByRole("button", { name: `编辑排课${scheduleId}`, exact: true })
    .waitFor({ state: "detached" });
  await screenshot(
    "step19-schedule-desktop.png",
    1366,
    900,
    "#manager-schedule-heading",
  );
  await screenshot(
    "step19-schedule-mobile.png",
    390,
    844,
    "#manager-schedule-heading",
  );
  await page.setViewportSize({ width: 1366, height: 900 });
  checks.push(
    "Real cancel, restore and DELETE requests change only the selected current-store schedule",
  );

  stage = "前端真实越店403保留身份";
  const boundaries = await page.evaluate(
    async ({ memberId, otherScheduleId }) => {
      const { requestData } = await import("/src/api/http.ts");
      const { useSessionStore } = await import("/src/stores/session.ts");
      const session = useSessionStore();
      const generation = session.generation;
      const statuses = [];
      for (const config of [
        {
          url: `/manager/members/${memberId}/membership`,
          method: "PUT",
          data: { joinTime: null, expireDate: null },
        },
        {
          url: `/manager/store-course-schedules/${otherScheduleId}`,
          method: "GET",
        },
      ]) {
        try {
          await requestData(config);
          statuses.push(200);
        } catch (error) {
          statuses.push(error.status);
        }
      }
      return {
        statuses,
        authenticated: session.authenticated,
        sameGeneration: generation === session.generation,
      };
    },
    {
      memberId: fixture.otherMemberId,
      otherScheduleId: fixture.otherScheduleId,
    },
  );
  requireCheck(
    boundaries.statuses.length === 2 &&
      boundaries.statuses.every((status) => status === 403) &&
      boundaries.authenticated &&
      boundaries.sameGeneration &&
      new URL(page.url()).pathname === "/manager",
  );
  checks.push(
    "Real frontend requests to another store's member and schedule receive HTTP403 without clearing login or changing session generation",
  );

  stage = "本人手机号专用PATCH及null清空";
  await section("本人安全");
  const phoneForm = page.locator(".self-phone-form");
  await phoneForm
    .getByLabel("本人手机号", { exact: true })
    .fill(input.nextPhone);
  let profilePending = responseFor("/api/me/profile", "PATCH");
  await phoneForm
    .getByRole("button", { name: "保存本人手机号", exact: true })
    .click();
  let profileResponse = await profilePending;
  requireCheck(
    Object.keys(profileResponse.request().postDataJSON()).join(",") === "phone",
  );
  let updated = await dataOf(profileResponse);
  requireCheck(
    updated.user.roleId === 2 &&
      updated.user.phone === input.nextPhone &&
      updated.reauthRequired === false,
  );
  await phoneForm.getByLabel("本人手机号", { exact: true }).fill("");
  profilePending = responseFor("/api/me/profile", "PATCH");
  await phoneForm
    .getByRole("button", { name: "保存本人手机号", exact: true })
    .click();
  profileResponse = await profilePending;
  requireCheck(profileResponse.request().postDataJSON().phone === null);
  updated = await dataOf(profileResponse);
  requireCheck(updated.user.phone === null && updated.reauthRequired === false);
  checks.push(
    "Manager phone edits use only PATCH /me/profile with the phone field and preserve explicit null clearing for the current identity",
  );

  stage = "本人密码专用PUT和旧会话失效";
  const passwordForm = page.locator(".self-password-form");
  await passwordForm
    .getByLabel("当前密码", { exact: true })
    .fill(input.password);
  await passwordForm
    .getByLabel("新密码", { exact: true })
    .fill(input.nextPassword);
  await passwordForm
    .getByLabel("确认新密码", { exact: true })
    .fill(input.nextPassword);
  const passwordPending = responseFor("/api/me/password", "PUT");
  await passwordForm
    .getByRole("button", { name: "更新本人密码并重新登录", exact: true })
    .click();
  requireCheck((await dataOf(await passwordPending)).reauthRequired === true);
  await page.waitForURL((url) => url.pathname === "/login");
  const oldSession = await context.request.get(to("/api/me"), {
    headers: { Authorization: `Bearer ${currentToken}` },
  });
  requireCheck(oldSession.status() === 401);
  await login(input.nextPassword);
  checks.push(
    "The manager's real password PUT revokes the old token with HTTP401 and the new password succeeds through the actual login form",
  );

  requireCheck(pageErrors === 0 && screenshots.length === 6);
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
