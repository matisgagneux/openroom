"""
Meeting platform support for OpenRoom.

Provides integration with video conferencing platforms:
- Google Meet
- Microsoft Teams
- Zoom

Includes advanced meeting controls and quality monitoring.
"""

from openroom.meeting.service import MeetingService
from openroom.meeting.providers.base import MeetingProvider, MeetingInfo, MeetingState

from openroom.meeting.controls import (
    ControlCapability,
    Reaction,
    LayoutMode,
    RecordingState,
    ShareType,
    Participant,
    ChatMessage,
    ScreenShareInfo,
    RecordingInfo,
    MeetingControlsInterface,
    BaseMeetingControls,
    GoogleMeetControls,
    TeamsControls,
    ZoomControls,
    WebexControls,
    get_controls_for_provider,
)

from openroom.meeting.quality import (
    QualityLevel,
    IssueType,
    QualityIssue,
    AudioMetrics,
    VideoMetrics,
    NetworkMetrics,
    QualitySnapshot,
    QualityMetricsCollector,
    MeetingQualityService,
)

__all__ = [
    # Core
    "MeetingService",
    "MeetingProvider",
    "MeetingInfo",
    "MeetingState",
    # Controls
    "ControlCapability",
    "Reaction",
    "LayoutMode",
    "RecordingState",
    "ShareType",
    "Participant",
    "ChatMessage",
    "ScreenShareInfo",
    "RecordingInfo",
    "MeetingControlsInterface",
    "BaseMeetingControls",
    "GoogleMeetControls",
    "TeamsControls",
    "ZoomControls",
    "WebexControls",
    "get_controls_for_provider",
    # Quality
    "QualityLevel",
    "IssueType",
    "QualityIssue",
    "AudioMetrics",
    "VideoMetrics",
    "NetworkMetrics",
    "QualitySnapshot",
    "QualityMetricsCollector",
    "MeetingQualityService",
]
