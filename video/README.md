# The daily video

One vertical video of about a minute for every day the bot works: Monday to Friday after the
evening snapshot (21:20 UTC), and on Sunday after the research session. `.github/workflows/video.yml`
starts `daily.py` on the Mac mini after each bot cycle, and `daily.py` decides whether a video is due.

| Step | File | It stops when |
| --- | --- | --- |
| Collect the facts | `facts.py` | the bot completed no session that day |
| Write the script | `write.py` | six drafts fail the rules, the layout or the fact check |
| Record it | `voice.py` | Google refuses, or its limit of 100 recordings a day is reached |
| Place the captions | `timeline.py` | a line or a number is not heard as written, three times |
| Draw it | `render.mjs`, `stage.js` | something does not fit on the screen |
| Publish it | `publish.py` | YouTube refuses, or that day was handled before |

If a step stops, nothing is published and GitHub emails you about the failed run.
The writer never types a number. It writes a token, and `facts.py` fills it in.

## Connect YouTube, once

1. On YouTube, open your [channel list](https://www.youtube.com/channel_switcher), click **Create a new channel** and name it **WarrenBOTfett**. It belongs to your Google account but has its own name, so nothing is posted under yours.
2. In the [Google Cloud console](https://console.cloud.google.com/), create a project and enable **YouTube Data API v3**.
3. Under **Google Auth Platform**, set the app up as **External**. On the Branding page, enter the website, its `/privacy` page as privacy policy and `/privacy#terms` as terms. Then publish it (**In production**) on the Audience page. While it is in testing, the permission ends after 7 days.
4. Create a client of the type **Desktop app** and keep its window open. The secret is shown only once.
5. Run `uv run python video/signin.py`, paste the client ID and secret, choose the WarrenBOTfett channel and allow both permissions. Any other channel is refused, here and again before every upload. Google warns that the app is not verified. It is your own.
6. Commit `secrets.sops.yaml`.

## By hand

```bash
uv run python video/daily.py --date 2026-12-29            # make a day's video, publish nothing
uv run python video/daily.py --date 2026-12-29 --publish  # and publish it
node video/render.mjs video/out/episodes/2026-12-29 1.5 20  # stills at those seconds
```

To make a day again, delete its folder. `published.json` inside it is what keeps a day from being
posted twice. On the Mac mini the folders are in `~/.warrenbotfett/videos`.
