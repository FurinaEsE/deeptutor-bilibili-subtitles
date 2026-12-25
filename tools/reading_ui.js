/*
 * Reader ergonomics for DeepTutor's Bilibili study page.
 *
 * The upstream menu renders every material title with `truncate`. Names longer
 * than one line therefore lose the part that distinguishes one lesson from
 * another. This DOM-only enhancement leaves short names untouched and adds an
 * explicit, keyboard-accessible expand/collapse control to overflowing names.
 * It also lets the reader stack all modules in normal document flow, scroll
 * independently at any zoom, and show or hide each module. Nothing is fetched
 * and no learning data is changed.
 */
;(function () {
  if (window.__dtMaterialTitleFold) return;
  window.__dtMaterialTitleFold = true;

  var STYLE_ID = "dt-material-title-fold-style";
  var TOGGLE_CLASS = "dt-material-title-toggle";
  var LABEL_CLASS = "dt-material-title-label";
  var FOLDABLE_CLASS = "dt-material-title-foldable";
  var EXPANDED_CLASS = "dt-material-title-expanded";

  function ensureStyle() {
    if (document.getElementById(STYLE_ID)) return;
    var style = document.createElement("style");
    style.id = STYLE_ID;
    style.textContent = [
      ".dt-menu-item.dt-material-title-foldable { align-items: flex-start; }",
      ".dt-menu-item.dt-material-title-foldable > svg { margin-top: 2px; }",
      ".dt-menu-item .dt-material-title-label { display: block; min-width: 0; }",
      ".dt-menu-item." + FOLDABLE_CLASS + ":not(." + EXPANDED_CLASS + ") ." + LABEL_CLASS + " { white-space: nowrap !important; overflow: hidden !important; text-overflow: ellipsis !important; }",
      ".dt-menu-item." + EXPANDED_CLASS + " ." + LABEL_CLASS + " { white-space: normal !important; overflow: visible !important; text-overflow: clip !important; overflow-wrap: anywhere !important; word-break: break-word !important; line-height: 1.55; }",
      "." + TOGGLE_CLASS + " { flex: none; display: inline-flex; align-items: center; justify-content: center; width: 24px; height: 24px; margin: -1px -2px 0 0; border-radius: 6px; color: var(--muted-foreground); font-size: 15px; line-height: 1; cursor: pointer; user-select: none; }",
      "." + TOGGLE_CLASS + ":hover, ." + TOGGLE_CLASS + ":focus-visible { background: var(--accent); color: var(--foreground); outline: 2px solid var(--primary); outline-offset: 1px; }",
      ".dt-menu-item." + EXPANDED_CLASS + " ." + TOGGLE_CLASS + " { color: var(--primary); }"
    ].join("\n");
    (document.head || document.documentElement).appendChild(style);
  }

  function findLabel(row) {
    for (var i = 0; i < row.children.length; i += 1) {
      var child = row.children[i];
      if (child.tagName === "SPAN" && child.classList.contains("truncate") && child.classList.contains("flex-1")) {
        return child;
      }
    }
    return null;
  }

  function setExpanded(toggle, expanded) {
    var row = toggle.closest(".dt-menu-item");
    if (!row) return;
    row.classList.toggle(EXPANDED_CLASS, expanded);
    row.setAttribute("data-dt-title-fold", expanded ? "expanded" : "collapsed");
    toggle.setAttribute("aria-expanded", String(expanded));
    toggle.setAttribute("aria-label", expanded ? "收起完整资料名" : "展开完整资料名");
    toggle.textContent = expanded ? "▴" : "▾";
  }

  function toggleFromEvent(event) {
    var target = event.target;
    if (!target || !target.closest) return null;
    return target.closest("." + TOGGLE_CLASS);
  }

  // Capture phase is intentional: the control lives inside a selectable menu
  // item, so it must stop the row's click / keyboard activation.
  document.addEventListener("click", function (event) {
    var toggle = toggleFromEvent(event);
    if (!toggle) return;
    event.preventDefault();
    event.stopPropagation();
    event.stopImmediatePropagation();
    toggle.focus({ preventScroll: true });
    setExpanded(toggle, toggle.getAttribute("aria-expanded") !== "true");
  }, true);

  document.addEventListener("keydown", function (event) {
    var toggle = toggleFromEvent(event);
    if (!toggle) return;
    if (event.key === "Enter" || event.key === " " || event.key === "Spacebar") {
      event.preventDefault();
      event.stopPropagation();
      event.stopImmediatePropagation();
      setExpanded(toggle, toggle.getAttribute("aria-expanded") !== "true");
    }
  }, true);

  function enhance(scope) {
    ensureStyle();
    var rows = (scope || document).querySelectorAll(".dt-crumb-rows .dt-menu-item[role='menuitem']");
    for (var i = 0; i < rows.length; i += 1) {
      var row = rows[i];
      if (row.hasAttribute("data-dt-title-fold")) continue;
      var label = findLabel(row);
      if (!label) continue;
      // Names that fit on one line stay exactly as DeepTutor rendered them.
      if (label.scrollWidth <= label.clientWidth + 1) {
        row.setAttribute("data-dt-title-fold", "single");
        continue;
      }
      label.classList.add(LABEL_CLASS);
      row.classList.add(FOLDABLE_CLASS);
      row.setAttribute("data-dt-title-fold", "collapsed");
      // The full name is available by expanding; no hover tooltip is needed.
      row.removeAttribute("title");
      var toggle = document.createElement("span");
      toggle.className = TOGGLE_CLASS;
      toggle.setAttribute("role", "button");
      toggle.setAttribute("tabindex", "0");
      toggle.setAttribute("aria-expanded", "false");
      toggle.setAttribute("aria-label", "展开完整资料名");
      toggle.textContent = "▾";
      label.insertAdjacentElement("afterend", toggle);
    }
  }

  // ---- Reader flow and per-module visibility -------------------------------
  // DeepTutor's reader root is a fixed-height flex column. Its note and
  // search-subtitle blocks use overflow:hidden, so when content exceeds the
  // viewport those flex items shrink to height 0 (or paint over neighbours).
  // Let the root grow with its content and keep every module at its intrinsic
  // height; the existing parent already owns overflow-y:auto and becomes the
  // single, always-usable scroll area.
  var READER_STYLE_ID = "dt-reader-module-layout-style";
  var BAR_CLASS = "dt-reader-module-bar";
  var ROOT_CLASS = "dt-reader-flow-root";
  var OFF_CLASS = "dt-reader-module-off";
  var STORAGE_KEY = "dt-reader-hidden-modules-v1";
  var MODULES = [
    { id: "video", label: "视频" },
    { id: "live", label: "实时字幕" },
    { id: "passage", label: "选择段落" },
    { id: "notes", label: "笔记" },
    { id: "search", label: "字幕搜索" }
  ];
  var hiddenModules = {};
  try {
    var savedHidden = JSON.parse(window.localStorage.getItem(STORAGE_KEY) || "{}");
    for (var mi = 0; mi < MODULES.length; mi += 1) {
      if (savedHidden && savedHidden[MODULES[mi].id] === true) hiddenModules[MODULES[mi].id] = true;
    }
  } catch { /* private mode or malformed value: start with everything visible */ }
  var activeRoot = null;

  function saveHidden() {
    try { window.localStorage.setItem(STORAGE_KEY, JSON.stringify(hiddenModules)); } catch { /* optional */ }
  }

  function ensureReaderStyle() {
    if (document.getElementById(READER_STYLE_ID)) return;
    var style = document.createElement("style");
    style.id = READER_STYLE_ID;
    style.textContent = [
      "." + ROOT_CLASS + " { height: auto !important; max-height: none !important; min-height: 100%; flex: 0 0 auto !important; }",
      "." + ROOT_CLASS + " > * { flex: 0 0 auto !important; min-height: auto !important; height: auto !important; max-height: none !important; }",
      "." + ROOT_CLASS + " > .overflow-hidden { overflow: visible !important; }",
      ".dt-reader-scroll { overflow-y: auto !important; overscroll-behavior: contain; scrollbar-gutter: stable; }",
      "." + OFF_CLASS + " { display: none !important; }",
      "." + ROOT_CLASS + ".dt-reader-notes-off button[aria-label='添加片段笔记']," +
        "." + ROOT_CLASS + ".dt-reader-notes-off button[title='添加片段笔记'] { display: none !important; }",
      "." + BAR_CLASS + " { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; margin: 0 0 12px; padding: 8px 12px; border-radius: 12px; background: var(--card); color: var(--foreground); box-shadow: 0 0 0 1px rgba(0,0,0,.06); font-size: 12px; line-height: 1.4; }",
      "." + BAR_CLASS + " .dt-reader-module-bar-title { color: var(--primary); font-size: 10px; font-weight: 600; letter-spacing: .12em; white-space: nowrap; }",
      "." + BAR_CLASS + " label { display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; cursor: pointer; user-select: none; }",
      "." + BAR_CLASS + " input { width: 14px; height: 14px; margin: 0; accent-color: var(--primary); cursor: pointer; }"
    ].join("\n");
    (document.head || document.documentElement).appendChild(style);
  }

  function findReaderRoot() {
    if (activeRoot && activeRoot.isConnected) return activeRoot;
    var nodes = document.querySelectorAll("div");
    for (var i = 0; i < nodes.length; i += 1) {
      var node = nodes[i];
      if (
        node.classList.contains("mx-auto") &&
        node.classList.contains("flex") &&
        node.classList.contains("h-full") &&
        node.classList.contains("flex-col") &&
        node.querySelector('iframe[src*="127.0.0.1:8768/embed"]')
      ) {
        activeRoot = node;
        return node;
      }
    }
    return null;
  }

  function topLevelChild(root, node) {
    var current = node;
    while (current && current.parentElement && current.parentElement !== root) current = current.parentElement;
    return current && current.parentElement === root ? current : null;
  }

  function collectModules(root) {
    var result = {};
    var iframe = root.querySelector('iframe[src*="127.0.0.1:8768/embed"]');
    if (iframe) {
      result.video = iframe.closest("div.aspect-video");
      var stage = result.video && topLevelChild(root, result.video);
      result.live = stage && stage.querySelector('[data-testid="bilibili-live-caption"]');
    }
    var passageProbe = root.querySelector('select[aria-label="选择段落"]');
    result.passage = passageProbe ? topLevelChild(root, passageProbe) : null;
    var noteProbe = root.querySelector('textarea[data-testid="media-note-input"]');
    result.notes = noteProbe ? topLevelChild(root, noteProbe) : null;
    var searchProbe = root.querySelector('input[aria-label="搜索字幕"]');
    result.search = searchProbe ? topLevelChild(root, searchProbe) : null;
    return result;
  }

  function ensureModuleBar(root) {
    var parent = root.parentElement;
    if (!parent) return null;
    var bar = null;
    for (var i = 0; i < parent.children.length; i += 1) {
      if (parent.children[i].classList && parent.children[i].classList.contains(BAR_CLASS)) {
        bar = parent.children[i];
        break;
      }
    }
    if (!bar) {
      bar = document.createElement("div");
      bar.className = BAR_CLASS;
      bar.setAttribute("role", "group");
      bar.setAttribute("aria-label", "页面模块显示");
      var title = document.createElement("span");
      title.className = "dt-reader-module-bar-title";
      title.textContent = "显示模块";
      bar.appendChild(title);
      for (var j = 0; j < MODULES.length; j += 1) {
        var module = MODULES[j];
        var label = document.createElement("label");
        var input = document.createElement("input");
        input.type = "checkbox";
        input.setAttribute("data-dt-module-toggle", module.id);
        input.addEventListener("change", function () {
          var id = this.getAttribute("data-dt-module-toggle");
          hiddenModules[id] = !this.checked;
          saveHidden();
          if (id === "video" && !this.checked && activeRoot) {
            var iframe = activeRoot.querySelector('iframe[src*="127.0.0.1:8768/embed"]');
            try {
              if (iframe && iframe.contentWindow) {
                iframe.contentWindow.postMessage({
                  channel: "deeptutor-bilibili-embed",
                  type: "command",
                  name: "pause"
                }, "http://127.0.0.1:8768");
              }
            } catch { /* the player may not be loaded yet */ }
          }
          var rootNow = findReaderRoot();
          if (rootNow) applyModuleVisibility(rootNow);
        });
        label.appendChild(input);
        label.appendChild(document.createTextNode(module.label));
        bar.appendChild(label);
      }
    }
    if (bar.parentElement !== parent || bar.nextElementSibling !== root) parent.insertBefore(bar, root);
    var inputs = bar.querySelectorAll("input[data-dt-module-toggle]");
    for (var k = 0; k < inputs.length; k += 1) {
      inputs[k].checked = !hiddenModules[inputs[k].getAttribute("data-dt-module-toggle")];
    }
    return bar;
  }

  function applyModuleVisibility(root) {
    var nodes = collectModules(root);
    for (var i = 0; i < MODULES.length; i += 1) {
      var module = MODULES[i];
      var node = nodes[module.id];
      if (!node) continue;
      var off = hiddenModules[module.id] === true;
      node.classList.toggle(OFF_CLASS, off);
      node.setAttribute("data-dt-module", module.id);
      node.setAttribute("data-dt-module-visible", off ? "false" : "true");
    }
    root.classList.toggle("dt-reader-notes-off", hiddenModules.notes === true);
  }

  function enhanceReaderLayout() {
    var root = findReaderRoot();
    if (!root) return;
    ensureReaderStyle();
    root.classList.add(ROOT_CLASS);
    if (root.parentElement) root.parentElement.classList.add("dt-reader-scroll");
    ensureModuleBar(root);
    applyModuleVisibility(root);
  }

  var scheduled = false;
  function schedule() {
    if (scheduled) return;
    scheduled = true;
    var raf = window.requestAnimationFrame || function (fn) { return window.setTimeout(fn, 16); };
    raf(function () { scheduled = false; enhance(document); enhanceReaderLayout(); });
  }

  new MutationObserver(schedule).observe(document.documentElement, { childList: true, subtree: true });
  window.addEventListener("resize", schedule, { passive: true });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", schedule);
  else schedule();
})();
