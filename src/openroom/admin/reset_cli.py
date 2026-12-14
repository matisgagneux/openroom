"""
`openroom-reset`: bring a room back to a working state from a terminal, as root, for when the room page itself does not work (spec
2026-12-14 system reset, section 5).

    sudo /opt/openroom/venv/bin/openroom-reset --repair
    sudo /opt/openroom/venv/bin/openroom-reset --settings [--keep-keys] [--forget-pin] [--new-https]
    sudo /opt/openroom/venv/bin/openroom-reset --factory
    sudo /opt/openroom/venv/bin/openroom-reset --status

It says what the reset deletes and what it keeps, then asks: y for a repair or a settings reset, the word RESET typed for a factory reset.
`--yes` asks nothing (for scripts). The PIN is not asked: whoever is root on the room computer can read and delete its PIN file already.

The reset goes through the root helper when it answers (/run/openroom-admin.sock), so that it waits its turn with an update, a restart or a
Wi-Fi change, and the command follows its record until it ends. When the helper does not answer, the command does the same work itself
(openroom.admin.reset), after the same refusals: during a meeting, and while the helper's record says an update is under way.
"""

import argparse
import asyncio
import grp
import os
import pwd
import sys
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from openroom.admin.client import SOCKET_PATH, AdminClient, AdminError, AdminUnavailable
from openroom.admin.reset import CONFIRM_WORD, Options, what_goes, what_stays

POLL_S = 2.0
FOLLOW_LIMIT_S = 20 * 60        # a repair's apt-get can take a while; the restart's watch 2 minutes more
NOT_ROOT = "Run it as root: sudo /opt/openroom/venv/bin/openroom-reset"
EXIT_REFUSED, EXIT_FAILED, EXIT_USAGE = 1, 3, 2


