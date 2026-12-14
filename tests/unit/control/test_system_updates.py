"""The room's part of the system updates (spec 2026-12-14 automatic system updates): when it asks the root helper for an update and for
a restart, what /api/status says, and Settings › Software's System card's routes. The helper is a stand-in that answers its jobs from a
record a test sets: nothing here runs apt, dpkg, systemctl or a reboot."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from openroom.admin.client import AdminError
from openroom.control.system_updates import (ANNOUNCE_S, AUTO_EVERY_S, SystemUpdates, busy, in_window, minutes_of, reboot_step,
                                             update_due)
from openroom.core.config import SystemUpdatesConfig
from openroom.meeting.providers.base import MeetingState
from openroom.settings.pin import PinStore
from tests.unit.control.test_service import StubMeeting, client_factory, make_service  # noqa: F401  (client_factory is a fixture)

PARIS = timezone(timedelta(hours=1))
NIGHT = datetime(2026, 12, 15, 2, 30, tzinfo=PARIS)
DAY = datetime(2026, 12, 15, 14, 0, tzinfo=PARIS)
PIN = "1234"


# --- the decisions


def test_a_time_of_day_is_read_as_the_settings_write_it_and_as_yaml_reads_it():
    assert minutes_of("02:00", "05:00") == 120 and minutes_of(120, "05:00") == 120 and minutes_of("22:15", "05:00") == 22 * 60 + 15
    assert minutes_of("nonsense", "05:00") == 300 and minutes_of(None, "05:00") == 300 and minutes_of(True, "05:00") == 300


@pytest.mark.parametrize("hour, minute, start, end, open_now", [
    (2, 30, "02:00", "05:00", True), (1, 59, "02:00", "05:00", False), (5, 0, "02:00", "05:00", False),
    (23, 0, "22:00", "05:00", True), (4, 0, "22:00", "05:00", True), (12, 0, "22:00", "05:00", False),
    (3, 0, "03:00", "03:00", False),
])
def test_the_window_may_run_past_midnight(hour, minute, start, end, open_now):
    now = datetime(2026, 12, 15, hour, minute, tzinfo=PARIS)
    assert in_window(now, minutes_of(start, "02:00"), minutes_of(end, "05:00")) is open_now


def test_the_room_is_idle_with_no_meeting_and_no_booking_on_or_soon():
    assert busy(NIGHT, None, [], 60) is None
    assert busy(NIGHT, "A meeting is on", [], 60) == "A meeting is on"
    assert busy(NIGHT, None, [(NIGHT - timedelta(minutes=10), NIGHT + timedelta(minutes=20))], 60) == "A booking is on"
    assert busy(NIGHT, None, [(NIGHT + timedelta(minutes=45), NIGHT + timedelta(minutes=90))], 60) == "A booking starts at 03:15"
    assert busy(NIGHT, None, [(NIGHT + timedelta(minutes=75), NIGHT + timedelta(minutes=90))], 60) is None
    assert busy(NIGHT, None, [(NIGHT - timedelta(hours=2), NIGHT - timedelta(hours=1))], 60) is None   # over


def test_an_update_by_itself_is_once_a_night_inside_the_window_while_idle():
    now = 1_800_000_000.0
    assert update_due(True, True, True, None, now, False) is True
    assert update_due(True, True, True, now - AUTO_EVERY_S, now, False) is True
    assert update_due(True, True, True, now - 3600, now, False) is False      # one began an hour ago
    assert update_due(False, True, True, None, now, False) is False           # switched off
    assert update_due(True, False, True, None, now, False) is False           # outside the window
    assert update_due(True, True, False, None, now, False) is False           # a meeting, or a booking soon
    assert update_due(True, True, True, None, now, True) is False             # one under way


def test_a_restart_is_announced_then_made_and_taken_back_when_the_room_is_used():
    now = 1_800_000_000.0
    assert reboot_step(False, True, True, None, now) == "none"
    assert reboot_step(True, True, True, None, now) == "announce"
    assert reboot_step(True, True, True, now + 60, now) == "wait"
    assert reboot_step(True, True, True, now - 1, now) == "reboot"
    assert reboot_step(True, True, False, now + 60, now) == "cancel"         # someone joined: never during a meeting
    assert reboot_step(True, False, True, now + 60, now) == "cancel"         # the window closed, or the setting was switched off
    assert reboot_step(True, True, False, None, now) == "none"


# --- the looks, against a stand-in service and helper


class Helper:
    """The root helper's client: `record` is what system_status answers; what was asked is kept in `calls`."""

    def __init__(self, record=None):
        self.record = dict(record or {"state": "none", "reboot_required": False, "reboot_why": []})
        self.calls = []
        self.refuse = None

    def available(self):
        return True

    async def call(self, job, **args):
        self.calls.append(job)
        if self.refuse:
            raise AdminError(self.refuse)
        if job == "system_status":
            return {"ok": True, **self.record}
        if job == "system_upgrade":
            self.record.update(state="updating", action="upgrade", percent=0.0)
            return {"ok": True, "updating": True}
        return {"ok": True}


