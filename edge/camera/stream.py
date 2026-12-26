"""Local RTSP camera capture & in-memory privacy-masking abstraction."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol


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
