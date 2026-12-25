/*
 * Bilibili danmaku presentation and filtering rules for the local player.
 *
 * Behaviour is modelled on BiliSail's viewer options (GPL-3.0), independently
 * implemented for the plain timeline data this plugin already receives from
 * Bilibili's public XML endpoint. Only standard scroll/top/bottom comments are
 * relevant here. Colour-blocking is intentionally not provided.
 */
(function (root, factory) {
  "use strict";
  var api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.BiliDanmakuPolicy = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  var DEFAULTS = Object.freeze({
    opacity: 0.8,
    area: 0.75,
    fontScale: 1,
    speed: 1,
    maxPerSecond: 20,
    maxOnScreen: 0,
    scrollEnabled: true,
    topEnabled: true,
    bottomEnabled: true,
    minimumWeight: 0,
    mergeDuplicates: false,
    blockedWords: Object.freeze([])
  });

  var SAFETY_MAX_ON_SCREEN = 120;
  var MAX_BLOCKED_WORDS = 200;
  var MAX_WORD_LENGTH = 100;

  function clampNumber(value, minimum, maximum, fallback) {
    var number = Number(value);
    if (!Number.isFinite(number)) return fallback;
    return Math.max(minimum, Math.min(maximum, number));
  }

  function booleanOr(value, fallback) {
    return typeof value === "boolean" ? value : fallback;
  }

  function cleanBlockedWords(value) {
    var source = Array.isArray(value) ? value : [];
    var seen = Object.create(null);
    var result = [];
    for (var i = 0; i < source.length && result.length < MAX_BLOCKED_WORDS; i += 1) {
      if (typeof source[i] !== "string") continue;
      var word = source[i].trim().slice(0, MAX_WORD_LENGTH);
      if (!word || seen[word]) continue;
      seen[word] = true;
      result.push(word);
    }
    return result;
  }

  function parseBlockedWords(text) {
    var lines = String(text == null ? "" : text).split(/\r?\n/);
    return cleanBlockedWords(lines);
  }

  function normaliseSettings(raw) {
    var input = raw && typeof raw === "object" ? raw : {};
    return {
      opacity: clampNumber(input.opacity, 0.2, 1, DEFAULTS.opacity),
      area: clampNumber(input.area, 0.25, 1, DEFAULTS.area),
      fontScale: clampNumber(input.fontScale, 0.5, 1.5, DEFAULTS.fontScale),
      speed: clampNumber(input.speed, 0.5, 2, DEFAULTS.speed),
      maxPerSecond: Math.round(clampNumber(input.maxPerSecond, 0, 100, DEFAULTS.maxPerSecond)),
      maxOnScreen: Math.round(clampNumber(input.maxOnScreen, 0, SAFETY_MAX_ON_SCREEN, DEFAULTS.maxOnScreen)),
      scrollEnabled: booleanOr(input.scrollEnabled, DEFAULTS.scrollEnabled),
      topEnabled: booleanOr(input.topEnabled, DEFAULTS.topEnabled),
      bottomEnabled: booleanOr(input.bottomEnabled, DEFAULTS.bottomEnabled),
      minimumWeight: Math.round(clampNumber(input.minimumWeight, 0, 10, DEFAULTS.minimumWeight)),
      mergeDuplicates: booleanOr(input.mergeDuplicates, DEFAULTS.mergeDuplicates),
      blockedWords: cleanBlockedWords(input.blockedWords)
    };
  }

  function effectiveMaxOnScreen(settings) {
    if (!settings || !settings.maxOnScreen) return SAFETY_MAX_ON_SCREEN;
    return Math.min(SAFETY_MAX_ON_SCREEN, Math.max(0, Math.round(Number(settings.maxOnScreen) || 0)));
  }

  function modeEnabled(row, settings) {
    var mode = Number(row && row.mode);
    if (mode === 1) return settings.topEnabled;
    if (mode === 2) return settings.bottomEnabled;
    return settings.scrollEnabled;
  }

  /*
   * Apply the viewer-side filter once to the complete timeline. The caller
   * resets its playback cursor afterwards, so changing a setting affects both
   * upcoming and recently playing comments without fetching the list again.
   * maxOnScreen and duplicate merging depend on what is actually visible and
   * are enforced by the player at admission time.
   */
  function filterDanmaku(rows, rawSettings) {
    var settings = normaliseSettings(rawSettings);
    if (!Array.isArray(rows)) return [];
    var output = [];
    var seenIds = Object.create(null);
    var currentSecond = null;
    var inSecond = 0;
    for (var i = 0; i < rows.length; i += 1) {
      var row = rows[i];
      if (!row || typeof row !== "object") continue;
      var text = String(row.text == null ? "" : row.text);
      if (!text) continue;

      if (row.id !== undefined && row.id !== null && String(row.id) !== "") {
        var id = String(row.id);
        if (seenIds[id]) continue;
        seenIds[id] = true;
      }
      if (!modeEnabled(row, settings)) continue;
      if (settings.minimumWeight > 0) {
        var weight = Number(row.weight);
        if (!Number.isFinite(weight)) weight = 0;
        if (weight < settings.minimumWeight) continue;
      }
      var blocked = false;
      for (var wordIndex = 0; wordIndex < settings.blockedWords.length; wordIndex += 1) {
        var word = settings.blockedWords[wordIndex];
        if (word && text.indexOf(word) !== -1) { blocked = true; break; }
      }
      if (blocked) continue;

      if (settings.maxPerSecond > 0) {
        var second = Math.floor(Math.max(0, Number(row.time) || 0));
        if (second !== currentSecond) {
          currentSecond = second;
          inSecond = 0;
        }
        inSecond += 1;
        if (inSecond > settings.maxPerSecond) continue;
      }
      output.push(row);
    }
    return output;
  }

  function isActiveDuplicate(active, row) {
    if (!Array.isArray(active) || !row) return false;
    for (var i = 0; i < active.length; i += 1) {
      var entry = active[i];
      if (Number(entry.mode) === Number(row.mode) && String(entry.text) === String(row.text)) return true;
    }
    return false;
  }

  return Object.freeze({
    DEFAULTS: DEFAULTS,
    SAFETY_MAX_ON_SCREEN: SAFETY_MAX_ON_SCREEN,
    normaliseSettings: normaliseSettings,
    parseBlockedWords: parseBlockedWords,
    filterDanmaku: filterDanmaku,
    effectiveMaxOnScreen: effectiveMaxOnScreen,
    isActiveDuplicate: isActiveDuplicate
  });
});
