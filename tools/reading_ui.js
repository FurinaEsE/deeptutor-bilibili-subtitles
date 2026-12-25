/*
 * Keep long material names usable in DeepTutor's compact reader picker.
 *
 * The upstream menu renders every material title with `truncate`. Names longer
 * than one line therefore lose the part that distinguishes one lesson from
 * another. This DOM-only enhancement leaves short names untouched and adds an
 * explicit, keyboard-accessible expand/collapse control to overflowing names.
 * It does not use hover tooltips, fetch data, or change selection behaviour.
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

  var scheduled = false;
  function schedule() {
    if (scheduled) return;
    scheduled = true;
    var raf = window.requestAnimationFrame || function (fn) { return window.setTimeout(fn, 16); };
    raf(function () { scheduled = false; enhance(document); });
  }

  new MutationObserver(schedule).observe(document.documentElement, { childList: true, subtree: true });
  window.addEventListener("resize", schedule, { passive: true });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", schedule);
  else schedule();
})();
