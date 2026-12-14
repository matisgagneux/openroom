"""
Bring a room back to a working state (spec 2026-12-14 system reset): the root helper's jobs `reset` and `reset_status`, and the work they
do, which `openroom-reset` (openroom.admin.reset_cli) also runs as root over SSH when the helper itself is not there.

Three levels, from the gentlest:

- **repair**: `dpkg --configure -a` and `apt-get -f install` (a package state an update or a power cut left broken), a check that the
  running release imports, then the room software restarted (and its TV browser with it) and watched as any restart is. Nothing is
  deleted.
- **settings**: the room software stopped; config.yaml put back to the installer's own settings, keeping the room's name and language,
  where the room page listens, and (with `keep_keys`) the lines that name the keys; the room page's own choices (control-settings.json)
  deleted; the Settings PIN deleted unless `keep_pin`, the HTTPS authority unless `keep_https`, and, unless `keep_keys`, the key files under
  /etc/openroom and the Google sign-in (data directory's meet-profile/); then the room software started and watched.
- **factory**: the room software stopped; config.yaml put back to the installer's own settings, named after the machine as on a first
  install, keeping only where the room page listens; the older configs, every key file and everything in the data directory deleted; the
  first-run mark written; the machine rebooted. Kept: the installed software (/opt/openroom), the network (NetworkManager's Wi-Fi is not
  touched), the update source file, the helper's own record and the journal.

Every path deleted is one of the paths named here, under the config folder or the data folder, and never a link followed: a link is removed
as a link. Nothing runs a shell. The record is the helper's own ("reset" in Paths.state): {"state", "level", "at", "lines", "deleted",
"kept", "why"?}, state one of resetting (under way), done, failed, rebooting.
"""

import logging
import os
import shutil
import socket
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import yaml

from openroom.admin.jobs import UPDATE_UNDER_WAY, WIFI_UNDER_WAY, JobError, Jobs, _only, check_config_yaml
from openroom.settings.credentials import KINDS as CREDENTIAL_KINDS

logger = logging.getLogger(__name__)

LEVELS = ("repair", "settings", "factory")
UNDER_WAY = ("resetting",)
CONFIRM_WORD = "RESET"            # what is typed to confirm a factory reset, on the room page and at the command line
LEAVE_FIRST = "Leave the meeting first"
RESET_UNDER_WAY = "A reset is under way: wait for it to finish"
RESTARTING = "The room is restarting: wait for it to come back"
BUSY_PATH = "/api/devices/busy"
MAX_LINES = 40
DEFAULT_NAME = "Conference Room"
MAX_NAME = 80
GOOGLE_PROFILE = "meet-profile"   # the Google sign-in, in the data folder (the installer's meeting.google_profile_dir)
FIRST_RUN = "first-run"
ROOM_PAGE_CHOICES = "control-settings.json"
PIN_FILE = "settings-pin.json"
HTTPS_FOLDER = "https"
KEPT_VERSIONS = tuple(f"config.yaml.{n}" for n in range(1, 6)) + ("config.yaml.good",)
KEY_FILES = tuple(sorted({kind.file_name for kind in CREDENTIAL_KINDS.values()}))
KEY_SETTINGS = tuple(sorted({kind.setting for kind in CREDENTIAL_KINDS.values()}))
REACHED_AT = ("host", "port", "https_port")   # where the room page listens: kept by both resets, so the room is found where it was
NONINTERACTIVE = ["env", "DEBIAN_FRONTEND=noninteractive"]
REPAIR_STEPS = (
    ("Finishing what the package manager left half done (dpkg --configure -a)", [*NONINTERACTIVE, "dpkg", "--configure", "-a"]),
    ("Mending broken package dependencies (apt-get -f install)",
     [*NONINTERACTIVE, "apt-get", "-f", "install", "-y", "-o", "Dpkg::Options::=--force-confold"]),
)
IMPORT_CHECK = "import openroom.core.agent, openroom.admin.jobs"


@dataclass(frozen=True)
class Options:
    """What a reset does: its level, and for a settings reset what it keeps (a factory reset keeps none of these; repair deletes
    nothing)."""
    level: str
    keep_keys: bool = False
    keep_pin: bool = True
    keep_https: bool = True

    def to_json(self) -> Dict[str, Any]:
        if self.level != "settings":
            return {"level": self.level}
        return {"level": self.level, "keep_keys": self.keep_keys, "keep_pin": self.keep_pin, "keep_https": self.keep_https}


