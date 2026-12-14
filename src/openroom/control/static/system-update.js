// The room computer's system update, on the table screen (spec 2026-12-14 automatic system updates): a line in the top bar while the
// room updates its system's packages ("Updating the system… 42 %"), and while a restart to finish one is announced. It blocks nothing:
// the room can be used meanwhile, and an announced restart is taken back as soon as someone joins a meeting. The status has a
// `system_update` block then, and none otherwise.
(function () {
  "use strict";

  const P = window.openroomPage;
  const I18N = window.openroomI18n;
  const T = I18N.T;

  const line = document.createElement("p");
  line.id = "system-update-note";
  line.className = "next-warning system-update-note";
  line.setAttribute("role", "status");
  line.hidden = true;
  const when = document.querySelector(".top-right .when");
  if (when) when.before(line);

  function words(update) {
    if (!update) return "";
    if (update.state === "updating") return T("system.updating", "Updating the system… {percent} %", { percent: Math.round(update.percent || 0) });
    if (update.state === "restarting") return T("system.restarting", "The room restarts in a moment to finish a system update");
    return "";
  }

  P.onRender((s) => {
    const text = words(s && s.system_update);
    if (line.textContent !== text) line.textContent = text;
    line.hidden = !text;
  });
})();
