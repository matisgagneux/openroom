"""
The room computer's own system packages (spec 2026-12-14 automatic system updates): the root helper's jobs `system_check`,
`system_upgrade` and `system_status`, and what it does at its start about a system update that was cut short.

The room software's own updates are openroom.admin.update; these are the operating system's packages, through apt, on a Raspberry Pi
and a PC alike. Each job is one of a fixed list of argument lists, never a shell, and takes no argument: the room page cannot name a
package, a source or an option.

- `system_check`, in the background: `dpkg --configure -a` (an earlier run that was cut short is finished first), `apt-get update`,
  then `apt-get --simulate upgrade --with-new-pkgs`, which counts what an upgrade would install. Nothing is installed.
- `system_upgrade`, in the background: the same, then `apt-get -y upgrade --with-new-pkgs`, unattended (DEBIAN_FRONTEND=noninteractive,
  the configuration files a person changed kept: --force-confdef --force-confold), with needrestart told to restart nothing (the room's
  own services are the room's to restart). `upgrade --with-new-pkgs` installs the new packages an upgrade needs (a new kernel) and
  never removes one. After a failure `dpkg --configure -a` is run again at once, and again before the next run.
- `system_status`: the last run's record, the progress of the one under way, and whether the computer needs a restart to finish it:
  /run/reboot-required (Debian's and Ubuntu's mark), or a package that only a restart brings into use (a kernel, the C library, systemd)
  upgraded since this boot.

The progress comes from apt's own machine-readable lines (`-o APT::Status-Fd=<fd>`), read from a pipe of their own:
`dlstatus:<n>:<percent>:<words>` while it downloads and `pmstatus:<package>:<percent>:<words>` while dpkg installs. They are turned
into one bar from 0 to 100 (`overall`): for an upgrade, the lists to 10 %, the download to 40 %, the install to 100 %.

The restart itself is the helper's `reboot` job, asked for by the room software when the room is idle (openroom.control.system_updates);
it is refused while a system update runs, and so are a software update and a second system update.

The record is the helper's own (Paths.state, root's alone): "system_update", {"state", "action", "started", "started_ts", "last_upgrade_ts" (when the last upgrade began), "at",
"available", "packages", "upgraded", "why", "reboot_required", "reboot_why", "boot_id", "interrupted"}, where state is checking or
updating (under way), checked, done or failed.
"""

import logging
import os
import re
import select
import subprocess
import time
from collections import deque
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from openroom.admin.jobs import SYSTEM_UNDER_WAY, UPDATE_UNDER_WAY, WIFI_UNDER_WAY, JobError, Jobs, _only

logger = logging.getLogger(__name__)

STATUS_FD = "{status_fd}"          # in a command, the number of the pipe apt writes its progress lines to
UNDER_WAY = ("checking", "updating")
UPGRADE_TIMEOUT_S = 90 * 60        # a Raspberry Pi's whole upgrade on a slow card and a slow mirror
LISTS_TIMEOUT_S = 15 * 60
REPAIR_TIMEOUT_S = 30 * 60
DRAIN_S = 2.0                      # after apt has ended, how long what it wrote last is still read (a daemon a package started may
                                   # hold the pipes open for good: it is not waited for)
TAIL_LINES = 40                    # apt's own last lines, kept for a failure's words
MAX_PACKAGES = 30                  # names kept in the record
MAX_WHY = 300
LOCK_WAIT_S = 600                  # apt waits this long for another apt (unattended-upgrades) to let the lock go

# apt and dpkg unattended: no question, the configuration files a person changed kept, needrestart restarting nothing, the words in
# English (the progress lines are read, and the page is in English)
APT_ENV = {"DEBIAN_FRONTEND": "noninteractive", "NEEDRESTART_MODE": "l", "NEEDRESTART_SUSPEND": "1", "APT_LISTCHANGES_FRONTEND": "none",
           "UCF_FORCE_CONFFOLD": "1", "LC_ALL": "C.UTF-8", "LANG": "C.UTF-8"}
