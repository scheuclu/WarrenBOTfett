import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import type { Run } from "./schema";
import { readFeed, videoAbout } from "./videos.ts";

const feed = readFileSync("e2e/videos.xml", "utf8");
const run = (id: number, started_at: string) => ({ id, started_at }) as Run;

test("reads the bot's videos, newest first, and leaves out any other", () => {
  const videos = readFeed(feed);
  assert.deepEqual(
    videos.map(({ id, session }) => [id, session]),
    [
      ["sample-0029", 35],
      ["sample-0028", 32],
    ],
  );
  assert.equal(videos[1].title, "How I beat the S&P 500 today without making a trade");
  assert.match(videos[0].summary, /^I bought nothing today .* consider buying\.$/);
});

test("an empty channel has no videos, and an error page is not an empty channel", () => {
  assert.deepEqual(readFeed('<?xml version="1.0"?><feed></feed>'), []);
  assert.throws(() => readFeed("<html>Error 500</html>"));
});

test("every session of a day gets that day's video", () => {
  const runs = [run(35, "2026-12-29T15:00:00Z"), run(34, "2026-12-29T14:00:00Z"), run(31, "2026-12-27T16:00:00Z")];
  const videos = readFeed(feed);
  assert.equal(videoAbout(runs[1], videos, runs)?.id, "sample-0029");
  assert.equal(videoAbout(runs[2], videos, runs), undefined);
});
