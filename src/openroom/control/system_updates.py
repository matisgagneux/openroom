"""
The room computer's own system packages, updated by themselves (spec 2026-12-14 automatic system updates): when the room asks the root
helper to update them and to restart, what the room page's Settings › Software shows of it, and what the TV and the table screen say.

The work is the root helper's (openroom.admin.system: apt, behind its fixed jobs); the decisions are the room's, which knows its meetings
and its bookings:

- **An update by itself** (`system_updates.enabled`, on by default): once a night, inside the window (`window_start` to `window_end`,
  02:00 to 05:00 by default, the computer's own time; a window may run past midnight), when no upgrade began in the last
  AUTO_EVERY_S, and only while the room is idle (`busy`): no meeting on (nor Laptop mode's, nor notes being taken), no booking on and
  none starting within `booking_margin_minutes` (60 by default).
- **A restart** when an update needs one (the helper says so: /run/reboot-required, or a kernel, the C library or systemd upgraded in
  this boot), with `system_updates.reboot` on (the default): inside the window, while the room is idle, announced on the TV and the table
  screen ANNOUNCE_S before; the announcement is taken back if the room stops being idle, and the restart waits for the next idle moment
  of the window. Never during a meeting.
- **Check now** and **Update now** (POST /api/settings/system/check and /update, behind the PIN): at once, whatever the window; Update
  now is refused in a meeting. A restart it needs waits for the window, or for Reboot.

Routes (behind the PIN): GET /api/settings/system, POST /api/settings/system/check, POST /api/settings/system/update. `/api/status`
carries `system_update` only while an upgrade runs ({"state": "updating", "percent", "words"}) or a restart is announced ({"state":
"restarting", "at", "in_s"}): no key otherwise.
"""

import asyncio
import contextlib
import logging
import time
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, Iterable, Optional, Tuple

from aiohttp import web

from openroom.admin.client import NOT_AVAILABLE, AdminError, AdminUnavailable
from openroom.core.config import SystemUpdatesConfig
from openroom.settings.schema import SettingError

logger = logging.getLogger(__name__)

PATHS = tuple(f"system_updates.{name}" for name in ("enabled", "window_start", "window_end", "booking_margin_minutes", "reboot"))
FIRST_LOOK_S = 60          # after the room software starts: the room is up and its calendar read before anything is decided
LOOK_S = 60                # how often the room looks whether it is time
FOLLOW_S = 2               # while the helper works, or a restart is announced: the screens' bar follows it
AUTO_EVERY_S = 12 * 3600   # one update by itself a night: none when an upgrade began in the last 12 hours
ANNOUNCE_S = 120           # a restart is announced on the screens this long before
REBOOT_AGAIN_S = 30 * 60   # a restart asked for that did not happen is asked for again after this long
ASK_S = 5.0                # how long the helper is given to answer a look
SETTINGS_KEPT_S = 10.0
UNDER_WAY = ("checking", "updating")
DEFAULT_WINDOW = ("02:00", "05:00")


# --- the decisions (pure: the tests hold them)


def minutes_of(value: Any, default: str) -> int:
    """A time of day as minutes after midnight: "HH:MM", or the number YAML 1.1 reads an unquoted 02:00 as (120). `default` for
    anything else."""
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 24 * 60:
        return value
    for text in (value, default):
        if isinstance(text, str):
            hours, _, minutes = text.strip().partition(":")
            if hours.isdigit() and minutes.isdigit() and int(hours) < 24 and int(minutes) < 60:
                return int(hours) * 60 + int(minutes)
    return 0


def in_window(now: datetime, start: int, end: int) -> bool:
    """Whether `now` (its own clock time) is in the window from `start` to `end` (minutes after midnight); a window whose end is before
    its start runs past midnight. A window of no length is never open."""
    minute = now.hour * 60 + now.minute
    if start < end:
        return start <= minute < end
    if start > end:
        return minute >= start or minute < end
    return False


def busy(now: datetime, meeting: Optional[str], bookings: Iterable[Tuple[datetime, datetime]], margin_minutes: int) -> Optional[str]:
    """Why the room is not idle now, in words; None when it is. `meeting` is what is on (a meeting, the laptop's, notes), or None;
    `bookings` the (start, end) of the calendar's bookings, with their offsets."""
    if meeting:
        return meeting
    soon = now + timedelta(minutes=max(0, margin_minutes))
    for start, end in sorted(bookings):
        if start <= now < end:
            return "A booking is on"
        if now < start <= soon:
            return f"A booking starts at {start.astimezone(now.tzinfo).strftime('%H:%M')}"
    return None


def update_due(enabled: bool, open_now: bool, idle: bool, last_upgrade: Optional[float], now: float, under_way: bool) -> bool:
    """Whether the room asks for an update by itself now: switched on, inside the window, idle, nothing under way, and no upgrade begun
    in the last AUTO_EVERY_S."""
    if not (enabled and open_now and idle) or under_way:
        return False
    return last_upgrade is None or now - last_upgrade >= AUTO_EVERY_S


