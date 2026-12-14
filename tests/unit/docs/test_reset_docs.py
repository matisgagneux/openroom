"""What the reference says of resetting a room (spec 2026-12-14 system reset), held to the code: the levels and what each deletes and
keeps, the command line's options, the numbers of the crash-loop watch, the routes, the helper's jobs and the menu's new page."""

import re
from pathlib import Path

from openroom.admin import reset, reset_cli, safe_mode
from openroom.admin.jobs import Jobs
from openroom.settings.credentials import KINDS

ROOT = Path(__file__).resolve().parents[3]
REFERENCE = (ROOT / "docs" / "reference.md").read_text(encoding="utf-8")
FLAT = " ".join(REFERENCE.split())
SECTION = " ".join(REFERENCE[REFERENCE.index("### Reset a room"):REFERENCE.index("### Devices that check in")].split())
SPEC = " ".join((ROOT / "docs" / "superpowers" / "specs" / "2026-12-14-system-reset-design.md").read_text(encoding="utf-8").split())
SERVICE = (ROOT / "src" / "openroom" / "control" / "service.py").read_text(encoding="utf-8")
INSTALL = (ROOT / "installer" / "install.sh").read_text(encoding="utf-8")
STATIC = ROOT / "src" / "openroom" / "control" / "static"


def test_the_section_says_it_is_tested_against_stand_ins_only():
    for sentence in (
        "**It is tested against stand-ins only: no reset has been run on a Raspberry Pi, on real PC hardware or in a real room.**",
        "**Tested against stand-ins for systemd only: no room has been seen in such a loop.**",
    ):
        assert sentence in SECTION, sentence
    assert "| Resetting a room (repair, settings, factory), `openroom-reset`, and the root helper's watch" in FLAT
    assert "Never run on a Raspberry Pi, on real PC hardware or in a real room, and no room has been seen in a restart loop." in FLAT


def test_the_levels_are_the_codes_and_their_commands_are_the_ones_named():
    assert reset.LEVELS == ("repair", "settings", "factory")
    for words, command in reset.REPAIR_STEPS:
        named = " ".join(command[2:4])
        assert f"`{named}" in SECTION, named
    assert "Runs `dpkg --configure -a` and `apt-get -f install`" in SECTION
    assert "watches it come back for 2 minutes as **Restart now** does" in SECTION


def test_what_each_level_deletes_is_named_in_the_reference():
    for name in reset.KEY_FILES:
        assert name in FLAT, name                          # in the table of the room's files
    assert set(reset.KEY_FILES) == {kind.file_name for kind in KINDS.values()}
    for needle in (f"`{reset.ROOM_PAGE_CHOICES}`", f"`{reset.PIN_FILE}`", f"the `{reset.HTTPS_FOLDER}/` folder",
                   f"`/var/lib/openroom/{reset.GOOGLE_PROFILE}/`", "`config.yaml.1` to `.5` and `config.yaml.good`",
                   "everything in `/var/lib/openroom`", f"`/var/lib/openroom/{reset.FIRST_RUN}`",
                   "A link there is removed as a link; what it points to is not touched.",
                   "NetworkManager and its Wi-Fi are not touched", "`/etc/openroom/update-source.json`", "`/var/lib/openroom-admin`"):
        assert needle in SECTION, needle
    assert reset.REACHED_AT == ("host", "port", "https_port")
    assert "(`control.host`, `port` and `https_port`)" in SECTION


def test_the_page_and_the_command_line_are_as_the_reference_says():
    assert reset.CONFIRM_WORD == "RESET" and "the word `RESET` typed" in SECTION
    assert "**Keep the keys** (off), **Keep the PIN** (on) and **Keep the HTTPS authority** (on)" in SECTION
    help_text = reset_cli.parse.__code__.co_consts
    for flag in ("--repair", "--settings", "--keep-keys", "--forget-pin", "--new-https", "--factory", "--status", "--yes"):
        assert flag in SECTION, flag
        assert flag in help_text, flag
    assert "`sudo /opt/openroom/venv/bin/openroom-reset --repair`" in SECTION
    assert 'openroom-reset = "openroom.admin.reset_cli:main"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    for route in ('add_get("/api/settings/reset"', 'add_post("/api/settings/reset"', 'add_post("/api/settings/safe-mode/dismiss"'):
        assert route in SERVICE, route
    assert "`GET /api/settings/reset` and `POST /api/settings/reset`" in SECTION


def test_the_crash_loop_watchs_numbers_are_the_codes_and_the_units():
    assert safe_mode.CRASH_LIMIT == 5 and "has restarted it 5 times since it last answered" in SECTION
    assert safe_mode.CHECK_EVERY_S == 30 and "looks every 30 seconds" in SECTION
    assert "Restart=always\nRestartSec=10" in INSTALL and "10 seconds after it stops, for ever" in SECTION
    assert str(safe_mode.DISPLAY) in INSTALL                           # openroom.service's ExecStartPre waits for that socket
    assert safe_mode.NOTICE_FILE == "recovery-notice.json" and "`/var/lib/openroom/recovery-notice.json`" in FLAT
    assert safe_mode.decide(5, [], True, True) == "config" and safe_mode.decide(5, ["config"], True, True) == "release"
    tv = (STATIC / "tv.js").read_text(encoding="utf-8")
    for words in ("The room kept stopping as it started: it went back to the settings it last started with.",
                  "If it happens again: Options, Settings, Reset on the table screen."):
        assert words in tv and words in SECTION, words


def test_the_helpers_new_jobs_are_on_its_list_and_in_the_reference():
    table = Jobs().table
    for name in ("reset", "reset_status", "safe_mode_status"):
        assert name in table and f"`{name}`" in FLAT, name


def test_reset_is_the_fourteenth_page_between_software_and_security():
    menu = re.findall(r'\{ key: "[a-z]+", label: "([^"]+)"', (STATIC / "settings.js").read_text(encoding="utf-8"))
    assert menu[-3:] == ["Software", "Reset", "Security"] and len(menu) == 14
    assert "**Settings**, then **Reset**, the fourteenth page, between **Software** and **Security**" in SPEC
    assert '<script src="/static/settings-reset.js"></script>' in (STATIC / "index.html").read_text(encoding="utf-8")
