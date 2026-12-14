"""`openroom-reset` (spec 2026-12-14 system reset, section 5): its arguments and refusals, what it says before it acts, its questions, the
way through the root helper and the way without it. The helper's client and the machine are stand-ins; refusing stand-ins are first on
PATH (tests/unit/admin/refusing.py), and the one run of the command as a process is as a user who is not root, which it refuses."""

import io
import os
import subprocess
import sys
from pathlib import Path

import pytest

from openroom.admin.client import AdminError, AdminUnavailable
from openroom.admin.reset_cli import EXIT_FAILED, EXIT_REFUSED, EXIT_USAGE, NOT_ROOT, main, options_of, parse
from openroom.admin.reset import Options
from tests.unit.admin.refusing import refusing_path  # noqa: F401  (an autouse fixture)
from tests.unit.admin.test_reset import machine, room  # noqa: F401  (room is a fixture)

ROOT = Path(__file__).resolve().parents[3]


class Client:
    """The helper's client: `answers` maps a job to its answer (a dict, a list of dicts in turn, or an exception to raise)."""

    def __init__(self, answers):
        self.answers = answers
        self.calls = []

    async def call(self, job, **args):
        self.calls.append((job, args))
        answer = self.answers.get(job, AdminUnavailable("Not available on this device"))
        if isinstance(answer, list):
            answer = answer.pop(0) if len(answer) > 1 else answer[0]
        if isinstance(answer, Exception):
            raise answer
        return {"ok": True, **answer}


def run(argv, client=None, typed="", jobs=None, paths=None, root=True):
    out = io.StringIO()
    answers = iter(typed.splitlines() or [""])
    asked = []

    def ask(prompt):
        asked.append(prompt)
        try:
            return next(answers)
        except StopIteration:
            raise EOFError
    code = main(argv, out=out, ask=ask, client=client or Client({}), jobs=jobs, paths=paths, euid=lambda: 0 if root else 1000)
    return code, out.getvalue(), asked


# --- the arguments


def test_one_level_and_only_one_is_asked_for():
    for argv in ([], ["--repair", "--factory"], ["--settings", "--status"], ["--factory", "--keep-keys"], ["--repair", "--forget-pin"],
                 ["--everything"]):
        with pytest.raises(SystemExit) as stopped:
            parse(argv)
        assert stopped.value.code == 2, argv
    assert options_of(parse(["--repair"])) == Options("repair")
    assert options_of(parse(["--factory", "--yes"])) == Options("factory")
    assert options_of(parse(["--settings"])) == Options("settings", keep_keys=False, keep_pin=True, keep_https=True)
    assert options_of(parse(["--settings", "--keep-keys", "--forget-pin", "--new-https"])) == Options("settings", True, False, False)


def test_it_is_refused_to_anyone_but_root(room):
    client = Client({})
    code, out, asked = run(["--factory", "--yes"], client=client, paths=room, root=False)
    assert code == EXIT_USAGE and client.calls == [] and asked == []
    assert (room.data_dir / "settings-pin.json").exists()


def test_as_a_process_it_says_how_it_is_used_and_refuses_a_user_who_is_not_root():
    if os.geteuid() == 0:
        pytest.skip("the tests run as root here: the refusal of a user who is not root is shown in-process above")
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    shown = subprocess.run([sys.executable, "-m", "openroom.admin.reset_cli", "--help"], capture_output=True, text=True, env=env, timeout=60)
    assert shown.returncode == 0 and "--factory" in shown.stdout and "--keep-keys" in shown.stdout
    refused = subprocess.run([sys.executable, "-m", "openroom.admin.reset_cli", "--factory", "--yes"], capture_output=True, text=True,
                             env=env, timeout=60)
    assert refused.returncode == EXIT_USAGE and NOT_ROOT in refused.stderr


def test_the_command_is_installed_with_the_room_software():
    assert 'openroom-reset = "openroom.admin.reset_cli:main"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


# --- what it says, and what it asks