def options_from(args: Dict[str, Any]) -> Options:
    """The reset a request asks for; JobError in words when it is not one."""
    level = args.get("level")
    if level not in LEVELS:
        raise JobError("The level must be repair, settings or factory")
    flags = {}
    for name in ("keep_keys", "keep_pin", "keep_https"):
        if name in args:
            if not isinstance(args[name], bool):
                raise JobError(f"{name} must be true or false")
            if level != "settings":
                raise JobError(f"{name} goes with a settings reset only")
            flags[name] = args[name]
    return Options(level, **flags)


# --- the config a reset writes


def machine_name(hostname: Optional[str] = None) -> str:
    """The name of a room nobody named, as the installer gives it: the first part of the machine's hostname, or Conference Room."""
    name = (hostname if hostname is not None else socket.gethostname()).split(".", 1)[0].strip()
    if not name or len(name) > MAX_NAME or any(ord(c) < 32 or ord(c) == 127 for c in name):
        return DEFAULT_NAME
    return name


def default_config(name: str) -> Dict[str, Any]:
    """The settings the installer writes for a room on its first run (installer/install.sh, create_config), without its comments and
    without Zoom keys: one room named `name`, Zoom and Google Meet, the Google sign-in's folder, no calendar, no dashboard."""
    return {
        "version": 2,
        "room": {"name": name, "location": "", "company": ""},
        "meeting": {
            "platforms": ["zoom", "google_meet"],
            "default_platform": "auto",
            "join_early_minutes": 1,
            "auto_leave": True,
            "camera_default_on": True,
            "mic_default_on": True,
            "google_profile_dir": "/var/lib/openroom/meet-profile",
            "dialogs": {
                "acknowledge": ["is being recorded", "is being transcribed", "AI Companion", "Zoom AI is on", "has been muted",
                                "has been unmuted", "recording has started", "recording has stopped",
                                "others may see your video differently"],
                "ask_everything": False,
            },
            "controls": {"reactions": ["Thumbs Up", "Clap", "Heart", "Joy", "Open Mouth", "Tada"]},
        },
        "calendar": {"providers": [], "sync_interval_seconds": 60},
        "ai": {"enabled": False, "backend": "auto", "person_detection": True, "noise_reduction": True, "echo_cancellation": True,
               "auto_framing": True, "occupancy_counting": True, "speaker_detection": False, "hand_raise_detection": False,
               "privacy_mode": False},
        "audio": {"backend": "auto", "input_device": "auto", "output_device": "auto", "noise_reduction_level": "medium",
                  "echo_cancellation": True},
        "video": {"backend": "auto", "device": "auto", "resolution": "1080p", "framerate": 30},
        "display": {"backend": "auto", "power_on_boot": True, "power_off_shutdown": True, "touch_enabled": True},
        "control": {"enabled": True, "host": "0.0.0.0", "port": 8080},
        "dashboard": {"enabled": False, "url": "", "enrollment_token": "", "heartbeat_interval_seconds": 30,
                      "metrics_interval_seconds": 60},
        "updates": {"auto_check": True, "auto_install": False, "check_interval_hours": 24, "channel": "stable"},
        "security": {"admin_pin": "", "ssh_enabled": True, "require_encryption": True},
    }


def _section(data: Any, name: str) -> Dict[str, Any]:
    value = data.get(name) if isinstance(data, dict) else None
    return value if isinstance(value, dict) else {}


def _get(data: Any, path: str) -> Any:
    section, _, key = path.partition(".")
    return _section(data, section).get(key)


