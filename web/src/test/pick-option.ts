import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

/** Opens a drop-down (components/app/select-field.tsx) and picks an option by its words. */
export async function pickOption(select: HTMLElement, name: string | RegExp) {
  await userEvent.click(select);
  await userEvent.click(await screen.findByRole("option", { name }));
}
