import type { Locator, Page } from "@playwright/test";

import { expect, open, test } from "./fake-server";

/** 한 일: the numbers of its table (docs/design-system.md "한 일 표") and the ways through its days and weeks. */
test.use({ viewport: { width: 1280, height: 900 } });

const work = (page: Page) => page.getByRole("list", { name: "한 일" });
const title = (page: Page, name: string) => page.getByRole("heading", { level: 1, name, exact: true });
/** What a row opened: the very next thing under it. */
const under = (row: Locator) => row.locator("xpath=following-sibling::*[1]");
const overflow = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - innerWidth);

test("every row is the same height", async ({ page }) => {
  for (const width of [1280, 1000]) {
    await page.setViewportSize({ width, height: 900 });
    // The week: its five days so far, and its six projects.
    for (const [path, rows] of [["/done", 5], ["/done?view=week", 11]] as const) {
      await open(page, path);
      const closed = page.locator("#app-main [data-row]");
      await expect(closed).toHaveCount(rows);
      expect(await closed.evaluateAll((all) => all.map((e) => e.getBoundingClientRect().height)), `${path} ${width}px`).toEqual(Array(rows).fill(60));
      expect(await overflow(page), `${path} ${width}px`).toBeLessThanOrEqual(0);
    }
    // The long title is cut, not wrapped: it is one line of a row that is no taller for it.
    await open(page, "/done");
    const long = work(page).getByText(/^아주 긴 문장도/).first();
    expect((await long.boundingBox())!.height).toBe(20);
    // The rows around an open one stay as they are.
    await work(page).getByRole("button").nth(1).click();
    await expect(work(page).getByRole("button").nth(1)).toHaveAttribute("aria-expanded", "true");
    expect(await page.locator("#app-main [data-row]:not([aria-expanded=true])").evaluateAll((all) => all.map((e) => e.getBoundingClientRect().height))).toEqual(Array(4).fill(60));
    expect(await overflow(page)).toBeLessThanOrEqual(0);
  }
});

test("the bars keep to the hours over them, and give way in a narrow window", async ({ page }) => {
  await open(page, "/done");
  const head = page.locator("#app-main [aria-hidden]", { hasText: "나온 것" }).first();
  const left = async (name: string) => (await head.getByText(name, { exact: true }).boundingBox())!.x;
  const [ten, twelve] = [await left("10시"), await left("12시")];
  // 12:20 to 13:05.
  const row = work(page).getByRole("button", { name: /백업이 멈춘/ });
  const bar = (await row.locator("[style*='--color-chart-3'][style*='width']").boundingBox())!;
  const px = (twelve - ten) / 120;
  expect(Math.abs(bar.x - (twelve + 20 * px))).toBeLessThan(1.5);
  expect(Math.abs(bar.width - 45 * px)).toBeLessThan(1.5);
  // So does every other column keep to its name.
  for (const [name, cell] of [["시각", "12:20–13:05"], ["한 일", "백업이 멈춘 까닭을 찾았다"], ["나온 것", "PR #7 병합 전"]] as const)
    expect((await row.getByText(cell).boundingBox())!.x, name).toBe(await left(name));
  await page.setViewportSize({ width: 1000, height: 900 });
  await expect(head.getByText("12시", { exact: true })).toBeHidden();
  await expect(work(page).getByText("PR #41 병합")).toBeVisible();
});

test("the names of the hours never touch", async ({ page }) => {
  // The narrowest window that still has the bars.
  await page.setViewportSize({ width: 1101, height: 900 });
  for (const path of ["/done?day=2026-12-17", "/done?view=week"]) {
    await open(page, path);
    const names = await page.locator("#app-main [aria-hidden] span").filter({ hasText: /^\d\d시$/ }).evaluateAll((all) =>
      all.map((e) => {
        const words = document.createRange();
        words.selectNodeContents(e);
        const { left, right } = words.getBoundingClientRect();
        return { left, right };
      }),
    );
    expect(names.length, path).toBeGreaterThan(5);
    for (const [i, n] of names.entries()) if (i) expect(n.left - names[i - 1].right, path).toBeGreaterThanOrEqual(3);
  }
});

