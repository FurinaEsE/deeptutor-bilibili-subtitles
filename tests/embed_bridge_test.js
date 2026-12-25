"use strict";

// Regression tests for the React bridge patched into DeepTutor's Bilibili reader.
// The real tools/embed_bridge.js source runs against a tiny hook harness so we
// cover both the playback clock and the independent live-caption timeline.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "..", "tools", "embed_bridge.js"), "utf8");
let cells = [];
let hookCursor = 0;
let effects = [];
let tree = null;
const context = {
  URLSearchParams,
  window: {
    addEventListener(type, fn) { if (type === "message") listener = fn; },
    removeEventListener(type, fn) { if (type === "message" && listener === fn) listener = null; }
  },
  b: {
    useRef(initial) {
      const index = hookCursor++;
      if (!(index in cells)) cells[index] = { current: initial };
      return cells[index];
    },
    useState(initial) {
      const index = hookCursor++;
      if (!(index in cells)) cells[index] = { value: initial };
      const cell = cells[index];
      return [cell.value, (next) => {
        const value = typeof next === "function" ? next(cell.value) : next;
        if (Object.is(value, cell.value)) return;
        cell.value = value;
        tree = render();
      }];
    },
    useMemo(fn) { hookCursor++; return fn(); },
    useEffect(fn) { hookCursor++; effects.push(fn); }
  },
  v: { Bd: () => ({ t: (value) => value }) },
  a: { jsx: (type, props) => ({ type, props }) }
};
let listener = null;
let bridge = null;
const props = {
  source: { bvid: "BV1test", page: 1 },
  startSeconds: 100,
  duration: 300,
  title: "test",
  onController: (value) => { bridge.controller = value; },
  onTime: (...args) => bridge.times.push(args),
  onError: (...args) => bridge.errors.push(args)
};

function render() {
  hookCursor = 0;
  effects = [];
  return context.__bridge(props);
}

vm.runInNewContext(source + "\nthis.__bridge = $;", context);
bridge = { controller: null, times: [], errors: [] };
tree = render();
assert.equal(tree.type, "div");
assert.match(tree.props.className, /flex w-full flex-col/);
const videoShell = tree.props.children[0];
const iframe = videoShell.props.children;
assert.equal(videoShell.type, "div");
assert.match(videoShell.props.className, /aspect-video/);
assert.equal(iframe.type, "iframe");
assert.match(iframe.props.src, /embedded=1/);
assert.equal(iframe.props.src.includes("127.0.0.1:8768"), true);

const frame = iframe.props.ref;
const posted = [];
frame.current = { contentWindow: { postMessage: (data, target) => posted.push({ data, target }) } };
for (const effect of effects) effect();
assert.ok(bridge.controller);
assert.equal(bridge.controller.tracksPosition, true);

function captionNode() { return tree.props.children[1]; }
function captionText() {
  const caption = captionNode();
  return caption && caption.props.children[1].props.children;
}
assert.equal(captionText(), "正在加载字幕…", "fine captions start with a loading state below the picture");

function state(currentTime, extra = {}) {
  assert.equal(typeof listener, "function");
  listener({
    source: frame.current.contentWindow,
    origin: "http://127.0.0.1:8768",
    data: {
      channel: "deeptutor-bilibili-embed",
      type: "state",
      ready: true,
      currentTime,
      duration: 300,
      playbackRate: 1,
      ...extra
    }
  });
}
const seeks = () => posted.filter((item) => item.data.name === "seek");

// The initial seek is still pending while the iframe is loading. An old
// position reported before the command is acknowledged may be retried, and a
// stale caption must not replace the placeholder yet.
posted.length = 0;
bridge.times.length = 0;
state(99.2, { caption: "旧字幕" });
assert.equal(seeks().length, 1);
assert.equal(seeks()[0].data.time, 100);
assert.equal(bridge.times.length, 0, "stale state must not advance the reading time");
assert.equal(captionText(), "正在加载字幕…");

// Once the child reaches the requested location, the pending flag clears.
posted.length = 0;
state(100.1, { caption: "第一句实时字幕" });
assert.equal(seeks().length, 0);
assert.equal(bridge.times.at(-1)[0], 100.1);
assert.equal(captionText(), "第一句实时字幕");
assert.equal(captionNode().props["data-testid"], "bilibili-live-caption");

// Normal playback advances by more than 0.45 seconds between updates. This
// used to look like a failed seek and repeatedly dragged the video back (v0.5 bug).
state(100.8, { caption: "第二句实时字幕" });
assert.equal(seeks().length, 0, "normal playback advancement must never seek backward");
assert.equal(bridge.times.at(-1)[0], 100.8);
assert.equal(captionText(), "第二句实时字幕");
state(101.6, { caption: "第三句实时字幕" });
assert.equal(seeks().length, 0);
assert.equal(bridge.times.at(-1)[0], 101.6);
assert.equal(captionText(), "第三句实时字幕");

// The player's caption switch controls only the overlay inside the video.
// DeepTutor's independent live-caption card below the video stays visible
// and continues following the fine-grained Bilibili caption.
state(102.0, { caption: "不应画在画面上", embedded: 1 });
assert.equal(captionText(), "不应画在画面上");
state(102.2, { caption: "隐藏的字幕", captionsEnabled: false });
assert.notEqual(captionNode(), null, "turning the overlay off must not hide the live caption below");
assert.equal(captionText(), "隐藏的字幕");
state(102.4, { caption: "重新显示的字幕", captionsEnabled: true });
assert.equal(captionText(), "重新显示的字幕");

// An explicit seek remains retryable until the new target is observed.
posted.length = 0;
bridge.times.length = 0;
bridge.controller.seek(200);
assert.equal(seeks().length, 1);
assert.equal(seeks()[0].data.time, 200);
assert.equal(bridge.times.at(-1)[0], 200);
posted.length = 0;
bridge.times.length = 0;
state(101.6, { caption: "旧位置字幕" });
assert.equal(seeks().length, 1, "stale state after an explicit seek is retried");
assert.equal(seeks()[0].data.time, 200);
assert.equal(bridge.times.length, 0);
posted.length = 0;
state(200.2, { caption: "跳转后的字幕" });
assert.equal(seeks().length, 0, "reaching the explicit target clears pending");
assert.equal(captionText(), "跳转后的字幕");
state(201.0, { caption: "继续播放" });
assert.equal(seeks().length, 0, "playback after the explicit seek must not seek again");

// Messages that are not ready or come from another origin/source are ignored.
posted.length = 0;
const before = bridge.times.length;
state(250, { ready: false, caption: "未就绪" });
assert.equal(bridge.times.length, before);
assert.equal(captionText(), "继续播放");
listener({ source: {}, origin: "http://127.0.0.1:8768", data: { channel: "deeptutor-bilibili-embed", type: "state", ready: true, currentTime: 1, caption: "伪造" } });
listener({ source: frame.current.contentWindow, origin: "https://example.invalid", data: { channel: "deeptutor-bilibili-embed", type: "state", ready: true, currentTime: 1, caption: "伪造" } });
assert.equal(bridge.times.length, before);
assert.equal(captionText(), "继续播放");

console.log("embed_bridge_test: ok");
