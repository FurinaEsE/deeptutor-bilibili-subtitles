"use strict";

const assert = require("node:assert/strict");
const path = require("node:path");
const policy = require(path.join(__dirname, "..", "deeptutor_bili_subtitles", "embed_assets", "danmaku-policy.js"));

assert.equal(Object.hasOwn(policy.DEFAULTS, "blockColored"), false);
assert.equal(policy.DEFAULTS.opacity, 0.8);
assert.equal(policy.DEFAULTS.area, 0.75);
assert.equal(policy.DEFAULTS.fontScale, 1);
assert.equal(policy.DEFAULTS.speed, 1);
assert.equal(policy.DEFAULTS.maxPerSecond, 20);
assert.equal(policy.DEFAULTS.maxOnScreen, 0);
assert.deepEqual(Array.from(policy.DEFAULTS.blockedWords), []);

const clamped = policy.normaliseSettings({
  opacity: 0.01,
  area: 5,
  fontScale: 0.01,
  speed: 9,
  maxPerSecond: 999,
  maxOnScreen: 999,
  minimumWeight: 99,
  blockColored: true,
  blockedWords: ["  spoiler  ", "spoiler", "", "x".repeat(120), 42, "广告"]
});
assert.equal(clamped.opacity, 0.2);
assert.equal(clamped.area, 1);
assert.equal(clamped.fontScale, 0.5);
assert.equal(clamped.speed, 2);
assert.equal(clamped.maxPerSecond, 100);
assert.equal(clamped.maxOnScreen, 120);
assert.equal(clamped.minimumWeight, 10);
assert.equal(Object.hasOwn(clamped, "blockColored"), false);
assert.deepEqual(Array.from(clamped.blockedWords), ["spoiler", "x".repeat(100), "广告"]);

const low = policy.normaliseSettings({ opacity: 2, area: -1, fontScale: 8, speed: -1, maxPerSecond: -5, maxOnScreen: -1, minimumWeight: -2 });
assert.equal(low.opacity, 1);
assert.equal(low.area, 0.25);
assert.equal(low.fontScale, 1.5);
assert.equal(low.speed, 0.5);
assert.equal(low.maxPerSecond, 0);
assert.equal(low.maxOnScreen, 0);
assert.equal(low.minimumWeight, 0);

assert.deepEqual(Array.from(policy.parseBlockedWords(" a \r\n\n b \na\n")), ["a", "b"]);
assert.deepEqual(Array.from(policy.normaliseSettings({}).blockedWords), []);

const rows = [
  { id: "a", time: 0.1, mode: 0, text: "plain", color: "#ff0000", weight: 7 },
  { id: "b", time: 0.2, mode: 1, text: "top", color: "#ffffff", weight: 3 },
  { id: "c", time: 0.3, mode: 2, text: "bottom", color: "#00ff00" },
  { id: "d", time: 0.4, mode: 0, text: "contains 广告", color: "#ffffff", weight: 8 },
  { id: "e", time: 0.5, mode: 0, text: "second", color: "#ffffff", weight: 5 },
  { id: "f", time: 0.6, mode: 0, text: "third", color: "#ffffff", weight: 9 },
  { id: "g", time: 1.1, mode: 0, text: "next second", color: "#ffffff", weight: 9 },
  { id: "a", time: 1.2, mode: 0, text: "duplicate id" },
  { time: 1.3, mode: 0, text: "no id" },
  { time: 1.4, mode: 0, text: "no id" },
  { id: "empty", time: 1.5, mode: 1, text: "", color: "#ffffff" }
];

const defaults = policy.filterDanmaku(rows, {});
assert.equal(defaults.length, 9);
assert.equal(defaults[0], rows[0]);
assert.equal(defaults[0].color, "#ff0000");
assert.equal(defaults.some((row) => row.text === "duplicate id"), false);
assert.equal(defaults.some((row) => row.text === ""), false);

const noScroll = policy.filterDanmaku(rows, { scrollEnabled: false });
assert.deepEqual(noScroll.map((row) => row.mode), [1, 2]);
const noTop = policy.filterDanmaku(rows, { topEnabled: false });
assert.equal(noTop.some((row) => row.mode === 1), false);
const noBottom = policy.filterDanmaku(rows, { bottomEnabled: false });
assert.equal(noBottom.some((row) => row.mode === 2), false);
const noTypes = policy.filterDanmaku(rows, { scrollEnabled: false, topEnabled: false, bottomEnabled: false });
assert.equal(noTypes.length, 0);

const words = policy.filterDanmaku(rows, { blockedWords: ["广告", "spoiler"] });
assert.equal(words.some((row) => row.text.includes("广告")), false);
assert.equal(words.length, 8);

const weighted = policy.filterDanmaku(rows, { minimumWeight: 5 });
assert.equal(weighted.some((row) => row.id === "b" || row.id === "c"), false);
assert.deepEqual(weighted.map((row) => row.text), ["plain", "contains 广告", "second", "third", "next second"]);

const limited = policy.filterDanmaku(rows, { maxPerSecond: 2 });
assert.deepEqual(limited.map((row) => row.text), ["plain", "top", "next second", "no id"]);
const unlimited = policy.filterDanmaku(rows, { maxPerSecond: 0 });
assert.equal(unlimited.length, 9);

assert.equal(policy.effectiveMaxOnScreen({ maxOnScreen: 0 }), 120);
assert.equal(policy.effectiveMaxOnScreen({ maxOnScreen: 70 }), 70);
assert.equal(policy.effectiveMaxOnScreen({ maxOnScreen: 999 }), 120);
assert.equal(policy.effectiveMaxOnScreen(policy.normaliseSettings({})), 120);
assert.equal(policy.isActiveDuplicate([{ mode: 1, text: "same" }], { mode: 1, text: "same" }), true);
assert.equal(policy.isActiveDuplicate([{ mode: 0, text: "same" }], { mode: 1, text: "same" }), false);

console.log("danmaku policy tests passed");
