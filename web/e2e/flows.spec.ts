import type { Locator, Page } from "@playwright/test";

import { expect, open, test } from "./fake-server";

/** Opens a drop-down, checks that its list is whole and on the screen, and picks an option. */
async function pick(page: Page, select: Locator, option: string) {
  const width = (await select.boundingBox())!.width;
  await select.click();
  const list = page.getByRole("listbox");
  await expect(list).toBeVisible();
  // It grows as it opens: measure it once it stands still.
  await expect.poll(async () => list.evaluate((e) => e.getAnimations({ subtree: true }).length)).toBe(0);
  const box = (await list.boundingBox())!;
  const view = page.viewportSize()!;
  expect(box.x).toBeGreaterThanOrEqual(0);
  expect(box.y).toBeGreaterThanOrEqual(0);
  expect(box.x + box.width).toBeLessThanOrEqual(view.width);
  expect(box.y + box.height).toBeLessThanOrEqual(view.height);
  expect(box.width).toBeGreaterThanOrEqual(Math.floor(width) - 1);
  await page.getByRole("option", { name: option, exact: true }).click();
  await expect(list).toHaveCount(0);
  await expect(select).toContainText(option);
}

test.describe("홈", () => {
  test("the charts follow the span, and a bar tells its numbers", async ({ page }) => {
    await open(page, "/home");
    const saved = page.getByRole("region", { name: "쌓인 기억 흐름" });
    const bars = saved.locator(".recharts-bar-rectangle path");
    await expect(bars).toHaveCount(6); // seven days, one of them empty
    const value = page.getByRole("group", { name: "쌓인 기억", exact: true });
    const week = await value.innerText();

    await bars.last().hover();
    const tip = saved.locator(".recharts-tooltip-wrapper");
    await expect(tip).toBeVisible();
    await expect(tip).toContainText("오늘");
    // The numbers of the pointer and of the table for screen readers are the same.
    const row = saved.getByRole("row", { name: /^오늘/ });
    expect(await tip.innerText()).toContain((await row.getByRole("cell").innerText()).trim());

    // The arrow keys do what the pointer does.
    await page.mouse.move(0, 0);
    await expect(tip).toBeHidden();
    await saved.locator(".recharts-surface").focus();
    await page.keyboard.press("ArrowRight");
    await expect(tip).toBeVisible();

    await page.getByRole("radio", { name: "30일" }).click();
    await expect(value).not.toHaveText(week);
    await expect(saved.getByRole("row")).toHaveCount(31);
  });

  test("the names under the axis never touch, in any span and width", async ({ page }) => {
    for (const width of [1440, 1024, 390]) {
      await page.setViewportSize({ width, height: 900 });
      await open(page, "/home");
      for (const span of ["오늘", "7일", "30일", "전체"]) {
        await page.getByRole("radio", { name: span }).click();
        for (const chart of ["쌓인 기억 흐름", "기억 검색 흐름"]) {
          const region = page.getByRole("region", { name: chart });
          const names = region.locator(".recharts-xAxis-tick-labels text");
          await expect(names.last()).toBeVisible();
          const frame = (await region.boundingBox())!;
          const boxes = await names.evaluateAll((all) => all.map((e) => e.getBoundingClientRect()).map((r) => [r.left, r.right]));
          for (const [i, [left, right]] of boxes.entries()) {
            expect(left, `${chart} ${span} ${width}`).toBeGreaterThanOrEqual(frame.x);
            expect(right, `${chart} ${span} ${width}`).toBeLessThanOrEqual(frame.x + frame.width);
            if (i) expect(left - boxes[i - 1][1], `${chart} ${span} ${width}`).toBeGreaterThan(4);
          }
        }
      }
    }
  });

  test("splitting by agent stacks the bars and names each agent", async ({ page }) => {
    await open(page, "/home");
    const saved = page.getByRole("region", { name: "쌓인 기억 흐름" });
    await saved.getByRole("checkbox", { name: "에이전트별로 나눠 보기" }).click();
    await expect(saved.getByRole("list", { name: "쌓인 기억 범례" }).getByRole("listitem")).toHaveCount(3);
    const colours = await saved.locator(".recharts-bar-rectangle path").evaluateAll((all) => new Set(all.map((e) => getComputedStyle(e).fill)).size);
    expect(colours).toBe(3);
  });

  test("the profile picked at the top goes along to the memories", async ({ page }) => {
    await open(page, "/home");
    await pick(page, page.getByRole("combobox", { name: "칸" }), "work");
    await expect(page).toHaveURL(/profile=work/);
    await page.getByRole("link", { name: /^기억/ }).first().click();
    await expect(page).toHaveURL(/\/memories\?profile=work/);
    await expect(page.getByRole("combobox", { name: "칸" })).toContainText("work");
    await pick(page, page.getByRole("combobox", { name: "칸" }), "기본 칸");
    await expect(page).not.toHaveURL(/profile=/);
  });
});

