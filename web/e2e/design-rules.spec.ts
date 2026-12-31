import type { Page } from "@playwright/test";

import { expect, open, test } from "./fake-server";

/** The numbers of docs/design-system.md, measured on every signed-in screen. */

const SCREENS = [
  "/home", "/inbox", "/memories", "/memories?q=배포", "/memories?q=자동차", "/memories?q=고장", "/memories?q=AI 없음", "/memories?id=898", "/pages", "/pages/work/page-1", "/brief", "/brief?scope=claude-code",
  "/dream", "/dream?tab=cards", "/dream?tab=briefs", "/dream?tab=held",
  "/start", "/tokens", "/usage", "/usage?tab=agents", "/usage?tab=cost", "/jobs", "/settings",
  // Today, a row opened, a week, a day not made yet, a day nobody talked, and one whose talk held no work.
  "/done", "/done?open=personal-251", "/done?view=week", "/done?day=2026-12-23", "/done?day=2026-12-22", "/done?day=2026-12-21",
  // Long names that begin alike.
  "/done?view=week&day=2026-12-17", "/done?day=2026-12-17&open=personal-170",
];
/** Text sizes of the app. 18 and 24px: the pixel font, sharp only at multiples of its grid. */
const SIZES = [11, 12, 13, 14, 15, 18, 24];

