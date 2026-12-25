import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test } from "vitest";

import { SiteHeader } from "./site-header";

const button = (name: string) => screen.getByRole("button", { name });

function setup() {
  render(
    <>
      <SiteHeader signInHref="/home" installHref="/docs/quickstart" />
      <p>본문</p>
    </>,
  );
  return userEvent.setup();
}

describe("SiteHeader", () => {
  test("a menu opens on click, one at a time, and closes on a second click", async () => {
    const user = setup();
    // The first click arrives after the mouse already opened it by hovering: it must stay open.
    await user.click(button("개발자"));
    expect(button("개발자")).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("link", { name: /MCP 연결/ })).toHaveAttribute("href", "/docs/mcp");

    await user.click(button("쓰임새"));
    expect(button("개발자")).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByRole("link", { name: /이어서 코딩하기/ })).toHaveAttribute("href", "/use-cases/coding");

    await user.click(button("쓰임새"));
    expect(button("쓰임새")).toHaveAttribute("aria-expanded", "false");
  });

  test("a menu opened by hovering closes when the mouse leaves", async () => {
    const user = setup();
    await user.hover(button("자료"));
    expect(button("자료")).toHaveAttribute("aria-expanded", "true");
    await user.hover(screen.getByText("본문"));
    expect(button("자료")).toHaveAttribute("aria-expanded", "false");
  });

  test("Escape closes it and gives the focus back to its button", async () => {
    const user = setup();
    button("개발자").focus();
    await user.keyboard("{Enter}");
    await user.tab();
    expect(screen.getByRole("link", { name: /API 문서/ })).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(button("개발자")).toHaveAttribute("aria-expanded", "false");
    expect(button("개발자")).toHaveFocus();
  });

  test("a click elsewhere closes it", async () => {
    const user = setup();
    await user.click(button("개발자"));
    await user.click(screen.getByText("본문"));
    expect(button("개발자")).toHaveAttribute("aria-expanded", "false");
  });

  test("the phone menu lists every menu's links", async () => {
    const user = setup();
    await user.click(button("메뉴 열기"));
    const menu = within(screen.getByRole("navigation", { name: "전체 메뉴" }));
    for (const name of ["전체 보기", "핵심 개념", "API 문서", "상태", "에이전트끼리 일 넘기기", "벤치마크", "요금", "GitHub"]) {
      expect(menu.getByRole("link", { name })).toBeVisible();
    }
  });

  test("on the landing page it also leads through the sections, in the visitor's language", async () => {
    render(<SiteHeader locale="en" signInHref="/login" installHref="#install" onLanding />);
    const user = userEvent.setup();
    await user.click(button("Tour"));
    expect(screen.getByRole("link", { name: /^Memory paths/ })).toHaveAttribute("href", "#paths");
    await user.click(button("Docs"));
    expect(screen.getByRole("link", { name: /^Get started/ })).toHaveAttribute("href", "/docs/introduction");
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login");
  });
});
