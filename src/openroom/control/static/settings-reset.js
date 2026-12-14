// Settings › Reset (spec 2026-12-14 system reset), behind the PIN as every Settings page is: bring the room back to a working state,
// from the gentlest to the strongest.
//
// Repair: the package state mended and the room software restarted (nothing deleted). Reset settings: the room's settings back to the
// installer's own, keeping its name, its language and where its page is, and, as chosen here, the keys, the PIN and the HTTPS authority.
// Factory reset: the room's settings, keys and data deleted, and the room computer rebooted into its first run; it asks for the PIN again
// and the word RESET typed. Each asks for a second tap; none is allowed during a meeting (the agent and the helper refuse: "Leave the
// meeting first"). The root helper does the work: the room software stops, so the page waits for the room to answer again and then
// loads itself afresh. Under the three, what the last reset did; over them, when the room kept stopping at its start and the helper put
// back what it last started with, what it put back, with Hide this notice.
(function () {
  "use strict";
  const S = window.openroomSettings;
  const P = window.openroomPage;

  const NOT_AVAILABLE = "Not available on this device";
  const RETURN_POLL_MS = 3000;
  const RETURN_WAIT_MS = 10 * 60 * 1000;
  const NOTICES = {
    config: "The room kept stopping as it started: the root helper put back the settings it last started with (the others are kept as config.yaml.1).",
    release: "The room kept stopping as it started: the root helper switched it back to the version it ran before (Software says which).",
  };
  const DOWN = "The room kept stopping as it started, and putting back what it last started with did not help: reset it.";
  const LEVEL_WORDS = { repair: "Repair", settings: "Reset settings", factory: "Factory reset" };

  function make(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function button(label, className, icon) {
    const b = make("button", "button " + (className || "quiet"));
    b.type = "button";
    if (icon) P.labelWithIcon(b, label, icon);
    else b.textContent = label;
    P.keepFocus(b);
    return b;
  }
  // A Keep switch, in the words of Security's Settings over HTTPS only: "Keep the keys: Yes".
  function keep(label, on) {
    const b = button("", "quiet setting-switch");
    b.setAttribute("role", "switch");
    let value = on;
    const draw = () => { b.textContent = label + ": " + (value ? "Yes" : "No"); b.setAttribute("aria-checked", String(value)); };
    b.addEventListener("click", () => { value = !value; draw(); });
    draw();
    return { node: b, read: () => value };
  }
  function field(placeholder, numeric) {
    const input = make("input", "setting-input" + (numeric ? " setting-number" : ""));
    input.type = numeric ? "password" : "text";
    input.dataset.keyboard = "setting";
    input.autocomplete = "off";
    input.spellcheck = false;
    input.placeholder = placeholder;
    if (numeric) { input.inputMode = "numeric"; input.maxLength = 8; }
    return input;
  }
  // One level: a card of its own (as Software's), its name, its words, its controls and its button. The three stand side by side, so
  // that the whole page is on the table screen at once; a narrow screen (a phone) puts them one under another.
  function row(level, help, controls, action) {
    const r = make("section", "software-card reset-row");
    r.dataset.level = level;
    const title = make("h3", "software-title", LEVEL_WORDS[level]);
    const words = make("p", "setting-help", help);
    const line = make("div", "setting-choices");
    line.append(...controls);
    r.append(title, words, line, action);
    return r;
  }
  const when = (iso) => {
    const d = iso ? new Date(iso) : null;
    return d && !isNaN(d) ? d.toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "";
  };

  function drawReset(host) {
    let gone = false;
    let timer = null;
    const root = make("div", "tool-page reset-page");
    const lead = make("p", "tool-note", "From the gentlest to the strongest; none during a meeting. Over SSH: "
      + "sudo /opt/openroom/venv/bin/openroom-reset");
    const banner = make("div", "settings-banner reset-notice");
    banner.setAttribute("role", "status");
    banner.hidden = true;
    const bannerWords = make("p", "reset-notice-words");
    bannerWords.style.margin = "0";
    bannerWords.style.flex = "1 1 auto";
    const hide = button("Hide this notice", "quiet reset-hide");
    banner.append(bannerWords, hide);
    // The words and Hide this notice side by side, in place of the lead line: the page stays on one screen with the notice on it
    banner.style.alignItems = "center";
    banner.style.gap = "16px";
    hide.style.flex = "0 0 auto";

    const repair = button("Repair", "quiet reset-go", "refresh-cw");
    const keys = keep("Keep the keys", false);
    const pin = keep("Keep the PIN", true);
    const https = keep("Keep the HTTPS authority", true);
    const settings = button("Reset settings", "quiet reset-go", "rotate-ccw");
    const pinField = field("PIN", true);
    const confirmField = field("Type RESET", false);
    const factory = button("Factory reset", "primary reset-go", "power");
    const rows = make("div", "reset-levels");
    rows.style.display = "grid";
    rows.style.gridTemplateColumns = "repeat(auto-fit, minmax(300px, 1fr))";
    rows.style.gap = "16px";
    rows.style.alignItems = "start";
    rows.append(
      row("repair", "Mends the package state, checks that the room software starts, and restarts it with the TV's browser. "
        + "Deletes nothing.", [], repair),
      row("settings", "Settings back to the installer's own. Kept: the name, the language, the Wi-Fi, the TV and devices paired, "
        + "bookings and notes, and what you keep here. The room restarts.", [keys.node, pin.node, https.node], settings),
      row("factory", "Deletes settings, keys, Google sign-in, PIN, HTTPS authority, notes, bookings, pairings and the dashboard identity. "
        + "Keeps the software and the network. Reboots into the first run.", [pinField, confirmField], factory));
    const message = make("p", "message reset-message");
    message.setAttribute("role", "status");
    const last = make("p", "note reset-last");
    last.style.margin = "0";                       // one line, the whole of it on a long press (title): the page stays on one screen
    last.style.whiteSpace = "nowrap";
    last.style.overflow = "hidden";
    last.style.textOverflow = "ellipsis";
    root.append(lead, banner, rows, message, last);
    host.append(root);
    const goes = [repair, settings, factory];
    const say = (words, ok) => { message.textContent = words || ""; message.classList.toggle("ok", Boolean(ok)); };

    function show(answer) {
      const n = answer.notice;
      banner.hidden = !n;
      banner.style.display = n ? "flex" : "";
      lead.hidden = Boolean(n);
      bannerWords.textContent = !n ? "" : (n.state === "down" ? DOWN : NOTICES[n.what] || DOWN) + (n.at ? " (" + when(n.at) + ")" : "");
      const r = answer.reset || {};
      last.textContent = r.state && r.state !== "none"
        ? "Last reset: " + (LEVEL_WORDS[r.level] || r.level) + ", " + when(r.started || r.at) + ": "
          + ((r.lines || []).slice(-1)[0] || r.state) + (r.state === "failed" && r.why ? " (" + r.why + ")" : "")
        : "No reset has been done on this room yet.";
      last.title = last.textContent;
      for (const b of goes) b.disabled = Boolean(answer.in_meeting) || r.state === "resetting";
      if (answer.in_meeting) say("Leave the meeting first");
    }
    async function read() {
      try {
        show(await S.api("/api/settings/reset"));
      } catch (e) {
        if (e.locked || gone) return;
        last.textContent = "";
        if (e.message === NOT_AVAILABLE) { for (const b of goes) b.disabled = true; }
        say(e.message);
      }
    }

    // The second tap, as Reboot's and Make a new authority's: the first says what the next does, for a few seconds.
    let armed = null;
    let armTimer = null;
    function disarm() {
      clearTimeout(armTimer);
      if (armed) { armed.b.classList.remove("confirm"); P.labelWithIcon(armed.b, armed.label, armed.icon); }
      armed = null;
    }
    function second(b, label, icon, words) {
      if (armed && armed.b === b) { disarm(); return true; }
      disarm();
      armed = { b: b, label: label, icon: icon };
      b.classList.add("confirm");
      b.textContent = words;
      armTimer = setTimeout(disarm, P.CONFIRM_MS);
      return false;
    }

    // The room software stops: wait for the room to answer again, then load the page afresh (the PIN is asked again, or, after a factory
    // reset, chosen anew on the first-run screen).
    function waitForTheRoom() {
      const started = Date.now();
      let away = false;
      const poll = async () => {
        if (gone && !away) return;
        let up = false;
        try {
          const response = await fetch("/api/status", { cache: "no-store" });
          up = response.ok;
        } catch (e) { up = false; }
        if (!up) away = true;
        if (up && away) { location.reload(); return; }
        if (Date.now() - started > RETURN_WAIT_MS) { say("The room has not come back in 10 minutes: look at it over SSH (journalctl -u openroom)"); return; }
        timer = setTimeout(poll, RETURN_POLL_MS);
      };
      timer = setTimeout(poll, RETURN_POLL_MS);
    }

    async function go(b, body, words) {
      for (const x of goes) x.disabled = true;
      say("");
      try {
        await S.post("/api/settings/reset", body);
        say(words, true);
        if (body.level === "repair") {
          last.textContent = "Repairing: this takes a few minutes, then the room restarts.";
          const follow = async () => {
            if (gone) return;
            try {
              const answer = await S.api("/api/settings/reset");
              show(answer);
              if (answer.reset && answer.reset.state === "resetting") { timer = setTimeout(follow, RETURN_POLL_MS); return; }
              if (answer.reset && answer.reset.state === "failed") { say(answer.reset.why || "The repair failed"); return; }
            } catch (e) { /* the room is restarting */ }
            waitForTheRoom();
          };
          timer = setTimeout(follow, RETURN_POLL_MS);
        } else {
          waitForTheRoom();
        }
      } catch (e) {
        for (const x of goes) x.disabled = false;
        if (!e.locked) say(e.message);
      }
    }

    repair.addEventListener("click", () => {
      if (!second(repair, "Repair", "refresh-cw", "Tap again to repair")) return;
      go(repair, { level: "repair" }, "Repairing: the room restarts when it is done.");
    });
    settings.addEventListener("click", () => {
      if (!second(settings, "Reset settings", "rotate-ccw", "Tap again: the settings go back")) return;
      go(settings, { level: "settings", keep_keys: keys.read(), keep_pin: pin.read(), keep_https: https.read() },
        "Resetting the settings: the room restarts, and this page comes back when it answers.");
    });
    factory.addEventListener("click", () => {
      if (!pinField.value) { say("Enter the PIN again to confirm"); pinField.focus(); return; }
      if (confirmField.value.trim() !== "RESET") { say("Type RESET to confirm"); confirmField.focus(); return; }
      if (!second(factory, "Factory reset", "power", "Tap again: everything goes")) return;
      const typed = pinField.value;
      pinField.value = "";
      go(factory, { level: "factory", pin: typed, confirm: confirmField.value.trim() },
        "Resetting to factory settings: the room reboots, and this page comes back on its first run.");
    });
    hide.addEventListener("click", async () => {
      hide.disabled = true;
      try {
        await S.post("/api/settings/safe-mode/dismiss", {});
        banner.hidden = true;
        banner.style.display = "";
        lead.hidden = false;
      } catch (e) {
        if (!e.locked) say(e.message);
      } finally {
        hide.disabled = false;
      }
    });

    read();
    return () => { gone = true; clearTimeout(timer); clearTimeout(armTimer); };
  }

  S.define("reset", drawReset);
})();
