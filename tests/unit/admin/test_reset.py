"""The room's resets (spec 2026-12-14 system reset) against a fake machine: a temporary folder stands in for /etc/openroom,
/var/lib/openroom, /var/lib/openroom-admin and /opt/openroom, a fake runner for systemctl, dpkg and apt-get, a fake probe for
GET /api/status and a fake room for GET /api/devices/busy. Refusing stand-ins are first on PATH as well (tests/unit/admin/refusing.py):
nothing here may stop, restart or reboot the machine the tests run on, nor delete outside the temporary folder."""

import os
import re
from pathlib import Path

import pytest
import yaml

from openroom.admin.jobs import UPDATE_UNDER_WAY, JobError, check_config_yaml
from openroom.admin.reset import (CONFIRM_WORD, KEY_FILES, LEAVE_FIRST, RESET_UNDER_WAY, RESTARTING, Options, default_config,
                                  machine_name, options_from, remove, reset_config, what_goes, what_stays)
from openroom.core.config import Config
from openroom.settings.credentials import KINDS
from tests.unit.admin.refusing import refusing_path  # noqa: F401  (an autouse fixture)
from tests.unit.admin.test_update import A, P, Machine, Probe, link, release, write_state

ROOT = Path(__file__).resolve().parents[3]
CUSTOM = """room:
  name: Board room
  location: Floor 3
  company: Example Inc
  language: fr
meeting:
  platforms: [zoom, google_meet, jitsi]
  jitsi_domains: [meet.example.org]
  display_name: The board room
  google_profile_dir: /var/lib/openroom/meet-profile
  zoom_credentials_path: /etc/openroom/zoom-credentials.json
calendar:
  providers: [google]
  google_calendar_id: c_1885@resource.calendar.google.com
  google_credentials_path: /etc/openroom/google-service-account.json
control:
  port: 8099
  https_port: 8444
  screensaver: bounce
dashboard:
  enabled: true
  url: https://dashboard.example.org
"""


@pytest.fixture
def room(tmp_path):
    """A room that has been used: a config of its own, its older versions, every key, and the data folder's files."""
    from openroom.admin.jobs import Paths
    paths = Paths(config_dir=tmp_path / "etc", data_dir=tmp_path / "var", media_root=tmp_path / "media", install_dir=tmp_path / "opt")
    for folder in (paths.config_dir, paths.data_dir, paths.media_root, paths.install_dir):
        folder.mkdir()
    etc, var = paths.config_dir, paths.data_dir
    (etc / "config.yaml").write_text(CUSTOM)
    for name in ("config.yaml.1", "config.yaml.2", "config.yaml.good"):
        (etc / name).write_text(CUSTOM)
    for name in KEY_FILES:
        (etc / name).write_text("{}")
    (etc / "update-source.json").write_text('{"source": "https://git.example.org/it/openroom.git"}')
    (etc / "notes-by-hand.txt").write_text("a file the room does not know")
    for name in ("control-settings.json", "settings-pin.json", "tv-settings.json", "tv-0123abcd-key", "tv-client-key", "devices.json",
                 "dashboard-state.json", "bookings.json", "calendar-cache.json", "laptop.json", "element-call-sign-out.json"):
        (var / name).write_text("{}")
    for name in ("https/authority.pem", "https/authority-key.pem", "meet-profile/Default/Cookies", "notes/abc", "sign-pictures/own-1.jpg",
                 "door-sign/app.apk", "microsoft/bookings.json", "teams-library/2.0.0/sdk.bundle.js"):
        (var / name).parent.mkdir(parents=True, exist_ok=True)
        (var / name).write_text("x")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "precious.txt").write_text("not the room's")
    os.symlink(outside, var / "a-link-out")          # a link in the data folder: removed as a link, never followed
    release(paths, A)
    release(paths, P)
    link(paths, A)
    write_state(paths, {"previous_release": P})
    return paths


def machine(paths, **more):
    m = Machine(paths, **more)
    m.jobs._reset._hostname = lambda: "board-room-pc.example.org"
    return m


def names(folder):
    return sorted(str(p.relative_to(folder)) for p in Path(folder).rglob("*")) if Path(folder).exists() else []


def top(folder):
    return sorted(p.name for p in Path(folder).iterdir())


# --- what is asked


def test_the_levels_and_their_options_are_checked():
    assert options_from({"level": "repair"}) == Options("repair")
    assert options_from({"level": "settings", "keep_keys": True}) == Options("settings", keep_keys=True, keep_pin=True, keep_https=True)
    assert options_from({"level": "factory"}) == Options("factory")
    for args, words in (({"level": "everything"}, "repair, settings or factory"), ({}, "repair, settings or factory"),
                        ({"level": "settings", "keep_pin": "yes"}, "true or false"),
                        ({"level": "factory", "keep_keys": True}, "settings reset only"),
                        ({"level": "repair", "keep_https": False}, "settings reset only")):
        with pytest.raises(JobError, match=words):
            options_from(args)


