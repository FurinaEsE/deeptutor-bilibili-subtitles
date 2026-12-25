(function () {
  "use strict";

  var CHANNEL = "deeptutor-bilibili-embed";
  var params = new URLSearchParams(window.location.search);
  var embeddedMode = params.get("embedded") === "1";
  var player = document.getElementById("player");
  var video = document.getElementById("video");
  var loading = document.getElementById("loading");
  var loadingText = document.getElementById("loadingText");
  var errorBox = document.getElementById("error");
  var errorText = document.getElementById("errorText");
  var titleEl = document.getElementById("title");
  var subtitleEl = document.getElementById("subtitle");
  var danmakuLayer = document.getElementById("danmaku");
  var playButton = document.getElementById("play");
  var progress = document.getElementById("progress");
  var currentLabel = document.getElementById("current");
  var durationLabel = document.getElementById("duration");
  var toggleSub = document.getElementById("toggleSub");
  var toggleDanmaku = document.getElementById("toggleDanmaku");
  var toggleDanmakuSettings = document.getElementById("toggleDanmakuSettings");
  var danmakuSettings = document.getElementById("danmakuSettings");
  var resetDanmakuSettingsButton = document.getElementById("resetDanmakuSettings");
  var closeDanmakuSettingsButton = document.getElementById("closeDanmakuSettings");
  var speedSelect = document.getElementById("speed");
  var muteButton = document.getElementById("mute");
  var fullscreenButton = document.getElementById("fullscreen");
  var policy = window.BiliDanmakuPolicy;
  var SETTINGS_KEY = "deeptutor-bilibili-danmaku-settings-v1";
  var CONTROLS_IDLE_MS = 3000;

  var payload = null;
  var subtitles = [];
  var sourceDanmaku = [];
  var danmaku = [];
  var segments = [];
  var segmentStarts = [];
  var segmentLengths = [];
  var segmentIndex = 0;
  var sourceIndex = 0;
  var pendingTarget = 0;
  var shouldAutoplay = false;
  var metadataReady = false;
  var pendingMessageSeek = null;
  // One caption switch controls both surfaces. Standalone previews draw it
  // over the picture; inside DeepTutor the bridge draws the same current
  // sentence *below* the video, keeping the picture clean. DeepTutor's own
  // compressed transcript stays on its separate, slower timeline.
  var subtitlesVisible = true;
  var danmakuEnabled = true;
  var settings = loadStoredSettings();
  var displayedSubtitle = null;
  var danmakuCursor = 0;
  var activeDanmaku = [];
  var laneFree = [];
  var scrollLaneCount = 1;
  var scrubbing = false;
  var frameRequest = 0;
  var stateTimer = 0;
  var controlsHideTimer = 0;

  toggleSub.classList.toggle("on", subtitlesVisible);
  toggleSub.setAttribute("aria-pressed", String(subtitlesVisible));

  var settingFields = {
    opacity: document.getElementById("settingOpacity"),
    area: document.getElementById("settingArea"),
    fontScale: document.getElementById("settingFontScale"),
    speed: document.getElementById("settingSpeed"),
    scrollEnabled: document.getElementById("settingScroll"),
    topEnabled: document.getElementById("settingTop"),
    bottomEnabled: document.getElementById("settingBottom"),
    mergeDuplicates: document.getElementById("settingMergeDuplicates"),
    maxPerSecond: document.getElementById("settingMaxPerSecond"),
    maxOnScreen: document.getElementById("settingMaxOnScreen"),
    minimumWeight: document.getElementById("settingMinimumWeight"),
    blockedWords: document.getElementById("settingBlockedWords")
  };

  function loadStoredSettings() {
    var stored = {};
    try {
      var raw = window.localStorage.getItem(SETTINGS_KEY);
      if (raw) stored = JSON.parse(raw);
    } catch (_) { /* storage may be disabled by browser policy */ }
    return policy.normaliseSettings(stored);
  }

  function saveSettings() {
    try { window.localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings)); } catch (_) { /* optional */ }
  }

  function syncSettingControls(syncWords) {
    settingFields.opacity.value = String(Math.round(settings.opacity * 100));
    settingFields.area.value = String(Math.round(settings.area * 100));
    settingFields.fontScale.value = String(Math.round(settings.fontScale * 100));
    settingFields.speed.value = String(Math.round(settings.speed * 100));
    settingFields.scrollEnabled.checked = settings.scrollEnabled;
    settingFields.topEnabled.checked = settings.topEnabled;
    settingFields.bottomEnabled.checked = settings.bottomEnabled;
    settingFields.mergeDuplicates.checked = settings.mergeDuplicates;
    settingFields.maxPerSecond.value = String(settings.maxPerSecond);
    settingFields.maxOnScreen.value = String(settings.maxOnScreen);
    settingFields.minimumWeight.value = String(settings.minimumWeight);
    if (syncWords !== false) settingFields.blockedWords.value = settings.blockedWords.join("\n");
    document.getElementById("outOpacity").textContent = Math.round(settings.opacity * 100) + "%";
    document.getElementById("outArea").textContent = Math.round(settings.area * 100) + "%";
    document.getElementById("outFontScale").textContent = settings.fontScale.toFixed(2).replace(/0$/, "") + "×";
    document.getElementById("outSpeed").textContent = settings.speed.toFixed(2).replace(/0$/, "") + "×";
  }

  function clamp(value, low, high) {
    if (!Number.isFinite(value)) return low;
    return Math.max(low, Math.min(high, value));
  }

  function mediaDuration() {
    if (!payload) return 0;
    var declared = Number(payload.duration_seconds || 0);
    if (declared > 0) return declared;
    var fromStream = Number((payload.stream && payload.stream.timelength_ms) || 0) / 1000;
    if (fromStream > 0) return fromStream;
    return segmentLengths.reduce(function (sum, value) { return sum + value; }, 0);
  }

  function currentSegmentLength() {
    var raw = Number((video.duration || 0));
    if (Number.isFinite(raw) && raw > 0) return raw;
    return segmentLengths[segmentIndex] || 0;
  }

  function globalTime() {
    if (!metadataReady) return pendingTarget;
    var value = (segmentStarts[segmentIndex] || 0) + Number(video.currentTime || 0);
    var total = mediaDuration();
    if (total > 0) value = Math.min(value, total);
    return Math.max(0, value);
  }

  function fmt(seconds) {
    var value = Number(seconds);
    if (!Number.isFinite(value) || value < 0) value = 0;
    value = Math.floor(value);
    var h = Math.floor(value / 3600);
    var m = Math.floor((value % 3600) / 60);
    var s = value % 60;
    function two(n) { return n < 10 ? "0" + n : String(n); }
    if (h > 0) return h + ":" + two(m) + ":" + two(s);
    return two(m) + ":" + two(s);
  }

  function post(type, data) {
    var message = { channel: CHANNEL, type: type };
    if (data) {
      Object.keys(data).forEach(function (key) { message[key] = data[key]; });
    }
    try { parent.postMessage(message, "*"); } catch (_) { /* top-level opening */ }
  }

  function sendState() {
    if (!payload) return;
    var now = globalTime();
    syncSubtitle(now);
    post("state", {
      ready: metadataReady,
      currentTime: now,
      duration: mediaDuration(),
      paused: Boolean(video.paused),
      ended: Boolean(video.ended),
      playbackRate: Number(video.playbackRate || 1),
      caption: displayedSubtitle ? String(displayedSubtitle.text || "") : "",
      captionsEnabled: subtitlesVisible
    });
  }

  function showError(message) {
    loading.hidden = true;
    errorBox.hidden = false;
    errorText.textContent = String(message || "未知错误");
    player.dataset.state = "error";
    post("error", { message: String(message || "未知错误") });
  }

  function updatePlayButton() {
    var paused = Boolean(video.paused && !video.ended);
    playButton.textContent = paused ? "▶" : "❚❚";
    playButton.setAttribute("aria-label", paused ? "播放" : "暂停");
    playButton.title = paused ? "播放（空格）" : "暂停（空格）";
  }

  function updateMuteButton() {
    muteButton.textContent = video.muted ? "🔇" : "🔊";
    muteButton.setAttribute("aria-label", video.muted ? "取消静音" : "静音");
  }

  function updateProgress() {
    if (!payload) return;
    var total = Math.max(mediaDuration(), 0.001);
    var now = globalTime();
    if (!scrubbing) {
      progress.max = String(total);
      progress.value = String(clamp(now, 0, total));
      progress.style.setProperty("--played", String(clamp(now / total * 100, 0, 100)) + "%");
      currentLabel.textContent = fmt(now);
    }
    durationLabel.textContent = fmt(total);
  }

  // ---------------------------------------------------------- auto-hide controls
  function controlsCanIdle() {
    return Boolean(payload && metadataReady && !video.paused && !video.ended
      && !scrubbing && danmakuSettings.hidden && player.dataset.state === "ready");
  }

  function hideControls() {
    controlsHideTimer = 0;
    if (!controlsCanIdle()) return;
    player.classList.add("controls-hidden");
    player.dataset.controlsHidden = "true";
  }

  function showControls(restartTimer) {
    if (controlsHideTimer) {
      window.clearTimeout(controlsHideTimer);
      controlsHideTimer = 0;
    }
    player.classList.remove("controls-hidden");
    player.dataset.controlsHidden = "false";
    if (restartTimer !== false && controlsCanIdle()) {
      controlsHideTimer = window.setTimeout(hideControls, CONTROLS_IDLE_MS);
    }
  }

  function onControlsActivity() {
    showControls(true);
  }

  // ------------------------------------------------------------------ subtitles
  function syncSubtitle(now) {
    if (!subtitles.length) {
      if (!subtitleEl.hidden) subtitleEl.hidden = true;
      displayedSubtitle = null;
      return;
    }
    var low = 0;
    var high = subtitles.length - 1;
    var best = -1;
    while (low <= high) {
      var mid = (low + high) >> 1;
      if (Number(subtitles[mid].from || 0) <= now + 0.03) {
        best = mid;
        low = mid + 1;
      } else {
        high = mid - 1;
      }
    }
    var found = null;
    for (var i = best; i >= 0 && i > best - 5; i -= 1) {
      var row = subtitles[i];
      if (now <= Number(row.to || 0) + 0.1) { found = row; break; }
    }
    if (found) {
      if (displayedSubtitle !== found) {
        subtitleEl.textContent = String(found.text || "");
        displayedSubtitle = found;
      }
      // DeepTutor hosts the caption below the picture. Only standalone mode
      // paints it over the video itself.
      subtitleEl.hidden = embeddedMode || !subtitlesVisible;
    } else {
      subtitleEl.hidden = true;
      displayedSubtitle = null;
    }
  }

  // ------------------------------------------------------------------- danmaku
  function cancelDanmaku() {
    activeDanmaku.forEach(function (row) {
      try { row.animation.cancel(); } catch (_) { /* already removed */ }
      if (row.element && row.element.parentNode) row.element.parentNode.removeChild(row.element);
    });
    activeDanmaku = [];
    laneFree = new Array(scrollLaneCount).fill(0);
    danmakuLayer.textContent = "";
  }

  function lowerBound(time) {
    var low = 0;
    var high = danmaku.length;
    while (low < high) {
      var mid = (low + high) >> 1;
      if (Number(danmaku[mid].time || 0) < time - 0.03) low = mid + 1;
      else high = mid;
    }
    return low;
  }

  function resetDanmakuForSeek(time) {
    cancelDanmaku();
    danmakuCursor = lowerBound(time);
  }

  function applyDanmakuSettings(syncWords) {
    settings = policy.normaliseSettings(settings);
    saveSettings();
    syncSettingControls(syncWords);
    danmakuLayer.style.opacity = String(settings.opacity);
    player.style.setProperty("--danmaku-font-scale", String(settings.fontScale));
    var playerHeight = Math.max(1, player.clientHeight || 1);
    var usableHeight = Math.max(40, playerHeight - 38 - 84);
    danmakuLayer.style.top = "38px";
    danmakuLayer.style.bottom = "auto";
    danmakuLayer.style.height = String(Math.max(1, Math.round(usableHeight * settings.area))) + "px";
    recomputeLanes();
    danmaku = policy.filterDanmaku(sourceDanmaku, settings);
    if (payload) resetDanmakuForSeek(globalTime());
  }

  function recomputeLanes() {
    var laneHeight = Math.max(10, Math.round(29 * settings.fontScale));
    var height = danmakuLayer.clientHeight || 200;
    var total = Math.max(1, Math.floor((height - 4) / laneHeight));
    scrollLaneCount = Math.max(1, total - 2);
    laneFree = new Array(scrollLaneCount).fill(0);
  }

  function syncDanmaku(now) {
    if (!danmakuEnabled || video.paused || video.ended) return;
    while (danmakuCursor < danmaku.length && Number(danmaku[danmakuCursor].time || 0) <= now + 0.12) {
      var row = danmaku[danmakuCursor];
      danmakuCursor += 1;
      if (now - Number(row.time || 0) <= 1.25) emitDanmaku(row);
    }
  }

  function emitDanmaku(row) {
    if (!danmakuEnabled) return;
    if (activeDanmaku.length >= policy.effectiveMaxOnScreen(settings)) return;
    if (settings.mergeDuplicates && policy.isActiveDuplicate(activeDanmaku, row)) return;
    var text = String(row.text || "").slice(0, 180);
    if (!text) return;
    var item = document.createElement("span");
    item.className = "danmaku-item";
    item.textContent = text;
    if (/^#[0-9a-f]{6}$/i.test(String(row.color || ""))) item.style.color = row.color;
    var mode = row.mode === undefined || row.mode === null ? 0 : Number(row.mode);
    var animation;
    if (mode === 1 || mode === 2) {
      item.classList.add("danmaku-fixed");
      item.classList.add(mode === 1 ? "top" : "bottom");
      danmakuLayer.appendChild(item);
      animation = item.animate(
        [{ opacity: 0 }, { opacity: 1, offset: .07 }, { opacity: 1, offset: .84 }, { opacity: 0 }],
        { duration: 4200, easing: "ease-out", fill: "forwards" }
      );
    } else {
      var width = danmakuLayer.clientWidth || 480;
      var lane = 0;
      var nowMs = performance.now();
      for (var i = 1; i < scrollLaneCount; i += 1) {
        if (laneFree[i] < laneFree[lane]) lane = i;
      }
      item.style.top = String(lane * Math.max(10, Math.round(29 * settings.fontScale)) + 1) + "px";
      danmakuLayer.appendChild(item);
      var itemWidth = item.getBoundingClientRect().width || 80;
      var baseDuration = clamp((width + itemWidth) / 118 * 1000, 5200, 14000);
      var duration = baseDuration / settings.speed;
      var finishAt = nowMs + duration * (width / (width + itemWidth));
      laneFree[lane] = finishAt;
      animation = item.animate(
        [{ transform: "translateX(" + (width + 8) + "px)" }, { transform: "translateX(" + (-(itemWidth + 12)) + "px)" }],
        { duration: duration, easing: "linear", fill: "forwards" }
      );
    }
    animation.playbackRate = Number(video.playbackRate || 1);
    var record = {
      element: item,
      animation: animation,
      mode: mode,
      text: text
    };
    activeDanmaku.push(record);
    animation.onfinish = function () {
      if (item.parentNode) item.parentNode.removeChild(item);
      activeDanmaku = activeDanmaku.filter(function (entry) { return entry !== record; });
    };
  }

  function setDanmakuRunning(running) {
    activeDanmaku.forEach(function (row) {
      try { if (running) row.animation.play(); else row.animation.pause(); } catch (_) { /* ignore */ }
    });
  }

  function applyRate() {
    var rate = Number(video.playbackRate || 1);
    activeDanmaku.forEach(function (row) {
      try { row.animation.playbackRate = rate; } catch (_) { /* ignore */ }
    });
  }

  function tick() {
    if (!payload) return;
    frameRequest = 0;
    var now = globalTime();
    syncSubtitle(now);
    syncDanmaku(now);
    updateProgress();
    if (!video.paused && !video.ended) frameRequest = requestAnimationFrame(tick);
  }

  function kick() {
    if (!frameRequest) frameRequest = requestAnimationFrame(tick);
  }

  // -------------------------------------------------------------- video source
  function segmentCandidates(index) {
    var segment = segments[index] || {};
    var values = [segment.url].concat(Array.isArray(segment.backup_urls) ? segment.backup_urls : []);
    return values.filter(function (value, pos) {
      return typeof value === "string" && value.indexOf("https://") === 0 && values.indexOf(value) === pos;
    });
  }

  function indexForTime(time) {
    var result = 0;
    for (var i = 0; i < segmentStarts.length; i += 1) {
      if (segmentStarts[i] <= time + 0.05) result = i;
    }
    return result;
  }

  function loadSegment(index, targetTime, autoplay) {
    if (index < 0 || index >= segments.length) return;
    segmentIndex = index;
    sourceIndex = 0;
    metadataReady = false;
    pendingTarget = clamp(targetTime - segmentStarts[index], 0, Math.max(0, segmentLengths[index] || 0));
    if (targetTime <= segmentStarts[index]) pendingTarget = 0;
    shouldAutoplay = Boolean(autoplay);
    var candidates = segmentCandidates(index);
    if (!candidates.length) { showError("这个分P没有可用的视频流地址。"); return; }
    loading.hidden = false;
    loadingText.textContent = "正在加载视频流…";
    errorBox.hidden = true;
    video.src = candidates[0];
    video.load();
  }

  function loadInitial(time) {
    var total = mediaDuration();
    var target = clamp(time, 0, Math.max(0, total - 0.05));
    var index = indexForTime(target);
    pendingTarget = target - segmentStarts[index];
    shouldAutoplay = false;
    metadataReady = false;
    loading.hidden = false;
    loadingText.textContent = "正在加载视频流…";
    var candidates = segmentCandidates(index);
    if (!candidates.length) { showError("这个分P没有可用的视频流地址。"); return; }
    video.src = candidates[0];
    video.load();
  }

  function seekGlobal(rawTime) {
    if (!payload) return;
    var time = clamp(Number(rawTime), 0, Math.max(0, mediaDuration() - 0.02));
    var wasPlaying = !video.paused && !video.ended;
    var targetIndex = indexForTime(time);
    if (metadataReady && targetIndex === segmentIndex) {
      video.currentTime = Math.max(0, time - segmentStarts[segmentIndex]);
      resetDanmakuForSeek(time);
      kick();
      sendState();
    } else {
      loadSegment(targetIndex, time, wasPlaying);
    }
  }

  video.addEventListener("loadedmetadata", function () {
    if (!payload) return;
    metadataReady = true;
    var target = pendingTarget;
    if (pendingMessageSeek !== null) {
      pendingMessageSeek = clamp(pendingMessageSeek, 0, mediaDuration());
      var wantedIndex = indexForTime(pendingMessageSeek);
      if (wantedIndex !== segmentIndex) {
        var pending = pendingMessageSeek;
        pendingMessageSeek = null;
        loadSegment(wantedIndex, pending, shouldAutoplay);
        return;
      }
      target = pendingMessageSeek - segmentStarts[segmentIndex];
      pendingMessageSeek = null;
    }
    var localMax = Math.max(0, (Number(video.duration || 0) || currentSegmentLength()) - 0.03);
    video.currentTime = clamp(target, 0, localMax);
    loading.hidden = true;
    player.dataset.state = "ready";
    resetDanmakuForSeek(globalTime());
    updateProgress();
    showControls(false);
    kick();
    sendState();
    if (shouldAutoplay) {
      var playing = video.play();
      if (playing && typeof playing.catch === "function") {
        playing.catch(function () { updatePlayButton(); sendState(); });
      }
    }
  });

  video.addEventListener("timeupdate", function () {
    if (!payload) return;
    kick();
  });

  video.addEventListener("seeked", function () {
    resetDanmakuForSeek(globalTime());
    kick();
    sendState();
  });

  video.addEventListener("play", function () {
    updatePlayButton(); setDanmakuRunning(true); applyRate(); showControls(true); kick(); sendState();
  });

  video.addEventListener("playing", function () {
    updatePlayButton(); setDanmakuRunning(true); loading.hidden = true; showControls(true); kick(); sendState();
  });

  video.addEventListener("pause", function () {
    updatePlayButton(); setDanmakuRunning(false); showControls(false); updateProgress(); sendState();
  });

  video.addEventListener("waiting", function () { setDanmakuRunning(false); kick(); });

  video.addEventListener("ratechange", function () { applyRate(); sendState(); });

  video.addEventListener("volumechange", updateMuteButton);

  video.addEventListener("ended", function () {
    if (segmentIndex + 1 < segments.length) {
      loadSegment(segmentIndex + 1, segmentStarts[segmentIndex + 1], true);
      return;
    }
    updatePlayButton(); setDanmakuRunning(false); showControls(false); updateProgress(); sendState();
  });

  video.addEventListener("error", function () {
    if (!payload) return;
    var candidates = segmentCandidates(segmentIndex);
    if (sourceIndex + 1 < candidates.length) {
      sourceIndex += 1;
      video.src = candidates[sourceIndex];
      video.load();
      return;
    }
    if (segmentIndex + 1 < segments.length) {
      loadSegment(segmentIndex + 1, segmentStarts[segmentIndex + 1], shouldAutoplay);
      return;
    }
    showError("视频流加载失败，地址可能已过期。请回到 DeepTutor 重新打开这条资料后再试。");
  });

  // --------------------------------------------------------------- UI controls
  playButton.addEventListener("click", function () {
    if (!payload) return;
    if (video.paused || video.ended) {
      var attempt = video.play();
      if (attempt && typeof attempt.catch === "function") attempt.catch(function () { updatePlayButton(); });
    } else {
      video.pause();
    }
  });

  progress.addEventListener("input", function () {
    if (!payload) return;
    scrubbing = true;
    showControls(true);
    var value = Number(progress.value);
    currentLabel.textContent = fmt(value);
    progress.style.setProperty("--played", String(clamp(value / Math.max(mediaDuration(), .001) * 100, 0, 100)) + "%");
    syncSubtitle(value);
  });

  progress.addEventListener("change", function () {
    scrubbing = false;
    seekGlobal(Number(progress.value));
    showControls(true);
  });

  toggleSub.addEventListener("click", function () {
    subtitlesVisible = !subtitlesVisible;
    toggleSub.classList.toggle("on", subtitlesVisible);
    toggleSub.setAttribute("aria-pressed", String(subtitlesVisible));
    displayedSubtitle = null;
    subtitleEl.hidden = true;
    if (payload) syncSubtitle(globalTime());
    if (payload) sendState();
  });

  toggleDanmaku.addEventListener("click", function () {
    danmakuEnabled = !danmakuEnabled;
    toggleDanmaku.classList.toggle("on", danmakuEnabled);
    toggleDanmaku.setAttribute("aria-pressed", String(danmakuEnabled));
    if (!danmakuEnabled) cancelDanmaku();
    else if (payload) resetDanmakuForSeek(globalTime());
  });

  function readDanmakuSettingsFromControls() {
    return policy.normaliseSettings({
      opacity: Number(settingFields.opacity.value) / 100,
      area: Number(settingFields.area.value) / 100,
      fontScale: Number(settingFields.fontScale.value) / 100,
      speed: Number(settingFields.speed.value) / 100,
      scrollEnabled: settingFields.scrollEnabled.checked,
      topEnabled: settingFields.topEnabled.checked,
      bottomEnabled: settingFields.bottomEnabled.checked,
      mergeDuplicates: settingFields.mergeDuplicates.checked,
      maxPerSecond: Number(settingFields.maxPerSecond.value),
      maxOnScreen: Number(settingFields.maxOnScreen.value),
      minimumWeight: Number(settingFields.minimumWeight.value),
      blockedWords: policy.parseBlockedWords(settingFields.blockedWords.value)
    });
  }

  function onDanmakuSettingInput(event) {
    settings = readDanmakuSettingsFromControls();
    applyDanmakuSettings(!(event && event.target === settingFields.blockedWords));
  }

  Object.keys(settingFields).forEach(function (key) {
    settingFields[key].addEventListener("input", onDanmakuSettingInput);
    settingFields[key].addEventListener("change", onDanmakuSettingInput);
  });

  function setDanmakuSettingsOpen(open) {
    danmakuSettings.hidden = !open;
    toggleDanmakuSettings.classList.toggle("on", open);
    toggleDanmakuSettings.setAttribute("aria-expanded", String(open));
    showControls(true);
  }

  toggleDanmakuSettings.addEventListener("click", function () {
    setDanmakuSettingsOpen(danmakuSettings.hidden);
  });
  closeDanmakuSettingsButton.addEventListener("click", function () {
    setDanmakuSettingsOpen(false);
    toggleDanmakuSettings.focus();
  });
  resetDanmakuSettingsButton.addEventListener("click", function () {
    settings = policy.normaliseSettings({});
    applyDanmakuSettings();
  });

  speedSelect.addEventListener("change", function () {
    if (!payload) return;
    video.playbackRate = Number(speedSelect.value || 1);
  });

  muteButton.addEventListener("click", function () { video.muted = !video.muted; });

  function toggleFullscreen() {
    if (document.fullscreenElement) {
      if (document.exitFullscreen) document.exitFullscreen().catch(function () { /* ignore */ });
    } else if (player.requestFullscreen) {
      player.requestFullscreen().catch(function () { /* unavailable in sandbox */ });
    }
  }

  fullscreenButton.addEventListener("click", toggleFullscreen);

  document.addEventListener("fullscreenchange", function () {
    fullscreenButton.textContent = document.fullscreenElement ? "⤢" : "⛶";
    fullscreenButton.setAttribute("aria-label", document.fullscreenElement ? "退出全屏" : "全屏");
    window.setTimeout(applyDanmakuSettings, 40);
  });

  document.addEventListener("keydown", function (event) {
    if (!payload) return;
    showControls(true);
    var tag = event.target && event.target.tagName ? event.target.tagName.toLowerCase() : "";
    if (tag === "input" || tag === "select" || tag === "textarea" || tag === "button" || tag === "a") return;
    if (event.code === "Space" || event.key === " ") {
      event.preventDefault();
      playButton.click();
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      seekGlobal(globalTime() - 5);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      seekGlobal(globalTime() + 5);
    } else if (event.key === "f" || event.key === "F") {
      toggleFullscreen();
    } else if (event.key === "m" || event.key === "M") {
      video.muted = !video.muted;
    }
  });

  window.addEventListener("resize", applyDanmakuSettings);
  player.addEventListener("pointermove", onControlsActivity, { passive: true });
  player.addEventListener("pointerenter", onControlsActivity, { passive: true });
  player.addEventListener("pointerdown", onControlsActivity, { passive: true });
  player.addEventListener("wheel", onControlsActivity, { passive: true });
  player.addEventListener("pointerleave", function () {
    if (controlsHideTimer) window.clearTimeout(controlsHideTimer);
    controlsHideTimer = 0;
    if (controlsCanIdle()) controlsHideTimer = window.setTimeout(hideControls, 700);
  });

  window.addEventListener("message", function (event) {
    if (event.source !== window.parent) return;
    var message = event.data;
    if (!message || message.channel !== CHANNEL || message.type !== "command") return;
    if (message.name === "ping") { sendState(); return; }
    if (!payload) return;
    if (message.name === "seek") {
      var target = Number(message.time);
      if (!Number.isFinite(target)) return;
      if (!metadataReady && !pendingAutoplayLoad()) {
        pendingMessageSeek = target;
      } else {
        seekGlobal(target);
      }
    } else if (message.name === "play") {
      var attempt = video.play();
      if (attempt && typeof attempt.catch === "function") attempt.catch(function () { /* wait for a click */ });
    } else if (message.name === "pause") {
      video.pause();
    } else if (message.name === "setRate") {
      var rate = clamp(Number(message.rate), 0.5, 2.5);
      video.playbackRate = rate;
      if (!Array.prototype.some.call(speedSelect.options, function (option) { return Number(option.value) === rate; })) {
        speedSelect.value = "1";
      } else {
        speedSelect.value = String(rate);
      }
    }
  });

  function pendingAutoplayLoad() {
    return metadataReady === false && !loading.hidden && player.dataset.state !== "error";
  }

  function start(data) {
    payload = data;
    subtitles = Array.isArray(data.subtitles) ? data.subtitles.slice() : [];
    sourceDanmaku = Array.isArray(data.danmaku) ? data.danmaku.slice() : [];
    segments = data.stream && Array.isArray(data.stream.segments) ? data.stream.segments.slice() : [];
    if (!segments.length) { showError("这个分P没有可用的视频流。"); return; }
    var total = Number(data.duration_seconds || 0);
    var fromStream = Number((data.stream && data.stream.timelength_ms) || 0) / 1000;
    if (!(total > 0)) total = fromStream;
    var sum = 0;
    segmentLengths = segments.map(function (segment) {
      var raw = Number(segment.length_ms || 0) / 1000;
      return raw > 0 ? raw : 0;
    });
    var declaredSum = segmentLengths.reduce(function (a, b) { return a + b; }, 0);
    if (!(total > 0)) total = declaredSum;
    if (!total && segmentLengths.length) total = segmentLengths.length * 0.001;
    segmentStarts = [];
    for (var i = 0; i < segments.length; i += 1) {
      if (!(segmentLengths[i] > 0)) {
        var remainder = Math.max(0, total - declaredSum);
        segmentLengths[i] = remainder > 0 ? remainder / Math.max(1, segments.filter(function (_, j) { return !(Number(segments[j].length_ms || 0) > 0); }).length) : total / segments.length;
      }
      segmentStarts.push(sum);
      sum += segmentLengths[i];
    }
    titleEl.textContent = String(data.title || payload.bvid || "Bilibili 视频");
    progress.max = String(Math.max(total, .001));
    durationLabel.textContent = fmt(total);
    applyDanmakuSettings();
    var initial = Number(params.get("t") || 0);
    if (!Number.isFinite(initial) || initial < 0) initial = 0;
    initial = Math.min(initial, Math.max(0, total - 0.05));
    loadInitial(initial);
    stateTimer = window.setInterval(function () {
      if (payload && metadataReady && !video.paused) sendState();
    }, 250);
  }

  async function boot() {
    var bvid = String(params.get("bvid") || "").trim();
    var page = Number(params.get("p") || 1);
    if (!/^BV[0-9A-Za-z]{10}$/.test(bvid) || !Number.isInteger(page) || page < 1) {
      showError("地址参数不完整，请从 DeepTutor 或字幕操作台重新打开这个分P。");
      return;
    }
    try {
      var response = await fetch("/api/embed/player?bvid=" + encodeURIComponent(bvid) + "&p=" + encodeURIComponent(String(page)), { cache: "no-store" });
      var data = await response.json();
      if (!response.ok || !data || data.ok !== true) throw new Error((data && data.error) || "加载视频数据失败。");
      start(data);
    } catch (error) {
      showError(error && error.message ? error.message : "加载视频数据失败。");
    }
  }

  updatePlayButton();
  updateMuteButton();
  applyDanmakuSettings();
  window.addEventListener("beforeunload", function () {
    if (stateTimer) window.clearInterval(stateTimer);
    if (controlsHideTimer) window.clearTimeout(controlsHideTimer);
    if (frameRequest) cancelAnimationFrame(frameRequest);
  });
  showControls(false);
  boot();
})();
