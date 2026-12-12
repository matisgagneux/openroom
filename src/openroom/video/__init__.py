"""
Video module for OpenRoom.

Provides camera capture and video processing:
- Camera abstraction (libcamera, v4l2, USB)
- Frame processing pipeline
- Resolution and format management
"""

from openroom.video.service import VideoService, create_video_service
from openroom.video.camera import (
    Camera,
    CameraInfo,
    CameraBackend,
    Resolution,
    get_cameras,
)
from openroom.video.processor import (
    VideoProcessor,
    FrameInfo,
)

__all__ = [
    "VideoService",
    "create_video_service",
    "Camera",
    "CameraInfo",
    "CameraBackend",
    "Resolution",
    "get_cameras",
    "VideoProcessor",
    "FrameInfo",
]