def test_a_factory_reset_lists_what_goes_and_what_stays_and_asks_for_the_word(room):
    client = Client({})
    code, out, asked = run(["--factory"], client=client, typed="reset", paths=room)
    assert code == EXIT_REFUSED and "Nothing was changed." in out
    assert asked == ["Type RESET to reset this room to factory settings: "]
    assert str(room.data_dir / "settings-pin.json") in out and str(room.config_dir / "zoom-credentials.json") in out
    assert "the network connection (Wi-Fi and Ethernet are not touched)" in out and "Then it reboots" in out
    assert client.calls == [] and (room.data_dir / "settings-pin.json").exists()


def test_a_settings_reset_asks_yes_or_no_and_no_answer_is_no(room):
    code, out, asked = run(["--settings"], typed="n", paths=room)
    assert code == EXIT_REFUSED and asked == ["Go on? [y/N] "] and "the Settings PIN" in out
    code, out, _ = run(["--settings"], typed="", paths=room)   # the end of the input (a script without --yes)
    assert code == EXIT_REFUSED and "Nothing was changed" in out


# --- through the helper


def test_through_the_helper_it_asks_for_the_reset_and_follows_its_lines(room):
    client = Client({"reset": {"resetting": True},
                     "reset_status": [{"state": "resetting", "lines": ["Stopping the room software"]},
                                      {"state": "done", "lines": ["Stopping the room software", "The room answers again"]}]})
    code, out, asked = run(["--settings", "--keep-keys", "--yes"], client=client, paths=room)
    assert code == 0 and asked == []
    assert client.calls[0] == ("reset", {"level": "settings", "keep_keys": True, "keep_pin": True, "keep_https": True})
    assert out.count("Stopping the room software") == 1 and "The room answers again" in out
    assert (room.data_dir / "settings-pin.json").exists()                     # the helper (a stand-in here) does the work, not the command


def test_the_helpers_refusal_is_said_and_nothing_is_done(room, capsys):
    client = Client({"reset": AdminError("Leave the meeting first")})
    code, out, _ = run(["--factory", "--yes"], client=client, paths=room)
    assert code == EXIT_REFUSED and "Refused: Leave the meeting first" in capsys.readouterr().err
    assert (room.data_dir / "settings-pin.json").exists()


def test_a_failed_reset_ends_with_its_own_code(room):
    client = Client({"reset": {"resetting": True}, "reset_status": {"state": "failed", "lines": ["dpkg failed"]}})
    assert run(["--repair", "--yes"], client=client, paths=room)[0] == EXIT_FAILED


def test_status_says_how_the_last_reset_went(room):
    client = Client({"reset_status": {"state": "done", "level": "settings", "at": "2026-12-14T10:00:00+01:00", "lines": ["The room answers again"]}})
    code, out, _ = run(["--status"], client=client, paths=room)
    assert code == 0 and "Last reset: settings, done, 2026-12-14T10:00:00+01:00" in out


# --- without the helper


def test_without_the_helper_it_does_the_reset_itself(room):
    m = machine(room)
    code, out, _ = run(["--factory", "--yes"], jobs=m.jobs, paths=room)
    assert code == 0 and "The root helper does not answer: doing the reset here." in out
    assert sorted(p.name for p in room.data_dir.iterdir()) == ["first-run"]
    assert m.runner.systemctl() == [["systemctl", "stop", "openroom"], ["systemctl", "reboot"]]


def test_a_helper_from_before_resets_is_passed_by(room):
    m = machine(room)
    code, out, _ = run(["--repair", "--yes"], client=Client({"reset": AdminError("Unknown job")}), jobs=m.jobs, paths=room)
    assert code == 0 and m.runner.calls[0][2:4] == ["dpkg", "--configure"]


def test_without_the_helper_it_still_refuses_during_a_meeting_and_an_update(room, capsys):
    m = machine(room)
    m.busy = True
    assert run(["--factory", "--yes"], jobs=m.jobs, paths=room)[0] == EXIT_REFUSED
    assert "Leave the meeting first" in capsys.readouterr().err
    m.busy = False
    m.jobs._update_state(update={"state": "building", "commit": "b" * 40})
    assert run(["--factory", "--yes"], jobs=m.jobs, paths=room)[0] == EXIT_REFUSED
    assert "An update is under way" in capsys.readouterr().err
    assert m.runner.calls == [] and (room.data_dir / "settings-pin.json").exists()