def reset_config(current: Optional[Dict[str, Any]], options: Options, hostname: Optional[str] = None) -> Dict[str, Any]:
    """The config a settings or a factory reset writes, from the config on disk now (`current`, None when it can't be read).

    Both keep where the room page listens (control.host, port and https_port) and the config's data_dir and platform_type, so that the
    room is found where it was and keeps its files where they are. A settings reset also keeps the room's name and language and, with
    keep_keys, every line that names a key file and the Google sign-in's folder (meeting.google_profile_dir). A factory reset names the
    room after the machine, as a first install does."""
    current = current if isinstance(current, dict) else {}
    room = _section(current, "room")
    name = room.get("name") if options.level == "settings" else None
    if not isinstance(name, str) or not name.strip() or len(name) > MAX_NAME:
        name = machine_name(hostname)
    config = default_config(name.strip())
    if options.level == "settings" and isinstance(room.get("language"), str) and room.get("language"):
        config["room"]["language"] = room["language"]
    control = _section(current, "control")
    for key in REACHED_AT:
        if key in control:
            config["control"][key] = control[key]
    for key in ("data_dir", "platform_type"):
        if key in current:
            config[key] = current[key]
    if options.level == "settings" and options.keep_keys:
        for path in (*KEY_SETTINGS, "meeting.google_profile_dir"):
            value = _get(current, path)
            if isinstance(value, str) and value:
                section, _, key = path.partition(".")
                config.setdefault(section, {})[key] = value
    return config


def config_text(config: Dict[str, Any], options: Options) -> str:
    head = (f"# OpenRoom room configuration (openroom), as a {options.level} reset wrote it on "
            f"{datetime.now().astimezone().isoformat(timespec='seconds')}. Every setting here can be changed on the room page, under "
            "Options, then Settings.\n")
    return head + yaml.safe_dump(config, sort_keys=False, allow_unicode=True, default_flow_style=False)


# --- what a reset deletes


def what_goes(paths, options: Options) -> List[Path]:
    """The files and folders a reset deletes, of those that are there now, in the order they go. Every one is under the config folder or
    the data folder: the callers never add another."""
    config_dir, data_dir = Path(paths.config_dir), Path(paths.data_dir)
    if options.level == "repair":
        return []
    named: List[Path] = []
    if options.level == "factory":
        named += [config_dir / name for name in KEPT_VERSIONS]
        named += [config_dir / name for name in KEY_FILES]
        try:
            named += sorted(data_dir.iterdir()) if data_dir.is_dir() and not data_dir.is_symlink() else []
        except OSError:
            pass
    else:
        named.append(data_dir / ROOM_PAGE_CHOICES)
        if not options.keep_pin:
            named.append(data_dir / PIN_FILE)
        if not options.keep_https:
            named.append(data_dir / HTTPS_FOLDER)
        if not options.keep_keys:
            named += [config_dir / name for name in KEY_FILES]
            named.append(data_dir / GOOGLE_PROFILE)
    seen, found = set(), []
    for path in named:
        if path not in seen and (path.exists() or path.is_symlink()):
            seen.add(path)
            found.append(path)
    return found


def what_stays(options: Options) -> List[str]:
    """What a reset keeps, in words, for the record, the room page and the command line's prompt."""
    if options.level == "repair":
        return ["every setting, key and file: nothing is deleted"]
    stays = ["the installed software (/opt/openroom)", "the network connection (Wi-Fi and Ethernet are not touched)",
             "where the room page listens (control.host, port and https_port)", "the update source file (/etc/openroom/update-source.json)",
             "the root helper's record (/var/lib/openroom-admin) and the journal"]
    if options.level == "factory":
        return stays
    stays += ["the room's name and language", "the TV it is paired with, the door signs and table screens that joined",
              "bookings, meeting notes, the door sign's own pictures and the dashboard identity",
              "the previous config, as /etc/openroom/config.yaml.1"]
    if options.keep_pin:
        stays.append("the Settings PIN")
    if options.keep_https:
        stays.append("the room's HTTPS authority (screens that trust it keep trusting it)")
    if options.keep_keys:
        stays.append("the keys (/etc/openroom/*-credentials.json and the Google service-account key) and the Google sign-in")
    return stays


def remove(path: Path, roots: List[Path]) -> None:
    """Delete `path`, which must be inside one of `roots` and not one of them: a link is removed as a link and never followed, a folder
    with everything in it (shutil.rmtree, which does not follow links either)."""
    real_roots = [Path(os.path.realpath(root)) for root in roots]
    if not path.is_symlink() and Path(os.path.realpath(path)) in real_roots:
        raise JobError(f"{path} is a whole folder a reset never deletes")
    parent = Path(os.path.realpath(path.parent))
    if not any(parent == root or root in parent.parents for root in real_roots):
        raise JobError(f"{path} is not in a folder a reset may delete in")
    if path.is_symlink() or not path.is_dir():
        path.unlink(missing_ok=True)
    else:
        shutil.rmtree(path)


