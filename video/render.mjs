// node video/render.mjs <episode folder>            renders its timeline.json to video.mp4
// node video/render.mjs <episode folder> check      draws every caption, reports what does not fit
// node video/render.mjs <episode folder> 1.5 20     saves stills at those seconds
import { spawn } from "node:child_process";
import { once } from "node:events";
import { readFile, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { join } from "node:path";

const here = import.meta.dirname, web = join(here, "../web");
const { chromium } = createRequire(join(web, "package.json"))("@playwright/test");
const [out, ...rest] = process.argv.slice(2), WORKERS = 5;
const inline = async (path, type) => `data:${type};base64,${await readFile(path, "base64")}`;

const timeline = JSON.parse(await readFile(join(out, "timeline.json"), "utf8"));
const assets = {
  timeline,
  portrait: await inline(join(web, "src/assets/portrait-map.png"), "image/png"),
  circuits: await inline(join(here, "assets/circuit-map.png"), "image/png"),
  fonts: [
    [450, await inline(join(web, "assets/MonaSans-450.ttf"), "font/ttf")],
    [600, await inline(join(web, "assets/MonaSans-600.ttf"), "font/ttf")],
  ],
};

async function open(browser) {
  const page = await browser.newPage();
  page.on("pageerror", (error) => { throw error; });
  await page.setContent('<canvas width="1080" height="1920"></canvas>');
  await page.addScriptTag({ path: join(here, "stage.js") });
  await page.evaluate((a) => window.setup(a), assets);
  return page;
}
const shoot = async (page, n) => Buffer.from(await page.evaluate((i) => window.frame(i), n), "base64");

// Sound is encoded with `aac_at`, which is Apple's: the `aac` of ffmpeg 9.1 never finishes a mono voice at 192k.
async function ffmpeg(args, feed) {
  const run = spawn("ffmpeg", ["-v", "error", "-y", ...args], { stdio: ["pipe", "inherit", "inherit"], timeout: 300_000, killSignal: "SIGKILL" });
  const finished = once(run, "close").then(([code, signal]) => {
    if (signal) throw new Error(`ffmpeg did not finish within 5 minutes (${signal})`);
    if (code !== 0) throw new Error(`ffmpeg failed with ${code}`);
  });
  run.stdin.on("error", () => {}); // `finished` says what happened.
  await Promise.race([feed?.(run.stdin), finished]); // Without ffmpeg, nobody takes the frames and the feed never ends.
  run.stdin.end();
  await finished;
}

// One browser each: pages of the same browser would share a process and wait for one another.
async function worker(index, job) {
  const browser = await chromium.launch();
  try { return await job(await open(browser), index); } finally { await browser.close(); }
}

if (rest[0] === "check") {
  const problems = await worker(0, (page) => page.evaluate(() => window.check()));
  console.log(JSON.stringify(problems));
} else if (rest.length) {
  await Promise.all(Array.from({ length: Math.min(WORKERS, rest.length) }, (_, w) => worker(w, async (page) => {
    for (let i = w; i < rest.length; i += WORKERS)
      await writeFile(join(out, `still-${rest[i]}.jpg`), await shoot(page, Math.round(rest[i] * timeline.fps)));
  })));
} else {
  const share = Math.ceil(timeline.frames / WORKERS);
  await Promise.all(Array.from({ length: WORKERS }, (_, w) => worker(w, (page) =>
    ffmpeg(["-f", "image2pipe", "-framerate", String(timeline.fps), "-c:v", "mjpeg", "-i", "-", "-vf", "scale=in_color_matrix=bt601:in_range=pc:out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-threads", "2", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", join(out, `part-${w}.mp4`)], async (pipe) => {
      for (let n = w * share; n < Math.min(timeline.frames, (w + 1) * share); n++)
        if (!pipe.write(await shoot(page, n))) await once(pipe, "drain");
    }))));
  await writeFile(join(out, "parts.txt"), Array.from({ length: WORKERS }, (_, w) => `file 'part-${w}.mp4'\n`).join(""));
  await ffmpeg(["-f", "concat", "-i", join(out, "parts.txt"), "-i", join(out, "voice.wav"), "-c:v", "copy", "-af", "loudnorm=I=-15:TP=-1.5:LRA=9", "-ar", "48000", "-c:a", "aac_at", "-b:a", "192k", "-movflags", "+faststart", join(out, "video.mp4")]);
}
