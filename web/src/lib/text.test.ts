import assert from "node:assert/strict";
import { test } from "node:test";
import { calm, firstSentences, humanize, numberedItems, opening, paragraphs } from "./text.ts";

test("dates, comparisons and codes become readable", () => {
  assert.equal(humanize("exit if MSFT_US_EQ closes <= 440 by 2027-01-27"), "Exit if MSFT closes \u2264440 by 27 Jan 2027");
  assert.equal(humanize("SXR8d_EQ"), "SXR8");
});

test("a sentence does not end at vs.", () => {
  assert.equal(firstSentences("Up to 99.94 vs. 99.56 for the index. Then more.", 1), "Up to 99.94 vs. 99.56 for the index.");
});

test("a sentence does not end inside a ticker", () => {
  assert.equal(firstSentences("Bought the fund (`SXR8.DE`) today. Then more.", 1), "Bought the fund (SXR8.DE) today.");
  assert.equal(firstSentences("It said \"wait.\" Then more.", 1), "It said \"wait.\"");
});

test("an opening adds sentences until there is enough to read", () => {
  assert.equal(opening("Short. Also short. The end.", 12), "Short. Also short.");
  assert.equal(opening("Only this.", 500), "Only this.");
  assert.equal(opening("", 60), "");
});

test("a number in brackets is not a new rule", () => {
  assert.deepEqual(numberedItems("1) Buy low; 2) Avoid risk (UNH Jan 12) and traps."), [
    "Buy low",
    "Avoid risk (UNH Jan 12) and traps.",
  ]);
});

test("shouting is lowered and ordinary text is left alone", () => {
  assert.equal(calm("REJECTED UNTIL FCF RECOVERS"), "Rejected until FCF recovers");
  assert.equal(calm("Approved at 3.5% NAV"), "Approved at 3.5% NAV");
});

test("a wall of text splits between sentences and loses nothing", () => {
  const wall = "One sentence here. Then a second one. And a third to finish. End.";
  const parts = paragraphs(wall, 30);
  assert.deepEqual(parts, ["One sentence here. Then a second one.", "And a third to finish. End."]);
  assert.equal(parts.join(" "), wall);
  assert.deepEqual(paragraphs(""), []);
});

test("a hyphen before a number is a minus, between numbers it is a range", () => {
  assert.equal(humanize("XLK -13.6% (-0.5%), cap 2.5-3.0%"), "XLK \u221213.6% (\u22120.5%), cap 2.5-3.0%");
});