/** Everything on the page that breaks a rule, in words. */
function breaches(page: Page) {
  return page.evaluate((sizes) => {
    const found = new Set<string>();
    const name = (e: Element) => `<${e.tagName.toLowerCase()}> "${(e.getAttribute("aria-label") || e.textContent || "").trim().slice(0, 24)}"`;
    const seen = (e: Element) => {
      const r = e.getBoundingClientRect();
      return r.width > 1 && r.height > 1 && getComputedStyle(e).visibility !== "hidden";
    };
    const canvas = document.createElement("canvas").getContext("2d", { willReadFrequently: true })!;
    const rgba = (color: string) => {
      canvas.clearRect(0, 0, 1, 1);
      canvas.fillStyle = color;
      canvas.fillRect(0, 0, 1, 1);
      const [r, g, b, a] = canvas.getImageData(0, 0, 1, 1).data;
      return [r, g, b, a / 255];
    };
    const light = (c: number[]) => {
      const [r, g, b] = c.map((v) => (v / 255 <= 0.03928 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4));
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const ground = (e: Element) => {
      const layers: number[][] = [];
      for (let x: Element | null = e; x; x = x.parentElement) {
        const c = rgba(getComputedStyle(x).backgroundColor);
        if (c[3] > 0) layers.push(c);
        if (c[3] > 0.99) break;
      }
      return layers.reverse().reduce((under, c) => under.map((v, i) => v * (1 - c[3]) + c[i] * c[3]), [0, 0, 0]);
    };

    if (document.documentElement.scrollWidth > innerWidth) found.add(`the page is ${document.documentElement.scrollWidth}px wide in a ${innerWidth}px window`);

    for (const e of document.querySelectorAll("body *")) {
      const style = getComputedStyle(e);
      const hasText = [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent?.trim());
      if (!hasText || !seen(e) || e.closest(".sr-only, style, title")) continue;
      const size = parseFloat(style.fontSize);
      // The code block is a part of the public docs too and keeps its own label sizes.
      if (!sizes.includes(size)) found.add(`text is ${size}px: ${name(e)}`);
      if (e.closest(":disabled, [aria-disabled=true], [data-disabled]")) continue;
      const [a, b] = [light(rgba(e.closest("svg") ? style.fill : style.color)), light(ground(e))];
      const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
      if (ratio < 4.5) found.add(`contrast is ${ratio.toFixed(2)}: ${name(e)}`);
    }

    const main = document.querySelector("#app-main")!;
    for (const h of main.querySelectorAll("section > header h2")) {
      if (seen(h) && getComputedStyle(h).fontSize !== "14px" && !h.closest("[aria-label$=대화]")) found.add(`card title is ${getComputedStyle(h).fontSize}: ${name(h)}`);
    }
    for (const b of main.querySelectorAll("[data-slot=button], [data-slot=toggle], [data-slot=select-trigger], [data-slot=input]")) {
      if (seen(b) && getComputedStyle(b).borderTopLeftRadius !== "4px") found.add(`corner is ${getComputedStyle(b).borderTopLeftRadius}: ${name(b)}`);
    }
    for (const row of main.querySelectorAll("[data-slot=table-header] tr")) {
      const h = row.getBoundingClientRect().height;
      if (Math.abs(h - 36) > 1) found.add(`table head is ${h}px: ${name(row)}`);
    }
    for (const row of main.querySelectorAll("[data-slot=table-body] tr")) {
      const h = row.getBoundingClientRect().height;
      if (Math.abs(h - 40) > 1) found.add(`table row is ${h}px: ${name(row)}`);
    }
    // A control's words stay inside it.
    for (const c of main.querySelectorAll("button:not([role=checkbox]), [data-slot=badge]")) {
      if (seen(c) && c.scrollWidth > c.clientWidth + 1 && getComputedStyle(c).overflow === "visible") found.add(`words run out of ${name(c)}`);
    }
    // A plain browser drop-down looks like nothing else here.
    for (const s of main.querySelectorAll("select:not([aria-hidden])")) found.add(`plain <select>: ${name(s)}`);
    return [...found];
  }, SIZES);
}

for (const mode of ["dark", "light"] as const) {
  for (const width of [1440, 768, 390]) {
    test(`every screen keeps the rules: ${mode}, ${width}px`, async ({ page }) => {
      test.slow();
      await page.setViewportSize({ width, height: 900 });
      await page.addInitScript((m) => localStorage.setItem("folio-theme", m), mode);
      // A colour halfway through a fade is no colour of the design.
      await page.addInitScript(() =>
        addEventListener("DOMContentLoaded", () => {
          document.head.append(Object.assign(document.createElement("style"), { textContent: "* { transition: none !important }" }));
        }),
      );
      for (const path of SCREENS) {
        await open(page, path);
        await expect(page.locator("html")).toHaveAttribute("data-theme", mode);
        expect.soft(await breaches(page), path).toEqual([]);
      }
      // A page the dream edited, opened: the edits, their painted words and their notes.
      await open(page, "/dream");
      await page.getByRole("button", { name: /20번 고침/ }).click();
      await expect(page.getByRole("list", { name: "근거 노트" })).toBeVisible();
      expect.soft(await breaches(page), "/dream, a page opened").toEqual([]);
      // What one agent looks like: on, switched off, and a name left only in letters.
      for (const name of ["laptop", "home-server, 꺼짐", "codex, 편지에만 남은 이름"]) {
        await open(page, "/inbox");
        await page.getByRole("button", { name, exact: true }).click();
        await page.getByRole("button", { name: "자세히" }).click();
        expect.soft(await breaches(page), `/inbox ${name}`).toEqual([]);
      }
    });
  }
}

test("the frame: 176px menu, 44px bar, 12px between cards", async ({ page }) => {
  await open(page, "/home");
  expect((await page.locator("aside").first().boundingBox())!.width).toBe(176);
  const cards = page.getByRole("region", { name: "요약" }).getByRole("group");
  const [a, b] = [(await cards.nth(0).boundingBox())!, (await cards.nth(1).boundingBox())!];
  expect(Math.round(b.x - a.x - a.width)).toBe(12);
  expect((await page.locator("#app-main").boundingBox())!.y).toBe(44);
});

test("the side menu fits a window 640px high without scrolling", async ({ page }) => {
  await page.setViewportSize({ width: 1024, height: 640 });
  await open(page, "/home");
  const menu = page.locator("aside").first();
  await expect(menu.getByText("마지막 드림")).toBeInViewport({ ratio: 1 });
  expect(await menu.evaluate((el) => el.scrollHeight - el.clientHeight)).toBe(0);
});