DPKG_KEEP = ["-o", "Dpkg::Options::=--force-confdef", "-o", "Dpkg::Options::=--force-confold"]
LOCK = ["-o", f"DPkg::Lock::Timeout={LOCK_WAIT_S}"]
REPAIR = ["dpkg", "--force-confdef", "--force-confold", "--configure", "-a"]
LISTS = ["apt-get", "-q", *LOCK, "-o", f"APT::Status-Fd={STATUS_FD}", "update"]
SIMULATE = ["apt-get", "-q", "--simulate", "--with-new-pkgs", "upgrade"]
UPGRADE = ["apt-get", "-q", "-y", *DPKG_KEEP, *LOCK, "-o", "Dpkg::Use-Pty=0", "-o", f"APT::Status-Fd={STATUS_FD}", "--with-new-pkgs",
           "upgrade"]

# Where each step's progress sits on the one bar, by action: (step, first, last)
RANGES = {
    "check": {"repair": (0, 5), "lists": (5, 95), "simulate": (95, 100)},
    "upgrade": {"repair": (0, 2), "lists": (2, 10), "simulate": (10, 10), "download": (10, 40), "install": (40, 100)},
}
STEP_WORDS = {"repair": "Finishing an earlier update", "lists": "Reading the package lists", "simulate": "Looking for updates",
              "download": "Downloading", "install": "Installing"}

# A package that only a restart brings into use: the kernel and its firmware, the C library, systemd and D-Bus
REBOOT_PACKAGES = re.compile(r"(linux-image-.*|linux-(generic|virtual|raspi|rpi-.*)|raspberrypi-kernel.*|raspberrypi-bootloader|"
                             r"raspi-firmware|linux-firmware.*|firmware-.*|libc6|libc-bin|systemd|systemd-sysv|libsystemd0|dbus|dbus-daemon)")
STATUS_LINE = re.compile(r"(dlstatus|pmstatus|pmerror|pmconffile|media-change):")


# --- apt's progress lines


def parse_status_line(line: str) -> Optional[Tuple[str, str, Optional[float], str]]:
    """One of apt's Status-Fd lines as (kind, item, percent, words): kind is dlstatus, pmstatus, pmerror, pmconffile or media-change,
    item the file's number or the package (without its architecture), percent 0 to 100 (None when the line has none). None for a line
    that is not one of them."""
    line = line.strip()
    if not STATUS_LINE.match(line):
        return None
    parts = line.split(":")
    kind = parts[0]
    if kind == "media-change":
        return kind, "", None, ":".join(parts[1:]).strip()
    # kind:item:percent:words, where the item may carry its architecture ("libc6:amd64") and the words may hold colons: the percent is
    # the first field after the item that is a number
    for index in range(2, len(parts) - 1):
        try:
            value = min(100.0, max(0.0, float(parts[index])))
        except ValueError:
            continue
        item = parts[1] if kind in ("pmstatus", "pmerror") else ":".join(parts[1:index])
        return kind, item, value, ":".join(parts[index + 1:]).strip()
    return None


def overall(action: str, step: str, percent: Optional[float]) -> float:
    """Where `percent` of `step` sits on the one bar of `action` (0 to 100); the step's start when the line said no percent."""
    first, last = RANGES.get(action, RANGES["upgrade"]).get(step, (0, 0))
    if percent is None:
        return float(first)
    return first + (last - first) * min(100.0, max(0.0, percent)) / 100.0


def simulated(lines: List[str]) -> List[str]:
    """The packages `apt-get --simulate upgrade` would install, in its order: each of its "Inst <package> ..." lines."""
    found = []
    for line in lines:
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "Inst":
            found.append(parts[1])
    return found


def needs_reboot(flag: bool, flagged: List[str], upgraded: List[str], earlier: List[str] = ()) -> List[str]:
    """Why the computer needs a restart: what an earlier upgrade of this boot needed it for (`earlier`, as it was said), the packages
    /run/reboot-required.pkgs names (or "the system" when the mark names none), and those upgraded that only a restart brings into
    use. Empty when it needs none."""
    why: List[str] = []
    for name in [*earlier, *flagged]:
        if name not in why:
            why.append(name)
    if flag and not flagged and "the system" not in why:
        why.append("the system")
    for name in upgraded:
        if REBOOT_PACKAGES.fullmatch(name) and name not in why:
            why.append(name)
    return why


