"""Commercial-safe (Apache-2.0 / MIT) edge detection, tracking & café zone analytics.

Architecture:
- Production edge nodes load Apache-2.0 RT-DETR / RF-DETR / YOLOX ONNX weights + MIT ByteTrack.
- Facial recognition and biometric feature extraction are strictly prohibited.
- All outputs are aggregate anonymized counts & wait-time metrics.
"""

from __future__ import annotations

import math
import os
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import Any, Literal, Protocol

from edge.camera.stream import FramePacket, point_in_polygon
from edge.processing.tracker import SimpleByteTracker

AllowedObjectClass = Literal["person", "cup_tray", "till_interaction"]

# Standard 0-indexed COCO class IDs (verified on PekingU/rtdetr_r18vd Apache-2.0)
# Includes far-field person, drinks/bottles/bowls & table/chair service context
COCO_CLASS_MAP: dict[int, AllowedObjectClass] = {
    0: "person",
    39: "cup_tray",  # bottle (counter stock & table drinks)
    40: "cup_tray",  # wine glass
    41: "cup_tray",  # cup
    45: "cup_tray",  # bowl
}

# Fine-tuned 3-class CAFFÉA RT-DETR class IDs (exported by edge/evaluation/train_rtdetr.py)
CAFFEA_FINETUNED_CLASS_MAP: dict[int, AllowedObjectClass] = {
    0: "person",
    1: "cup_tray",
    2: "till_interaction",
}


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
    prev_y_center: float | None = None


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


class ONNXCafeDetector:
    """Commercial-safe Apache-2.0 ONNX Runtime detector (RT-DETR / RF-DETR / YOLOX) + ByteTrack.

    Imports `onnxruntime` and `numpy` lazily so unit tests run cleanly on headless CI
    environments without GPU/ONNX binary wheels installed.
    """

    license_id = "Apache-2.0"
    facial_recognition_enabled = False

    def __init__(
        self,
        model_path: str | Path,
        *,
        model_name: str = "rtdetr-r18-apache2-onnx",
        input_size: int = 640,
        conf_threshold: float = 0.42,
        class_map: dict[int, AllowedObjectClass] | None = None,
    ) -> None:
        self.model_path = Path(model_path)
        self.model_name = model_name
        self.input_size = input_size
        self.conf_threshold = conf_threshold
        self.class_map = dict(class_map or COCO_CLASS_MAP)
        self.tracker = SimpleByteTracker(
            high_conf_threshold=conf_threshold,
            low_conf_threshold=max(0.20, conf_threshold * 0.55),
        )
        self._session: Any = None
        self._input_name: str | None = None

    def _ensure_session(self) -> None:
        if self._session is not None:
            return
        if not self.model_path.exists():
            raise FileNotFoundError(
                f"ONNX model weights not found at '{self.model_path}'. "
                "Export an Apache-2.0 RT-DETR / RF-DETR / YOLOX model first."
            )
        import onnxruntime as ort  # type: ignore[import-not-found]

        sess_opts = ort.SessionOptions()
        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        sess_opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        sess_opts.intra_op_num_threads = max(1, min(8, os.cpu_count() or 4))
        sess_opts.inter_op_num_threads = 1

        providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        avail = set(ort.get_available_providers())
        selected = [p for p in providers if p in avail] or ["CPUExecutionProvider"]
        self._session = ort.InferenceSession(
            str(self.model_path), sess_options=sess_opts, providers=selected
        )
        self._input_name = str(self._session.get_inputs()[0].name)

    def decode_outputs(
        self, outputs: list[Any]
    ) -> list[tuple[str, float, float, float, float, float]]:
        """Decode both RT-DETR 2-output (logits, pred_boxes) and post-NMS (N, 6) ONNX formats."""
        raw_dets: list[tuple[str, float, float, float, float, float]] = []
        if not outputs:
            return raw_dets

        # Layout A: Hugging Face RT-DETR / RF-DETR 2-output: logits (1,Q,C), pred_boxes (1,Q,4)
        if len(outputs) >= 2:
            logits_batch = outputs[0]
            boxes_batch = outputs[1]
            logits_rows = logits_batch[0] if len(logits_batch) == 1 else logits_batch
            boxes_rows = boxes_batch[0] if len(boxes_batch) == 1 else boxes_batch
            for logit_row, box_row in zip(logits_rows, boxes_rows, strict=False):
                best_cls = -1
                best_logit = -1e9
                for cls_idx, val in enumerate(logit_row):
                    fval = float(val)
                    if fval > best_logit:
                        best_logit = fval
                        best_cls = cls_idx
                mapped = self.class_map.get(best_cls)
                if mapped is None:
                    continue
                # Numerically stable sigmoid
                score = (
                    1.0 / (1.0 + math.exp(-best_logit))
                    if best_logit >= 0.0
                    else math.exp(best_logit) / (1.0 + math.exp(best_logit))
                )
                if score < self.tracker.low_conf_threshold:
                    continue
                xc = max(0.0, min(1.0, float(box_row[0])))
                yc = max(0.0, min(1.0, float(box_row[1])))
                w = max(0.001, min(1.0, float(box_row[2])))
                h = max(0.001, min(1.0, float(box_row[3])))
                raw_dets.append((mapped, xc, yc, w, h, score))
            return raw_dets

        # Layout B: Post-NMS 1-output -> (1, N, 6) or (N, 6) [x1, y1, x2, y2, score, class_id]
        first = outputs[0]
        rows = first[0] if (len(first) == 1 and hasattr(first[0], "__len__")) else first
        for row in rows:
            if len(row) < 6:
                continue
            score = float(row[4])
            cls_id = int(row[5])
            mapped = self.class_map.get(cls_id)
            if mapped is None or score < self.tracker.low_conf_threshold:
                continue
            x1, y1, x2, y2 = (
                float(row[0]) / self.input_size,
                float(row[1]) / self.input_size,
                float(row[2]) / self.input_size,
                float(row[3]) / self.input_size,
            )
            w = max(0.001, min(1.0, x2 - x1))
            h = max(0.001, min(1.0, y2 - y1))
            xc = max(0.0, min(1.0, x1 + w / 2.0))
            yc = max(0.0, min(1.0, y1 + h / 2.0))
            raw_dets.append((mapped, xc, yc, w, h, score))
        return raw_dets

    def detect(self, frame: FramePacket) -> list[DetectionBox]:
        """Run ONNX inference on an in-RAM masked frame and return tracked DetectionBoxes."""
        if frame.raw_buffer is None:
            return []
        self._ensure_session()

        import cv2  # type: ignore[import-not-found]
        import numpy as np  # type: ignore[import-not-found]

        resized = cv2.resize(frame.raw_buffer, (self.input_size, self.input_size))
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        blob = np.transpose(rgb, (2, 0, 1))[None, ...]

        outputs = self._session.run(None, {self._input_name: blob})
        raw_dets = self.decode_outputs(list(outputs))

        tracks = self.tracker.update(raw_dets, captured_at=frame.captured_at)
        boxes: list[DetectionBox] = []
        for tr in tracks:
            if (
                tr.label in ("person", "cup_tray", "till_interaction")
                and tr.confidence >= self.conf_threshold
            ):
                boxes.append(
                    DetectionBox(
                        label=tr.label,  # type: ignore[arg-type]
                        x_center=tr.x_center,
                        y_center=tr.y_center,
                        width=tr.width,
                        height=tr.height,
                        confidence=tr.confidence,
                        track_id=tr.track_id,
                        prev_y_center=tr.prev_y_center,
                    )
                )
        return boxes


