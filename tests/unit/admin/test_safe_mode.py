"""A room that keeps stopping at its start (spec 2026-12-14 system reset, section 6): the decision, and the helper's watch on a fake machine
(systemd's restart count, the room's answer, the desktop's display, the config the room last started with, the release kept before).
Refusing stand-ins are first on PATH (tests/unit/admin/refusing.py)."""

import json

import pytest

from openroom.admin.safe_mode import CRASH_LIMIT, NOTICE_FILE, decide
from tests.unit.admin.refusing import refusing_path  # noqa: F401  (an autouse fixture)
from tests.unit.admin.test_update import A, GOOD, P, Machine, Probe, link, paths, read_state, release, write_state  # noqa: F401  (paths is a fixture)

BAD = "room:\n  name: Conference A\nmeeting:\n  display_name: Broken on purpose\n"


@pytest.mark.parametrize("restarts, tried, differs, previous, action", [
    (0, [], True, True, "wait"),
    (CRASH_LIMIT - 1, [], True, True, "wait"),
    (CRASH_LIMIT, [], True, True, "config"),
    (CRASH_LIMIT, [], False, True, "release"),
    (CRASH_LIMIT, ["config"], True, True, "release"),
    (CRASH_LIMIT, ["config"], True, False, "give_up"),
    (CRASH_LIMIT, ["config", "release"], True, True, "give_up"),
    (CRASH_LIMIT, [], False, False, "give_up"),
    (40, ["release"], False, True, "give_up"),
])
def test_the_decision_takes_each_step_once_in_order(restarts, tried, differs, previous, action):
    assert decide(restarts, tried, differs, previous) == action


class Room(Machine):
    """The fake machine, with systemd's NRestarts and the desktop's display."""

    def __init__(self, paths, restarts=0, up=False, display=True):
        self.restarts = restarts
        self.up = up
        super().__init__(paths, probe=Probe(up=lambda asked: self.up))
        self.runner.answers["systemctl show openroom --property=NRestarts --value"] = lambda: (0, f"{self.restarts}\n")
        self.display = paths.install_dir / "X0"
        if display:
            self.display.write_text("")
        self.jobs.safe_mode._display = self.display

    def tick(self):
        return self.jobs.safe_mode.tick()

    def notice(self):
        path = self.paths.data_dir / NOTICE_FILE
        return json.loads(path.read_text()) if path.exists() else None


@pytest.fixture
def layout(paths):
    release(paths, A)
    release(paths, P)
    link(paths, A)
    write_state(paths, {"previous_release": P})
    return paths


def restarted_by_hand(room):
    return [c for c in room.runner.calls if c[:2] == ["systemctl", "restart"]]


def test_a_room_that_answers_is_left_alone_and_its_count_is_the_new_start(layout):
    room = Room(layout, restarts=12, up=True)
    assert room.tick() == "answers"
    assert read_state(layout)["safe_mode_baseline"] == 12 and restarted_by_hand(room) == []
    room.up, room.restarts = False, 12 + CRASH_LIMIT - 1
    assert room.tick() == "wait"                     # four more since it last answered: not a loop yet


def test_a_loop_with_a_changed_config_puts_back_the_one_it_last_started_with(layout):
    layout.good_config.write_text(GOOD)
    layout.config.write_text(BAD)
    room = Room(layout, restarts=CRASH_LIMIT)
    assert room.tick() == "config"
    assert layout.config.read_text() == GOOD and (layout.config_dir / "config.yaml.1").read_text() == BAD
    assert restarted_by_hand(room) == [["systemctl", "restart", "openroom"]]
    record = room.job("safe_mode_status")
    assert record["state"] == "trying" and record["tried"] == ["config"] and "kept as config.yaml.1" in record["why"]
    room.up = True
    assert room.tick() == "answers"
    assert room.job("safe_mode_status")["state"] == "recovered"
    assert room.notice()["state"] == "recovered" and room.notice()["what"] == "config"


def test_then_the_release_before_and_then_it_gives_up_saying_how_to_reset(layout):
    layout.good_config.write_text(GOOD)
    layout.config.write_text(GOOD)                   # the config is the one it started with: only the release is left to try
    room = Room(layout, restarts=CRASH_LIMIT)
    room.jobs._updater.helper_starts = lambda name: True
    room.jobs._updater._trusted = lambda name: True
    assert room.tick() == "release"
    update = room.job("update_status")
    assert update["rollback"] is True and update["safe_mode"] is True and update["commit"] == P
    assert room.job("safe_mode_status")["tried"] == ["release"]
    # the release before stops at its start too: the update's own watch went back to A, and the next loop gives up
    room.restarts += CRASH_LIMIT
    assert room.tick() == "give_up"
    record = room.job("safe_mode_status")
    assert record["state"] == "down" and "openroom-reset --repair" in record["why"]
    assert room.notice()["state"] == "down"
    calls = len(room.runner.calls)
    assert room.tick() == "give_up" and len([c for c in room.runner.calls[calls:] if c[1] != "show"]) == 0   # said once, nothing more done


def test_no_display_is_not_a_loop(layout):
    layout.good_config.write_text(GOOD)
    layout.config.write_text(BAD)
    room = Room(layout, restarts=50, display=False)
    assert room.tick() == "no display"
    assert layout.config.read_text() == BAD and restarted_by_hand(room) == []


@pytest.mark.parametrize("busy", ["_updating", "_watching", "_wifi_changing"])
def test_the_watch_stands_aside_while_the_helper_restarts_the_room_itself(layout, busy):
    layout.good_config.write_text(GOOD)
    layout.config.write_text(BAD)
    room = Room(layout, restarts=50)
    setattr(room.jobs, busy, True)
    assert room.tick() == "busy"
    assert layout.config.read_text() == BAD and room.runner.calls == []


def test_systemd_that_does_not_say_is_not_acted_on(layout):
    room = Room(layout)
    room.runner.answers["systemctl show openroom --property=NRestarts --value"] = (1, "Failed to connect to bus")
    assert room.tick() == "unknown"