test.describe("기억", () => {
  test("a picked question is answered with its sources, a source opens, and going back asks nothing again", async ({ page, server }) => {
    await open(page, "/memories");
    await expect(page.getByRole("heading", { name: "무엇이 궁금하세요?" })).toBeVisible();
    await page.getByRole("button", { name: "맥미니는 어떤 모델을 쓰지?" }).click();
    await expect(page).toHaveURL(/\/memories\?q=/);
    await expect(page.getByRole("heading", { name: /바로 배포되지 않습니다/ })).toBeVisible();
    const asked = () => server.sent.filter((s) => s.path === "mem:ask");
    expect(asked().at(-1)?.body).toEqual({ question: "맥미니는 어떤 모델을 쓰지?" });

    const sources = page.getByRole("list", { name: "근거" }).getByRole("link");
    await expect(sources).toHaveCount(3);
    await sources.nth(2).click();
    await expect(page.getByRole("article", { name: "기억 #899" })).toBeVisible();
    await page.goBack();
    await expect(page.getByRole("heading", { name: /바로 배포되지 않습니다/ })).toBeVisible();
    expect(asked()).toHaveLength(1);
  });

  test("the top bar asks from any screen, in the picked profile", async ({ page, server }) => {
    await open(page, "/home?profile=work");
    await page.getByRole("searchbox", { name: "기억에 물어보기" }).fill("내 자동차 번호가 뭐지?");
    await page.keyboard.press("Enter");
    await expect(page.getByRole("heading", { name: "기억에 없습니다" })).toBeVisible();
    await expect(page.getByRole("list", { name: "가까운 주제" }).getByRole("link")).toHaveCount(1);
    expect(server.sent.at(-1)?.body).toEqual({ question: "내 자동차 번호가 뭐지?", profile: "work" });
  });

  test("a failure keeps the question field, so another one can be asked", async ({ page }) => {
    await open(page, "/memories?q=고장");
    await expect(page.getByText("답을 만들지 못했습니다")).toBeVisible();
    await page.getByRole("textbox", { name: "물어볼 것" }).fill("배포는?");
    await page.getByRole("button", { name: "묻기" }).click();
    await expect(page.getByRole("list", { name: "근거" })).toBeVisible();
  });
});