def test_the_job_takes_nothing_else(room):
    m = machine(room)
    with pytest.raises(JobError, match="does not take"):
        m.job("reset", level="repair", path="/")
    assert m.runner.calls == []


# --- the config a reset writes


def test_the_default_config_is_the_installers_and_the_room_starts_with_it():
    config = default_config("Lab")
    assert Config.from_dict(config).room.name == "Lab"
    check_config_yaml(yaml.safe_dump(config))
    installer = (ROOT / "installer" / "install.sh").read_text(encoding="utf-8")
    written = installer[installer.index("# OpenRoom room configuration (openroom), as the installer writes it"):installer.index('} > "$CONFIG_DIR/config.yaml"')]
    written = re.sub(r"^\s*#.*\n", "", written, flags=re.M)
    for line in ("google_profile_dir: /var/lib/openroom/meet-profile", "providers: []", "    - zoom\n    - google_meet",
                 'host: "0.0.0.0"', "port: 8080", "enabled: false", "ask_everything: false", '"others may see your video differently"',
                 'reactions: ["Thumbs Up", "Clap", "Heart", "Joy", "Open Mouth", "Tada"]'):
        assert line in written, line
    assert config["meeting"]["google_profile_dir"] == "/var/lib/openroom/meet-profile"
    assert config["meeting"]["platforms"] == ["zoom", "google_meet"] and config["calendar"]["providers"] == []
    assert config["dashboard"]["enabled"] is False and config["control"] == {"enabled": True, "host": "0.0.0.0", "port": 8080}
    assert len(config["meeting"]["dialogs"]["acknowledge"]) == installer.count('      - "', installer.index("acknowledge:"),
                                                                                 installer.index("ask_everything: false"))


def test_a_room_nobody_named_is_named_after_the_machine_as_the_installer_names_it():
    assert machine_name("board-room-pc.example.org") == "board-room-pc"
    assert machine_name("") == "Conference Room" and machine_name("x" * 81) == "Conference Room"
    assert machine_name("bad\x01name") == "Conference Room"


def test_a_settings_reset_keeps_the_name_the_language_and_where_the_page_is():
    current = yaml.safe_load(CUSTOM)
    config = reset_config(current, Options("settings"), "pc")
    assert config["room"] == {"name": "Board room", "location": "", "company": "", "language": "fr"}
    assert config["control"] == {"enabled": True, "host": "0.0.0.0", "port": 8099, "https_port": 8444}
    assert config["meeting"]["platforms"] == ["zoom", "google_meet"] and "jitsi_domains" not in config["meeting"]
    assert "zoom_credentials_path" not in config["meeting"] and "google_credentials_path" not in config["calendar"]
    assert config["calendar"]["providers"] == [] and config["dashboard"]["enabled"] is False
    check_config_yaml(yaml.safe_dump(config), current)


def test_a_settings_reset_that_keeps_the_keys_keeps_the_lines_that_name_them():
    current = yaml.safe_load(CUSTOM)
    config = reset_config(current, Options("settings", keep_keys=True), "pc")
    assert config["meeting"]["zoom_credentials_path"] == "/etc/openroom/zoom-credentials.json"
    assert config["calendar"]["google_credentials_path"] == "/etc/openroom/google-service-account.json"
    assert config["calendar"]["providers"] == [] and "google_calendar_id" not in config["calendar"]   # the key stays; the choice goes
    assert {kind.setting for kind in KINDS.values()} >= {"meeting.zoom_credentials_path", "calendar.google_credentials_path"}


def test_a_factory_reset_names_the_room_after_the_machine_and_keeps_only_where_the_page_is():
    config = reset_config(yaml.safe_load(CUSTOM), Options("factory"), "board-room-pc.example.org")
    assert config["room"] == {"name": "board-room-pc", "location": "", "company": ""}
    assert config["control"]["port"] == 8099 and config["control"]["https_port"] == 8444
    assert "zoom_credentials_path" not in config["meeting"]
    assert reset_config(None, Options("factory"), "")["room"]["name"] == "Conference Room"   # no config to read


# --- what each level deletes and keeps


