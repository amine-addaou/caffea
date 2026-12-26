"""Commercial-safe (Apache-2.0 / MIT) edge detection, tracking & café zone analytics.

Architecture:
- Production edge nodes load Apache-2.0 RF-DETR or RT-DETR weights + MIT ByteTrack.
- Facial recognition and biometric feature extraction are strictly prohibited.
- All outputs are aggregate anonymized counts & wait-time metrics.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

from edge.camera.stream import FramePacket, point_in_polygon

AllowedObjectClass = Literal["person", "cup_tray", "till_interaction"]


@dataclass(frozen=True)
class DetectionBox:
    """Normalized [0..1] bounding box — zero identity or biometric attributes."""

    label: AllowedObjectClass
    x_center: float
    y_center: float
    width: float
    height: float
    confidence: float
    track_id: int | None = None


@dataclass(frozen=True)
class OperationalZone:
    zone_id: str
    name: str
    zone_type: Literal[
        "entrance_line",
        "seating_area",
        "counter_prep",
        "counter_ready",
        "counter_pickup",
        "till_zone",
    ]
    polygon: tuple[tuple[float, float], ...]
    capacity: int | None = None


class EdgeDetector(Protocol):
    model_name: str
    license_id: str
    facial_recognition_enabled: bool

    def detect(self, frame: FramePacket) -> list[DetectionBox]:
        ...


class SyntheticSceneDetector:
    """Deterministic Apache-2.0 contract detector for offline dry-run verification."""

    model_name = "rf-detr-nano-apache2-dryrun"
    license_id = "Apache-2.0"
    facial_recognition_enabled = False

    def __init__(self, script: dict[int, list[DetectionBox]]) -> None:
        self._script = script

    def detect(self, frame: FramePacket) -> list[DetectionBox]:
        return list(self._script.get(frame.frame_index, []))


class CafeZoneAnalytics:
    """Translates anonymized track boxes into structured café telemetry payloads."""

    def __init__(self, *, zones: tuple[OperationalZone, ...], model_name: str) -> None:
        self.zones = zones
        self.model_name = model_name
        self._seen_entrance_tracks: set[int] = set()

    def analyze_occupancy(
        self, frame: FramePacket, detections: list[DetectionBox]
    ) -> list[dict[str, object]]:
        events: list[dict[str, object]] = []
        person_boxes = [d for d in detections if d.label == "person"]
        for zone in self.zones:
            if zone.zone_type != "seating_area":
                continue
            count = sum(
                1 for p in person_boxes if point_in_polygon(p.x_center, p.y_center, zone.polygon)
            )
            avg_conf = (
                round(sum(p.confidence for p in person_boxes) / len(person_boxes), 3)
                if person_boxes
                else 1.0
            )
            events.append(
                {
                    "event_type": "occupancy_snapshot",
                    "captured_at": frame.captured_at.isoformat(),
                    "zone_id": zone.zone_id,
                    "zone_name": zone.name,
                    "occupancy_count": count,
                    "occupancy_capacity": zone.capacity or 1,
                    "confidence": avg_conf,
                    "model_name": self.model_name,
                    "metadata_json": {"privacy_masks": list(frame.privacy_masks_applied)},
                }
            )
        return events

    def analyze_people_crossing(
        self, frame: FramePacket, detections: list[DetectionBox], *, entry_y_threshold: float = 0.5
    ) -> dict[str, object] | None:
        people_in = 0
        people_out = 0
        for det in detections:
            if det.label != "person" or det.track_id is None:
                continue
            if det.track_id in self._seen_entrance_tracks:
                continue
            self._seen_entrance_tracks.add(det.track_id)
            if det.y_center >= entry_y_threshold:
                people_in += 1
            else:
                people_out += 1
        if people_in == 0 and people_out == 0:
            return None
        return {
            "event_type": "people_count",
            "captured_at": frame.captured_at.isoformat(),
            "people_in": people_in,
            "people_out": people_out,
            "confidence": 0.91,
            "model_name": self.model_name,
            "metadata_json": {"tracker": "ByteTrack-MIT"},
        }

    def analyze_counter_eye(
        self,
        frame: FramePacket,
        detections: list[DetectionBox],
        *,
        avg_wait_seconds: int,
    ) -> list[dict[str, object]]:
        stage_map = {
            "counter_prep": "preparation",
            "counter_ready": "ready",
            "counter_pickup": "pickup",
        }
        events: list[dict[str, object]] = []
        for zone in self.zones:
            stage = stage_map.get(zone.zone_type)
            if stage is None:
                continue
            queue_len = sum(
                1
                for d in detections
                if d.label in {"person", "cup_tray"}
                and point_in_polygon(d.x_center, d.y_center, zone.polygon)
            )
            events.append(
                {
                    "event_type": "counter_eye",
                    "captured_at": frame.captured_at.isoformat(),
                    "zone_id": zone.zone_id,
                    "zone_name": zone.name,
                    "counter_stage": stage,
                    "queue_length": queue_len,
                    "avg_wait_seconds": max(0, avg_wait_seconds),
                    "confidence": 0.89,
                    "model_name": self.model_name,
                    "metadata_json": {},
                }
            )
        return events

    def build_smart_till_event(
        self,
        frame: FramePacket,
        detections: list[DetectionBox],
        *,
        window_minutes: int = 15,
    ) -> dict[str, object] | None:
        till_zones = [z for z in self.zones if z.zone_type == "till_zone"]
        if not till_zones:
            return None
        zone = till_zones[0]
        interactions = sum(
            1
            for d in detections
            if d.label == "till_interaction"
            and point_in_polygon(d.x_center, d.y_center, zone.polygon)
        )
        return {
            "event_type": "smart_till_check",
            "captured_at": frame.captured_at.isoformat(),
            "zone_id": zone.zone_id,
            "zone_name": zone.name,
            "observed_till_interactions": interactions,
            "window_minutes": window_minutes,
            "confidence": 0.88,
            "model_name": self.model_name,
            "metadata_json": {"human_review_only": True},
        }
