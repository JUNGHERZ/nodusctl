/* nodusctl.dev: the light/dark switch, the phone menu, the copy buttons and the docs search. Every page works
   without this file: the theme then follows the system, the menu is a plain details element, code and the
   agent prompt have no copy button and the search box stays hidden. The theme itself is set by a line in each
   page's head, before the first paint; the choice is kept in localStorage ("nodus-theme") and nowhere else. */
(function () {
  "use strict";

  var root = document.documentElement;
  var KEY = "nodus-theme";
  var dark = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

  /* ---------- Light and dark ---------- */

  function theme() {
    var chosen = root.getAttribute("data-theme");
    if (chosen === "light" || chosen === "dark") return chosen;
    return dark && dark.matches ? "dark" : "light";
  }

  function labelToggles() {
    var isDark = theme() === "dark";
    document.querySelectorAll("[data-theme-toggle]").forEach(function (button) {
      var label = isDark ? button.getAttribute("data-label-light") : button.getAttribute("data-label-dark");
      if (!label) return;
      button.setAttribute("aria-label", label);
      button.setAttribute("title", label);
    });
  }

  document.querySelectorAll("[data-theme-toggle]").forEach(function (button) {
    button.addEventListener("click", function () {
      var next = theme() === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      try { localStorage.setItem(KEY, next); } catch (e) { /* private mode: the choice lasts for this page */ }
      labelToggles();
    });
  });
  if (dark && dark.addEventListener) dark.addEventListener("change", labelToggles);
  labelToggles();

  /* ---------- Phone menu (a details element) ---------- */

  document.querySelectorAll("details.menu").forEach(function (menu) {
    var summary = menu.querySelector("summary");
    function label() {
      if (!summary) return;
      var text = menu.open ? summary.getAttribute("data-label-close") : summary.getAttribute("data-label-open");
      if (text) summary.setAttribute("aria-label", text);
    }
    menu.addEventListener("toggle", label);
    menu.addEventListener("click", function (event) {
      if (event.target instanceof Element && event.target.closest(".menu__panel a")) menu.open = false;
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && menu.open) {
        menu.open = false;
        if (summary) summary.focus();
      }
    });
    document.addEventListener("click", function (event) {
      if (menu.open && event.target instanceof Node && !menu.contains(event.target)) menu.open = false;
    });
    label();
  });

  /* ---------- Copy buttons: on code, and on a text to paste elsewhere, such as the prompt for an agent ---------- */

  if (navigator.clipboard) {
    var copied = root.getAttribute("data-copied") || "Copied";
    var copyOn = function (button, node, text) {
      var holder = button.querySelector("[data-label]") || button;  /* a button with an icon keeps it */
      var label = holder.textContent;
      button.addEventListener("click", function () {
        navigator.clipboard.writeText(text()).then(function () {
          holder.textContent = copied;
          button.classList.add("is-done");
          window.setTimeout(function () { holder.textContent = label; button.classList.remove("is-done"); }, 2000);
        }, function () { /* no permission, as in some embedded browsers: select the text to copy by hand */
          var selection = window.getSelection();
          if (selection) selection.selectAllChildren(node);
        });
      });
    };
    document.querySelectorAll("pre.codeblock").forEach(function (pre) {
      var code = pre.querySelector("code");
      if (!code) return;
      var button = document.createElement("button");
      button.type = "button";
      button.className = "copy";
      button.textContent = root.getAttribute("data-copy") || "Copy";
      copyOn(button, code, function () { return code.textContent.replace(/\n$/, ""); });
      pre.appendChild(button);
    });
    document.querySelectorAll("[data-copy-target]").forEach(function (button) {
      var target = document.getElementById(button.getAttribute("data-copy-target"));
      if (!target) return;
      copyOn(button, target, function () { return target.textContent.replace(/\s+/g, " ").trim(); });
      button.hidden = false;
    });
  }

  /* ---------- Docs search: an index of this language's sections, searched in the browser ---------- */

  var box = document.querySelector("[data-search]");
  if (!box) return;
  var input = box.querySelector("input");
  var list = box.querySelector(".search__results");
  var loading = null;
  var index = [];
  var hits = [];
  var selected = -1;

  function fold(text) {
    return text.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ß/g, "ss");
  }

  function load() {
    if (!loading) {
      loading = fetch(box.getAttribute("data-index"), { credentials: "same-origin" })
        .then(function (response) { return response.ok ? response.json() : []; })
        .then(function (entries) {
          index = entries.map(function (e) { return { e: e, t: fold(e.t), h: fold(e.h), x: fold(e.x) }; });
        }, function () { index = []; });
    }
    return loading;
  }

  function snippet(entry, term) {
    var at = fold(entry.x).indexOf(term);
    if (at < 0) return entry.x.slice(0, 140) + (entry.x.length > 140 ? "…" : "");
    var from = Math.max(0, at - 50);
    return (from ? "…" : "") + entry.x.slice(from, from + 150) + (from + 150 < entry.x.length ? "…" : "");
  }

  function show(open) {
    list.hidden = !open;
    input.setAttribute("aria-expanded", open ? "true" : "false");
  }

  function mark(n) {
    selected = n;
    list.querySelectorAll("a").forEach(function (a, i) { a.setAttribute("aria-selected", i === n ? "true" : "false"); });
  }

  function search() {
    var query = fold(input.value.trim());
    if (!query) { show(false); return; }
    var terms = query.split(/\s+/);
    hits = [];
    index.forEach(function (item) {
      var score = 0;
      for (var i = 0; i < terms.length; i++) {
        var t = terms[i];
        var inTitle = item.t.indexOf(t) >= 0, inHead = item.h.indexOf(t) >= 0, inText = item.x.indexOf(t) >= 0;
        if (!inTitle && !inHead && !inText) return;
        score += (inTitle ? 6 : 0) + (inHead ? 4 : 0) + (inText ? 1 : 0);
      }
      if (!item.h) score += 1;
      hits.push({ item: item, score: score });
    });
    hits.sort(function (a, b) { return b.score - a.score; });
    hits = hits.slice(0, 8);
    list.textContent = "";
    if (!hits.length) {
      var empty = document.createElement("p");
      empty.className = "search__empty";
      empty.textContent = box.getAttribute("data-empty") || "Nothing found";
      list.appendChild(empty);
    }
    hits.forEach(function (hit, n) {
      var e = hit.item.e;
      var a = document.createElement("a");
      var title = document.createElement("b");
      var text = document.createElement("small");
      a.href = e.u;
      a.setAttribute("role", "option");
      a.id = "search-hit-" + n;
      title.textContent = e.h ? e.t + " › " + e.h : e.t;
      text.textContent = snippet(e, terms[0]);
      a.appendChild(title);
      a.appendChild(text);
      list.appendChild(a);
    });
    mark(-1);
    show(true);
  }

  input.addEventListener("focus", load);
  input.addEventListener("input", function () { load().then(search); });
  input.addEventListener("keydown", function (event) {
    var links = list.querySelectorAll("a");
    if (event.key === "ArrowDown" && links.length) {
      event.preventDefault();
      mark((selected + 1) % links.length);
    } else if (event.key === "ArrowUp" && links.length) {
      event.preventDefault();
      mark(selected <= 0 ? links.length - 1 : selected - 1);
    } else if (event.key === "Enter" && links.length) {
      event.preventDefault();
      window.location.href = links[selected < 0 ? 0 : selected].href;
    } else if (event.key === "Escape") {
      input.value = "";
      show(false);
      input.blur();
    }
  });
  document.addEventListener("keydown", function (event) {
    var t = event.target;
    var typing = t instanceof Element && (t.closest("input, textarea, select") || t.isContentEditable);
    if (event.key === "/" && !typing && !event.metaKey && !event.ctrlKey && !event.altKey) {
      event.preventDefault();
      input.focus();
    }
  });
  document.addEventListener("click", function (event) {
    if (event.target instanceof Node && !box.contains(event.target)) show(false);
  });
})();