class CafeZoneAnalytics:
    """Translates anonymized track boxes into calibrated café telemetry payloads."""

    def __init__(
        self,
        *,
        zones: tuple[OperationalZone, ...],
        model_name: str,
        occupancy_median_window: int = 9,
        till_cooldown_seconds: float = 8.0,
    ) -> None:
        self.zones = zones
        self.model_name = model_name
        self.occupancy_median_window = max(1, occupancy_median_window)
        self.till_cooldown_seconds = max(0.0, till_cooldown_seconds)
        self._seen_entrance_tracks: set[int] = set()
        self._last_track_y: dict[int, float] = {}
        self._occupancy_history: dict[str, deque[int]] = {}
        self._zone_entry_times: dict[tuple[str, int], datetime] = {}
        self._last_till_interaction_at: dict[str, datetime] = {}

    def analyze_occupancy(
        self, frame: FramePacket, detections: list[DetectionBox]
    ) -> list[dict[str, object]]:
        """Estimate seating occupancy using bottom-center footpoint + sliding median filter."""
        events: list[dict[str, object]] = []
        person_boxes = [d for d in detections if d.label == "person"]
        for zone in self.zones:
            if zone.zone_type != "seating_area":
                continue
            raw_count = 0
            for p in person_boxes:
                foot_y = min(1.0, p.y_center + (p.height * 0.45))
                if point_in_polygon(p.x_center, foot_y, zone.polygon) or point_in_polygon(
                    p.x_center, p.y_center, zone.polygon
                ):
                    raw_count += 1

            hist = self._occupancy_history.setdefault(
                zone.zone_id, deque(maxlen=self.occupancy_median_window)
            )
            hist.append(raw_count)
            smoothed_count = round(median(hist))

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
                    "occupancy_count": smoothed_count,
                    "occupancy_capacity": zone.capacity or 1,
                    "confidence": avg_conf,
                    "model_name": self.model_name,
                    "metadata_json": {
                        "privacy_masks": list(frame.privacy_masks_applied),
                        "raw_instant_count": raw_count,
                        "median_window": len(hist),
                    },
                }
            )
        return events

    def analyze_people_crossing(
        self,
        frame: FramePacket,
        detections: list[DetectionBox],
        *,
        entry_y_threshold: float = 0.5,
        hysteresis: float = 0.03,
    ) -> dict[str, object] | None:
        """Count directional entrances/exits using oriented trajectory crossing per track_id."""
        people_in = 0
        people_out = 0
        for det in detections:
            if det.label != "person" or det.track_id is None:
                continue
            prev_y = (
                det.prev_y_center
                if det.prev_y_center is not None
                else self._last_track_y.get(det.track_id)
            )
            self._last_track_y[det.track_id] = det.y_center

            if det.track_id in self._seen_entrance_tracks:
                continue

            if prev_y is not None:
                # True oriented crossing with hysteresis band to prevent threshold jitter
                if prev_y < (entry_y_threshold - hysteresis) and det.y_center >= (
                    entry_y_threshold + hysteresis
                ):
                    people_in += 1
                    self._seen_entrance_tracks.add(det.track_id)
                elif prev_y > (entry_y_threshold + hysteresis) and det.y_center <= (
                    entry_y_threshold - hysteresis
                ):
                    people_out += 1
                    self._seen_entrance_tracks.add(det.track_id)
            else:
                # Single-frame synthetic fallback when no prior frame exists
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
        avg_wait_seconds: int | None = None,
    ) -> list[dict[str, object]]:
        """Measure counter queue length and real per-track dwell wait time."""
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
            in_zone = [
                d
                for d in detections
                if d.label in {"person", "cup_tray"}
                and point_in_polygon(d.x_center, d.y_center, zone.polygon)
            ]
            active_keys: set[tuple[str, int]] = set()
            dwell_samples: list[float] = []
            for d in in_zone:
                if d.track_id is not None:
                    zkey = (zone.zone_id, d.track_id)
                    active_keys.add(zkey)
                    entered = self._zone_entry_times.setdefault(zkey, frame.captured_at)
                    dwell_samples.append(max(0.0, (frame.captured_at - entered).total_seconds()))

            # Clean departed tracks from this zone
            for k in list(self._zone_entry_times.keys()):
                if k[0] == zone.zone_id and k not in active_keys:
                    del self._zone_entry_times[k]

            computed_wait = (
                max(0, avg_wait_seconds)
                if avg_wait_seconds is not None
                else (round(sum(dwell_samples) / len(dwell_samples)) if dwell_samples else 0)
            )
            events.append(
                {
                    "event_type": "counter_eye",
                    "captured_at": frame.captured_at.isoformat(),
                    "zone_id": zone.zone_id,
                    "zone_name": zone.name,
                    "counter_stage": stage,
                    "queue_length": len(in_zone),
                    "avg_wait_seconds": computed_wait,
                    "confidence": 0.89,
                    "model_name": self.model_name,
                    "metadata_json": {"tracked_dwell_samples": len(dwell_samples)},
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
        """Count anonymized till interactions with debounce for human POS reconciliation only."""
        till_zones = [z for z in self.zones if z.zone_type == "till_zone"]
        if not till_zones:
            return None
        zone = till_zones[0]
        raw_interactions = sum(
            1
            for d in detections
            if d.label == "till_interaction"
            and point_in_polygon(d.x_center, d.y_center, zone.polygon)
        )
        if raw_interactions > 0:
            last_seen = self._last_till_interaction_at.get(zone.zone_id)
            if (
                last_seen is not None
                and self.till_cooldown_seconds > 0
                and (frame.captured_at - last_seen).total_seconds() < self.till_cooldown_seconds
            ):
                return None
            self._last_till_interaction_at[zone.zone_id] = frame.captured_at

        return {
            "event_type": "smart_till_check",
            "captured_at": frame.captured_at.isoformat(),
            "zone_id": zone.zone_id,
            "zone_name": zone.name,
            "observed_till_interactions": raw_interactions,
            "window_minutes": window_minutes,
            "confidence": 0.88,
            "model_name": self.model_name,
            "metadata_json": {"human_review_only": True},
        }
