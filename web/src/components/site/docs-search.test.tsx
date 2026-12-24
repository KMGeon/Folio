import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";

import { DocsSearch } from "./docs-search";

const push = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

test("Ctrl+K opens the search, and Enter goes to the best match", async () => {
  const user = userEvent.setup();
  render(<DocsSearch />);
  await user.keyboard("{Control>}k{/Control}");
  const input = await screen.findByRole("combobox");
  await user.type(input, "백업에서 되살리기");
  const best = await screen.findByRole("option", { name: /› 백업에서 되살리기/ }, { timeout: 3000 });
  await waitFor(() => expect(input).toHaveAttribute("aria-activedescendant", best.id));
  await user.keyboard("{Enter}");
  expect(push).toHaveBeenCalledWith("/docs/selfhost#백업에서-되살리기");
});