test("a drop-down works from the keyboard alone", async ({ page }) => {
  await open(page, "/memories");
  const picker = page.getByRole("combobox", { name: "칸" });
  await picker.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("option", { name: "기본 칸" })).toBeFocused();
  await page.keyboard.press("ArrowDown");
  await expect(page.getByRole("option", { name: "personal" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(picker).toContainText("personal");
  await expect(picker).toBeFocused();
});

test("페이지: the filters, the pager and a row lead to the page", async ({ page }) => {
  await open(page, "/pages");
  const table = page.getByRole("table", { name: "페이지 목록" });
  await expect(table.getByRole("row")).toHaveCount(51);
  await page.getByRole("button", { name: "다음 쪽" }).click();
  await expect(table.getByRole("row")).toHaveCount(11);
  await page.getByRole("button", { name: /^참고 자료/ }).click();
  await expect(table.getByRole("row")).toHaveCount(16);
  await page.getByRole("button", { name: /^고정/ }).click();
  await page.getByRole("button", { name: /^전체/ }).click();
  await table.getByRole("row").nth(1).getByRole("cell").nth(2).click();
  await expect(page).toHaveURL(/\/pages\/work\/page-1/);
  await expect(page.getByRole("heading", { level: 1, name: "주제 페이지 1" })).toBeVisible();
});

test("브리프: an edit is saved and shown", async ({ page, server }) => {
  await open(page, "/brief");
  const shared = page.getByRole("region", { name: /공용/ });
  await shared.getByRole("button", { name: "고치기" }).click();
  await shared.getByRole("textbox").fill("새 규칙");
  await shared.getByRole("button", { name: "저장" }).click();
  await expect(page.getByText(/저장했습니다/)).toBeVisible();
  await expect(shared).toContainText("새 규칙");
  expect(server.sent.at(-1)).toMatchObject({ method: "PUT", body: { scope: "shared", body: "새 규칙" } });
});

test("브리프: the picked scope is drawn from its markdown and stays in the address", async ({ page }) => {
  await open(page, "/brief");
  await page.getByRole("navigation", { name: "브리프 칸" }).getByRole("button", { name: /claude-code/ }).click();
  await expect(page).toHaveURL(/\/brief\?scope=claude-code$/);
  await page.reload();
  const own = page.getByRole("region", { name: "claude-code" });
  await expect(own.getByRole("heading", { name: "이 기기" })).toBeVisible();
  await expect(own.getByRole("listitem")).toHaveCount(2);
  // The app's own size for every <p> must not reach the text.
  await expect(own.getByText("이 기기의 경로와 설정입니다.")).toHaveCSS("font-size", "15px");
  await expect(own.getByRole("cell", { name: "8000" })).toBeVisible();
});

test("드림: what a day changed, down to the words and the notes behind them", async ({ page }) => {
  await open(page, "/dream");
  const today = page.getByRole("list", { name: "2026-12-25에 고친 페이지" });
  await expect(today.getByRole("listitem")).toHaveCount(10);
  await page.getByRole("button", { name: "이날 고친 페이지 4장 더 보기" }).click();
  await expect(today.getByRole("listitem")).toHaveCount(14);
  await today.getByRole("button", { name: /20번 고침/ }).click();
  await expect(page.locator("mark")).toHaveText(["화요일", "목요일"].map((d) => new RegExp(d)));
  await page.getByRole("button", { name: "바뀐 줄 3개 더 보기" }).click();
  await expect(page.getByText("새로 더한 줄 9")).toBeVisible();
  await page.getByRole("button", { name: "더 앞의 날 보기" }).click();
  await expect(page.getByRole("list", { name: "2026-12-23에 고친 페이지" })).toBeVisible();
  await page.getByRole("link", { name: "정기 배포를 목요일로 옮겼다" }).click();
  await expect(page).toHaveURL(/\/memories\?id=898$/);
});

test("드림: a waiting card is reached from home and approved on top of the big changes", async ({ page }) => {
  await open(page, "/home");
  await page.getByRole("link", { name: "검토할 드림 카드 1" }).click();
  await expect(page).toHaveURL(/\/dream\?tab=cards$/);
  const waiting = page.getByRole("list", { name: "승인을 기다리는 카드" });
  await expect(waiting.getByText("페이지 합치기 제안")).toBeVisible();
  await waiting.getByRole("button", { name: "승인" }).click();
  await expect(waiting).toBeHidden();
  await expect(page.getByRole("list", { name: "2026-12-24의 큰 변경" })).toBeVisible();
  // The picked list stays in the address.
  await page.getByRole("tab", { name: /못 넣은 노트/ }).click();
  await expect(page).toHaveURL(/\/dream\?tab=held$/);
  await page.reload();
  await expect(page.getByRole("list", { name: "못 넣은 노트" }).getByRole("listitem")).toHaveCount(3);
});

test("우편함: a letter is marked read and every count follows", async ({ page }) => {
  await open(page, "/inbox");
  await expect(page.getByRole("button", { name: "모든 편지, 안 읽은 편지 1통" })).toBeVisible();
  await page.getByRole("button", { name: "안 읽은 것만" }).click();
  // The newest: the other one went to a name no agent has, and counts nowhere.
  await page.getByRole("button", { name: "읽음으로 표시" }).last().click();
  await expect(page.getByRole("button", { name: "모든 편지", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "읽음으로 표시" }).click();
  await expect(page.getByText("안 읽은 편지가 없습니다")).toBeVisible();
  await expect(page.getByRole("button", { name: "모든 편지", exact: true })).toBeVisible();
});

test("우편함: the instructions window fits a phone and its button stays in sight", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 700 });
  await open(page, "/inbox");
  await page.getByRole("button", { name: "에이전트에 붙일 안내문" }).first().click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("button", { name: "닫기" }).first()).toBeInViewport();
  const box = (await dialog.boundingBox())!;
  expect(box.y).toBeGreaterThanOrEqual(0);
  expect(box.y + box.height).toBeLessThanOrEqual(700);
  expect(await dialog.evaluate((e) => e.scrollWidth <= e.clientWidth)).toBe(true);
});

