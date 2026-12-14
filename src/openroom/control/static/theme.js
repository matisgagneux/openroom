// The room page's theme (spec 2026-12-14-room-page-shadcn-design.md): light, dark, or the screen's own setting (auto).
// Loaded in the page's head, before anything is drawn. ?theme=dark|light|auto chooses it, and the screen keeps the choice.
(function () {
  "use strict";
  var KEY = "openroom.theme";
  var CHOICES = ["light", "dark", "auto"];
  var choice = null;
  try {
    var asked = new URLSearchParams(window.location.search).get("theme");
    if (CHOICES.indexOf(asked) >= 0) {
      window.localStorage.setItem(KEY, asked);
      choice = asked;
    } else {
      choice = window.localStorage.getItem(KEY);
    }
  } catch (e) {
    choice = null;   // a browser that keeps nothing: the screen's own setting
  }
  if (choice === "light" || choice === "dark") document.documentElement.setAttribute("data-theme", choice);
  else document.documentElement.removeAttribute("data-theme");
})();
