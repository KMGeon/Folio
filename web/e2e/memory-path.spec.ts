import { expect, test } from "@playwright/test";

test("the oak scatters, the illustrated rooms appear, and replay starts the oak again", async ({ page }) => {
  await page.goto("/");
  const board = page.locator("#paths [data-stage]");
  await board.scrollIntoViewIfNeeded();
  await expect(board).toHaveAttribute("data-stage", "grow");
  await expect(board).toHaveAttribute("data-stage", "scatter", { timeout: 8000 });
  await expect(board).toHaveAttribute("data-stage", "formed", { timeout: 10000 });
  await expect(board.locator("[data-topic] svg")).toHaveCount(4);
  await expect(board.locator("[data-room] svg")).toHaveCount(4);
  await board.getByRole("button", { name: "처음부터 다시 보기" }).click();
  await expect(board).toHaveAttribute("data-stage", "grow");
});

for (const width of [320, 390, 1023, 1440]) {
  test(`at ${width}px reduced motion skips the intro and all eight rooms are in reach`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/");
    const section = page.locator("#paths");
    const board = section.locator("[data-stage]");
    await board.scrollIntoViewIfNeeded();
    await expect(board).toHaveAttribute("data-stage", "formed");
    await expect(board.getByRole("button", { name: "처음부터 다시 보기" })).toHaveCount(0);
    await expect(board.locator("[data-topic]")).toHaveText(["개발", "일정", "문서", "디자인"]);
    const rooms = board.locator("[data-room], [data-topic]");
    await expect(rooms).toHaveCount(8);
    for (const room of await rooms.all()) {
      await expect(room).toBeInViewport({ ratio: 1 });
      await room.click({ trial: true });
    }
    await board.getByRole("button", { name: "디자인 관련 기억 보기" }).click();
    await expect(section.locator("[aria-live]")).toContainText("화면 글꼴");
    await board.getByRole("button", { name: "디자인 관련 기억 보기" }).click();
    await expect(section.locator("[aria-live]")).toContainText("버튼 색");
    await board.getByRole("button", { name: "Codex가 남긴 기억 보기" }).click();
    // A phone has no zoom steps: the way back is all it shows.
    const all = section.getByRole("button", { name: "전체 보기" });
    await expect(all).toBeVisible();
    if (width >= 768) await expect(section.getByText("2.4×")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(all).toHaveCount(0);
    if (width >= 768) await expect(section.getByText("1×")).toBeVisible();
  });
}
