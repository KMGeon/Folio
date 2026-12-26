import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test } from "vitest";

import { SiteHeader } from "./site-header";

const MENU = [
  ["Home", "/"],
  ["Price", "/pricing"],
  ["Docs", "/docs"],
];
const linksIn = (name: string) =>
  within(screen.getByRole("navigation", { name }))
    .getAllByRole("link")
    .map((link) => [link.textContent, link.getAttribute("href")]);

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
  test("leads to home, price and docs, in that order", () => {
    setup();
    expect(linksIn("사이트 메뉴")).toEqual(MENU);
    expect(screen.getByRole("link", { name: "로그인" })).toHaveAttribute("href", "/home");
  });

  test("the phone menu opens the same links and sign-in, and closes on a second click", async () => {
    const user = setup();
    await user.click(screen.getByRole("button", { name: "메뉴 열기" }));
    expect(linksIn("전체 메뉴")).toEqual([...MENU, ["로그인", "/home"]]);
    await user.click(screen.getByRole("button", { name: "메뉴 닫기" }));
    expect(screen.queryByRole("navigation", { name: "전체 메뉴" })).toBeNull();
  });

  test("Escape closes the phone menu and gives the focus back to its button", async () => {
    const user = setup();
    screen.getByRole("button", { name: "메뉴 열기" }).focus();
    await user.keyboard("{Enter}");
    await user.tab();
    await user.keyboard("{Escape}");
    expect(screen.getByRole("button", { name: "메뉴 열기" })).toHaveFocus();
  });

  test("a click elsewhere closes the phone menu", async () => {
    const user = setup();
    await user.click(screen.getByRole("button", { name: "메뉴 열기" }));
    await user.click(screen.getByText("본문"));
    expect(screen.getByRole("button", { name: "메뉴 열기" })).toHaveAttribute("aria-expanded", "false");
  });

  test("on the landing page the language button is there too, and the words follow the language", () => {
    render(<SiteHeader locale="en" signInHref="/login" installHref="#install" onLanding />);
    expect(linksIn("Site")).toEqual(MENU);
    expect(screen.getByRole("button", { name: "한국어" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login");
  });
});
