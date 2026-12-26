import { expect, test } from "@playwright/test";

/** The phone rules of docs/design-system.md ("휴대폰의 첫 화면"), measured on the landing page. */

test.use({ hasTouch: true, isMobile: true });

for (const locale of ["ko-KR", "en-US"]) {
  for (const width of [320, 360, 390]) {
    test.describe(`${locale}, ${width}px`, () => {
      test.use({ locale, viewport: { width, height: 664 } });

      test("nothing runs off the side, and every button is tall enough for a thumb", async ({ page }) => {
        await page.goto("/");
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
        const low = await page.evaluate(() =>
          [...document.querySelectorAll<HTMLElement>("a, button")]
            // Links inside a sentence, the name (a link to /), and the acorns (their rooms are the large targets) keep their size.
            .filter((el) => !el.closest("p") && !el.dataset.knot)
            .filter((el) => el.offsetHeight > 0 && el.offsetHeight < 44 && el.getAttribute("href") !== "/")
            .map((el) => `${el.textContent} ${el.offsetHeight}px`),
        );
        expect(low).toEqual([]);
        for (const command of await page.locator("#install pre").all()) {
          expect(await command.evaluate((el) => el.scrollWidth - el.clientWidth)).toBe(0);
        }
      });
    });
  }
}

test.describe("on a phone", () => {
  test.use({ viewport: { width: 390, height: 664 } });

  test("the header stays, and offers the install once the first button is gone", async ({ page }) => {
    await page.goto("/");
    const header = page.getByRole("banner");
    const install = header.getByRole("link", { name: "설치" });
    await expect(page.locator("#hero-action").getByRole("link")).toHaveCount(2);
    for (const link of await page.locator("#hero-action").getByRole("link").all()) await expect(link).toBeInViewport({ ratio: 1 });
    await expect(install).toBeHidden();
    await page.locator("#benchmark").scrollIntoViewIfNeeded();
    await expect(install).toBeInViewport({ ratio: 1 });
    await install.tap();
    const title = page.locator("#install h2");
    await expect(title).toBeInViewport({ ratio: 1 });
    // Clear of the header, not under it.
    await expect.poll(async () => (await title.boundingBox())!.y).toBeGreaterThanOrEqual(64);
  });

  test("the menu holds sign-in and the language", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "메뉴 열기" }).tap();
    const menu = page.getByRole("navigation", { name: "전체 메뉴" });
    await expect(menu.getByRole("link", { name: "로그인" })).toBeVisible();
    await menu.getByRole("button", { name: "English" }).tap();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Agents forget. Memory grows.");
  });

  test("the whole network fits under the header, and does not jump when a memory is picked", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/");
    const board = page.locator("#paths [data-stage]");
    expect((await board.boundingBox())!.height).toBeLessThanOrEqual(664 - 64 + 8);
    const top = () => board.evaluate((el) => el.getBoundingClientRect().top + scrollY);
    const before = await top();
    await board.getByRole("button", { name: "Codex가 남긴 기억 보기" }).tap();
    await expect(page.getByRole("button", { name: "전체 보기" })).toBeVisible();
    expect(await top()).toBe(before);
    await page.getByRole("button", { name: "전체 보기" }).tap();
    await expect(page.getByRole("button", { name: "전체 보기" })).toHaveCount(0);
  });
});
