"""
Calendar providers.

Each provider implements the CalendarProvider interface for
a specific calendar service.
"""

from openroom.calendar.providers.base import CalendarProvider, CalendarEvent
from openroom.calendar.providers.caldav import CalDAVCalendarProvider
from openroom.calendar.providers.google import GoogleCalendarProvider
from openroom.calendar.providers.microsoft import MicrosoftCalendarProvider


def get_provider(provider_name: str) -> type:
    """
    Get provider class by name.

    Args:
        provider_name: Provider name ('google', 'microsoft', 'caldav')

    Returns:
        Provider class
    """
    providers = {
        "google": GoogleCalendarProvider,
        "microsoft": MicrosoftCalendarProvider,
        "caldav": CalDAVCalendarProvider,
    }
    return providers.get(provider_name)


def get_all_providers() -> dict:
    """Get all available provider classes."""
    return {
        "google": GoogleCalendarProvider,
        "microsoft": MicrosoftCalendarProvider,
        "caldav": CalDAVCalendarProvider,
    }


__all__ = [
    "CalendarProvider",
    "CalendarEvent",
    "GoogleCalendarProvider",
    "MicrosoftCalendarProvider",
    "CalDAVCalendarProvider",
    "get_provider",
    "get_all_providers",
]