test("names that begin alike can be told apart", async ({ page }) => {
  const alike = ["example_admin_front", "example_admin_back", "example_admin_batch"];
  const isWhole = (name: Locator) => name.locator("span").last().evaluate((e) => e.scrollWidth <= e.clientWidth && e.scrollHeight <= e.clientHeight);
  for (const width of [1280, 1000, 768, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await open(page, "/done?view=week&day=2026-12-17");
    const projects = page.getByRole("list", { name: "프로젝트" }).getByRole("button");
    await expect(projects).toHaveCount(5);
    for (const name of alike) {
      const row = projects.filter({ has: page.getByTitle(name, { exact: true }) });
      expect(await isWhole(row.getByTitle(name, { exact: true })), `${name} ${width}px`).toBe(true);
      if (width > 760) expect((await row.boundingBox())!.height).toBe(60);
    }
    // The day they were all worked on: whole names, then how many more there are.
    const thursday = page.getByRole("list", { name: "날", exact: true }).getByRole("link", { name: /^17일/ });
    const shown = thursday.locator("[title]:has([data-dot])").filter({ visible: true });
    const count = await shown.count();
    expect(count, `${width}px`).toBeGreaterThan(0);
    expect(count, `${width}px`).toBeLessThan(5);
    for (let i = 0; i < count; i++) expect(await isWhole(shown.nth(i)), `${width}px, name ${i}`).toBe(true);
    const more = thursday.getByText(`외 ${5 - count}개`);
    await expect(more).toBeVisible();
    const [line, end] = [(await thursday.boundingBox())!, (await more.boundingBox())!];
    expect(end.x + end.width).toBeLessThan(line.x + line.width);
    // A day with a few short names has room for all of them.
    await open(page, "/done?view=week");
    await expect(page.getByRole("link", { name: /^24일/ })).toContainText("docsshopfolio");
    await expect(page.getByRole("link", { name: /^24일/ }).getByText(/^외 /)).toHaveCount(0);
  }
  await open(page, "/done?day=2026-12-17");
  for (const name of alike) expect(await isWhole(work(page).getByTitle(name, { exact: true })), name).toBe(true);
});

test("a row opens under itself", async ({ page }) => {
  await open(page, "/done");
  const first = work(page).getByRole("button", { name: /주문 화면의 느린 조회/ });
  const third = work(page).getByRole("button", { name: /백업이 멈춘/ });
  await third.click();
  await expect(third).toHaveAttribute("aria-expanded", "true");
  await expect(under(third)).toContainText("오래된 백업을 지우는 일은 남았다");
  const [row, more] = [(await third.boundingBox())!, (await under(third).boundingBox())!];
  expect(more.y).toBe(row.y + row.height);
  expect(more.x).toBe(row.x);
  await first.click();
  await expect(first).toHaveAttribute("aria-expanded", "true");
  await expect(third).toHaveAttribute("aria-expanded", "false");
  await expect(under(third)).toHaveCount(0);
  // The open row is in the address; pressing it again closes it.
  await expect(page).toHaveURL(/\/done\?open=personal-250$/);
  await page.reload();
  await expect(first).toHaveAttribute("aria-expanded", "true");
  await first.click();
  await expect(under(first)).toHaveCount(0);
  await expect(page).toHaveURL(/\/done$/);
  // What is left leads back to its row.
  await page.getByRole("region", { name: "남은 일" }).getByRole("button", { name: "디스크 알림 걸기" }).click();
  await expect(third).toHaveAttribute("aria-expanded", "true");
  await expect(third).toBeInViewport();
});

test("days turn back and forth", async ({ page }) => {
  await open(page, "/done");
  await expect(title(page, "12월 25일 금요일")).toBeVisible();
  const [back, on] = [page.getByRole("button", { name: "전날" }), page.getByRole("button", { name: "다음 날" })];
  await expect(on).toBeDisabled();
  await back.click();
  await expect(title(page, "12월 24일 목요일")).toBeVisible();
  await expect(work(page).getByRole("button")).toHaveCount(3);
  await expect(page).toHaveURL(/\/done\?day=2026-12-24$/);
  await back.click();
  await expect(title(page, "12월 23일 수요일")).toBeVisible();
  await page.goBack();
  await expect(title(page, "12월 24일 목요일")).toBeVisible();
  await expect(work(page).getByRole("button")).toHaveCount(3);
  await on.click();
  await expect(title(page, "12월 25일 금요일")).toBeVisible();
  await expect(on).toBeDisabled();
  await expect(page).toHaveURL(/\/done$/);
});

test("a day of the week opens that day", async ({ page }) => {
  await open(page, "/done");
  await page.getByRole("radio", { name: "주", exact: true }).click();
  await expect(title(page, "12월 21일 – 12월 27일")).toBeVisible();
  const days = page.getByRole("list", { name: "날", exact: true }).getByRole("link");
  await expect(days).toHaveCount(5);
  await expect(days.nth(1)).toContainText("대화가 없습니다");
  await expect(days.nth(2)).toContainText("아직 정리하지 않았습니다");
  await days.nth(3).click();
  await expect(page).toHaveURL(/\/done\?day=2026-12-24$/);
  await expect(title(page, "12월 24일 목요일")).toBeVisible();
  await expect(work(page)).toContainText("배포 안내서를 다시 썼다");
  await page.goBack();
  await expect(days).toHaveCount(5);
});

test("weeks turn back and forth", async ({ page }) => {
  await open(page, "/done?view=week");
  const [back, on] = [page.getByRole("button", { name: "지난주" }), page.getByRole("button", { name: "다음 주" })];
  const days = page.getByRole("list", { name: "날", exact: true }).getByRole("link");
  await expect(on).toBeDisabled();
  await back.click();
  await expect(title(page, "12월 14일 – 12월 20일")).toBeVisible();
  await expect(days).toHaveCount(7);
  await on.click();
  await expect(title(page, "12월 21일 – 12월 27일")).toBeVisible();
  await expect(on).toBeDisabled();
  await page.goBack();
  await expect(title(page, "12월 14일 – 12월 20일")).toBeVisible();
});

test("a project opens its work", async ({ page }) => {
  await open(page, "/done?view=week");
  const shop = page.getByRole("list", { name: "프로젝트" }).getByRole("button", { name: /^shop/ });
  await shop.click();
  await expect(shop).toHaveAttribute("aria-expanded", "true");
  await expect(under(shop).getByRole("link")).toHaveText(["목결제 시험을 더하고 새 버전을 냈다", "금주문 화면의 느린 조회를 고쳤다"]);
  await under(shop).getByRole("link", { name: /결제 시험/ }).click();
  await expect(title(page, "12월 24일 목요일")).toBeVisible();
  const row = work(page).getByRole("button", { name: /결제 시험/ });
  await expect(row).toHaveAttribute("aria-expanded", "true");
  await expect(row).toBeInViewport();
  await expect(under(row)).toContainText("환불 시험 여섯 개를 더했다");
});

test("a day not made yet is made on request", async ({ page, server }) => {
  await open(page, "/done?day=2026-12-23");
  await expect(page.getByText("아직 정리하지 않았습니다")).toBeVisible();
  expect(server.sent).toEqual([]);
  await page.getByRole("button", { name: "이 날 정리하기" }).click();
  await expect(page.getByRole("status").filter({ hasText: "대화를 읽고 정리하는 중입니다" })).toBeVisible();
  await expect(work(page)).toContainText("검색 순서를 바꿨다");
  await expect(page.getByText("대화를 읽고 정리하는 중입니다")).toHaveCount(0);
  expect(server.sent).toEqual([{ method: "POST", path: "mem:worklog/generate", body: undefined }]);
});

test("copies the day as text", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await open(page, "/done?day=2026-12-24");
  await page.getByRole("button", { name: "글로 복사" }).click();
  await expect(page.getByText("복사했습니다")).toBeVisible();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(
    [
      "12월 24일 목요일", "안내서를 다시 쓰고 shop 1.4.0을 냈다", "",
      "한 일", "- 19:05–20:34 [docs] 배포 안내서를 다시 썼다 (안내서 한 장)", "- 21:40–23:15 [shop] 결제 시험을 더하고 새 버전을 냈다 (1.4.0 냄)", "- 00:05–02:07 [folio] 토큰 화면을 정리했다 (PR #11 병합)", "",
      "남은 일", "- 토큰 화면 그림 바꾸기", "",
      "정한 것", "- 안내서는 설치부터 시작한다",
    ].join("\n"),
  );
});