def parse(argv: Optional[List[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="openroom-reset", description="Bring this room back to a working state: repair it, reset its settings, or reset it to "
                                           "factory settings (it starts on its first run).")
    level = parser.add_mutually_exclusive_group(required=True)
    level.add_argument("--repair", action="store_true", help="repair the package state and restart the room software (deletes nothing)")
    level.add_argument("--settings", action="store_true", help="put the room's settings back to the installer's own")
    level.add_argument("--factory", action="store_true", help="delete the room's settings, keys and data, and reboot into its first run")
    level.add_argument("--status", action="store_true", help="say how the last reset went, and nothing else")
    parser.add_argument("--keep-keys", action="store_true", help="with --settings: keep the keys and the Google sign-in")
    parser.add_argument("--forget-pin", action="store_true", help="with --settings: delete the Settings PIN as well")
    parser.add_argument("--new-https", action="store_true", help="with --settings: delete the room's HTTPS authority as well")
    parser.add_argument("--yes", action="store_true", help="ask nothing (for scripts)")
    args = parser.parse_args(argv)
    if not args.settings and (args.keep_keys or args.forget_pin or args.new_https):
        parser.error("--keep-keys, --forget-pin and --new-https go with --settings only")
    return args


def options_of(args: argparse.Namespace) -> Options:
    if args.repair:
        return Options("repair")
    if args.factory:
        return Options("factory")
    return Options("settings", keep_keys=args.keep_keys, keep_pin=not args.forget_pin, keep_https=not args.new_https)


def describe(options: Options, paths) -> List[str]:
    """What the prompt says: what goes, then what stays."""
    lines = []
    if options.level == "repair":
        lines.append("This runs dpkg --configure -a and apt-get -f install, checks that the room software starts, and restarts it "
                     "(the TV goes dark for a moment).")
    else:
        goes = what_goes(paths, options)
        lines.append("This stops the room software, writes its settings back to the installer's own (/etc/openroom/config.yaml), and "
                     f"deletes {len(goes)} {'file or folder' if len(goes) == 1 else 'files and folders'}:")
        lines += [f"  - {path}" for path in goes]
        if options.level == "factory":
            lines.append("Then it reboots, and the room starts on its first run.")
        else:
            lines.append("Then it starts the room software again.")
    lines.append("Kept:")
    lines += [f"  - {words}" for words in what_stays(options)]
    return lines


def confirmed(options: Options, ask: Callable[[str], str]) -> bool:
    if options.level == "factory":
        return ask(f"Type {CONFIRM_WORD} to reset this room to factory settings: ").strip() == CONFIRM_WORD
    return ask("Go on? [y/N] ").strip().lower() in ("y", "yes")


# --- the way through the helper


def call(client: AdminClient, job: str, **args: Any) -> Dict[str, Any]:
    return asyncio.run(client.call(job, **args))


def follow(client: AdminClient, out, sleep: Callable[[float], None] = time.sleep, monotonic: Callable[[], float] = time.monotonic,
           limit: float = FOLLOW_LIMIT_S) -> Dict[str, Any]:
    """Print the reset's lines as the helper writes them, until its record ends (or the helper goes away: a factory reset's reboot)."""
    shown = 0
    started = monotonic()
    record: Dict[str, Any] = {}
    while True:
        try:
            record = call(client, "reset_status")
        except (AdminUnavailable, AdminError):
            print("The helper went away (the room is restarting or rebooting): look again in a few minutes with --status", file=out)
            return record
        lines = record.get("lines") or []
        for line in lines[shown:]:
            print(line, file=out)
        shown = len(lines)
        if record.get("state") not in ("resetting",):
            return record
        if monotonic() - started >= limit:
            print("Still under way: look again with --status", file=out)
            return record
        sleep(POLL_S)


# --- the way without it


def room_owner(data_dir) -> Tuple[str, str]:
    """The room's user and group: the data folder's owner, as the installer made it."""
    info = os.stat(data_dir)
    return pwd.getpwuid(info.st_uid).pw_name, grp.getgrgid(info.st_gid).gr_name


def in_process(options: Options, out, jobs=None) -> Dict[str, Any]:
    """The reset done here, as root, with the helper's own code: refused during a meeting and while an update is under way."""
    from openroom.admin.jobs import Host, JobError, Jobs, Paths
    from openroom.admin.update import UNDER_WAY as UPDATE_UNDER_WAY_STATES
    if jobs is None:
        paths = Paths()
        owner, group = room_owner(paths.data_dir)
        jobs = Jobs(Host(paths=paths, owner=owner, group=group, background=lambda work: work()))
    update = jobs._read_state().get("update")
    if isinstance(update, dict) and update.get("state") in UPDATE_UNDER_WAY_STATES:
        raise JobError("An update is under way: wait for it to finish")
    jobs._reset.begin(options)
    jobs._reset.carry_out(options)
    record = jobs._reset.record()
    for line in record.get("lines") or []:
        print(line, file=out)
    return record


def main(argv: Optional[List[str]] = None, out=None, ask: Callable[[str], str] = input, client: Optional[AdminClient] = None,
         paths=None, jobs=None, euid: Callable[[], int] = os.geteuid) -> int:
    out = out or sys.stdout
    args = parse(argv)
    if euid() != 0:
        print(NOT_ROOT, file=sys.stderr)
        return EXIT_USAGE
    client = client or AdminClient(SOCKET_PATH, timeout=30.0)
    if args.status:
        try:
            record = call(client, "reset_status")
        except (AdminUnavailable, AdminError) as e:
            print(f"The helper does not answer ({e})", file=sys.stderr)
            return EXIT_FAILED
        for line in record.get("lines") or []:
            print(line, file=out)
        print(f"Last reset: {record.get('level', 'none')}, {record.get('state', 'none')}" + (f", {record['at']}" if record.get("at") else ""),
              file=out)
        return 0
    options = options_of(args)
    if paths is None:
        from openroom.admin.jobs import Paths
        paths = jobs._host.paths if jobs is not None else Paths()
    for line in describe(options, paths):
        print(line, file=out)
    if not args.yes:
        try:
            if not confirmed(options, ask):
                print("Nothing was changed.", file=out)
                return EXIT_REFUSED
        except EOFError:
            print("Nothing was changed (no answer: use --yes to ask nothing).", file=out)
            return EXIT_REFUSED
    from openroom.admin.jobs import JobError
    try:
        call(client, "reset", **options.to_json())
        through_helper = True
    except AdminError as e:
        if str(e) != "Unknown job":      # a helper from a release before resets: the reset is done here
            print(f"Refused: {e}", file=sys.stderr)
            return EXIT_REFUSED
        through_helper = False
    except AdminUnavailable:
        through_helper = False
    if not through_helper:
        print("The root helper does not answer: doing the reset here.", file=out)
        try:
            record = in_process(options, out, jobs)
        except JobError as e:
            print(f"Refused: {e}", file=sys.stderr)
            return EXIT_REFUSED
    else:
        record = follow(client, out)
    return EXIT_FAILED if record.get("state") == "failed" else 0


if __name__ == "__main__":
    sys.exit(main())