class Editor:
    def __init__(self, settings=None):
        self.settings = settings or SystemUpdatesConfig()

    def on_change(self, paths, hook):
        pass

    def config(self):
        return SimpleNamespace(system_updates=self.settings)


def stand_in(helper, state="idle", events=(), laptop=None, settings=None):
    return SimpleNamespace(_admin=helper, _editor=Editor(settings), _meeting_state=lambda: state, _laptop_refusal=lambda: laptop,
                           _notes=None, _calendar=SimpleNamespace(events=list(events)))


class Clock:
    def __init__(self, when):
        self.when = when

    def now(self):
        return self.when

    def __call__(self):
        return self.when.timestamp()


async def test_at_night_an_idle_room_asks_for_an_update_and_the_screens_follow_its_bar():
    helper, clock = Helper(), Clock(NIGHT)
    updates = SystemUpdates(stand_in(helper), clock=clock, now=clock.now)
    await updates.look()
    assert helper.calls == ["system_status", "system_upgrade"]
    helper.record.update(percent=42.4, words="Unpacking curl (amd64)")
    await updates.look()
    assert updates.status() == {"state": "updating", "percent": 42, "words": "Unpacking curl (amd64)"}
    assert helper.calls[-1] == "system_status"       # no second update while one runs


@pytest.mark.parametrize("state, laptop, events, when", [
    ("connected", None, (), NIGHT), ("idle", "The laptop has the camera", (), NIGHT),
    ("idle", None, [SimpleNamespace(start_time=NIGHT + timedelta(minutes=30), end_time=NIGHT + timedelta(minutes=60))], NIGHT),
    ("idle", None, (), DAY),
])
async def test_no_update_by_itself_in_a_meeting_near_a_booking_or_by_day(state, laptop, events, when):
    helper, clock = Helper(), Clock(when)
    updates = SystemUpdates(stand_in(helper, state, events, laptop), clock=clock, now=clock.now)
    await updates.look()
    assert helper.calls == ["system_status"] and updates.status() is None


async def test_none_by_itself_when_switched_off_or_after_one_this_night():
    helper, clock = Helper(), Clock(NIGHT)
    await SystemUpdates(stand_in(helper, settings=SystemUpdatesConfig(enabled=False)), clock=clock, now=clock.now).look()
    helper.record.update(state="done", last_upgrade_ts=clock() - 1800)
    await SystemUpdates(stand_in(helper), clock=clock, now=clock.now).look()
    assert helper.calls == ["system_status", "system_status"]


async def test_a_restart_an_update_needs_is_announced_then_made_while_the_room_stays_idle():
    helper, clock = Helper({"state": "done", "last_upgrade_ts": NIGHT.timestamp() - 600, "reboot_required": True, "reboot_why": ["libc6"]}), Clock(NIGHT)
    room = stand_in(helper)
    updates = SystemUpdates(room, clock=clock, now=clock.now)
    await updates.look()
    assert updates.status()["state"] == "restarting" and updates.status()["in_s"] == ANNOUNCE_S
    assert "reboot" not in helper.calls
    clock.when += timedelta(seconds=60)
    await updates.look()
    assert updates.status()["in_s"] == ANNOUNCE_S - 60 and "reboot" not in helper.calls
    clock.when += timedelta(seconds=ANNOUNCE_S)
    await updates.look()
    assert helper.calls[-1] == "reboot" and updates.status() is None


async def test_an_announced_restart_is_taken_back_when_a_meeting_starts():
    helper, clock = Helper({"state": "done", "last_upgrade_ts": NIGHT.timestamp(), "reboot_required": True, "reboot_why": ["the system"]}), Clock(NIGHT)
    room = stand_in(helper)
    updates = SystemUpdates(room, clock=clock, now=clock.now)
    await updates.look()
    assert updates.status()["state"] == "restarting"
    room._meeting_state = lambda: "connected"
    clock.when += timedelta(seconds=ANNOUNCE_S + 5)
    await updates.look()
    assert updates.status() is None and "reboot" not in helper.calls


