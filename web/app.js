// Text size, colours, one open alert at a time, and the "this page is old" warning.
// The page holds everything without this script; all it does is arrange it.
"use strict";
(function () {
  var root = document.documentElement;

  function stored(key) {
    try { return localStorage.getItem("we-" + key); } catch (err) { return null; }
  }
  function store(key, value) {
    try { localStorage.setItem("we-" + key, value); } catch (err) { /* private browsing */ }
  }
  // Before the page is drawn, so that a remembered choice does not flash.
  if (root) {
    var size = stored("size"), theme = stored("theme");
    if (size === "2" || size === "3") { root.setAttribute("data-size", size); }
    if (theme === "light" || theme === "dark") { root.setAttribute("data-theme", theme); }
  }

  // Worked out in the reader's browser, so it appears even when the job that builds the page has stopped.
  function check() {
    var built = Date.parse(document.body.dataset.built);
    var limit = Number(document.body.dataset.staleHours) * 3600000;
    var warning = document.getElementById("old-page");
    if (!warning) { return; }
    warning.hidden = !(Date.now() - built > limit);
    // The box shows if the page was built with a warning in it, or has grown old since.
    var box = warning.parentNode;
    if (box) { box.hidden = warning.hidden && !box.hasAttribute("data-warn"); }
  }

  function arrange() {
    var desk = document.querySelector(".desk");
    if (!desk) { return; }
    var sheets = Array.prototype.slice.call(document.querySelectorAll(".sheet"));
    var links = Array.prototype.slice.call(document.querySelectorAll(".list a[data-for]"));
    var current = sheets.length ? sheets[0].id : "";
    var device = window.matchMedia("(prefers-color-scheme: dark)");

    function wide() { return getComputedStyle(desk).getPropertyValue("--wide").trim() === "1"; }

    function mark() {
      var size = root.getAttribute("data-size") || "1";
      var theme = root.getAttribute("data-theme") || (device.matches ? "dark" : "light");
      document.querySelectorAll("[data-set-size]").forEach(function (b) {
        b.setAttribute("aria-pressed", String(b.getAttribute("data-set-size") === size));
      });
      document.querySelectorAll("[data-set-theme]").forEach(function (b) {
        b.setAttribute("aria-pressed", String(b.getAttribute("data-set-theme") === theme));
      });
    }

    function route(focus) {
      var id = location.hash.slice(1);
      var target = id ? document.getElementById(id) : null;
      var sheet = !!target && target.classList.contains("sheet");
      if (sheet) { current = id; }
      var reading = sheet && !wide();
      root.classList.toggle("reading", reading);
      sheets.forEach(function (s) { s.classList.toggle("on", s.id === current && (wide() || reading)); });
      links.forEach(function (a) {
        var open = wide() && a.getAttribute("data-for") === current;
        a.setAttribute("aria-current", String(open));
        a.querySelector(".now").textContent = open ? "· Open now" : "";
      });
      if (!focus || !target) { return; }
      var account = target.querySelector("details.account");
      if (account) { account.open = true; }
      target.focus({preventScroll: true});
      if (reading) { window.scrollTo(0, 0); } else { target.scrollIntoView({block: "nearest"}); }
    }

    document.addEventListener("click", function (event) {
      var button = event.target.closest("button");
      if (button && button.hasAttribute("data-set-size")) {
        root.setAttribute("data-size", button.getAttribute("data-set-size"));
        store("size", button.getAttribute("data-set-size"));
        mark();
        route(false);
      } else if (button && button.hasAttribute("data-set-theme")) {
        root.setAttribute("data-theme", button.getAttribute("data-set-theme"));
        store("theme", button.getAttribute("data-set-theme"));
        mark();
      } else if (button && button.classList.contains("disp")) {
        var shown = document.getElementById("ctrl").classList.toggle("show");
        button.setAttribute("aria-expanded", String(shown));
      } else if (button && button.classList.contains("back")) {
        history.pushState(null, "", "#alerts");
        route(false);
        var link = links.filter(function (a) { return a.getAttribute("data-for") === current; })[0];
        if (link) { link.focus(); }
      } else {
        // Links to an alert or a signal, from the list, the map or the words under it.
        var anchor = event.target.closest("a");
        var href = anchor ? anchor.getAttribute("href") : "";
        if (/^#[es]-/.test(href || "") && !(event.metaKey || event.ctrlKey || event.shiftKey)) {
          event.preventDefault();
          history.pushState(null, "", href);
          route(true);
        }
      }
    });
    window.addEventListener("popstate", function () { route(true); });
    window.addEventListener("hashchange", function () { route(false); });
    window.addEventListener("resize", function () { route(false); });
    if (device.addEventListener) { device.addEventListener("change", mark); }
    root.classList.add("js");
    mark();
    route(true);
  }

  // Community items are listed under their heading; here the heading becomes a button that folds them.
  function fold() {
    var heading = document.querySelector && document.querySelector(".community h3");
    if (!heading) { return; }
    var list = heading.parentNode.querySelector("ul");
    var button = document.createElement("button");
    button.type = "button";
    function set(open) {
      list.hidden = !open;
      button.setAttribute("aria-expanded", String(open));
      button.textContent = heading.getAttribute(open ? "data-hide" : "data-show");
    }
    button.addEventListener("click", function () { set(list.hidden); });
    set(false);
    heading.textContent = "";
    heading.appendChild(button);
  }

  function start() {
    fold();
    check();
    setInterval(check, 60000);
    document.addEventListener("visibilitychange", check);
    if (document.querySelector) { arrange(); }
  }
  if (document.readyState === "loading") { document.addEventListener("DOMContentLoaded", start); } else { start(); }
}());
