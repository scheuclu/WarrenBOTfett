import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";

test("every font size comes from the scale in globals.css", () => {
  const styles = readdirSync("src", { recursive: true, encoding: "utf8" }).filter((file) => file.endsWith(".css"));
  const strays = styles.flatMap((file) =>
    [...readFileSync(`src/${file}`, "utf8").matchAll(/font-size:\s*([^;]+);/g)]
      .filter(([, size]) => !/^var\(--text-(s|m|l|xl|title|hero)\)$/.test(size))
      .map(([, size]) => `${file}: ${size}`),
  );
  assert.deepEqual(strays, []);
});
