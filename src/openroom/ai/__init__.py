"""
AI features for OpenRoom.

This module provides AI-powered features including:
- Person detection
- Face detection
- Auto-framing with smooth tracking
- Speaker tracking and localization
- PTZ camera control
- Noise reduction
- Occupancy counting
"""

from openroom.ai.service import AIService
from openroom.ai.backends.base import AIBackend

from openroom.ai.auto_framing import (
    FramingMode,
    TransitionType,
    BoundingBox,
    FrameRegion,
    AutoFramingEngine,
    AutoFramingService,
)

from openroom.ai.speaker_tracking import (
    SpeakerState,
    SpeakerInfo,
    AudioActivityDetector,
    SpeakerTracker,
    SpeakerTrackingService,
)

from openroom.ai.ptz_control import (
    PTZProtocol,
    PTZCapability,
    PTZPosition,
    PTZPreset,
    PTZController,
    VISCAController,
    SoftwarePTZController,
    PTZService,
)

from openroom.ai.gesture_recognition import (
    GestureType,
    GestureAction,
    HandLandmarks,
    GestureEvent,
    GestureConfig,
    GestureClassifier,
    GestureActionMapper,
    GestureRecognitionService,
    GestureMeetingController,
)

from openroom.ai.privacy_mode import (
    AIFeature,
    PrivacyLevel,
    PrivacySchedule,
    PrivacyConfig,
    PrivacyModeService,
    PrivacyIndicator,
)

__all__ = [
    # Core
    "AIService",
    "AIBackend",
    # Auto-framing
    "FramingMode",
    "TransitionType",
    "BoundingBox",
    "FrameRegion",
    "AutoFramingEngine",
    "AutoFramingService",
    # Speaker tracking
    "SpeakerState",
    "SpeakerInfo",
    "AudioActivityDetector",
    "SpeakerTracker",
    "SpeakerTrackingService",
    # PTZ control
    "PTZProtocol",
    "PTZCapability",
    "PTZPosition",
    "PTZPreset",
    "PTZController",
    "VISCAController",
    "SoftwarePTZController",
    "PTZService",
    # Gesture recognition
    "GestureType",
    "GestureAction",
    "HandLandmarks",
    "GestureEvent",
    "GestureConfig",
    "GestureClassifier",
    "GestureActionMapper",
    "GestureRecognitionService",
    "GestureMeetingController",
    # Privacy mode
    "AIFeature",
    "PrivacyLevel",
    "PrivacySchedule",
    "PrivacyConfig",
    "PrivacyModeService",
    "PrivacyIndicator",
]
