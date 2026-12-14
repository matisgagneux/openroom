# Reset a room: repair, settings, factory, and a room that keeps stopping at its start

**Date:** 2026-12-14. **Status:** asked for by the owner on 2026-12-14 ("un système pour reset le système en cas de problème"); this
spec was written before the code, and the code is built and tested against stand-ins only (section 8). Nothing of it has been run on a
Raspberry Pi, on real PC hardware or in a real room. **Builds on:** `2026-10-29-room-settings-design.md` (the PIN, the root helper and its
fixed list of jobs, the restart and its watch, `config.yaml.good`, the releases and Switch back), `2026-11-29-https-room-pages-design.md`
(the room's own authority, made again when its folder is missing), the room's first run (`docs/quick-start.md`, the `first-run` mark)
and `2026-11-29-system-package-design.md` (what the package is, and that there is no apt repository).

## 1. Intent

A room that has gone wrong today is mended over SSH by someone who knows where its files are, or by running the installer again. The
owner asked for a way back to a working state, at three levels from the gentlest to the strongest, from the room page when it works and
from a terminal when it does not, and for a room that does not stay dead when its software stops at every start.

Out of scope: reinstalling the operating system; changing the network (a reset never touches NetworkManager); the table Pi and the door
sign (their own resets are their installer and Android's); a reset started from the dashboard.

## 2. The three levels

| Level | Does | Deletes | Keeps |
|---|---|---|---|
| repair | `dpkg --configure -a`; `apt-get -f install -y -o Dpkg::Options::=--force-confold` (both with `DEBIAN_FRONTEND=noninteractive`); the running release's import check (`python -c "import openroom.core.agent, openroom.admin.jobs"`, the update's own); then the room software restarted and watched as **Restart now** is (2 minutes) | nothing | everything |
| settings | the room software stopped; config.yaml written back to the installer's first-run config (section 3), the old one rotated to config.yaml.1 as any save rotates it; the room software restarted and watched | `control-settings.json`; unless keep_keys: every key file of `openroom.settings.credentials.KINDS` under /etc/openroom and `/var/lib/openroom/meet-profile/`; unless keep_pin: `settings-pin.json`; unless keep_https: `https/` | the name and language, where the room page listens, data_dir; with keep_keys the config lines that name the key files and `meeting.google_profile_dir`; the paired TV, devices.json, bookings, notes, sign pictures, dashboard-state.json; the network |
| factory | the room software stopped; config.yaml written as the first-run config named after the machine; config.yaml.good written the same; `first-run` written (empty, mode 644, the room user's); `systemctl reboot` | config.yaml.1 to .5 and config.yaml.good (before it is written again), every key file, everything in the data directory | /opt/openroom (the software), the network, where the room page listens, update-source.json, any file in /etc/openroom the room does not know, /var/lib/openroom-admin, the journal |

**Why a repair does not reinstall the package.** The `openroom` package carries the installer, not the room's software
(`2026-11-29-system-package-design.md`), and there is no apt repository: `apt-get install --reinstall openroom` has nothing to fetch a
`.deb` installed from a file. `apt-get -f install` and `dpkg --configure -a` are what mends a package state an update or a power cut left
half done; a release that does not import is switched back from **Software**, or mended by the installer. The repair says so in its
record when the import check fails, and restarts nothing.

**Why the keys are a choice and the PIN and HTTPS are kept by default.** What is reset should not cut the person off the room: the PIN
is what lets them in after the restart, and the authority is what every table screen and phone that trusts the room trusts. The keys
are what costs the most to fetch again (a Google service-account key, Zoom's), so a person who suspects a setting, not a key, keeps
them; one who wants a clean room does not.

**Why the name is kept by a settings reset and not by a factory reset.** A settings reset puts the room's behaviour back; the room is
still the room it was (its door signs, its bookings, its dashboard identity). A factory reset makes the machine a new room, named as a
first install names it.

## 3. The config a reset writes

`openroom.admin.reset.default_config(name)` is the installer's own first-run config (`installer/install.sh`, `create_config`), without
its comments and without Zoom keys. A test reads the installer's text and holds the two to the same values. Both resets keep
`control.host`, `control.port` and `control.https_port` from the config on disk, so the room's page is found where it was, and its
`data_dir` and `platform_type`. The new config is checked with the helper's own `check_config_yaml` against the config on disk before
anything is stopped (the room page may not be moved or turned off), so a reset never leaves a room that would not start with its config.

## 4. The root helper's jobs

`reset {"level", "keep_keys"?, "keep_pin"?, "keep_https"?}` and `reset_status`, in `openroom.admin.reset`, on the helper's fixed list.
A flag with another level, or that is not true or false, is refused. The job:

1. asks the room on the loopback whether a meeting is on (`GET /api/devices/busy`, as an update does) and refuses with "Leave the
   meeting first" when it is (a room that does not answer has none on);
2. claims the helper as a restart does (`_watching`), and is refused while an update, a restart's watch, a Wi-Fi change or another
   reset runs; while it runs, a restart, a config write, an update and a Wi-Fi change are refused;
3. answers at once, and does the work in the background (`Host.background`), writing its record ("reset" in the helper's state:
   state resetting, done, failed or rebooting; the level; when; its lines; the paths deleted; what was kept);
4. deletes only paths it names under the config folder and the data folder (`what_goes`), never a whole folder of the two, and never
   follows a link (a link is unlinked; a folder goes with `shutil.rmtree`, which does not follow links);
5. after a settings reset or a repair, hands over to the restart's own watch (`Jobs._watch`, with nothing to undo), and closes the
   record by how the watch ended; after a factory reset, reboots a second later (`Jobs._reboot_soon`).

At the helper's start (`resume`), a record still resetting is closed as cut off ("run it again"), and a record that says rebooting is
closed as done.

## 5. The command line: `openroom-reset`

A console script of the room software, `openroom.admin.reset_cli:main`, so every release has it at
`/opt/openroom/venv/bin/openroom-reset`. It is not linked onto `sudo`'s path: that would be a change to the installer's steps for a
Raspberry Pi and for a PC, and to what `apt remove` deletes, which this work leaves for a change of its own (section 9).

`--repair`, `--settings [--keep-keys] [--forget-pin] [--new-https]`, `--factory`, `--status`; exactly one of the four; the three flags
with `--settings` only. Refused to anyone but root. It prints what goes (`what_goes`, the paths there now) and what stays (`what_stays`),
then asks: y for repair and settings, the word `RESET` typed for factory; `--yes` asks nothing; no answer (the end of the input) is no.
The PIN is not asked: root can read and delete the PIN's file.

It asks the helper first, so a reset waits its turn with whatever the helper does, and prints the record's lines until it ends (the
helper going away is a restart or a reboot: it says so). When the helper does not answer, or answers "Unknown job" (a release before
resets), it does the work itself as root with the helper's own code (`Jobs`, on the real paths, the room's user read from the data
folder's owner), after the same meeting check and a refusal while the helper's record says an update is under way.

## 6. A room that keeps stopping at its start

`openroom.service` has `Restart=always` and `RestartSec=10`, and no start limit: a room software that stops at its start is started
again for ever, and the room stays dead. The helper (which is another unit, and runs from the same release) watches for it,
`openroom.admin.safe_mode`:

- every 30 seconds, `systemctl show openroom --property=NRestarts --value` and the room's `GET /api/status`;
- the room answers: its count is the new starting point (`safe_mode_baseline` in the helper's state); a record that said trying
  becomes recovered;
- the room does not answer, systemd has restarted it 5 times since the starting point (`CRASH_LIMIT`), and `/tmp/.X11-unix/X0` is
  there (what `ExecStartPre` waits for: a room whose desktop has not started fails in `ExecStartPre`, and is not a room that stops at
  its start): `decide()` takes one step, each once per loop:
  1. **config**, when `config.yaml` is not `config.yaml.good`: the restart watch's own undo (`_undo_to_good`), and a restart;
  2. **release**, when a release is kept before the running one, whole and root's, and its helper starts: the update's own switch back
     (`Updater.switch_back_for_safe_mode`, which is `rollback` without its refusal while a config waits for a restart), with its
     3-minute watch, which goes back to the running release if that one does not answer either;
  3. **give up**: the record says down and why, and the journal says how to reset (`openroom-reset --repair`, then `--settings`), once;
- it stands aside while the helper restarts the room itself (a restart's watch, an update, a Wi-Fi change, a reset);
- `safe_mode_status` gives the record.

**What is shown.** The room page and the TV cannot ask the helper at every status (the status is asked every two seconds by every
screen, and the tests of other routes count the helper's calls), and the helper's own state is root's alone. So the helper writes the
notice, `{"state", "what", "at"}`, to `recovery-notice.json` in the data folder, as the room user's file, when its record comes to
recovered or down, and never reads it back (it acts on nothing in it). The control service reads it when it changes, and
`/api/status` carries it as `recovery` for a day; **Hide this notice** (`POST /api/settings/safe-mode/dismiss`, behind the PIN) deletes
the file. The TV shows it at the foot of its screen, in the room's language (three new keys); **Settings**, **Reset** shows it in
English as the rest of Settings is. A release switched back to that is older than this one has no such code: its screens say nothing.

**Kept small on purpose.** It does not tell a crash from an `ExecStartPre` that times out other than by the display's socket, it does
not read the journal, it does not fall back to the installer's config (a factory reset does that, by a person's choice), and it never
deletes anything.

## 7. The room page

**Settings**, then **Reset**, the fourteenth page, between **Software** and **Security**, drawn by `settings-reset.js` with the page's
existing classes (`setting-row`, `setting-switch`, `setting-input`, `settings-banner`, `tool-page`) and one new icon from Lucide
(`rotate-ccw`). Three cards side by side (one under another on a phone): **Repair**; **Reset settings** with **Keep the keys** (off), **Keep the PIN** (on) and **Keep the HTTPS
authority** (on); **Factory reset** with the PIN and the word. Each asks for a second tap. The agent refuses during a meeting and while
Laptop mode has the camera, and for a factory reset checks the PIN with the PIN store's own `unlock` (a wrong one counts towards the
lock-out) and the word. After a settings or factory reset the page waits for `/api/status` to stop answering and answer again, then
loads itself; after a repair it follows the record first. It fits 1280 by 800 without scrolling.

Routes: `GET /api/settings/reset`, `POST /api/settings/reset`, `POST /api/settings/safe-mode/dismiss`, in
`openroom.control.reset`, beside the control service as Report a problem is.

## 8. Tests

All against stand-ins, with refusing stand-ins for `sudo`, `systemctl`, `reboot`, `shutdown`, `poweroff`, `halt`, `apt`, `apt-get`,
`dpkg`, `dpkg-query`, `rm`, `nmcli`, `timedatectl`, `journalctl` and `runuser` first on `PATH` in every test of the reset
(`tests/unit/admin/refusing.py`), on top of the helper's own fake runner:

- `tests/unit/admin/test_reset.py`: each level on a temporary room with every file a used room has, what goes and what stays, a link
  out of the data folder removed and not followed, the commands asked for in order, a repair that fails and one whose release does not
  import, a room that does not come back, the refusals (meeting, update, restart, Wi-Fi, another reset), what is refused while a reset
  runs, a reset cut off, the config written against the installer's own.
- `tests/unit/admin/test_safe_mode.py`: the decision, each step on a fake systemd count, the display, standing aside.
- `tests/unit/admin/test_reset_cli.py`: the arguments, root only, the prompts, through the helper and without it, the refusals; the one
  run as a process is `--help` and the refusal of a user who is not root.
- `tests/unit/control/test_reset_api.py` and `test_settings_reset_page.py`: the routes, the PIN and the word, the meeting, the notice;
  the page in Chromium at 1280 by 800, and the TV's notice.
- `tests/unit/docs/test_reset_docs.py`: the reference's sentences held to the code.

**Not tested:** any of it on a room computer; a real broken package state; a real reboot into the first run; a real restart loop;
whether `NRestarts` counts as systemd documents on Raspberry Pi OS and Debian 13.

## 9. Next steps, not built

- A link `/usr/local/sbin/openroom-reset` made by the installer for a Raspberry Pi and for a PC (and removed by `apt remove`), so that
  `sudo openroom-reset` works without the whole path.
- Telling a crash from a slow start better (the unit's `ExecMainStatus`), and showing a room that gave up on a screen the agent does not
  draw (the desktop's own notification).
- A reset from the dashboard.
