// Settings › Software, the System card (spec 2026-12-14 automatic system updates): the room computer's own system packages, which
// it updates by itself once a night inside the window while the room is idle (Settings › Room, System updates), and restarts for when an
// update needs it. The card says how the last run went, how many updates there are, a bar while one runs, whether a restart is needed
// and when it comes, and has Check now and Update now (refused in a meeting, in the agent's words). It reads GET /api/settings/system
// at each reading of the Software page, and every 2 seconds while a run is under way or a restart is announced.
(function () {
  "use strict";
  const S = window.openroomSettings;
  const P = window.openroomPage;

  const POLL_MS = 2000;
  const UNDER_WAY = ["checking", "updating"];

  function make(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function button(label, className, icon) {
    const b = make("button", "button " + className);
    b.type = "button";
    P.labelWithIcon(b, label, icon);
    P.keepFocus(b);
    return b;
  }
  const count = (n, one, many) => n + " " + (n === 1 ? one : many);
  function when(iso) {
    const d = iso ? new Date(iso) : null;
    return d && !isNaN(d) ? d.toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "";
  }

  // What the card says of the last run, and of the one under way
  function stateWords(record) {
    const percent = Math.round(record.percent || 0);
    if (record.state === "checking") return "Looking for system updates… " + percent + " %";
    if (record.state === "updating") return "Updating the system… " + percent + " %" + (record.words ? " (" + record.words + ")" : "");
    if (record.state === "checked") return record.available ? count(record.available, "system update", "system updates") + " to install" : "The system is up to date";
    if (record.state === "done") return record.upgraded ? count(record.upgraded, "package", "packages") + " updated " + when(record.at) : "The system is up to date (" + when(record.at) + ")";
    if (record.state === "failed") return "The last system update did not finish";
    return "No system update has run yet";
  }

  function draw(box, softwareAnswer, again) {
    let gone = false;
    let timer = null;
    const card = make("section", "system-card");
    card.dataset.device = "system";
    const head = make("div", "software-head");
    const title = make("h3", "system-title", "System");
    const actions = make("div", "software-actions");
    const check = button("Check now", "quiet system-check", "refresh-cw");
    const update = button("Update now", "primary system-update", "save");
    actions.append(check, update);
    head.append(title, actions);
    const state = make("p", "system-state", "Loading");
    const bar = make("progress", "system-progress");
    bar.max = 100;
    bar.value = 0;
    bar.hidden = true;
    bar.setAttribute("aria-label", "System update");
    const plan = make("p", "system-plan");
    const notice = make("p", "settings-banner system-notice");
    notice.setAttribute("role", "status");
    notice.hidden = true;
    const message = make("p", "message system-message");
    message.setAttribute("role", "status");
    card.append(head, state, bar, plan, notice, message);
    box.append(card);
    const say = (words, ok) => { message.textContent = words || ""; message.classList.toggle("ok", Boolean(ok)); };

    function fill(answer) {
      card.classList.toggle("unavailable", !answer.available);
      if (!answer.available) {
        state.textContent = answer.error || "Not available on this device";
        state.classList.add("settings-unavailable");
        for (const node of [actions, bar, plan, notice]) node.hidden = true;
        return false;
      }
      state.classList.remove("settings-unavailable");
      actions.hidden = false;
      const record = answer.record || { state: "none" };
      const busy = UNDER_WAY.includes(record.state);
      state.textContent = stateWords(record);
      bar.hidden = !busy;
      bar.value = Math.round(record.percent || 0);
      check.disabled = busy;
      update.disabled = busy || Boolean(answer.in_meeting);
      update.title = answer.in_meeting ? "Leave the meeting first" : "";
      // When it runs by itself, and the restart an update needs
      const s = answer.settings || {};
      let words = s.enabled ? "Updates by itself between " + s.window_start + " and " + s.window_end + " while the room is idle"
        : "Updates only with Update now (Settings, Room, System updates)";
      if (record.reboot_required) {
        words = answer.reboot_at ? "Restarting at " + when(answer.reboot_at) + " to finish the update"
          : "A restart is needed to finish the update (" + (record.reboot_why || []).join(", ") + "): " +
            (s.reboot ? "it restarts between " + s.window_start + " and " + s.window_end + " while the room is idle, or tap Reboot" : "tap Reboot");
      }
      plan.textContent = words;
      plan.hidden = false;
      // What went wrong last, in the helper's words; and what an interrupted run leaves for the next one
      notice.hidden = true;
      notice.classList.remove("ok");
      if (record.state === "failed") {
        notice.textContent = (record.why || "The system update did not finish") + (record.interrupted ? ". The next update finishes it first." : "");
        notice.hidden = false;
      } else if (record.state === "checked" && record.packages && record.packages.length) {
        notice.classList.add("ok");
        notice.textContent = "To install: " + record.packages.join(", ") + (record.available > record.packages.length ? " and " + (record.available - record.packages.length) + " more" : "");
        notice.hidden = false;
      }
      if (!busy && /^(Checking|Updating)$/.test(message.textContent)) say("");
      return busy || Boolean(answer.reboot_at);
    }

    async function read() {
      clearTimeout(timer);
      let answer;
      try {
        answer = await S.api("/api/settings/system");
      } catch (e) {
        if (gone || e.locked) return;
        state.textContent = e.message;
        return;
      }
      if (gone) return;
      if (fill(answer)) timer = setTimeout(read, POLL_MS);
    }

    async function ask(path, words, node) {
      node.disabled = true;
      say("");
      try {
        await S.post(path, {});
        if (!gone) say(words, true);
      } catch (e) {
        if (gone || e.locked) return;
        say(e.message);
      }
      node.disabled = false;
      if (!gone) read();
    }
    check.addEventListener("click", () => ask("/api/settings/system/check", "Checking", check));
    update.addEventListener("click", () => ask("/api/settings/system/update", "Updating", update));

    read();
    return () => { gone = true; clearTimeout(timer); };
  }

  S.softwareCard(draw);
  // The tests' hold on the words
  window.openroomSystemUpdates = { stateWords: stateWords };
})();
