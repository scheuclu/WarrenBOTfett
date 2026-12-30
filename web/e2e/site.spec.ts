import { expect, type Page, test } from "@playwright/test";

/** Nothing here may depend on what the bot happened to do: its data changes every day. */

const errors = new WeakMap<Page, string[]>();

test.beforeEach(({ page }) => {
  const seen: string[] = [];
  errors.set(page, seen);
  page.on("pageerror", (error) => seen.push(String(error)));
  page.on("console", (message) => {
    if (message.type() === "error" || message.type() === "warning") seen.push(message.text());
  });
});

async function firstLink(page: Page, list: string, prefix: string): Promise<string> {
  await page.goto(list);
  const href = await page.locator(`main a[href^="${prefix}"]`).first().getAttribute("href");
  if (!href) throw new Error(`No link to ${prefix} on ${list}`);
  return href;
}

for (const width of [390, 1440]) {
  test(`every page fits and loads cleanly at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const paths = [
      "/",
      "/theses",
      "/activity",
      "/plan",
      "/privacy",
      await firstLink(page, "/theses", "/theses/"),
      await firstLink(page, "/activity", "/runs/"),
    ];
    for (const path of paths) {
      const response = await page.goto(path);
      expect(response?.status(), path).toBe(200);
      await expect(page.locator("h1"), path).toBeVisible();
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      expect(overflow, `${path} scrolls sideways`).toBeLessThanOrEqual(0);
    }
    expect(errors.get(page)).toEqual([]);
  });
}

test("scrubbing the chart rewrites the score, and leaving restores it", async ({ page }) => {
  await page.goto("/");
  const slider = page.getByRole("slider", { name: "Day" });
  const today = await slider.getAttribute("aria-valuetext");
  const scores = page.locator("figure dd");
  const now = await scores.allInnerTexts();

  await slider.scrollIntoViewIfNeeded();
  const box = await slider.boundingBox();
  if (!box) throw new Error("The chart is not on the page");
  await page.mouse.move(box.x + 2, box.y + box.height / 2);
  await expect(slider).not.toHaveAttribute("aria-valuetext", today ?? "");
  const [, reading] = ((await slider.getAttribute("aria-valuetext")) ?? "").split(": ");
  await expect(page.locator("h1")).toHaveText(reading);

  await page.mouse.move(5, 5);
  await expect(slider).toHaveAttribute("aria-valuetext", today ?? "");
  expect(await scores.allInnerTexts()).toEqual(now);

  await slider.focus();
  await page.keyboard.press("ArrowLeft");
  await expect(slider).not.toHaveAttribute("aria-valuetext", today ?? "");
});

test("the price chart zooms, scrubs, and comes back", async ({ page }) => {
  await page.goto(await firstLink(page, "/theses", "/theses/"));
  const slider = page.getByRole("slider", { name: "Day" });
  test.skip((await slider.count()) === 0, "This export has no prices yet");
  const reading = () => slider.getAttribute("aria-valuetext");
  const today = await reading();
  const earliest = Number(await slider.getAttribute("min"));

  const range = page.getByRole("group", { name: "Time range" });
  await range.getByRole("button", { name: "3 months" }).click();
  await expect(range.getByRole("button", { name: "3 months" })).toHaveAttribute("aria-pressed", "true");
  expect(Number(await slider.getAttribute("min"))).toBeGreaterThan(earliest);
  expect(await reading()).toBe(today);

  const box = await slider.boundingBox();
  if (!box) throw new Error("The chart is not on the page");
  await page.mouse.move(box.x + 4, box.y + box.height / 2);
  await expect.poll(reading).not.toBe(today);
  await page.mouse.move(5, 5);
  await expect.poll(reading).toBe(today);
  expect(errors.get(page)).toEqual([]);
});

for (const width of [390, 1280]) {
  test(`no dot on the timeline covers another at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/activity");
    for (const dot of await page.locator('main a[href^="#session-"]').all()) {
      await dot.click({ trial: true, timeout: 2_000 });
      await dot.click({ trial: true, timeout: 2_000, position: { x: 2, y: 14 } });
    }
  });
}