def test_a_settings_reset_deletes_the_page_choices_and_the_keys_and_keeps_the_rest(room):
    m = machine(room)
    etc_before, var_before = names(room.config_dir), names(room.data_dir)
    assert m.job("reset", level="settings") == {"resetting": True, "level": "settings", "keep_keys": False, "keep_pin": True,
                                                "keep_https": True}
    etc, var = room.config_dir, room.data_dir
    gone_etc = sorted(set(etc_before) - set(names(etc)))
    gone_var = sorted(set(var_before) - set(names(var)))
    assert gone_etc == sorted(KEY_FILES)
    assert gone_var == ["control-settings.json", "meet-profile", "meet-profile/Default", "meet-profile/Default/Cookies"]
    for kept in ("settings-pin.json", "https/authority.pem", "tv-settings.json", "tv-0123abcd-key", "devices.json", "dashboard-state.json",
                 "bookings.json", "notes/abc", "sign-pictures/own-1.jpg", "teams-library/2.0.0/sdk.bundle.js", "a-link-out"):
        assert (var / kept).exists() or (var / kept).is_symlink(), kept
    assert (etc / "update-source.json").exists() and (etc / "notes-by-hand.txt").exists()
    assert (etc / "config.yaml.1").read_text() == CUSTOM                            # the config before, kept as any save keeps it
    config = yaml.safe_load((etc / "config.yaml").read_text())
    assert config["room"]["name"] == "Board room" and config["control"]["port"] == 8099
    assert m.runner.systemctl()[:2] == [["systemctl", "stop", "openroom"], ["systemctl", "restart", "openroom"]]
    assert ["systemctl", "reboot"] not in m.runner.calls
    record = m.job("reset_status")
    assert record["state"] == "done" and record["level"] == "settings"
    assert sorted(record["deleted"]) == sorted(str(p) for p in [*(etc / n for n in KEY_FILES), var / "control-settings.json",
                                                                 var / "meet-profile"])
    assert "the Settings PIN" in record["kept"] and record["lines"][-1] == "The room answers again"
    assert (etc / "config.yaml.good").read_text() == (etc / "config.yaml").read_text()   # the room started with it: the one an undo puts back
    assert (room.data_dir.parent / "outside" / "precious.txt").exists()


def test_a_settings_reset_can_keep_the_keys_and_forget_the_pin_and_the_authority(room):
    m = machine(room)
    m.job("reset", level="settings", keep_keys=True, keep_pin=False, keep_https=False)
    var = room.data_dir
    assert all((room.config_dir / name).exists() for name in KEY_FILES)
    assert (var / "meet-profile" / "Default" / "Cookies").exists()
    assert not (var / "settings-pin.json").exists() and not (var / "https").exists() and not (var / "control-settings.json").exists()
    config = yaml.safe_load(room.config.read_text())
    assert config["meeting"]["zoom_credentials_path"] == "/etc/openroom/zoom-credentials.json"


def test_a_factory_reset_wipes_the_data_and_keys_keeps_the_software_and_reboots_into_the_first_run(room):
    m = machine(room)
    m.job("reset", level="factory")
    etc, var = room.config_dir, room.data_dir
    assert top(etc) == ["config.yaml", "config.yaml.good", "notes-by-hand.txt", "update-source.json"]
    assert top(var) == ["first-run"] and (var / "first-run").read_bytes() == b""
    assert oct((var / "first-run").stat().st_mode & 0o777) == "0o644"
    assert (room.data_dir.parent / "outside" / "precious.txt").exists()           # the link was removed, not followed
    config = yaml.safe_load(room.config.read_text())
    assert config["room"]["name"] == "board-room-pc" and config["control"]["port"] == 8099
    assert config["dashboard"]["enabled"] is False and "zoom_credentials_path" not in config["meeting"]
    assert room.good_config.read_text() == room.config.read_text()
    assert oct(room.config.stat().st_mode & 0o777) == "0o640"
    assert os.readlink(room.venv_link) == os.path.join("releases", A, "venv") and (room.releases / P).is_dir()   # the software stays
    assert m.runner.systemctl() == [["systemctl", "stop", "openroom"], ["systemctl", "reboot"]]
    record = m.job("reset_status")
    assert record["state"] == "rebooting" and record["lines"][-1] == "Rebooting"
    assert str(var / "meet-profile") in record["deleted"] and str(var / "a-link-out") in record["deleted"]
    assert m.state()["previous_release"] == P                                     # the helper's own record is kept


def test_after_the_reboot_the_helper_closes_the_factory_resets_record(room):
    m = machine(room)
    m.job("reset", level="factory")
    machine(room).jobs.resume()
    assert machine(room).job("reset_status")["state"] == "done"


