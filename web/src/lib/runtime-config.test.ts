import { describe, expect, test } from "vitest";

import { inboxSignalUrl } from "./runtime-config";

describe("inboxSignalUrl", () => {
  test("unset or blank means this deployment has no signal", () => {
    expect(inboxSignalUrl({})).toBeNull();
    expect(inboxSignalUrl({ FOLIO_INBOX_SIGNAL_URL: "  " })).toBeNull();
  });

  test("returns the configured address", () => {
    expect(inboxSignalUrl({ FOLIO_INBOX_SIGNAL_URL: "http://100.64.0.1:8788/mcp/inbox/signal" })).toBe(
      "http://100.64.0.1:8788/mcp/inbox/signal",
    );
  });

  test("a value that is not an http(s) URL is a configuration error, not ignored", () => {
    expect(() => inboxSignalUrl({ FOLIO_INBOX_SIGNAL_URL: "not a url" })).toThrow("not a URL");
    expect(() => inboxSignalUrl({ FOLIO_INBOX_SIGNAL_URL: "ftp://192.0.2.1/x" })).toThrow("http or https");
  });
});
