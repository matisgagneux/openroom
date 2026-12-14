# Automatic system updates

**Date:** 2026-12-14. **Status:** asked for by the owner on 2026-12-14 ("un système de mise à jour automatique du système quand il est
installé, avec une barre de téléchargement, si besoin il reboot"); built, and tested against stand-ins for apt and dpkg only. Never run
on a real room computer, a Raspberry Pi or a PC. **Builds on:** `2026-10-29-room-settings-design.md` (the root helper, section 5;
software updates, section 6; Settings and the PIN), `2026-11-29-room-screens-languages-design.md` (the words of the TV and the table).

## 1. Intent

A room updates its own software (OpenRoom's releases) from **Settings › Software**. The operating system under it (Raspberry Pi OS,
Debian 13 or Ubuntu 24.04) was left to whoever looks after the machine over SSH, which in practice is nobody: security fixes for the
kernel, OpenSSL or the browser's libraries wait for months.

So: the room computer updates its own system packages, through apt, **by itself, at night, when the room is idle**; shows a **progress
bar** while it does (Settings, the table screen, the TV); and **restarts when an update needs it**, inside the same window, never during a
meeting, announced on the screens a little before, and comes back by itself.

Out of scope: choosing packages, holding one back, adding or changing apt sources, a distribution upgrade (Debian 13 to 14),
`autoremove`, firmware updates outside apt (`rpi-eeprom-update`), the table Pi's own system (its agent is standard-library Python and has
no such job yet), the dashboard.

## 2. Decisions

1. **The root helper does the work, with three fixed jobs and no argument.** `system_status`, `system_check`, `system_upgrade`. The room's
   user cannot name a package, a source or an option: the commands are constants in `openroom.admin.system`. No sudo rule is added and
   the installer is not changed, on a Raspberry Pi or a PC: `openroom-admin.service` already runs as root.
2. **The room decides when.** The helper knows nothing of meetings and bookings; the control service does
   (`openroom.control.system_updates`). It looks every minute, and asks for an upgrade when all of these hold: switched on
   (`system_updates.enabled`, default on); inside the window (`window_start` 02:00 to `window_end` 05:00 by default, the computer's
   own time, past midnight when the end is before the start); no upgrade begun in the last 12 hours (the helper's record keeps
   `last_upgrade_ts`, so a restart of the room software does not start a second one); and the room idle: no meeting (nor Laptop mode,
   nor notes being taken), no booking on, and none starting within `booking_margin_minutes` (60).
3. **`upgrade --with-new-pkgs`, never `dist-upgrade`.** New packages an upgrade needs (a new kernel's package) are installed; none is
   ever removed. Unattended: `DEBIAN_FRONTEND=noninteractive`, `--force-confdef --force-confold` (a configuration file a person
   changed is kept), `NEEDRESTART_MODE=l` and `NEEDRESTART_SUSPEND=1` (needrestart, on Ubuntu, would otherwise restart services,
   the room's among them), `DPkg::Lock::Timeout=600` (unattended-upgrades may hold the lock), `LC_ALL=C.UTF-8` (the words the page
   shows).
4. **apt's own machine-readable progress.** `-o APT::Status-Fd=<fd>` on a pipe of its own, read with `select` as the lines come:
   `dlstatus:<n>:<percent>:<words>` while downloading, `pmstatus:<package>[:<arch>]:<percent>:<words>` while dpkg works, `pmerror`
   for a package that failed. One bar from 0 to 100: for an upgrade, `dpkg --configure -a` 0–2, the lists 2–10, the download 10–40,
   the install 40–100; for a check, the lists 5–95. The bar never goes back. The progress lives in the helper's memory (the record is
   written at each step, not at each line: every write is fsynced). The pipes are read until apt ends and two seconds more, never longer:
   a daemon a package's script starts can keep them open for good.
5. **A restart is needed** when `/run/reboot-required` is there (its `.pkgs` names why), or when this boot's upgrades included a
   package that only a restart brings into use (`linux-image-*`, the Raspberry Pi kernel and bootloader packages, firmware, `libc6`,
   `systemd`, `dbus`). Raspberry Pi OS and Debian write the mark only where some package (unattended-upgrades) does, hence the list.
   The need is kept with the boot's id (`/proc/sys/kernel/random/boot_id`) and forgotten after a restart.
6. **The restart.** With `system_updates.reboot` on (default), inside the window, while the room is idle: announced for 2 minutes on
   the TV and the table (`/api/status` `system_update` `{"state": "restarting", "at", "in_s"}`), then the helper's existing `reboot`
   job. If the room stops being idle, or the window closes, the announcement is taken back and the restart waits. One asked for and
   not done is asked for again after 30 minutes. **Update now** by day does not restart by day: the restart waits for the window, or
   for **Reboot**.
