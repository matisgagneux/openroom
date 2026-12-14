"""
Settings, Reset (spec 2026-12-14 system reset): the room page's way to the root helper's reset jobs, and what the room page and the TV are
told of a room that kept stopping at its start. Kept beside the control service rather than in it, as Report a problem is.

- **GET /api/settings/reset**, behind the PIN: {"reset": the last reset's record, "safe_mode": the crash-loop watch's record,
  "in_meeting", "confirm_word"}.
- **POST /api/settings/reset** {"level": "repair" | "settings" | "factory", "keep_keys"?, "keep_pin"?, "keep_https"? (settings only),
  "pin"?, "confirm"? (factory only)}, behind the PIN: refused during a meeting ("Leave the meeting first") and while Laptop mode has the
  camera; a factory reset asks for the PIN again (a wrong one counts towards the lock-out, as at the pad) and the word RESET typed.
  Answered at once with {"resetting": true, "level"}; the helper then stops the room software, so the page waits for the room to answer
  again.
- **POST /api/settings/safe-mode/dismiss**, behind the PIN: the notice of a room that kept stopping at its start is read (its file goes).
- **status.recovery**: {"state": "recovered" | "down", "what": "config" | "release" | "", "at"} while recovery-notice.json, which the
  helper's crash-loop watch writes in the data folder, is there and less than a day old; no key otherwise. The file is read again only
  when it changes: the status asks the helper nothing.
"""

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from aiohttp import web

from openroom.admin.client import AdminError, AdminUnavailable
from openroom.admin.reset import CONFIRM_WORD, LEVELS
from openroom.settings.pin import PinError

logger = logging.getLogger(__name__)

LEAVE_FIRST = "Leave the meeting first"
TYPE_THE_WORD = f"Type {CONFIRM_WORD} to confirm"
ENTER_THE_PIN_AGAIN = "Enter the PIN again to confirm"
NOTICE_FILE = "recovery-notice.json"   # openroom.admin.safe_mode.NOTICE_FILE (the control service does not import the helper's watch)
NOTICE_FOR = timedelta(days=1)
FLAGS = ("keep_keys", "keep_pin", "keep_https")
IN_PROGRESS_STATES = {"joining", "in_lobby", "connected", "leaving"}   # the control service's own (a test holds them the same)


def notice(record: Any, now: Optional[datetime] = None) -> Optional[Dict[str, Any]]:
    """What the room page and the TV say of the crash-loop watch's notice: None unless it says the room recovered (or gave up) less than
    a day ago."""
    if not isinstance(record, dict) or record.get("state") not in ("recovered", "down"):
        return None
    try:
        at = datetime.fromisoformat(str(record.get("at")))
    except ValueError:
        return None
    if at.tzinfo is None:
        at = at.astimezone()
    if (now or datetime.now(timezone.utc)) - at > NOTICE_FOR:
        return None
    what = record.get("what") if record.get("what") in ("config", "release") else ""
    return {"state": record["state"], "what": what, "at": record.get("at")}


class RoomReset:
    """The reset routes and status.recovery, on the control service `service` (its PIN, its helper, its meeting state)."""

    def __init__(self, service):
        self._service = service
        settings_file = service.config.get("settings_file")
        self._notice_file: Optional[Path] = Path(settings_file).parent / NOTICE_FILE if settings_file else None
        self._seen: Tuple[Any, Optional[Dict[str, Any]]] = (None, None)   # (the file's mtime and size, what it said)

    # --- status.recovery

    def _read_notice(self) -> Optional[Dict[str, Any]]:
        if self._notice_file is None:
            return None
        try:
            info = self._notice_file.stat()
        except OSError:
            self._seen = (None, None)
            return None
        key = (info.st_mtime_ns, info.st_size)
        if self._seen[0] != key:
            try:
                record = json.loads(self._notice_file.read_text(encoding="utf-8")) if info.st_size <= 4096 else None
            except (OSError, ValueError):
                record = None
            self._seen = (key, record)
        return self._seen[1]

    def status(self) -> Optional[Dict[str, Any]]:
        """The notice for /api/status, or None. Never raises: the status must always answer."""
        try:
            return notice(self._read_notice())
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Could not read {NOTICE_FILE}: {type(e).__name__}: {e}")
            return None

    # --- the routes

    async def handle_state(self, request: web.Request) -> web.Response:
        service = self._service
        refused = service._settings_refusal(request, post=False)
        if refused is not None:
            return refused
        try:
            reset = await service._admin.call("reset_status")
            safe_mode = await service._admin.call("safe_mode_status")
        except AdminUnavailable as e:
            return service._error_response(str(e), 503)
        except AdminError as e:
            return service._error_response(str(e), 409)
        strip = lambda answer: {key: value for key, value in answer.items() if key != "ok"}  # noqa: E731
        return web.json_response({"reset": strip(reset), "safe_mode": strip(safe_mode), "notice": self.status(),
                                  "in_meeting": service._meeting_state() in IN_PROGRESS_STATES,
                                  "confirm_word": CONFIRM_WORD})

    async def handle_reset(self, request: web.Request) -> web.Response:
        service = self._service
        refused = service._settings_refusal(request, post=True)
        if refused is not None:
            return refused
        data = await service._read_object(request)
        if data is None:
            return service._error_response("Send a JSON object", 400)
        level = data.get("level")
        if level not in LEVELS:
            return service._error_response("The level must be repair, settings or factory", 400)
        args: Dict[str, Any] = {"level": level}
        for name in FLAGS:
            if name in data:
                if level != "settings" or not isinstance(data[name], bool):
                    return service._error_response(f"{name} is true or false, with a settings reset only", 400)
                args[name] = data[name]
        if service._meeting_state() in IN_PROGRESS_STATES:
            return service._error_response(LEAVE_FIRST, 409)
        refusal = service._laptop_refusal()
        if refusal:
            return service._error_response(refusal, 409)
        if level == "factory":
            if not isinstance(data.get("confirm"), str) or data["confirm"].strip() != CONFIRM_WORD:
                return service._error_response(TYPE_THE_WORD, 400, "confirm")
            if not data.get("pin"):
                return service._error_response(ENTER_THE_PIN_AGAIN, 400, "pin")
            try:
                token = service._pins.unlock(data.get("pin"))   # a wrong PIN counts towards the lock-out, as at the pad
            except PinError as e:
                return service._pin_refusal(e)
            service._pins.lock(token)
        try:
            await service._admin.call("reset", **args)
        except AdminUnavailable as e:
            return service._error_response(str(e), 503)
        except AdminError as e:
            return service._error_response(str(e), 409)
        logger.warning(f"A {level} reset was asked for from Settings")
        return web.json_response({"resetting": True, "level": level})

    async def handle_dismiss(self, request: web.Request) -> web.Response:
        """Hide this notice: the notice's file goes (it is the room user's own), and the room page and the TV stop saying it."""
        service = self._service
        refused = service._require_unlock(request)
        if refused is None:
            refused = service._require_json(request)
        if refused is not None:
            return refused
        if self._notice_file is not None:
            try:
                self._notice_file.unlink(missing_ok=True)
            except OSError as e:
                return service._error_response(f"The notice could not be hidden: {e.strerror or e}", 500)
        self._seen = (None, None)
        return web.json_response({"notice": None})
