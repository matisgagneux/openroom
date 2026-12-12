"""
Calendar integration for OpenRoom.

Reads the room's bookings from one calendar:
- Google Calendar, which the room also books in from its screens
- a Microsoft 365 room mailbox, which it reads through Microsoft Graph, and books in when its application may write to it
"""

from openroom.calendar.service import CalendarService, create_calendar_service
from openroom.calendar.providers.base import (
    CalendarProvider,
    CalendarEvent,
    MeetingPlatform,
)
from openroom.calendar.providers.google import GoogleCalendarProvider
from openroom.calendar.providers.microsoft import MicrosoftCalendarProvider

__all__ = [
    "CalendarService",
    "create_calendar_service",
    "CalendarProvider",
    "CalendarEvent",
    "MeetingPlatform",
    "GoogleCalendarProvider",
    "MicrosoftCalendarProvider",
]