# --- the jobs


class ResetJobs:
    """The reset jobs of one helper: they share its Jobs' lock, record, restart and health watch, and the machine (Host)."""

    def __init__(self, jobs: Jobs, hostname: Callable[[], str] = socket.gethostname):
        self._jobs = jobs
        self._host = jobs._host
        self._hostname = hostname
        self._resetting = False   # guarded by jobs._watch_lock

    @property
    def _paths(self):
        return self._host.paths

    @property
    def resetting(self) -> bool:
        return self._resetting

    # --- the record

    def _now(self) -> str:
        return datetime.fromtimestamp(self._host.clock()).astimezone().isoformat(timespec="seconds")

    def record(self) -> Dict[str, Any]:
        record = self._jobs._read_state().get("reset")
        return record if isinstance(record, dict) else {"state": "none"}

    def _line(self, words: str, **changes: Any) -> None:
        logger.info(f"Reset: {words}")
        record = dict(self.record())
        lines = list(record.get("lines") or [])
        record.update(changes, lines=(lines + [words])[-MAX_LINES:], at=self._now())
        self._jobs._update_state(reset=record)

    # --- what may go on

    def _meeting_on(self) -> bool:
        """Whether the room says a meeting is on (GET /api/devices/busy, on the loopback); a room that does not answer has none on."""
        host, port = self._jobs._control_address()
        answer = self._host.ask_room(host, port, BUSY_PATH)
        return isinstance(answer, dict) and answer.get("busy") is True

    def _claim(self) -> None:
        """One thing at a time: refused while an update, a restart's watch, a Wi-Fi change or another reset runs. A reset holds the
        restart's guard (_watching) for as long as it runs, so a restart, a config write and an update are refused meanwhile."""
        with self._jobs._watch_lock:
            if self._resetting:
                raise JobError(RESET_UNDER_WAY)
            if self._jobs._updating:
                raise JobError(UPDATE_UNDER_WAY)
            if self._jobs._watching:
                raise JobError(RESTARTING)
            if self._jobs._wifi_changing:
                raise JobError(WIFI_UNDER_WAY)
            self._resetting = True
            self._jobs._watching = True

    def _release(self) -> None:
        with self._jobs._watch_lock:
            self._resetting = False
            self._jobs._watching = False

    # --- the jobs

    def reset_status(self, args: Dict[str, Any]) -> Dict[str, Any]:
        """The last reset's record (state none before any)."""
        _only(args)
        return self.record()

    def reset(self, args: Dict[str, Any]) -> Dict[str, Any]:
        """{"level": repair | settings | factory, "keep_keys"?, "keep_pin"?, "keep_https"? (settings only)}: refused during a meeting and
        while anything else runs; otherwise answered at once, and done in the background (reset_status follows it)."""
        _only(args, "level", "keep_keys", "keep_pin", "keep_https")
        options = options_from(args)
        self.begin(options)
        self._host.background(lambda: self.carry_out(options))
        return {"resetting": True, **options.to_json()}

    def begin(self, options: Options) -> None:
        """Claim the helper for a reset and open its record; JobError when it may not start."""
        if self._meeting_on():
            raise JobError(LEAVE_FIRST)
        self._claim()
        try:
            self._jobs._update_state(reset={"state": "resetting", **options.to_json(), "lines": [], "started": self._now(),
                                            "at": self._now(), "deleted": [], "kept": what_stays(options)})
        except BaseException:
            self._release()
            raise

    def carry_out(self, options: Options) -> None:
        """The reset itself, after begin(); never raises (the record says what happened)."""
        handed_on = False
        try:
            if options.level == "repair":
                handed_on = self._repair()
            else:
                handed_on = self._wipe(options)
        except Exception as e:  # noqa: BLE001 - the record must end, whatever went wrong
            logger.exception("The reset failed")
            try:
                self._line(f"The reset failed: {type(e).__name__}: {e}", state="failed", why=f"{type(e).__name__}: {e}")
            except Exception:  # noqa: BLE001
                logger.exception("Could not close the reset's record")
        finally:
            if not handed_on:
                self._release()

    def _repair(self) -> bool:
        for words, command in REPAIR_STEPS:
            self._line(words)
            code, output = self._host.run_long(command)
            if code != 0:
                why = " ".join(output.split())[-300:] or f"{command[2]} said {code}"
                self._line(f"{words.split(' (')[0]} failed: {why}", state="failed", why=why)
                return False
        running = self._jobs._updater.running()
        if running is not None:
            self._line("Checking that the room software starts")
            python = str(self._paths.releases / running / "venv" / "bin" / "python")
            code, output = self._host.run([python, "-c", IMPORT_CHECK])
            if code != 0:
                why = " ".join(output.split())[-300:] or f"python said {code}"
                self._line(f"The room software of this release does not start ({why}): switch back under Software, or run the "
                           "installer again", state="failed", why=why)
                return False
        self._line("Restarting the room software and its TV browser")
        return self._restart_and_watch()

    def _restart_and_watch(self) -> bool:
        """The room software restarted and watched as any restart is (openroom.admin.jobs, the 2 minutes), the record closed by how it
        went. The watch lets go of the restart's guard when it ends; the reset's own flag goes here."""
        asked_at = self._host.clock()
        self._jobs._update_state(watch_asked_at=asked_at, watch_undo=False)
        self._jobs._record("restarting", False)
        with self._jobs._watch_lock:
            self._resetting = False      # the watch, from here, is a restart's like any other
        self._jobs._watch(asked_at, False, restart_first=True)
        restart = self._jobs.restart_status({})
        if restart.get("state") == "healthy":
            self._line("The room answers again", state="done")
        else:
            self._line("The room has not answered within 2 minutes of the restart: see Settings, Logs, or "
                       "journalctl -u openroom over SSH", state="done", why=restart.get("why") or "The room has not answered")
        return True

    def _wipe(self, options: Options) -> bool:
        paths = self._paths
        current = self._jobs._current_config()
        config = reset_config(current, options, self._hostname())
        text = config_text(config, options)
        check_config_yaml(text, current)      # the room starts with it, and its page is where it was: checked before anything stops
        self._line("Stopping the room software")
        code, output = self._host.run(["systemctl", "stop", "openroom"])
        if code != 0:
            logger.warning(f"systemctl stop openroom: exit {code}: {output.strip()}")
        goes = what_goes(paths, options)      # after the stop: the room software writes its page's choices as it stops
        deleted: List[str] = []
        roots = [Path(paths.config_dir), Path(paths.data_dir)]
        with self._jobs._write_lock:
            if options.level == "settings":
                self._jobs._rotate()            # the config before is kept as config.yaml.1, as any save keeps it
            for path in goes:
                remove(path, roots)
                deleted.append(str(path))
                logger.warning(f"Reset ({options.level}): deleted {path}")
            paths.config_dir.mkdir(parents=True, exist_ok=True)
            self._jobs._place(paths.config, text.encode("utf-8"), 0o640)
            if options.level == "factory":
                self._jobs._place(paths.good_config, text.encode("utf-8"), 0o640)
            self._jobs._update_state(last_write=None)
        self._line(f"Wrote the room's settings back to the installer's own, and deleted {len(deleted)} "
                   f"{'file or folder' if len(deleted) == 1 else 'files and folders'}", deleted=deleted)
        if options.level == "factory":
            paths.data_dir.mkdir(parents=True, exist_ok=True)
            self._jobs._place(paths.data_dir / FIRST_RUN, b"", 0o644)
            self._line("The room starts on its first run after the reboot")
            self._line("Rebooting", state="rebooting")
            self._release()
            self._jobs._reboot_soon()
            return True
        self._line("Starting the room software")
        return self._restart_and_watch()

    def resume(self) -> None:
        """At the helper's start: a reset the helper's stop cut short (a power cut) is closed as cut off, saying to run it again; a
        factory reset that reached its reboot is done."""
        record = self.record()
        if record.get("state") == "rebooting":
            self._line("The room rebooted after the factory reset", state="done")
        elif record.get("state") in UNDER_WAY:
            self._line("The reset was cut off before it was finished: run it again", state="failed",
                       why="The reset was cut off before it was finished")
