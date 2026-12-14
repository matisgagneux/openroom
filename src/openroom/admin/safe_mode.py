"""
A room that keeps stopping at its start (spec 2026-12-14 system reset, section 6): the root helper watches for it and puts back what it
last started with, so that the room does not stay dead.

systemd restarts the room software 10 seconds after it stops (openroom.service, Restart=always), for ever. Every CHECK_EVERY_S the helper
looks: how many times systemd has restarted it (NRestarts), and whether the room answers GET /api/status. When it answers, the count is
taken as the new starting point and nothing is done. When systemd has restarted it CRASH_LIMIT times since it last answered, and the
desktop's display is there (openroom.service waits for it before it starts: a room with no desktop yet is not a room that stops at its
start), the helper acts, one step at a time, each step once:

1. **config**: the config on disk is not the one the room last started with (config.yaml.good): that one is put back, as the restart
   watch puts it back (the one it did not start with kept as config.yaml.1), and the room software restarted.
2. **release**: a release kept before the running one is there, whole and root's, and its helper starts: the room is switched back to it,
   as Settings, Software, Switch back does, and watched for 3 minutes (when it does not answer there either, the update's own watch puts
   the running release back).
3. **give up**: nothing more is tried. The record says so, and the journal; the way back is a reset over SSH (openroom-reset) or the
   installer.

The record is the helper's own ("safe_mode" in Paths.state): {"state": trying | recovered | down, "tried": [...], "what"?, "at", "why"?}.
When it comes to recovered or down, the helper also writes what the room page and the TV say, {"state", "what", "at"}, to
recovery-notice.json in the data folder (the room user's file, mode 644; the helper writes it and never reads it): they say it for a day,
or until someone taps Hide this notice under Settings, Reset, which deletes the file.
The watch stands aside while a restart, an update, a Wi-Fi change or a reset is under way: each of those restarts the room itself.
"""

import json
import logging
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from openroom.admin.jobs import JobError, Jobs, _only

logger = logging.getLogger(__name__)

CRASH_LIMIT = 5                  # restarts by systemd with no answer from the room in between
CHECK_EVERY_S = 30
DISPLAY = Path("/tmp/.X11-unix/X0")   # what openroom.service's ExecStartPre waits for
STEPS = ("config", "release")
NOTICE_FILE = "recovery-notice.json"  # in the data folder, the room user's: what the room page and the TV say (the helper never reads it)


def decide(restarts: int, tried: List[str], config_differs: bool, previous_ok: bool, limit: int = CRASH_LIMIT) -> str:
    """What to do about a room that systemd has restarted `restarts` times since it last answered: "wait" (not a loop yet), "config" (put
    back the config it last started with), "release" (switch back to the release before) or "give_up". `tried`: the steps taken already
    in this loop, each taken once."""
    if restarts < limit:
        return "wait"
    if "config" not in tried and config_differs:
        return "config"
    if "release" not in tried and previous_ok:
        return "release"
    return "give_up"


