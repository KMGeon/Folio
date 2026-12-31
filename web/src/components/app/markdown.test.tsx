import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import { Markdown } from "./markdown";

test("headings, lists and code are drawn, not their signs", () => {
  const { container } = render(<Markdown>{"## 선호\n- 표로 보여 준다\n\n1. `pnpm`을 쓴다"}</Markdown>);
  expect(screen.getByRole("heading", { name: "선호" })).toBeInTheDocument();
  expect(screen.getAllByRole("listitem").map((li) => li.textContent)).toEqual(["표로 보여 준다", "pnpm을 쓴다"]);
  expect(container.querySelector("code")).toHaveTextContent("pnpm");
  expect(container).not.toHaveTextContent("##");
});

test("what the writer typed is not lost: a lone ~, tags and single line breaks", () => {
  const { container } = render(<Markdown>{"'~하지 마'와 '~해라'를 <name>에게\n다음 줄"}</Markdown>);
  expect(container.textContent?.trim()).toBe("'~하지 마'와 '~해라'를 <name>에게\n다음 줄");
  expect(container.querySelector("del")).toBeNull();
});

test("HTML is shown as text and a picture is a link, so opening a text runs and loads nothing", () => {
  const { container } = render(<Markdown>{'<script>alert(1)</script>\n\n![그림](https://example.com/a.png)\n\n[위험](javascript:alert(1))'}</Markdown>);
  expect(container.querySelector("script, img")).toBeNull();
  expect(container).toHaveTextContent("<script>alert(1)</script>");
  expect(screen.getByRole("link", { name: "그림" })).toHaveAttribute("href", "https://example.com/a.png");
  expect(container.innerHTML).not.toContain("javascript:");
});
