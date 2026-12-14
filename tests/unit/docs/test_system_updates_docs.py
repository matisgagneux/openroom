"""What the reference says of the system updates (spec 2026-12-14 automatic system updates), held to the code: the helper's jobs and
commands, the window and its defaults, the numbers, the words the screens and the helper say, that the installer is unchanged, and that
it is said to be tested against stand-ins only."""
import re
from pathlib import Path

from openroom.admin import system
from openroom.admin.jobs import SYSTEM_UNDER_WAY, Jobs
from openroom.control import system_updates
from openroom.core.config import SystemUpdatesConfig
from openroom.settings.schema import BY_PATH, GROUPS

ROOT = Path(__file__).resolve().parents[3]
REFERENCE = (ROOT / "docs" / "reference.md").read_text(encoding="utf-8")
FLAT = " ".join(REFERENCE.split())
SECTION = REFERENCE[REFERENCE.index("### System updates"):REFERENCE.index("### Updates from a mirror of your own")]
FLAT_SECTION = " ".join(SECTION.split())
SPEC = (ROOT / "docs" / "superpowers" / "specs" / "2026-12-14-automatic-system-updates-design.md").read_text(encoding="utf-8")
STATIC = ROOT / "src" / "openroom" / "control" / "static"
INSTALL = (ROOT / "installer" / "install.sh").read_text(encoding="utf-8")
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")


def test_the_section_says_it_is_tested_against_stand_ins_only():
    assert ("**This is tested against stand-ins for apt and dpkg only: it has never run on a real room computer, a Raspberry Pi or a "
            "PC.**") in FLAT_SECTION
    assert ("| System updates of the room computer's packages, the bar and the restart after them | Tested against stand-ins for apt and "
            "dpkg. Never on a real room computer, a Raspberry Pi or a PC. | [System updates](#system-updates) |") in REFERENCE
    assert "Verified against stand-ins for apt and dpkg, never on a real room computer." in GROUPS["system_updates"][1]
    assert "built, and tested against stand-ins for apt and dpkg only" in SPEC


def test_the_helpers_jobs_and_commands_are_the_codes():
    for job in ("system_status", "system_check", "system_upgrade"):
        assert job in Jobs().table and f"`{job}`" in FLAT_SECTION + FLAT
    assert "`apt-get update`" in FLAT_SECTION and system.LISTS[-1] == "update"
    assert "`apt-get --simulate --with-new-pkgs upgrade`" in FLAT_SECTION and system.SIMULATE[2:] == ["--simulate", "--with-new-pkgs", "upgrade"]
    assert "`apt-get -y upgrade --with-new-pkgs`" in FLAT_SECTION and "-y" in system.UPGRADE and system.UPGRADE[-2:] == ["--with-new-pkgs", "upgrade"]
    assert "`dpkg --configure -a`" in FLAT_SECTION and system.REPAIR[-2:] == ["--configure", "-a"]
    assert "`DEBIAN_FRONTEND=noninteractive`" in FLAT_SECTION and system.APT_ENV["DEBIAN_FRONTEND"] == "noninteractive"
    assert "(`--force-confdef --force-confold`)" in FLAT_SECTION
    assert "apt waits up to 10 minutes" in FLAT_SECTION and system.LOCK_WAIT_S == 600
    assert "`APT::Status-Fd`" in FLAT_SECTION and "`dlstatus`" in FLAT_SECTION and "`pmstatus`" in FLAT_SECTION
    assert "the lists to 10 %, the download to 40 %, the install to 100 %" in FLAT_SECTION
    assert system.RANGES["upgrade"]["lists"][1] == 10 and system.RANGES["upgrade"]["download"][1] == 40
    assert "`/run/reboot-required`" in FLAT_SECTION and Jobs()._host.paths.reboot_flag.as_posix() == "/run/reboot-required"


def test_the_window_the_defaults_and_the_numbers_are_the_codes():
    defaults = SystemUpdatesConfig()
    assert (defaults.enabled, defaults.window_start, defaults.window_end, defaults.booking_margin_minutes, defaults.reboot) == (
        True, "02:00", "05:00", 60, True)
    assert "(**Updates from** 02:00, **Updates until** 05:00 by default" in FLAT_SECTION
    assert "within **No update this close to a booking (minutes)**, 60 by default" in FLAT_SECTION
    for path, label in (("system_updates.enabled", "Update the system by itself"), ("system_updates.window_start", "Updates from"),
                        ("system_updates.window_end", "Updates until"),
                        ("system_updates.booking_margin_minutes", "No update this close to a booking (minutes)"),
                        ("system_updates.reboot", "Restart when an update needs it")):
        assert BY_PATH[path].label == label and f"**{label}**" in FLAT_SECTION + FLAT, path
    assert "no upgrade began in the last 12 hours" in FLAT_SECTION and system_updates.AUTO_EVERY_S == 12 * 3600
    assert "announced on the TV and the table 2 minutes before" in FLAT_SECTION and system_updates.ANNOUNCE_S == 120
    assert "asked for again after 30 minutes" in FLAT_SECTION and system_updates.REBOOT_AGAIN_S == 30 * 60
    assert "The room looks every minute." in FLAT_SECTION and system_updates.LOOK_S == 60
    assert ("| `system_updates` | `enabled`, `window_start`, `window_end`, `booking_margin_minutes`, `reboot` |") in REFERENCE


def test_the_words_are_the_rooms():
    assert f'("{SYSTEM_UNDER_WAY}")' in FLAT_SECTION
    assert ('("The room restarts in a moment to finish a system update")' in FLAT_SECTION
            and 'T("system.restarting", "The room restarts in a moment to finish a system update")' in (STATIC / "system-update.js").read_text())
    assert '"Updating the system… 42 %"' in FLAT_SECTION
    assert 'T("system.updating", "Updating the system… {percent} %"' in (STATIC / "system-update.js").read_text()
    assert 'T("system.updating", "Updating the system… {percent} %"' in (STATIC / "tv.js").read_text()
    cut = "The system update was cut short (the computer or the helper stopped): the next one finishes it first"
    assert f'("{cut}")' in FLAT_SECTION and cut in (ROOT / "src" / "openroom" / "admin" / "system.py").read_text()
    for card in ("Check now", "Update now"):
        assert f"**{card}**" in FLAT_SECTION and f'"{card}"' in (STATIC / "settings-system.js").read_text()


def test_the_routes_are_the_services():
    service = (ROOT / "src" / "openroom" / "control" / "service.py").read_text(encoding="utf-8")
    for route in ("/api/settings/system", "/api/settings/system/check", "/api/settings/system/update"):
        assert f'"{route}"' in service and f" {route}`" in SPEC, route
    assert "`system_update`" in FLAT_SECTION


def test_the_installer_is_unchanged_and_ci_refuses_apt_and_dpkg():
    assert "The installer is unchanged on a Raspberry Pi and on a PC: the root helper already runs as root." in FLAT_SECTION
    for word in ("apt-get upgrade", "openroom-system", "system_upgrade"):
        assert word not in INSTALL, word
    refused = re.search(r"for command in ([a-z -]+); do", CI).group(1).split()
    assert {"apt-get", "apt", "dpkg", "systemctl", "reboot", "sudo"} <= set(refused)
    assert "docs/superpowers/specs/2026-12-14-automatic-system-updates-design.md" in REFERENCE
