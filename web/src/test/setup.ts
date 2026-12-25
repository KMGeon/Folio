import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// jsdom has no pointer capture and no scrolling; the Radix select calls both.
Element.prototype.hasPointerCapture ??= () => false;
Element.prototype.releasePointerCapture ??= () => {};
Element.prototype.scrollIntoView ??= () => {};

// Nor does it watch sizes; the charts and the Radix select do.
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
};

// Nor a modal <dialog>; the search window of the public docs (Astryx) calls it.
type DialogProto = {
  showModal?: (this: HTMLDialogElement) => void;
  show?: (this: HTMLDialogElement) => void;
  close?: (this: HTMLDialogElement) => void;
};
const dialog = HTMLDialogElement.prototype as DialogProto;
dialog.showModal ??= function (this: HTMLDialogElement) {
  this.setAttribute("open", "");
};
dialog.show ??= dialog.showModal;
dialog.close ??= function (this: HTMLDialogElement) {
  this.removeAttribute("open");
  this.dispatchEvent(new Event("close"));
};

afterEach(() => {
  cleanup();
});