def reboot_step(required: bool, allowed: bool, idle: bool, announced_for: Optional[float], now: float) -> str:
    """What to do about a restart an update needs: "none", "announce" (it will be in ANNOUNCE_S), "wait" (announced, not yet), "reboot"
    (announced, and the time has come, the room still idle) or "cancel" (announced, and the room is no longer idle, or the window has
    closed, or it is no longer needed). `allowed`: the setting is on and the window open."""
    if not (required and allowed and idle):
        return "cancel" if announced_for is not None else "none"
    if announced_for is None:
        return "announce"
    return "reboot" if now >= announced_for else "wait"


# --- the room's part


class SystemUpdates:
    """The system updates of the control service `service`: its root helper (`service._admin`), its settings, its meeting and calendar.
    `clock` gives Unix seconds and `now` the local time with its offset (a test's own)."""

    def __init__(self, service, clock: Callable[[], float] = time.time,
                 now: Callable[[], datetime] = lambda: datetime.now().astimezone(), first_look_s: float = FIRST_LOOK_S):
        self._service = service
        self._clock, self._now = clock, now
        self._first_look_s = first_look_s
        self._record: Dict[str, Any] = {}           # what the helper said last (system_status)
        self._reboot_at: Optional[float] = None     # when the announced restart is (Unix seconds)
        self._reboot_asked: Optional[float] = None  # when a restart was last asked for
        self._task: Optional[asyncio.Task] = None
        self._wake = asyncio.Event()
        self._settings, self._read_at = self._read_settings(), time.monotonic()
        service._editor.on_change(PATHS, lambda values: self._refresh())

    # --- the settings, as saved

    def _read_settings(self) -> SystemUpdatesConfig:
        try:
            return self._service._editor.config().system_updates
        except (SettingError, AttributeError):
            return SystemUpdatesConfig()

    def _refresh(self) -> None:
        self._settings, self._read_at = self._read_settings(), time.monotonic()
        self._wake.set()

    def settings(self) -> SystemUpdatesConfig:
        if time.monotonic() - self._read_at >= SETTINGS_KEPT_S:
            self._refresh()
        return self._settings

    def window(self) -> Tuple[int, int]:
        s = self.settings()
        return minutes_of(s.window_start, DEFAULT_WINDOW[0]), minutes_of(s.window_end, DEFAULT_WINDOW[1])

    def margin(self) -> int:
        value = self.settings().booking_margin_minutes
        return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 60

    # --- what the room is doing

    def busy_now(self) -> Optional[str]:
        """Why the room is not idle now, in words; None when it is."""
        service = self._service
        meeting = None
        if service._meeting_state() in ("joining", "in_lobby", "connected", "leaving"):
            meeting = "A meeting is on"
        elif service._laptop_refusal():
            meeting = "Laptop mode is on"
        else:
            notes = service._notes.status() if getattr(service, "_notes", None) is not None else None
            if isinstance(notes, dict) and notes.get("on"):
                meeting = "Notes are being taken"
        bookings = []
        calendar = getattr(service, "_calendar", None)
        for event in (getattr(calendar, "events", None) or []) if calendar is not None else []:
            start, end = getattr(event, "start_time", None), getattr(event, "end_time", None)
            if isinstance(start, datetime) and isinstance(end, datetime) and start.tzinfo is not None and end.tzinfo is not None:
                bookings.append((start, end))
        return busy(self._now(), meeting, bookings, self.margin())

    def _available(self) -> bool:
        admin = self._service._admin
        return admin is not None and admin.available()

    def under_way(self) -> bool:
        return self._record.get("state") in UNDER_WAY

    # --- the look

    async def _ask(self, job: str) -> Dict[str, Any]:
        return await asyncio.wait_for(self._service._admin.call(job), ASK_S)

    async def look(self) -> None:
        """One look: what the helper says, then whether to update, and whether to announce, take back or make a restart. Never raises."""
        if not self._available():
            self._reboot_at = None
            return
        try:
            self._record = {k: v for k, v in (await self._ask("system_status")).items() if k != "ok"}
        except (AdminError, AdminUnavailable, asyncio.TimeoutError) as e:
            logger.debug(f"The root helper did not say how the system update stands: {e}")
            return
        settings = self.settings()
        start, end = self.window()
        now = self._now()
        open_now = in_window(now, start, end)
        why_busy = self.busy_now()
        last = self._record.get("last_upgrade_ts")
        last = float(last) if isinstance(last, (int, float)) and not isinstance(last, bool) else None
        if update_due(settings.enabled is True, open_now, why_busy is None, last, self._clock(), self.under_way()):
            logger.info("Updating the system's packages: the room is idle, inside the update window")
            try:
                await self._service._admin.call("system_upgrade")
                self._record = dict(self._record, state="updating", action="upgrade", percent=0.0)
            except (AdminError, AdminUnavailable) as e:
                logger.warning(f"The system update could not be started: {e}")
            return
        if self.under_way():
            self._reboot_at = None
            return
        required = self._record.get("reboot_required") is True
        step = reboot_step(required, settings.reboot is True and open_now, why_busy is None, self._reboot_at, self._clock())
        if step == "announce":
            if self._reboot_asked is not None and self._clock() - self._reboot_asked < REBOOT_AGAIN_S:
                return
            self._reboot_at = self._clock() + ANNOUNCE_S
            logger.info(f"The room computer restarts in {ANNOUNCE_S // 60} minutes to finish a system update "
                        f"({', '.join(self._record.get('reboot_why') or [])})")
        elif step == "cancel":
            logger.info(f"The restart for the system update waits: {why_busy or 'outside the update window'}")
            self._reboot_at = None
        elif step == "reboot":
            self._reboot_at = None
            self._reboot_asked = self._clock()
            logger.warning("Restarting the room computer to finish a system update")
            try:
                await self._service._admin.call("reboot")
            except (AdminError, AdminUnavailable) as e:
                logger.warning(f"The restart for the system update was refused: {e}")

    async def _run(self) -> None:
        await self._sleep(self._first_look_s)
        while True:
            try:
                await self.look()
            except Exception:  # noqa: BLE001 - the looks go on, and the room with them
                logger.exception("The look at the system update failed")
            await self._sleep(FOLLOW_S if self.under_way() or self._reboot_at is not None else LOOK_S)

    async def _sleep(self, seconds: float) -> None:
        self._wake.clear()
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(self._wake.wait(), seconds)

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    # --- what the screens say

    def status(self) -> Optional[Dict[str, Any]]:
        """/api/status's `system_update`: an upgrade under way, or a restart announced; None (no key) otherwise."""
        if self._reboot_at is not None:
            left = max(0, int(round(self._reboot_at - self._clock())))
            return {"state": "restarting", "in_s": left,
                    "at": datetime.fromtimestamp(self._reboot_at).astimezone().isoformat(timespec="seconds")}
        if self._record.get("state") == "updating":
            percent = self._record.get("percent")
            percent = percent if isinstance(percent, (int, float)) and not isinstance(percent, bool) else 0
            return {"state": "updating", "percent": int(max(0, min(100, percent))), "words": str(self._record.get("words") or "")}
        return None

    # --- the routes

    async def handle_state(self, request: web.Request) -> web.Response:
        """GET: what Settings › Software's System card shows: {"available", "record" (the helper's system_status), "settings", "in_window",
        "busy" (why the room is not idle now, or null), "reboot_at", "in_meeting"}; {"available": false, "error"} without the helper."""
        service = self._service
        refused = service._require_unlock(request)
        if refused is not None:
            return refused
        if not self._available():
            return web.json_response({"available": False, "error": NOT_AVAILABLE})
        try:
            self._record = {k: v for k, v in (await self._ask("system_status")).items() if k != "ok"}
        except (AdminError, AdminUnavailable, asyncio.TimeoutError) as e:
            return web.json_response({"available": False, "error": str(e) or NOT_AVAILABLE})
        s = self.settings()
        start, end = self.window()
        return web.json_response({
            "available": True, "record": self._record,
            "settings": {"enabled": s.enabled is True, "window_start": f"{start // 60:02d}:{start % 60:02d}",
                         "window_end": f"{end // 60:02d}:{end % 60:02d}", "booking_margin_minutes": self.margin(),
                         "reboot": s.reboot is True},
            "in_window": in_window(self._now(), start, end), "busy": self.busy_now(),
            "reboot_at": self.status()["at"] if self._reboot_at is not None else None,
            "in_meeting": service._meeting_state() in ("joining", "in_lobby", "connected", "leaving"),
        })

    async def _ask_for(self, request: web.Request, job: str, answer: Dict[str, Any], in_meeting_too: bool) -> web.Response:
        service = self._service
        refused = service._settings_refusal(request, True)
        if refused is not None:
            return refused
        if not in_meeting_too:
            if service._meeting_state() in ("joining", "in_lobby", "connected", "leaving"):
                return service._error_response(service.LEAVE_FIRST, 409)
            laptop = service._laptop_refusal()
            if laptop:
                return service._error_response(laptop, 409)
        try:
            await service._admin.call(job)
        except AdminUnavailable as e:
            return service._error_response(str(e), 503)
        except AdminError as e:
            return service._error_response(str(e), 409)
        logger.info(f"{'Update' if job == 'system_upgrade' else 'Check'} of the system's packages asked for from Settings")
        self._record = dict(self._record, state="updating" if job == "system_upgrade" else "checking", percent=0.0)
        self._wake.set()
        return web.json_response(answer)

    async def handle_check(self, request: web.Request) -> web.Response:
        """POST {}: look for updates of the system's packages now (nothing is installed). Allowed in a meeting."""
        return await self._ask_for(request, "system_check", {"checking": True}, in_meeting_too=True)

    async def handle_update(self, request: web.Request) -> web.Response:
        """POST {}: install the updates of the system's packages now, whatever the window. Refused in a meeting and in Laptop mode."""
        return await self._ask_for(request, "system_upgrade", {"updating": True}, in_meeting_too=False)