def _words(output: str) -> str:
    """The end of a command's output, on one line: what apt or dpkg says last is what went wrong."""
    lines = [line.strip() for line in output.strip().splitlines() if line.strip()]
    errors = [line for line in lines if line.startswith(("E:", "dpkg: error", "Errors were encountered"))]
    return " ".join((errors or lines)[-3:])[-MAX_WHY:]


# --- running apt


def stream_command(args: List[str], on_status: Callable[[str], None], on_output: Callable[[str], None],
                   timeout: float = UPGRADE_TIMEOUT_S) -> Tuple[int, str]:
    """Run a command (an argument list: never a shell) with APT_ENV, giving each line of its progress pipe (STATUS_FD in `args` is that
    pipe's number) to `on_status` and each line it prints to `on_output`, as they come: (exit code, its last lines). A timeout is code
    124 and a missing command 127; neither raises. The pipes are read with select until the command ends and for DRAIN_S after, never
    longer: a daemon a package's script started may keep them open."""
    status_read, status_write = os.pipe()
    command = [part.replace(STATUS_FD, str(status_write)) for part in args]
    tail: deque = deque(maxlen=TAIL_LINES)
    try:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   pass_fds=(status_write,), env=dict(os.environ, **APT_ENV))
    except OSError as e:
        os.close(status_read)
        os.close(status_write)
        return 127, str(e)
    os.close(status_write)
    output_fd = process.stdout.fileno()

    def told_output(line: str) -> None:
        tail.append(line)
        on_output(line)

    handlers = {status_read: on_status, output_fd: told_output}
    pending = {status_read: b"", output_fd: b""}
    still_open = {status_read, output_fd}
    started, ended, timed_out = time.monotonic(), None, False

    def give(fd: int, raw: bytes) -> None:
        try:
            handlers[fd](raw.decode("utf-8", "replace").rstrip("\r"))
        except Exception:  # noqa: BLE001 - a line that can't be told is passed over; the command goes on
            logger.exception("A line of apt's could not be read")

    try:
        while still_open:
            if ended is None and process.poll() is not None:
                ended = time.monotonic()
            if ended is not None and time.monotonic() - ended > DRAIN_S:
                break
            if ended is None and time.monotonic() - started > timeout:
                process.kill()
                timed_out = True
                ended = time.monotonic()
            ready, _, _ = select.select(list(still_open), [], [], 0.2)
            for fd in ready:
                chunk = os.read(fd, 65536)
                if not chunk:
                    still_open.discard(fd)
                    continue
                *lines, pending[fd] = (pending[fd] + chunk).split(b"\n")
                for raw in lines:
                    give(fd, raw)
        for fd, rest in pending.items():
            if rest:
                give(fd, rest)
    finally:
        os.close(status_read)
        process.stdout.close()
        try:
            code = process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            code = process.wait()
    if timed_out:
        return 124, f"{args[0]} timed out after {timeout:g} s"
    return code, "\n".join(tail)


Streamer = Callable[[List[str], Callable[[str], None], Callable[[str], None], float], Tuple[int, str]]