7. **Never half done in silence.** Every run starts with `dpkg --configure -a`; one that fails stops the run, and the card says so
   in dpkg's words. A failed upgrade runs it again at once. A run cut short (power, the helper's stop: systemd kills apt with it) is
   closed at the helper's next start as `failed`, `interrupted`, with words that say the next run finishes it. The helper refuses a
   software update, a second system update and `reboot` while a system update runs, and a system update while a software update
   runs (its end restarts the helper, which would kill apt).
8. **Screens.** Settings › Software gets a **System** card (`settings-system.js`, plugged in with `openroomSettings.softwareCard`):
   the last run, the bar, the plan ("Updates by itself between 02:00 and 05:00 while the room is idle"), the restart needed, what
   went wrong, **Check now** and **Update now**. The table screen gets a line in its top bar (`system-update.js`, the existing
   `next-warning` look) and the TV a badge with a bar in the lower left corner, while no meeting is on. Both in the room's eleven
   languages; neither blocks anything. No restyling of the room page: a few rules for the new card and badge only.
9. **Settings.** A `system_updates` section of its own (a version from before this change passes over a section it does not know,
   so switching back keeps working): `enabled`, `window_start`, `window_end`, `booking_margin_minutes`, `reboot`, on **Settings ›
   Room** under the group **System updates**, all live (read at each look). A window that starts where it ends is refused.

## 3. Contracts

**Helper jobs** (`openroom.admin.system`, all `{}`):

- `system_status` → the record, with `reboot_required`, `reboot_why` and, while a run is under way, `step`, `percent`, `words`. The
  record: `state` (`none`, `checking`, `updating`, `checked`, `done`, `failed`), `action`, `started`, `started_ts`, `last_upgrade_ts`,
  `at`, `available`, `packages` (30 names at most), `upgraded`, `why`, `interrupted`.
- `system_check` → `{"checking": true}`; `system_upgrade` → `{"updating": true}`; both at once, the work in the background. Refused:
  "The system is updating: wait for it to finish", "An update is under way: wait for it to finish", "A Wi-Fi change is under way: wait
  for it to finish".

**Commands** (argument lists, never a shell): `dpkg --force-confdef --force-confold --configure -a`;
`apt-get -q -o DPkg::Lock::Timeout=600 -o APT::Status-Fd=<fd> update`; `apt-get -q --simulate --with-new-pkgs upgrade`;
`apt-get -q -y -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold -o DPkg::Lock::Timeout=600 -o Dpkg::Use-Pty=0
-o APT::Status-Fd=<fd> --with-new-pkgs upgrade`.

**Routes** (behind the PIN): `GET /api/settings/system` → `{"available", "record", "settings", "in_window", "busy", "reboot_at",
"in_meeting"}`; `POST /api/settings/system/check` → `{"checking": true}` (allowed in a meeting); `POST /api/settings/system/update` →
`{"updating": true}` (refused in a meeting and in Laptop mode, "Leave the meeting first"). `/api/status` carries `system_update` only
while an upgrade runs or a restart is announced.

**Numbers:** a look every 60 s (every 2 s while a run is under way or a restart announced; the first a minute after the room software
starts, and only in a room the agent starts, never in a test's service); 12 h between upgrades by itself; 2 min of announcement; 30 min
before a restart is asked for again; 90 min for an upgrade, 15 for the lists, 30 for `dpkg --configure -a`.

## 4. Tests

- `tests/unit/admin/test_system.py`: the progress parser (architectures, colons in the words, lines that are not progress), the bar,
  the simulation's list, the restart decision, the commands as constants, the real pipe plumbing with a Python of the test's own in
  apt's place, and the jobs against a fake apt: check, upgrade with its progress mid-way, nothing to install, a failed upgrade, a dpkg
  that cannot finish, lists that cannot be read, one run at a time, refusals of reboot and software update, a run cut short.
- `tests/unit/control/test_system_updates.py`: the window (past midnight, of no length), idle (meeting, booking on or soon), when an
  update is due, the restart's steps; the looks against a stand-in helper (update at night, none by day, near a booking, in a meeting
  or switched off; the announcement, the restart, the announcement taken back); the routes (PIN, refused in a meeting, without the
  helper, the status block).
- `tests/unit/control/test_settings_system_page.py`: the card, Update now and the bar, Check now, a failure, a meeting; the table's
  line and the TV's badge; each fits 1280 by 800.
- `tests/unit/docs`: the reference's sentences held to the code.

CI puts refusing stand-ins for `apt-get`, `apt`, `dpkg`, `systemctl`, `reboot` and `sudo` first on `PATH`: a test that forgot to fake
one fails instead of changing the runner.

## 5. Not verified

A real apt and dpkg on Raspberry Pi OS, Debian 13 or Ubuntu 24.04; a real kernel update and the restart after it; a power cut during
an upgrade; an upgrade of the system's Python, systemd or the meeting browser's libraries while the room runs; unattended-upgrades on
the same machine; how long an upgrade takes on a Raspberry Pi's card.
