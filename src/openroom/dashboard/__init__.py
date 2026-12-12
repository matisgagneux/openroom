"""
Dashboard client module for OpenRoom.

Provides communication between OpenRoom devices and the management dashboard:
- WebSocket real-time connection
- Metrics reporting
- Remote command execution
- Configuration sync
"""

from openroom.dashboard.client import DashboardClient
from openroom.dashboard.metrics import MetricsCollector, DeviceMetrics

__all__ = [
    "DashboardClient",
    "MetricsCollector",
    "DeviceMetrics",
]
