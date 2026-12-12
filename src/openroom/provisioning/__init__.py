"""
Device provisioning module for OpenRoom.

Provides zero-touch device provisioning:
- Captive portal setup via WiFi AP
- USB configuration file support
- QR code setup
- Dashboard auto-registration
"""

from openroom.provisioning.service import ProvisioningService, create_provisioning_service
from openroom.provisioning.captive_portal import CaptivePortal
from openroom.provisioning.usb_config import USBConfigReader
from openroom.provisioning.network import NetworkManager
from openroom.provisioning.enrollment import DashboardEnrollment

__all__ = [
    "ProvisioningService",
    "create_provisioning_service",
    "CaptivePortal",
    "USBConfigReader",
    "NetworkManager",
    "DashboardEnrollment",
]
