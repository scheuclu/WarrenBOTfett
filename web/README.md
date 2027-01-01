# WarrenBOTfett website

The public face of the bot: how it is doing against the S&P 500, a page for every thesis and every session, and the plan it follows.

```bash
pnpm install
pnpm dev          # http://localhost:4100, using ../dashboard/data/dashboard.json unless DASHBOARD_FILE is set
pnpm lint && pnpm typecheck && pnpm test
pnpm test:e2e     # builds the site and clicks through it
```

The first `test:e2e` run needs a browser: `pnpm exec playwright install chromium-headless-shell`.

## Where the data comes from

After each run the bot commits `dashboard/data/dashboard.json` to `main`. The site reads that file from GitHub and checks for a new one every five minutes, so a bot run never needs a deploy.

It only checks when someone visits, and that visitor still gets the old page. So after every run, `.github/workflows/refresh-website.yml` visits the pages until they show the new data. That can take a quarter of an hour: GitHub can serve the old file for five minutes, and the site keeps the data and the pages made from it for five each.

If the file is missing or does not match `src/lib/schema.ts`, visitors keep seeing the last good version.

The export also carries a year of daily closing prices for each company (`price_history`, from Yahoo). The price charts and sparklines need it. Without it, a thesis shows a simple price scale and the lists leave those columns out.

The videos come from the public feed of the YouTube channel, which needs no key. A video belongs to the day of the session its description links to, so videos without such a link are left out. If YouTube does not answer, the pages simply have no video until the next check. The player loads only when someone presses play.

Set `VIDEOS_FILE` to read a saved feed instead, such as `e2e/videos.xml`. Set `DASHBOARD_FILE` to read a local file instead. `.preview/` is git-ignored, so it is a good place for one. No other configuration or secret is needed.

## Deploying

The Vercel project's root directory is `web`. `vercel.json` skips the build when nothing in this folder changed since the last deployment, so the bot's own commits do not trigger one. Redeploying the version that is already live always builds, and so does anything it cannot compare.

## The look

- Six text sizes, defined at the top of `globals.css`. A unit test fails if any other size is used.
- Dashed or hatched means it has not happened yet.
- Two colours with fixed meaning: teal is the bot, orange is the index.
- The portrait doubles as the chart legend. Whichever half is ahead prints heavier.
- Each company has a seal generated from its ticker. The number of woven rings is the bot's conviction out of five.
- `assets/` holds the fonts and portrait for the preview cards. `portrait.png` is a render of the portrait on the home page.