def test_a_repair_mends_the_packages_checks_the_release_and_restarts_and_deletes_nothing(room):
    m = machine(room)
    before = names(room.config_dir), names(room.data_dir)
    assert m.job("reset", level="repair") == {"resetting": True, "level": "repair"}
    assert m.runner.calls[:3] == [
        ["env", "DEBIAN_FRONTEND=noninteractive", "dpkg", "--configure", "-a"],
        ["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "-f", "install", "-y", "-o", "Dpkg::Options::=--force-confold"],
        [str(room.releases / A / "venv" / "bin" / "python"), "-c", "import openroom.core.agent, openroom.admin.jobs"],
    ]
    assert ["systemctl", "restart", "openroom"] in m.runner.calls
    assert (names(room.config_dir), names(room.data_dir)) == before
    record = m.job("reset_status")
    assert record["state"] == "done" and record["deleted"] == [] and record["kept"] == ["every setting, key and file: nothing is deleted"]


def test_a_repair_whose_package_step_fails_says_why_and_restarts_nothing(room):
    m = machine(room)
    m.runner.fail["dpkg"] = (1, "dpkg: error: dpkg frontend lock was locked by another process")
    m.job("reset", level="repair")
    record = m.job("reset_status")
    assert record["state"] == "failed" and "frontend lock" in record["why"]
    assert m.runner.systemctl() == []
    m.job("restart")                                                               # the helper is free again
    assert ["systemctl", "restart", "openroom"] in m.runner.calls


def test_a_repair_says_when_the_release_does_not_start(room):
    m = machine(room)
    m.runner.fail["-c"] = (1, "ModuleNotFoundError: No module named 'aiohttp'")
    m.job("reset", level="repair")
    record = m.job("reset_status")
    assert record["state"] == "failed" and "switch back under Software" in record["lines"][-1]
    assert m.runner.systemctl() == []


def test_a_settings_reset_on_a_room_that_does_not_come_back_says_so(room):
    m = machine(room, probe=Probe(up=False))
    m.job("reset", level="settings")
    record = m.job("reset_status")
    assert record["state"] == "done" and "has not answered" in record["lines"][-1]


# --- refusals


def test_a_reset_is_refused_during_a_meeting_and_changes_nothing(room):
    m = machine(room)
    m.busy = True
    before = names(room.config_dir), names(room.data_dir), room.config.read_text()
    for level in ("repair", "settings", "factory"):
        with pytest.raises(JobError, match=LEAVE_FIRST):
            m.job("reset", level=level)
    assert (names(room.config_dir), names(room.data_dir), room.config.read_text()) == before
    assert m.runner.calls == [] and m.job("reset_status") == {"state": "none"}


@pytest.mark.parametrize("busy, words", [("_updating", UPDATE_UNDER_WAY), ("_watching", RESTARTING),
                                         ("_wifi_changing", "Wi-Fi change is under way")])
def test_a_reset_waits_its_turn(room, busy, words):
    m = machine(room)
    setattr(m.jobs, busy, True)
    with pytest.raises(JobError, match=words):
        m.job("reset", level="factory")
    assert m.runner.calls == [] and (room.data_dir / "settings-pin.json").exists()


def test_while_a_reset_runs_nothing_else_may_restart_write_or_reset(room):
    queued = []
    m = machine(room, background=queued.append)
    m.job("reset", level="settings")
    assert m.job("reset_status")["state"] == "resetting"
    with pytest.raises(JobError, match=RESET_UNDER_WAY):
        m.job("reset", level="repair")
    with pytest.raises(JobError, match="restarting"):
        m.job("restart")
    with pytest.raises(JobError, match="restarting"):
        m.job("write_config", yaml="room:\n  name: Other\n")
    with pytest.raises(JobError):
        m.job("update", commit="b" * 40)
    queued.pop(0)()
    assert m.job("reset_status")["state"] == "done"


def test_a_reset_cut_off_by_the_helpers_stop_is_closed_at_its_next_start(room):
    m = machine(room, background=lambda work: None)
    m.job("reset", level="factory")
    again = machine(room)
    again.jobs.resume()
    record = again.job("reset_status")
    assert record["state"] == "failed" and record["why"] == "The reset was cut off before it was finished"


def test_remove_deletes_inside_its_folders_only(tmp_path):
    inside = tmp_path / "var"
    (inside / "a").mkdir(parents=True)
    with pytest.raises(JobError, match="not in a folder"):
        remove(tmp_path / "elsewhere.txt", [inside])
    with pytest.raises(JobError, match="whole folder"):
        remove(inside, [inside])
    remove(inside / "a", [inside])
    assert not (inside / "a").exists() and inside.is_dir()


def test_what_goes_names_only_paths_under_the_two_folders(room):
    for options in (Options("settings"), Options("settings", keep_keys=True, keep_pin=False, keep_https=False), Options("factory")):
        for path in what_goes(room, options):
            assert room.config_dir in path.parents or room.data_dir in path.parents, path
    assert what_goes(room, Options("repair")) == []
    assert "the Settings PIN" not in what_stays(Options("factory")) and "the network connection (Wi-Fi and Ethernet are not touched)" in what_stays(Options("factory"))
    assert CONFIRM_WORD == "RESET"