test("우편함: an agent is made, switched off after asking, and on again", async ({ page, server }) => {
  await open(page, "/inbox");
  const book = page.getByRole("complementary", { name: "주소록" });
  await book.getByRole("button", { name: "새 에이전트" }).click();
  const make = page.getByRole("dialog");
  await make.getByLabel("에이전트 이름").fill("My Bot");
  await make.getByRole("button", { name: "만들기" }).click();
  await expect(make.getByRole("alert")).toHaveText(/^에이전트 이름은 영어 소문자/);
  await make.getByLabel("에이전트 이름").fill("laptop");
  await make.getByRole("button", { name: "만들기" }).click();
  await expect(make.getByRole("alert")).toHaveText("'laptop' 에이전트가 이미 있습니다");
  await make.getByLabel("에이전트 이름").fill("claude-code");
  await make.getByRole("button", { name: "만들기" }).click();
  await expect(book.getByRole("button", { name: "claude-code", exact: true })).toHaveAttribute("aria-pressed", "true");

  await page.getByRole("button", { name: "자세히" }).click();
  await page.getByRole("button", { name: "에이전트 끄기" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "끄기" }).click();
  await expect(book.getByRole("button", { name: "claude-code, 꺼짐" })).toBeVisible();
  expect(server.sent.at(-1)?.path).toBe("/api/inbox/agents/claude-code/retire");

  // Off: not among the agents a letter can go to.
  await book.getByRole("button", { name: "에이전트에 붙일 안내문" }).click();
  await expect(page.getByRole("group", { name: "연결된 에이전트" }).getByRole("button")).toHaveText(["hermes", "laptop", "research-bot"]);
  await page.keyboard.press("Escape");

  await page.getByRole("button", { name: "다시 켜기" }).click();
  await expect(book.getByRole("button", { name: "claude-code", exact: true })).toBeVisible();
  expect(server.sent.at(-1)?.path).toBe("/api/inbox/agents/claude-code/restore");
});

test("우편함: a name left only in letters can be made an agent, and nothing else", async ({ page, server }) => {
  await open(page, "/inbox");
  const book = page.getByRole("complementary", { name: "주소록" });
  await book.getByRole("button", { name: "codex, 편지에만 남은 이름" }).click();
  await page.getByRole("button", { name: "자세히" }).click();
  await expect(page.getByRole("button", { name: "에이전트 끄기" })).toHaveCount(0);
  await page.getByRole("button", { name: "이 이름으로 에이전트 만들기" }).click();
  await expect(book.getByRole("button", { name: /^codex(, 안 읽은 편지 1통)?$/ })).toBeVisible();
  expect(server.sent.at(-1)).toMatchObject({ method: "POST", path: "/api/inbox/agents", body: { name: "codex" } });
  await expect(page.getByRole("button", { name: "에이전트 끄기" })).toBeVisible();
});

test("우편함: the longest name fits a 320px screen", async ({ page, server }) => {
  // The widest letter: a narrow one fits without the rule this checks.
  const name = "m".repeat(40);
  server.agents.push({ ...server.agents.find((a) => a.name === "laptop")!, name });
  await page.setViewportSize({ width: 320, height: 800 });
  await open(page, "/inbox");
  await page.getByRole("button", { name }).click();
  await page.getByRole("button", { name: "자세히" }).click();
  const inside = async (what: Locator, box: Locator) => {
    const [a, b] = [(await what.boundingBox())!, (await box.boundingBox())!];
    expect(a.x).toBeGreaterThanOrEqual(b.x);
    expect(a.x + a.width).toBeLessThanOrEqual(b.x + b.width);
    expect(await what.evaluate((e) => e.scrollWidth <= e.clientWidth || getComputedStyle(e).display === "inline")).toBe(true);
  };
  const details = page.getByRole("region", { name: `${name} 자세히` });
  await inside(details.getByText(name, { exact: true }), details);
  await inside(page.getByText(`${name}와 오간 편지가 없습니다`), page.locator("[data-slot=empty]"));
  await page.getByRole("button", { name: "에이전트 끄기" }).click();
  const ask = page.getByRole("alertdialog");
  await inside(ask.getByRole("heading"), ask);
  // Closing it gives the keyboard back to the button that opened it.
  await ask.getByRole("button", { name: "취소" }).click();
  await expect(page.getByRole("button", { name: "에이전트 끄기" })).toBeFocused();
});

