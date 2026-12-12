"""
Display module for OpenRoom.

Provides display management and HDMI-CEC control:
- HDMI-CEC commands (power, input switching)
- Display detection and info
- Screen management
"""

from openroom.display.service import DisplayService, create_display_service
from openroom.display.cec import (
    CECController,
    CECDevice,
    CECPowerStatus,
)

__all__ = [
    "DisplayService",
    "create_display_service",
    "CECController",
    "CECDevice",
    "CECPowerStatus",
]
