"""Settings › Reset's routes (spec 2026-12-14 system reset): GET and POST /api/settings/reset, POST /api/settings/safe-mode/dismiss, and
status.recovery. All behind the PIN; a reset is refused in a meeting; a factory reset asks for the PIN again and the word RESET. The helper
is its real jobs on a temporary folder (JobsAdmin) with fake commands and a background that waits for the test: nothing here stops,
restarts or reboots anything, and refusing stand-ins for those commands are first on PATH as well."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from openroom.control import reset as room_reset
from openroom.control import service as control_service
from openroom.meeting.providers.base import MeetingState
from openroom.settings.pin import PinStore
from tests.unit.admin.refusing import refusing_path  # noqa: F401  (an autouse fixture)
from tests.unit.control.test_service import StubMeeting, client_factory, make_service  # noqa: F401  (client_factory is a fixture)
from tests.unit.control.test_settings_credentials_api import CONFIG, JobsAdmin

PIN = "1234"
ROUTES = (("get", "/api/settings/reset"), ("post", "/api/settings/reset"), ("post", "/api/settings/safe-mode/dismiss"))


class Helper(JobsAdmin):
    """The helper's real jobs on a temporary room whose work in the background is kept in `queued` (never run here) and whose room says
    no meeting is on."""

    def __init__(self, root):
        super().__init__(root)
        self.config.write_text(CONFIG)
        self.queued = []
        self.jobs._host.background = self.queued.append
        self.jobs._host.ask_room = lambda host, port, path: {"busy": False}
        (self.paths.data_dir / "settings-pin.json").write_text("{}")


@pytest.fixture
def pins(tmp_path):
    store = PinStore(tmp_path / "settings-pin.json")
    store.set_pin(PIN)
    return store


@pytest.fixture
def unlocked(pins):
    return {"X-OpenRoom-Unlock": pins.unlock(PIN)}


@pytest.fixture
def helper(tmp_path):
    return Helper(tmp_path / "room")


def service(pins, admin=None, meeting=None, **config):
    return make_service(pin_store=pins, admin=admin, meeting=meeting or StubMeeting(), **config)


def test_the_meeting_states_are_the_services_own():
    assert room_reset.IN_PROGRESS_STATES == control_service.IN_PROGRESS_STATES


async def test_every_reset_route_asks_for_the_pin_first(client_factory, pins, helper):  # noqa: F811
    client = await client_factory(service(pins, helper))
    for method, path in ROUTES:
        response = await getattr(client, method)(path, json={"level": "factory", "pin": PIN, "confirm": "RESET"}) if method == "post" \
            else await client.get(path)
        assert response.status == 401 and (await response.json())["error"] == "Enter the PIN", path
    assert helper.calls == [] and helper.queued == []


async def test_the_page_is_told_the_last_reset_and_the_word(client_factory, pins, helper, unlocked):  # noqa: F811
    client = await client_factory(service(pins, helper))
    answer = await (await client.get("/api/settings/reset", headers=unlocked)).json()
    assert answer == {"reset": {"state": "none"}, "safe_mode": {"state": "none", "tried": []}, "notice": None, "in_meeting": False,
                      "confirm_word": "RESET"}


async def test_a_settings_reset_is_asked_of_the_helper_with_what_it_keeps(client_factory, pins, helper, unlocked):  # noqa: F811
    client = await client_factory(service(pins, helper))
    response = await client.post("/api/settings/reset", headers=unlocked, json={"level": "settings", "keep_keys": True, "keep_pin": False})
    assert response.status == 200 and await response.json() == {"resetting": True, "level": "settings"}
    assert helper.calls == [("reset", {"level": "settings", "keep_keys": True, "keep_pin": False})]
    assert len(helper.queued) == 1                                            # the work waits: nothing was stopped or deleted
    assert (helper.paths.data_dir / "settings-pin.json").exists()
    state = await (await client.get("/api/settings/reset", headers=unlocked)).json()
    assert state["reset"]["state"] == "resetting" and state["reset"]["keep_keys"] is True


async def test_a_repair_needs_nothing_more(client_factory, pins, helper, unlocked):  # noqa: F811
    client = await client_factory(service(pins, helper))
    response = await client.post("/api/settings/reset", headers=unlocked, json={"level": "repair"})
    assert response.status == 200 and helper.calls == [("reset", {"level": "repair"})]


@pytest.mark.parametrize("body, words", [
    ({"level": "everything"}, "The level must be repair, settings or factory"),
    ({"level": "factory", "keep_keys": True}, "with a settings reset only"),
    ({"level": "settings", "keep_pin": "no"}, "true or false"),
])
async def test_what_is_not_a_reset_is_refused(client_factory, pins, helper, unlocked, body, words):  # noqa: F811
    client = await client_factory(service(pins, helper))
    response = await client.post("/api/settings/reset", headers=unlocked, json=body)
    assert response.status == 400 and words in (await response.json())["error"]
    assert helper.calls == []


async def test_a_factory_reset_asks_for_the_word_and_the_pin_again(client_factory, pins, helper, unlocked):  # noqa: F811
    client = await client_factory(service(pins, helper))
    for body, status, words in (({"level": "factory", "pin": PIN}, 400, "Type RESET to confirm"),
                                ({"level": "factory", "pin": PIN, "confirm": "reset"}, 400, "Type RESET to confirm"),
                                ({"level": "factory", "confirm": "RESET"}, 400, "Enter the PIN again to confirm"),
                                ({"level": "factory", "pin": "9999", "confirm": "RESET"}, 403, "")):
        response = await client.post("/api/settings/reset", headers=unlocked, json=body)
        assert response.status == status, body
        assert words in (await response.json())["error"], body
    assert helper.calls == [] and helper.queued == []
    response = await client.post("/api/settings/reset", headers=unlocked, json={"level": "factory", "pin": PIN, "confirm": " RESET "})
    assert response.status == 200 and helper.calls == [("reset", {"level": "factory"})]


@pytest.mark.parametrize("state", [MeetingState.JOINING, MeetingState.CONNECTED, MeetingState.IN_LOBBY, MeetingState.LEAVING])
async def test_no_reset_during_a_meeting(client_factory, pins, helper, unlocked, state):  # noqa: F811
    meeting = StubMeeting()
    meeting.state = state
    client = await client_factory(service(pins, helper, meeting))
    for level in ("repair", "settings", "factory"):
        response = await client.post("/api/settings/reset", headers=unlocked, json={"level": level, "pin": PIN, "confirm": "RESET"})
        assert response.status == 409 and (await response.json())["error"] == "Leave the meeting first", level
    assert helper.calls == []
    assert (await (await client.get("/api/settings/reset", headers=unlocked)).json())["in_meeting"] is True


async def test_the_helpers_own_refusal_is_said(client_factory, pins, helper, unlocked):  # noqa: F811
    helper.jobs._host.ask_room = lambda host, port, path: {"busy": True}    # the helper asks the room itself, too
    client = await client_factory(service(pins, helper))
    response = await client.post("/api/settings/reset", headers=unlocked, json={"level": "repair"})
    assert response.status == 409 and (await response.json())["error"] == "Leave the meeting first"


async def test_without_the_helper_it_is_not_available(client_factory, pins, unlocked):  # noqa: F811
    client = await client_factory(service(pins, None))
    response = await client.post("/api/settings/reset", headers=unlocked, json={"level": "repair"})
    assert response.status == 503 and (await response.json())["error"] == "Not available on this device"


# --- status.recovery


def notice_file(tmp_path, **record):
    (tmp_path / "recovery-notice.json").write_text(json.dumps(record))


async def test_a_room_that_recovered_says_so_in_its_status_until_it_is_hidden(client_factory, pins, helper, unlocked, tmp_path):  # noqa: F811
    at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    notice_file(tmp_path, state="recovered", what="release", at=at)
    client = await client_factory(service(pins, helper, settings_file=str(tmp_path / "control-settings.json")))
    status = await (await client.get("/api/status")).json()
    assert status["recovery"] == {"state": "recovered", "what": "release", "at": at}
    assert "safe_mode_status" not in [job for job, _ in helper.calls]           # the status asks the helper nothing
    assert (await (await client.get("/api/settings/reset", headers=unlocked)).json())["notice"]["what"] == "release"
    response = await client.post("/api/settings/safe-mode/dismiss", headers=unlocked, json={})
    assert response.status == 200 and not (tmp_path / "recovery-notice.json").exists()
    assert "recovery" not in await (await client.get("/api/status")).json()


def test_the_notice_lasts_a_day_and_says_only_what_it_knows():
    now = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
    fresh = (now - timedelta(hours=2)).isoformat()
    assert room_reset.notice({"state": "recovered", "what": "config", "at": fresh}, now) == {"state": "recovered", "what": "config", "at": fresh}
    assert room_reset.notice({"state": "recovered", "what": "config", "at": (now - timedelta(days=2)).isoformat()}, now) is None
    assert room_reset.notice({"state": "trying", "at": fresh}, now) is None
    assert room_reset.notice({"state": "down", "what": "rm -rf", "at": fresh}, now)["what"] == ""
    assert room_reset.notice({"state": "recovered", "at": "not a time"}, now) is None
    assert room_reset.notice("garbage", now) is None


async def test_without_a_notice_the_status_has_no_recovery_key(client_factory, pins, tmp_path):  # noqa: F811
    client = await client_factory(service(pins, None, settings_file=str(tmp_path / "control-settings.json")))
    assert "recovery" not in await (await client.get("/api/status")).json()
    (tmp_path / "recovery-notice.json").write_text("{not json")
    assert "recovery" not in await (await client.get("/api/status")).json()