test("토큰: a pinned name of the wrong shape is refused in the server's words, and an empty one pins nothing", async ({ page, server }) => {
  await open(page, "/tokens?new=1");
  await page.getByLabel(/^이름/).fill("시험 토큰");
  await page.getByLabel("에이전트 고정 (선택)").fill("My Laptop");
  await page.getByRole("button", { name: "만들기" }).click();
  await expect(page.getByRole("dialog").getByRole("alert")).toHaveText(/^에이전트 이름은 영어 소문자/);
  await page.getByLabel("에이전트 고정 (선택)").fill("");
  await page.getByRole("button", { name: "만들기" }).click();
  await expect(page.getByRole("alertdialog")).toContainText("--agent <이름>");
  expect(server.sent.at(-1)?.body).toMatchObject({ name: "시험 토큰", agent: null });
});

test("토큰: made, shown once, then revoked", async ({ page }) => {
  await open(page, "/tokens");
  await page.getByRole("button", { name: "새 토큰" }).click();
  await page.getByLabel(/^이름/).fill("시험 토큰");
  await page.getByRole("button", { name: "만들기" }).click();
  const shown = page.getByRole("alertdialog");
  await expect(shown).toContainText("folio_example-token-shown-once");
  // Escape and a click outside must not throw it away.
  await page.keyboard.press("Escape");
  await page.mouse.click(5, 5);
  await expect(shown).toBeVisible();
  await shown.getByRole("button", { name: "닫기" }).click();
  await expect(page.getByText("folio_example-token-shown-once")).toHaveCount(0);

  await page.getByRole("button", { name: "시험 토큰 폐기" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "폐기" }).click();
  await expect(page.getByRole("row", { name: /시험 토큰/ })).toHaveCount(0);
});

test("예약 작업: every job and every server on one screen, whatever the width", async ({ page }) => {
  await open(page, "/jobs");
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    const jobs = page.getByRole("region", { name: "스케줄러" }).getByRole("listitem");
    await expect(jobs).toHaveCount(2);
    await expect(jobs.filter({ hasText: "DB 백업" })).toContainText("매일 03:15, 09:15, 15:15, 21:15 · 서버 1");
    const servers = page.getByRole("region", { name: "서버", exact: true }).getByRole("listitem");
    await expect(servers).toHaveCount(3);
    await expect(servers.filter({ hasText: "서버 1" })).toContainText("연락됨");
    await expect(servers.last()).toBeInViewport({ ratio: 1 });
  }
});

test("사용량: the numbers switch the chart, a finding leads to its tab, and a picture turns into its table", async ({ page }) => {
  await open(page, "/usage");
  await expect(page.locator(".recharts-bar-rectangle path").first()).toBeVisible();
  await page.getByRole("button", { name: /^토큰/ }).click();
  await expect(page.getByRole("table", { name: "하루 토큰" })).toBeAttached();
  await page.getByRole("region", { name: "요점" }).getByRole("link", { name: /^에이전트/ }).click();
  await expect(page).toHaveURL(/\/usage\?tab=agents$/);
  const ways = page.getByRole("region", { name: "일하는 방식" });
  // Two marks of the first row: what is pointed at says its number.
  await ways.getByRole("listitem").first().locator("[data-tip]").nth(1).hover();
  await expect(page.getByText("laptop · 직접 찾기")).toBeVisible();
  await ways.getByRole("button", { name: "일하는 방식, 표로 보기" }).click();
  await expect(ways.getByRole("table", { name: "일하는 방식" }).getByRole("row", { name: /^laptop/ })).toBeVisible();
});

