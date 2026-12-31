import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import { pickOption } from "@/test/pick-option";

import { SelectField } from "./select-field";

const KINDS = [
  { value: "", label: "모든 종류" },
  { value: "note", label: "뽑은 기억" },
];

test('"" is an option like the others when the list has one', async () => {
  const onChange = vi.fn();
  const { rerender } = render(<SelectField label="종류" value="" options={KINDS} onChange={onChange} />);
  const select = screen.getByRole("combobox", { name: "종류" });
  expect(select).toHaveTextContent("모든 종류");
  await pickOption(select, "뽑은 기억");
  expect(onChange).toHaveBeenLastCalledWith("note");
  rerender(<SelectField label="종류" value="note" options={KINDS} onChange={onChange} />);
  await pickOption(select, "모든 종류");
  expect(onChange).toHaveBeenLastCalledWith("");
});

test('without one, "" asks for a choice', () => {
  render(<SelectField label="모델" hideLabel value="" options={[{ value: "a", label: "A" }]} onChange={() => {}} />);
  expect(screen.getByRole("combobox", { name: "모델" })).toHaveTextContent("고르세요");
});
