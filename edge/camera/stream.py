"""Local RTSP camera capture & in-memory privacy-masking abstraction."""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PrivacyMaskPolygon:
    """Normalized [0..1] polygon regions blacked out before inference (e.g., public street)."""

    mask_id: str
    reason: str
    points: tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class FramePacket:
    """In-memory frame metadata container — never persisted to disk in zero-retention mode."""

    frame_index: int
    captured_at: datetime
    width: int
    height: int
    privacy_masks_applied: tuple[str, ...] = field(default_factory=tuple)
    # Optional opaque numeric buffer on live OpenCV edge nodes; None in dry-run synthetic mode
    has_raw_buffer: bool = False
    raw_buffer: Any = field(default=None, repr=False, compare=False)


class FrameSource(Protocol):
    def iter_frames(self, max_frames: int) -> Iterator[FramePacket]:
        ...


class SyntheticFrameSource:
    """Deterministic zero-camera frame source for CI verification and edge dry-run checks."""

    def __init__(
        self,
        *,
        width: int = 1280,
        height: int = 720,
        privacy_masks: tuple[PrivacyMaskPolygon, ...] = (),
    ) -> None:
        self.width = width
        self.height = height
        self.privacy_masks = privacy_masks

    def iter_frames(self, max_frames: int = 5) -> Iterator[FramePacket]:
        mask_ids = tuple(m.mask_id for m in self.privacy_masks)
        for idx in range(max_frames):
            yield FramePacket(
                frame_index=idx,
                captured_at=datetime.now(UTC),
                width=self.width,
                height=self.height,
                privacy_masks_applied=mask_ids,
                has_raw_buffer=False,
                raw_buffer=None,
            )


def point_in_polygon(x: float, y: float, polygon: tuple[tuple[float, float], ...]) -> bool:
    """Ray-casting point-in-polygon check on normalized [0..1] coordinates."""
    if len(polygon) < 3:
        return False
    inside = False
    n = len(polygon)
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        intersects = ((yi > y) != (yj > y)) and (
            x < (xj - xi) * (y - yi) / ((yj - yi) + 1e-12) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return inside


@dataclass(frozen=True)
class RTSPReconnectPolicy:
    """Bounded exponential backoff policy for 24/7 café RTSP stream recovery."""

    initial_delay_seconds: float = 1.0
    max_delay_seconds: float = 60.0
    backoff_multiplier: float = 2.0

    def delay_for_attempt(self, attempt: int) -> float:
        if attempt <= 1:
            return self.initial_delay_seconds
        computed = self.initial_delay_seconds * (self.backoff_multiplier ** (attempt - 1))
        return float(min(self.max_delay_seconds, computed))


def apply_privacy_masks_in_ram(
    frame_bgr: Any, privacy_masks: tuple[PrivacyMaskPolygon, ...]
) -> tuple[str, ...]:
    """Black out configured normalized polygons directly in RAM before any model inference."""
    if not privacy_masks or frame_bgr is None:
        return ()
    import cv2  # type: ignore[import-not-found]
    import numpy as np  # type: ignore[import-not-found]

    height, width = int(frame_bgr.shape[0]), int(frame_bgr.shape[1])
    applied: list[str] = []
    for mask in privacy_masks:
        if len(mask.points) < 3:
            continue
        pts = np.array(
            [[int(max(0.0, min(1.0, x)) * width), int(max(0.0, min(1.0, y)) * height)]
             for x, y in mask.points],
            dtype=np.int32,
        )
        cv2.fillPoly(frame_bgr, [pts], (0, 0, 0))
        applied.append(mask.mask_id)
    return tuple(applied)


class OpenCVRTSPFrameSource:
    """Resilient 24/7 OpenCV RTSP frame source with TCP transport, FPS cap, and RAM-only masking.

    Never writes raw images or video files to disk. Reconnects automatically with exponential
    backoff when a café camera reboots or drops off the LAN.
    """

    def __init__(
        self,
        *,
        rtsp_url: str,
        target_fps: float = 3.0,
        privacy_masks: tuple[PrivacyMaskPolygon, ...] = (),
        reconnect_policy: RTSPReconnectPolicy | None = None,
    ) -> None:
        self.rtsp_url = rtsp_url
        self.target_fps = max(0.2, min(15.0, target_fps))
        self.privacy_masks = privacy_masks
        self.reconnect_policy = reconnect_policy or RTSPReconnectPolicy()

    def iter_frames(self, max_frames: int = 0) -> Iterator[FramePacket]:
        """Yield masked in-RAM frames indefinitely (max_frames=0) or up to max_frames."""
        import cv2

        os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
        min_interval = 1.0 / self.target_fps
        emitted = 0
        attempt = 0
        cap: Any = None

        try:
            while max_frames <= 0 or emitted < max_frames:
                if cap is None or not cap.isOpened():
                    attempt += 1
                    cap = cv2.VideoCapture(self.rtsp_url, cv2.CAP_FFMPEG)
                    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                    if not cap.isOpened():
                        delay = self.reconnect_policy.delay_for_attempt(attempt)
                        logger.warning(
                            "RTSP stream unavailable; retrying in %.1fs (attempt=%d)",
                            delay,
                            attempt,
                        )
                        cap.release()
                        cap = None
                        time.sleep(delay)
                        continue
                    attempt = 0

                frame_start = time.monotonic()
                ok, frame_bgr = cap.read()
                if not ok or frame_bgr is None:
                    cap.release()
                    cap = None
                    continue

                applied_masks = apply_privacy_masks_in_ram(frame_bgr, self.privacy_masks)
                height, width = int(frame_bgr.shape[0]), int(frame_bgr.shape[1])
                yield FramePacket(
                    frame_index=emitted,
                    captured_at=datetime.now(UTC),
                    width=width,
                    height=height,
                    privacy_masks_applied=applied_masks,
                    has_raw_buffer=True,
                    raw_buffer=frame_bgr,
                )
                # Explicit drop immediately after caller finishes processing
                del frame_bgr
                emitted += 1

                elapsed = time.monotonic() - frame_start
                if elapsed < min_interval:
                    time.sleep(min_interval - elapsed)
        finally:
            if cap is not None:
                cap.release()