test("over plain http the day's words can be copied by hand", async ({ page }) => {
  await page.addInitScript(() => Object.defineProperty(navigator, "clipboard", { value: undefined }));
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page, "/done?day=2026-12-24");
  await page.getByRole("button", { name: "글로 복사" }).click();
  const box = page.getByRole("textbox", { name: "복사할 글" });
  await expect(box).toBeFocused();
  await expect(box).toHaveValue(/^12월 24일 목요일\n/);
  expect(await box.evaluate((e: HTMLTextAreaElement) => e.value.slice(e.selectionStart, e.selectionEnd) === e.value)).toBe(true);
  expect(await overflow(page)).toBeLessThanOrEqual(0);
});

test("phone: nothing runs out", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  for (const path of ["/done", "/done?open=personal-251", "/done?view=week", "/done?view=week&open=folio", "/done?day=2026-12-23", "/done?view=week&day=2026-12-17", "/done?day=2026-12-17"]) {
    await open(page, path);
    expect(await overflow(page), path).toBeLessThanOrEqual(0);
    const out = await page.locator("#app-main").evaluate((main) =>
      [...main.querySelectorAll("*")]
        // Words cut by an ellipsis on purpose reach past the edge of their own box, not of the card.
        .filter((e) => e.checkVisibility() && !e.closest(".truncate, .sr-only") && e.getBoundingClientRect().right > innerWidth - 16 + 0.5)
        .map((e) => `${e.tagName} ${(e.textContent ?? "").slice(0, 30)}`),
    );
    expect(out, path).toEqual([]);
  }
  // A long title is read whole here: there is room under it.
  await open(page, "/done");
  const long = work(page).getByText(/^아주 긴 문장도/).first();
  expect(await long.evaluate((e) => e.scrollWidth <= e.clientWidth && e.getBoundingClientRect().height > 40)).toBe(true);
});
