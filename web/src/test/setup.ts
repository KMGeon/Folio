import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// jsdom has no modal <dialog> API; Astryx Dialog, AlertDialog and Drawer call it.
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