test("사용량: the span stays from tab to tab, and the picked agent comes forward", async ({ page }) => {
  await open(page, "/usage?tab=cost");
  await page.getByRole("radio", { name: "7일" }).click();
  await expect(page.getByRole("region", { name: "쌓인 비용과 앞으로" }).locator("path[stroke-dasharray]")).toBeVisible();
  await page.getByRole("navigation", { name: "사용량 보기" }).getByRole("link", { name: "에이전트" }).click();
  await expect(page.getByRole("radio", { name: "7일" })).toBeChecked();
  const lines = page.getByRole("region", { name: "에이전트별 활동" }).locator(".recharts-line-curve");
  await expect(lines).toHaveCount(5);
  await page.getByRole("button", { name: "hermes", exact: true }).click();
  await expect(page.getByRole("region", { name: "에이전트별 활동" }).locator('.recharts-line-curve[stroke-opacity="1"]')).toHaveCount(1);
});

test("a new server: the install screen sends the admin to the settings, where Claude takes two keys", async ({ page, server }) => {
  server.ai = { ...server.ai, providers: server.ai.providers.map((p) => ({ ...p, key: null })), llm: null, embed: null, rerank: null };
  await open(page, "/start");
  await page.getByRole("link", { name: "AI 설정하기" }).click();
  await page.getByRole("button", { name: "회사 고르기", exact: true }).click();
  const form = page.getByRole("dialog", { name: "AI 회사 고르기" });
  await form.getByRole("radio", { name: "Claude" }).click();
  await expect(form.getByRole("radio", { name: "Claude" })).toBeChecked();
  await expect(form.getByRole("radio", { name: "OpenAI" })).not.toBeChecked();
  await form.getByLabel("Claude API 키").fill("claude-key-1");
  await expect(form.getByRole("button", { name: "확인하고 저장" })).toBeDisabled();
  await form.getByLabel("Voyage AI API 키").fill("voyage-key-1");
  await form.getByRole("button", { name: "확인하고 저장" }).click();
  await expect(page.getByText("AI 설정을 저장했습니다")).toBeVisible();
  await expect(page.getByText("AI 회사를 골라 시작하세요")).toHaveCount(0);
  await expect(page.getByRole("table", { name: "AI 모델" }).getByRole("row", { name: /^노트 뽑기/ })).toContainText("켜짐");
  expect(server.sent.at(-1)?.body).toEqual({ provider: "anthropic", key: "claude-key-1", voyage_key: "voyage-key-1" });
});