class SafeMode:
    """The crash-loop watch of one helper, and its job safe_mode_status."""

    def __init__(self, jobs: Jobs, display: Path = DISPLAY):
        self._jobs = jobs
        self._host = jobs._host
        self._display = Path(display)
        self._stop = threading.Event()

    @property
    def _paths(self):
        return self._host.paths

    # --- the record

    def _now(self) -> str:
        return datetime.fromtimestamp(self._host.clock()).astimezone().isoformat(timespec="seconds")

    def record(self) -> Dict[str, Any]:
        record = self._jobs._read_state().get("safe_mode")
        return dict(record) if isinstance(record, dict) else {"state": "none", "tried": []}

    def _write(self, **changes: Any) -> None:
        record = self.record()
        record.update(changes, at=self._now())
        self._jobs._update_state(safe_mode=record)
        if record.get("state") in ("recovered", "down"):
            notice = {"state": record["state"], "what": record.get("what", ""), "at": record["at"]}
            try:
                self._jobs._place(self._paths.data_dir / NOTICE_FILE, json.dumps(notice).encode("utf-8"), 0o644)
            except (OSError, LookupError) as e:
                logger.warning(f"Could not write {NOTICE_FILE} for the room page and the TV: {e}")

    def safe_mode_status(self, args: Dict[str, Any]) -> Dict[str, Any]:
        """The record (state none before the watch ever acted)."""
        _only(args)
        return self.record()

    # --- what the machine says

    def _restarts(self) -> Optional[int]:
        """How many times systemd has restarted the room software by itself (it counts from 0 again at a start asked for by hand)."""
        code, output = self._host.run(["systemctl", "show", "openroom", "--property=NRestarts", "--value"])
        match = re.fullmatch(r"\d+", output.strip()) if code == 0 else None
        return int(match.group(0)) if match else None

    def _config_differs(self) -> bool:
        try:
            return self._paths.good_config.read_bytes() != self._paths.config.read_bytes()
        except OSError:
            return False

    def _busy(self) -> bool:
        jobs = self._jobs
        reset = getattr(jobs, "_reset", None)
        return jobs._watching or jobs._updating or jobs._wifi_changing or bool(reset is not None and reset.resetting)

    # --- one look

    def tick(self) -> str:
        """One look at the room, and the step it calls for, taken: what was decided ("busy", "answers", "no display", "unknown" when
        systemd does not say, or decide()'s word)."""
        with self._jobs._watch_lock:
            if self._busy():
                return "busy"
        restarts = self._restarts()
        if restarts is None:
            return "unknown"
        record = self.record()
        state = self._jobs._read_state()
        baseline = state.get("safe_mode_baseline")
        baseline = baseline if isinstance(baseline, int) and not isinstance(baseline, bool) and baseline <= restarts else 0
        host, port = self._jobs._control_address()
        if self._host.probe(host, port):
            if record.get("state") == "trying":
                tried = list(record.get("tried") or [])
                logger.warning(f"The room answers again after it kept stopping at its start: {', '.join(tried)} put back")
                self._write(state="recovered", what=tried[-1] if tried else "")
            if state.get("safe_mode_baseline") != restarts:
                self._jobs._update_state(safe_mode_baseline=restarts)
            return "answers"
        if not self._display.exists():
            return "no display"
        tried = list(record.get("tried") or []) if record.get("state") in ("trying", "down") else []
        if record.get("state") == "down" and restarts - baseline >= CRASH_LIMIT:
            return "give_up"   # said once already: the record stays as it is until the room answers
        updater = self._jobs._updater
        action = decide(restarts - baseline, tried, self._config_differs(), updater.previous() is not None)
        if action == "wait":
            return action
        if action == "give_up":
            why = (f"The room software stopped at its start {restarts - baseline} times, and "
                   + ("putting back what it last started with did not help" if tried else "there was nothing earlier to put back")
                   + ": reset it over SSH (sudo /opt/openroom/venv/bin/openroom-reset --repair, then --settings) or run the installer "
                   "again")
            logger.error(why)
            self._write(state="down", tried=tried, why=why, what="")
            return action
        return self._act(action, tried)

    def _act(self, action: str, tried: List[str]) -> str:
        tried = tried + [action]
        if action == "config":
            undone = self._jobs._undo_to_good()
            if undone is None:     # the config changed meanwhile: the next look decides again
                return "wait"
            why = (f"The room software kept stopping at its start: the settings it last started with are back ({undone['restored']}), "
                   f"and the ones it did not start with are kept as {undone['set_aside']}")
            logger.error(why)
            self._write(state="trying", tried=tried, why=why)
            self._jobs._restart_room()
            self._new_baseline()
            return action
        updater = self._jobs._updater
        previous, running = updater.previous(), updater.running()
        if previous is None or running is None:
            return "wait"
        why = f"The room software kept stopping at its start: switching back to the version it ran before ({previous[:7]})"
        logger.error(why)
        self._write(state="trying", tried=tried, why=why)
        try:
            updater.switch_back_for_safe_mode(previous, running)   # switched, restarted and watched, here: up to 3 minutes
        except JobError as e:
            logger.error(f"Could not switch back: {e}")
            self._write(state="trying", tried=tried, why=why + f", which could not be done: {e}")
        self._new_baseline()
        return action

    def _new_baseline(self) -> None:
        """After a step: the count systemd has now is where the next loop is counted from (a start asked for by hand sets it to 0)."""
        self._jobs._update_state(safe_mode_baseline=self._restarts() or 0)

    # --- the thread

    def start(self) -> None:
        """Look every CHECK_EVERY_S, in a thread of its own, until stop(). A look that fails is logged and the next one goes on."""
        def loop() -> None:
            while not self._stop.wait(CHECK_EVERY_S):
                try:
                    self.tick()
                except Exception:  # noqa: BLE001 - the watch must not end
                    logger.exception("The crash-loop watch failed to look at the room")
        threading.Thread(target=loop, name="openroom-admin-safe-mode", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()