async def test_a_restart_waits_for_the_window_and_for_the_setting():
    record = {"state": "done", "last_upgrade_ts": DAY.timestamp(), "reboot_required": True, "reboot_why": ["linux-image-amd64"]}
    helper, clock = Helper(record), Clock(DAY)
    await SystemUpdates(stand_in(helper), clock=clock, now=clock.now).look()
    clock.when = NIGHT
    off = SystemUpdates(stand_in(helper, settings=SystemUpdatesConfig(reboot=False)), clock=clock, now=clock.now)
    await off.look()
    assert off.status() is None and "reboot" not in helper.calls


async def test_a_helper_that_refuses_changes_nothing():
    helper, clock = Helper(), Clock(NIGHT)
    helper.refuse = "Not available on this device"
    updates = SystemUpdates(stand_in(helper), clock=clock, now=clock.now)
    await updates.look()
    assert updates.status() is None


# --- the routes


class JobsHelper(Helper):
    """As Helper, refusing an update while one is under way as the root helper does."""

    async def call(self, job, **args):
        if job == "system_upgrade" and self.record.get("state") == "updating":
            self.calls.append(job)
            raise AdminError("The system is updating: wait for it to finish")
        return await super().call(job, **args)


@pytest.fixture
def pins(tmp_path):
    store = PinStore(tmp_path / "settings-pin.json")
    store.set_pin(PIN)
    return store


@pytest.fixture
def unlocked(pins):
    return {"X-OpenRoom-Unlock": pins.unlock(PIN)}


async def test_the_routes_ask_for_the_pin_first(client_factory, pins):  # noqa: F811
    helper = JobsHelper()
    client = await client_factory(make_service(pin_store=pins, admin=helper, meeting=StubMeeting()))
    for method, path in (("get", "/api/settings/system"), ("post", "/api/settings/system/check"), ("post", "/api/settings/system/update")):
        response = await (client.get(path) if method == "get" else client.post(path, json={}))
        assert response.status == 401 and (await response.json())["error"] == "Enter the PIN", path
    assert helper.calls == []


async def test_update_now_asks_the_helper_and_the_status_carries_the_bar(client_factory, pins, unlocked):  # noqa: F811
    helper = JobsHelper()
    service = make_service(pin_store=pins, admin=helper, meeting=StubMeeting())
    client = await client_factory(service)
    status = await (await client.get("/api/status")).json()
    assert "system_update" not in status
    response = await client.post("/api/settings/system/update", json={}, headers=unlocked)
    assert response.status == 200 and await response.json() == {"updating": True}
    assert helper.calls == ["system_upgrade"]
    helper.record.update(percent=61.0, words="Unpacking libc6 (amd64)")
    card = await (await client.get("/api/settings/system", headers=unlocked)).json()
    assert card["available"] is True and card["record"]["state"] == "updating" and card["record"]["percent"] == 61.0
    assert card["settings"] == {"enabled": True, "window_start": "02:00", "window_end": "05:00", "booking_margin_minutes": 60,
                                "reboot": True}
    status = await (await client.get("/api/status")).json()
    assert status["system_update"] == {"state": "updating", "percent": 61, "words": "Unpacking libc6 (amd64)"}
    response = await client.post("/api/settings/system/update", json={}, headers=unlocked)
    assert response.status == 409 and (await response.json())["error"] == "The system is updating: wait for it to finish"


async def test_update_now_is_refused_in_a_meeting_and_check_now_is_not(client_factory, pins, unlocked):  # noqa: F811
    helper, meeting = JobsHelper(), StubMeeting()
    meeting.state = MeetingState.CONNECTED
    client = await client_factory(make_service(pin_store=pins, admin=helper, meeting=meeting))
    response = await client.post("/api/settings/system/update", json={}, headers=unlocked)
    assert response.status == 409 and (await response.json())["error"] == "Leave the meeting first"
    response = await client.post("/api/settings/system/check", json={}, headers=unlocked)
    assert response.status == 200 and await response.json() == {"checking": True}
    assert helper.calls == ["system_check"]


async def test_without_the_helper_the_card_is_not_available(client_factory, pins, unlocked):  # noqa: F811
    client = await client_factory(make_service(pin_store=pins, admin=None, meeting=StubMeeting()))
    assert await (await client.get("/api/settings/system", headers=unlocked)).json() == {"available": False,
                                                                                         "error": "Not available on this device"}
    response = await client.post("/api/settings/system/update", json={}, headers=unlocked)
    assert response.status == 503
