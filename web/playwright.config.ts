import { defineConfig } from "@playwright/test";

const PORT = Number(process.env.E2E_PORT ?? 3917);

/**
 * The built app in a real browser. The server behind it is made up in the browser itself
 * (e2e/fake-server.ts), so nothing else has to run: no database, no sign-in, no AI key.
 */
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["list"]] : "list",
  use: {
    baseURL: `http://localhost:${PORT}`,
    viewport: { width: 1440, height: 900 },
    locale: "ko-KR",
    timezoneId: "Asia/Seoul",
    trace: "retain-on-failure",
  },
  webServer: {
    command: `pnpm exec next start -p ${PORT}`,
    url: `http://localhost:${PORT}/login`,
    // Never someone else's: another worktree may have its own copy running on this port. Then this stops and says so.
    reuseExistingServer: false,
  },
});
