"""What the reference says of updates from a mirror (spec 2026-12-07), held to the code: the file, the command and its options, the
installer's variables, the words the room shows, the door sign list's example (read by the room's own parser), and the sudo caveat."""
import json
import re
from pathlib import Path

from openroom.settings.apk import DOOR_SIGN_OFF, parse_manifest
from openroom.settings.update_source import NOT_ROOTS, SHOWN_PATH
from openroom.settings.updates import BEFORE_FEATURE

ROOT = Path(__file__).resolve().parents[3]
REFERENCE = (ROOT / "docs" / "reference.md").read_text(encoding="utf-8")
FLAT = " ".join(REFERENCE.split())
SECTION = REFERENCE[REFERENCE.index("### Updates from a mirror of your own"):REFERENCE.index("### Devices that check in")]
FLAT_SECTION = " ".join(SECTION.split())
INSTALL = (ROOT / "installer" / "install.sh").read_text(encoding="utf-8")
KIOSK_INSTALL = (ROOT / "installer" / "install-kiosk.sh").read_text(encoding="utf-8")
ADMIN = (ROOT / "src" / "openroom" / "admin" / "__main__.py").read_text(encoding="utf-8")
AGENT = (ROOT / "tools" / "kiosk_agent" / "openroom_kiosk_agent.py").read_text(encoding="utf-8")
SERVICE = (ROOT / "src" / "openroom" / "control" / "service.py").read_text(encoding="utf-8")
PAGE = (ROOT / "src" / "openroom" / "control" / "static" / "settings-software.js").read_text(encoding="utf-8")


def test_the_planned_sentences_are_there():
    for sentence in (
        "The source, branch and hold are set by root over SSH with `python -m openroom.admin --update-source`, kept in "
        "`/etc/openroom/update-source.json`; Settings shows them and cannot change them.",
        "OpenRoom runs as the user who ran the installer with `sudo`. On Raspberry Pi OS that user usually keeps passwordless `sudo`: then the "
        "room's user is root already, and the update source file protects nothing until the administrator removes that.",
        "**Switch back to** a release from before this change brings the room back to GitHub and `main`",
        "The table Pi takes any commit on its own branch of its own source; the hold is held by the TV Pi.",
        "With a hold, **Update all** leaves the door signs to `--door-sign`.",
        "a held tag that moves is offered again",
        "An agent from before this change says nothing, and is taken as GitHub and `main`.",
        "Commits are not signature-checked",
        "Mirrors that need a sign-in are not supported.",
        "Without it, a room on GitHub keeps `github` and a room on a mirror takes `none`.",
    ):
        assert sentence in FLAT_SECTION, sentence
    assert "(which it is)" not in FLAT


def test_the_file_the_command_and_its_options_are_the_codes():
    assert SHOWN_PATH == "/etc/openroom/update-source.json"
    for option in re.findall(r"(--[a-z-]+)", SECTION):
        if option.startswith("--filter"):
            continue
        assert f'"{option}"' in ADMIN or option in ("--bare",), option
    assert "--update-source show" in SECTION and "--update-source github" in SECTION
    for variable in ("OPENROOM_UPDATE_SOURCE", "OPENROOM_UPDATE_BRANCH", "OPENROOM_UPDATE_HOLD", "OPENROOM_UPDATE_DOOR_SIGN",
                     "OPENROOM_UPDATE_BROWSER_DOWNLOAD_HOST"):
        assert variable in SECTION and f'{variable}="${{{variable}:-}}"' in INSTALL, variable
    for variable in ("KIOSK_REPO_URL", "KIOSK_BRANCH"):
        assert variable in SECTION and variable in KIOSK_INSTALL, variable


def test_the_words_are_the_rooms():
    for words in (BEFORE_FEATURE, NOT_ROOTS, DOOR_SIGN_OFF, "Can't check for updates right now"):
        assert words in FLAT_SECTION, words
    assert "This touch Pi's update source is not an https:// address: run install-kiosk.sh on it once more" in AGENT
    assert "This touch Pi's update source is not an https:// address: run install-kiosk.sh on it once more" in FLAT_SECTION
    assert "run install-kiosk.sh on it with KIOSK_REPO_URL\")" in SERVICE
    assert '"Updates from " + source.where + ", " + source.branch' in PAGE and "(set over SSH)" in PAGE
    assert '"Held at " + name' in PAGE and '"Move to " + card.held.name' in PAGE and '" (updates from GitHub)"' in PAGE


def test_the_door_signs_default_is_the_codes():
    from openroom.settings.update_source import UpdateSource
    assert UpdateSource().door_sign_mode == "github"
    assert UpdateSource(source="https://git.example.org/it/openroom.git").door_sign_mode == "none"


def test_the_door_sign_lists_example_is_read_by_the_room():
    example = SECTION[SECTION.index("```json") + len("```json"):]
    example = json.loads(example[:example.index("```")].replace("<64 hex>", "a" * 64))
    releases = parse_manifest(example, "https://git.example.org/it/door-sign/door-sign.json")
    assert releases[0]["version_code"] == 12 and releases[0]["url"] == "https://git.example.org/it/door-sign/door-sign-12.apk"


def test_what_an_update_still_reaches_is_said():
    for words in ("`/etc/pip.conf`", "`index-url`", "`cert = /etc/ssl/certs/ca-certificates.crt`", "`PLAYWRIGHT_DOWNLOAD_HOST`"):
        assert words in SECTION, words
    update = (ROOT / "src" / "openroom" / "admin" / "update.py").read_text(encoding="utf-8")
    assert "PLAYWRIGHT_DOWNLOAD_HOST" in update and "/etc/ssl/certs/ca-certificates.crt" in update
    assert "| Updates from a mirror of your own, and a version held | Tested against a stand-in HTTPS git server and Forgejo in a container." in FLAT