test("a dot on the timeline leads to its session", async ({ page }) => {
  await page.goto("/activity");
  const dot = page.locator('main a[href^="#session-"]').first();
  const target = await dot.getAttribute("href");
  await dot.click();
  await expect(page.locator(target ?? "")).toBeInViewport();
  await page.locator(`${target} h3 a`).click();
  await expect(page).toHaveURL(/\/runs\/\d+$/);
});

test("a thesis opens from the gallery at its top, and leads back", async ({ page }) => {
  await page.goto("/theses");
  const tile = page.locator('main a[href^="/theses/"]').last();
  const href = await tile.getAttribute("href");
  await tile.click();
  await expect(page).toHaveURL(new RegExp(`${href}$`));
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(0);
  await page.getByRole("link", { name: "All theses" }).click();
  await expect(page).toHaveURL(/\/theses$/);
  expect(errors.get(page)).toEqual([]);
});

test("the gallery filters by status", async ({ page }) => {
  await page.goto("/theses");
  const tiles = page.locator('main li a[href^="/theses/"]');
  const all = await tiles.count();
  const filters = page.getByRole("group", { name: "Filter by status" }).getByRole("button");
  let sum = 0;
  for (let i = 1; i < (await filters.count()); i++) {
    await filters.nth(i).click();
    await expect(filters.nth(i)).toHaveAttribute("aria-pressed", "true");
    // Leaving tiles stay in the page until their exit animation is done.
    await page.waitForFunction(() => document.getAnimations().length === 0);
    sum += await tiles.count();
  }
  expect(sum).toBe(all);
});

test("the theme choice survives a reload", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/");
  const ground = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  const light = await ground();
  await page.getByRole("button", { name: "Switch between light and dark" }).click();
  await expect.poll(ground).not.toBe(light);
  const dark = await ground();
  await page.reload();
  expect(await ground()).toBe(dark);
  // A missing thesis makes React rebuild the document, theme attribute included.
  await page.goto("/theses/nope");
  await expect.poll(ground).toBe(dark);
});

test("every page has its own preview card", async ({ page, request }) => {
  for (const path of ["/", await firstLink(page, "/theses", "/theses/"), await firstLink(page, "/activity", "/runs/")]) {
    await page.goto(path);
    const url = await page.locator('meta[property="og:image"]').getAttribute("content");
    const card = await request.get(new URL(url ?? "").pathname);
    expect(card.status(), path).toBe(200);
    expect(card.headers()["content-type"]).toBe("image/png");
  }
});

test("unknown pages say so", async ({ page }) => {
  expect((await page.goto("/nope"))?.status()).toBe(404);
  // These stream from a shared shell, so the status is already sent as 200 by the time the lookup fails.
  for (const path of ["/theses/nope", "/runs/999999"]) {
    await page.goto(path);
    await expect(page.locator("h1"), path).toHaveText("There is nothing at this address");
    await expect(page.locator('meta[name="robots"][content="noindex"]').first(), path).toBeAttached();
  }
});

for (const [where, path] of [["start page", "/"], ["session page", "/runs/35"]]) {
  test(`the video on the ${where} loads nothing from YouTube until someone presses play`, async ({ page }) => {
    const asked: string[] = [];
    await page.route(/youtube|google|ytimg/, (route) => {
      asked.push(route.request().url());
      return route.fulfill({ contentType: "text/html", body: "<p>The player</p>" });
    });
    await page.goto(path);
    const play = page.getByRole("button", { name: "Play the video" });
    await play.scrollIntoViewIfNeeded();
    await page.waitForLoadState("networkidle");
    expect(asked).toEqual([]);
    await play.click();
    await expect(page.frameLocator("iframe").getByText("The player")).toBeVisible();
    expect(asked).toEqual([expect.stringContaining("youtube-nocookie.com/embed/sample-0029?")]);
  });
}