class SystemUpdater:
    """The system update jobs of one helper: they share its Jobs' locks and state file."""

    def __init__(self, jobs: Jobs):
        self._jobs = jobs
        self._host = jobs._host
        self._live: Dict[str, Any] = {}      # the progress of the run under way: {"step", "percent", "words", "package"}

    @property
    def _paths(self):
        return self._host.paths

    # --- the record

    def _now(self) -> str:
        return datetime.fromtimestamp(self._host.clock()).astimezone().isoformat(timespec="seconds")

    def _record(self, **changes: Any) -> None:
        record = self._jobs._read_state().get("system_update")
        record = dict(record) if isinstance(record, dict) else {}
        record.update(changes, at=self._now())
        self._jobs._update_state(system_update=record)

    def boot_id(self) -> str:
        """This boot's id (the kernel's): a restart needed before it is not needed after it."""
        try:
            return self._paths.boot_id.read_text().strip()
        except OSError:
            return ""

    def _reboot_flag(self) -> Tuple[bool, List[str]]:
        """Whether /run/reboot-required is there, and the packages /run/reboot-required.pkgs names."""
        flag = self._paths.reboot_flag
        if not flag.exists():
            return False, []
        try:
            names = [line.strip() for line in flag.with_name(flag.name + ".pkgs").read_text().splitlines() if line.strip()]
        except OSError:
            names = []
        return True, names[:MAX_PACKAGES]

    def _still_needed(self) -> List[str]:
        """What an earlier upgrade of this boot needs a restart for (a second upgrade does not make the first one's need go)."""
        record = self._jobs._read_state().get("system_update")
        if (isinstance(record, dict) and record.get("reboot_required") is True and record.get("boot_id") == self.boot_id()
                and isinstance(record.get("reboot_why"), list)):
            return [str(name) for name in record["reboot_why"]]
        return []

    # --- the jobs

    def system_status(self, args: Dict[str, Any]) -> Dict[str, Any]:
        """The last run's record (state none before any), with the progress of the one under way ("step", "percent", "words") and
        whether the computer needs a restart now ("reboot_required", "reboot_why")."""
        _only(args)
        record = self._jobs._read_state().get("system_update")
        answer: Dict[str, Any] = dict(record) if isinstance(record, dict) else {"state": "none"}
        with self._jobs._watch_lock:
            running = self._jobs._system_updating
        if answer.get("state") in UNDER_WAY and running:
            answer.update(self._live)
        flag, flagged = self._reboot_flag()
        why = needs_reboot(flag, flagged, [], self._still_needed())
        answer["reboot_required"] = bool(why)
        answer["reboot_why"] = why
        answer.pop("boot_id", None)
        return answer

    def system_check(self, args: Dict[str, Any]) -> Dict[str, Any]:
        """Look for updates of the system's packages, in the background: the answer goes at once, and system_status follows it."""
        _only(args)
        self._start("check")
        return {"checking": True}

    def system_upgrade(self, args: Dict[str, Any]) -> Dict[str, Any]:
        """Install the updates of the system's packages, in the background: the answer goes at once, and system_status follows it."""
        _only(args)
        self._start("upgrade")
        return {"updating": True}

    def _start(self, action: str) -> None:
        with self._jobs._watch_lock:
            if self._jobs._system_updating:
                raise JobError(SYSTEM_UNDER_WAY)
            if self._jobs._updating:       # its end restarts this helper, which would cut apt off half way
                raise JobError(UPDATE_UNDER_WAY)
            if self._jobs._wifi_changing:
                raise JobError(WIFI_UNDER_WAY)
            self._jobs._system_updating = True
        try:
            self._live = {"step": "repair", "percent": 0.0, "words": STEP_WORDS["repair"]}
            started = self._host.clock()
            record = self._jobs._read_state().get("system_update")
            record = record if isinstance(record, dict) else {}
            last_upgrade = started if action == "upgrade" else record.get("last_upgrade_ts")
            self._jobs._update_state(system_update={
                "state": "checking" if action == "check" else "updating", "action": action, "started": self._now(), "started_ts": started,
                "last_upgrade_ts": last_upgrade, "at": self._now(), "available": None, "packages": [], "upgraded": 0,
                "interrupted": bool(record.get("interrupted")),
                # what an upgrade before it found needs a restart for still does, in this boot
                **{key: record[key] for key in ("reboot_required", "reboot_why", "boot_id") if key in record}})
            self._host.background(lambda: self._run(action))
        except BaseException:
            with self._jobs._watch_lock:
                self._jobs._system_updating = False
            raise

    # --- the work, in the background

    def _step(self, action: str, step: str, percent: Optional[float] = None, words: str = "") -> None:
        value = overall(action, step, percent)
        self._live = {"step": step, "percent": round(max(value, float(self._live.get("percent") or 0.0)), 1),
                      "words": words or STEP_WORDS.get(step, "")}

    def _stream(self, command: List[str], timeout: float, on_status: Callable[[str], None] = lambda line: None,
                on_output: Callable[[str], None] = lambda line: None) -> Tuple[int, str]:
        return self._host.stream(command, on_status, on_output, timeout)

    def _repair(self, action: str) -> Optional[str]:
        """dpkg --configure -a: what an earlier run left unconfigured is configured now. Its words when it fails, None otherwise."""
        self._step(action, "repair")
        code, output = self._stream(REPAIR, REPAIR_TIMEOUT_S)
        if code != 0:
            return _words(output) or f"dpkg said {code}"
        return None

    def _run(self, action: str) -> None:
        """Repair, read the lists, count, and (for an upgrade) install; never raises (the record says what happened)."""
        try:
            self._work(action)
        except Exception as e:  # noqa: BLE001 - the record must end, whatever went wrong
            logger.exception("The system update failed")
            self._fail(f"The helper failed: {type(e).__name__}")
        finally:
            self._live = {}
            with self._jobs._watch_lock:
                self._jobs._system_updating = False

    def _fail(self, why: str, **more: Any) -> None:
        logger.error(f"System update: {why}")
        self._record(state="failed", why=why[:MAX_WHY], **more)

    def _work(self, action: str) -> None:
        why = self._repair(action)
        if why is not None:
            self._fail(f"An earlier system update could not be finished (dpkg --configure -a): {why}", interrupted=True)
            return
        self._record(interrupted=False)
        self._step(action, "lists")

        def lists_line(line: str) -> None:
            parsed = parse_status_line(line)
            if parsed and parsed[0] == "dlstatus":
                self._step(action, "lists", parsed[2], STEP_WORDS["lists"])

        code, output = self._stream(LISTS, LISTS_TIMEOUT_S, on_status=lists_line)
        if code != 0:
            self._fail(f"The package lists could not be read (apt-get update): {_words(output) or f'apt-get said {code}'}")
            return
        self._step(action, "simulate")
        printed: List[str] = []
        code, output = self._stream(SIMULATE, LISTS_TIMEOUT_S, on_output=printed.append)
        if code != 0:
            self._fail(f"The updates could not be listed: {_words(output) or f'apt-get said {code}'}")
            return
        packages = simulated(printed)
        if action == "check" or not packages:
            logger.info(f"System update: {len(packages)} package(s) to update")
            self._record(state="checked" if action == "check" else "done", available=len(packages), packages=packages[:MAX_PACKAGES],
                         upgraded=0, why="")
            return
        self._record(available=len(packages), packages=packages[:MAX_PACKAGES])
        self._step(action, "download", 0.0, f"Downloading {len(packages)} updates")
        installed: List[str] = []
        errors: List[str] = []

        def upgrade_line(line: str) -> None:
            parsed = parse_status_line(line)
            if parsed is None:
                return
            kind, item, percent, words = parsed
            if kind == "dlstatus":
                self._step(action, "download", percent, words or STEP_WORDS["download"])
            elif kind == "pmstatus":
                if item and item not in installed:
                    installed.append(item)
                self._step(action, "install", percent, words or STEP_WORDS["install"])
            elif kind == "pmerror":
                errors.append(f"{item}: {words}" if item else words)

        code, output = self._stream(UPGRADE, UPGRADE_TIMEOUT_S, on_status=upgrade_line)
        upgraded = [name for name in packages if name in installed] or (packages if code == 0 else installed)
        flag, flagged = self._reboot_flag()
        reboot_why = needs_reboot(flag, flagged, upgraded, self._still_needed())
        mark = {"reboot_required": bool(reboot_why), "reboot_why": reboot_why, "boot_id": self.boot_id(), "upgraded": len(upgraded)}
        if code != 0:
            why = "; ".join(errors[:2]) or _words(output) or f"apt-get said {code}"
            again = self._repair(action)   # what it left half configured, configured now (and again before the next run)
            self._fail(f"The system update did not finish: {why}" + ("" if again is None else f". dpkg --configure -a: {again}"),
                       interrupted=again is not None, **mark)
            return
        logger.info(f"System update: {len(upgraded)} package(s) updated" + (f"; a restart is needed ({', '.join(reboot_why)})"
                                                                              if reboot_why else ""))
        self._record(state="done", why="", **mark)

    # --- the helper's start

    def resume(self) -> None:
        """At the helper's start. A system update the helper's own stop cut short (a reboot, a power cut, the helper restarted) is
        closed as failed and marked interrupted: the next run finishes it first (dpkg --configure -a), and Settings says so."""
        record = self._jobs._read_state().get("system_update")
        if isinstance(record, dict) and record.get("state") in UNDER_WAY:
            logger.warning("A system update was cut short when the helper stopped: the next one finishes it first")
            self._record(state="failed", interrupted=True,
                         why="The system update was cut short (the computer or the helper stopped): the next one finishes it first")