test("설정: another company for notes changes only that row, and a long list scrolls inside the screen", async ({ page, server }) => {
  await open(page, "/settings");
  const button = page.getByRole("button", { name: "노트 뽑기 모델 바꾸기" });
  await button.click();
  const dialog = page.getByRole("dialog", { name: "노트 뽑기 모델 바꾸기" });
  await dialog.getByRole("radio", { name: "OpenAI" }).click();
  const model = dialog.getByRole("combobox", { name: "모델" });
  await expect(model).toContainText("openai-model-1");
  await pick(page, model, "openai-model-40");
  await dialog.getByRole("button", { name: "확인하고 저장" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(button).toBeFocused();
  const table = page.getByRole("table", { name: "AI 모델" });
  await expect(table.getByRole("row", { name: /^노트 뽑기/ })).toContainText("openai-model-40");
  await expect(table.getByRole("row", { name: /^페이지 정리/ })).toContainText("claude-sonnet-5-5");
  expect(server.sent.at(-1)?.body).toEqual({
    provider: "openai",
    extract_model: "openai-model-40",
    dream_provider: "anthropic",
    dream_model: "claude-sonnet-5-5",
  });
});

test("설정: a key is replaced right where it is listed", async ({ page, server }) => {
  await open(page, "/settings");
  const row = page.getByRole("table", { name: "API 키" }).getByRole("row", { name: /^Voyage AI/ });
  await expect(row).toContainText("환경 변수");
  await row.getByRole("button", { name: "Voyage AI 키 바꾸기" }).click();
  const typed = "made-up-voyage-5678";
  await page.getByLabel("Voyage AI API 키").fill(typed);
  await page.getByRole("button", { name: "확인하고 저장" }).click();
  await expect(page.getByText("Voyage AI 키를 저장했습니다")).toBeVisible();
  await expect(row).toContainText("····5678");
  expect(server.sent.at(-1)).toMatchObject({ method: "PUT", body: { key: typed } });
});

test("설정: a company out of credit says so over the tables, and a check after paying clears it", async ({ page, server }) => {
  server.ai = { ...server.ai, providers: server.ai.providers.map((p) => (p.id === "anthropic" ? { ...p, status: { state: "no_credit", at: new Date().toISOString() } } : p)) };
  await open(page, "/settings");
  const notice = page.getByRole("alert").filter({ hasText: "Claude 잔액이 없거나" });
  const row = page.getByRole("table", { name: "API 키" }).getByRole("row", { name: /^Claude/ });
  await expect(row).toContainText("잔액 없음");
  await notice.getByRole("button", { name: "지금 확인" }).click();
  await expect(row).toContainText("정상");
  await expect(notice).toHaveCount(0);
  expect(server.sent.at(-1)).toMatchObject({ method: "POST" });
});

test("설정: the two tables share their edges and columns, and on a phone every button is in sight", async ({ page }) => {
  await open(page, "/settings");
  const lines = (name: string) =>
    page.getByRole("table", { name }).evaluate((t) => [...t.querySelectorAll("th")].map((th) => Math.round(th.getBoundingClientRect().left)));
  await expect(page.getByRole("table", { name: "API 키" })).toBeVisible();
  expect(await lines("AI 모델")).toEqual(await lines("API 키"));
  const cards = await Promise.all(["AI 모델", "API 키", "계정 권한"].map(async (name) => (await page.getByRole("region", { name }).boundingBox())!));
  for (const [above, card] of [cards.slice(0, 2), cards.slice(1)]) {
    expect([card.x, card.width]).toEqual([above.x, above.width]);
    expect(Math.round(card.y - above.y - above.height)).toBe(12);
  }

  await page.setViewportSize({ width: 390, height: 844 });
  for (const name of ["AI 모델", "API 키"]) {
    const buttons = page.getByRole("list", { name }).getByRole("button");
    await expect(buttons.first()).toBeVisible();
    for (const b of await buttons.all()) {
      const box = (await b.boundingBox())!;
      expect(box.x).toBeGreaterThan(0);
      expect(box.x + box.width).toBeLessThan(390);
    }
  }
});

test("설정: a role is changed from its drop-down", async ({ page, server }) => {
  await open(page, "/settings");
  await pick(page, page.getByRole("combobox", { name: "friend 역할" }), "관리자");
  await expect(page.getByText(/변경되었습니다/)).toBeVisible();
  expect(server.sent.at(-1)).toMatchObject({ method: "PATCH", body: { role: "admin" } });
});

test("the screen turns light and stays so after a reload", async ({ page }) => {
  await open(page, "/home");
  await page.getByRole("button", { name: "밝은 화면으로" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.reload();
  await expect(page.getByRole("button", { name: "어두운 화면으로" })).toBeVisible();
});

test("signing out from the account menu ends at the sign-in screen", async ({ page, server }) => {
  await open(page, "/home");
  await page.getByRole("button", { name: "계정 owner" }).click();
  await page.getByRole("menuitem", { name: "로그아웃" }).click();
  await expect(page).toHaveURL(/\/login/);
  expect(server.signedIn).toBe(false);
});

test("a server that fails says so, and trying again brings the screen back", async ({ page, server }) => {
  server.broken.add("/api/tokens");
  await page.goto("/tokens");
  await expect(page.getByRole("alert").filter({ hasText: "불러오지 못했습니다" })).toBeVisible();
  server.broken.clear();
  await page.getByRole("button", { name: "다시 시도" }).click();
  await expect(page.getByRole("table", { name: "토큰 목록" })).toBeVisible();
});

test("토큰: the prompt for an agent is copied from here", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await open(page, "/tokens");
  await page.getByRole("region", { name: "LLM 프롬프트" }).getByRole("button", { name: "프롬프트 복사" }).click();
  await expect.poll(() => page.evaluate(() => navigator.clipboard.readText())).toContain("## For AI agents");
});
