import { defineConfig } from "@playwright/test";

const port = 4200;

/** Runs against a production build of the data committed in this repo. */
export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  timeout: 20_000,
  use: { baseURL: `http://localhost:${port}` },
  webServer: {
    command: `pnpm build && pnpm exec next start -p ${port}`,
    url: `http://localhost:${port}`,
    env: {
      DASHBOARD_FILE: process.env.DASHBOARD_FILE ?? "../dashboard/data/dashboard.json",
      VIDEOS_FILE: "e2e/videos.xml",
    },
    timeout: 90_000,
  },
});
