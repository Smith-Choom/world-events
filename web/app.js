// Show the "this page is old" warning. Worked out in the reader's browser, so it
// appears even when the job that builds the page has stopped.
"use strict";
(function () {
  function check() {
    var built = Date.parse(document.body.dataset.built);
    var limit = Number(document.body.dataset.staleHours) * 3600000;
    var warning = document.getElementById("old-page");
    if (warning) { warning.hidden = !(Date.now() - built > limit); }
  }
  check();
  setInterval(check, 60000);
  document.addEventListener("visibilitychange", check);
}());
