"""MIT-compatible two-stage ByteTrack-style multi-object tracker (zero biometrics).

Associates normalized bounding boxes across frames using high-confidence then
low-confidence IoU matching, maintaining ephemeral in-RAM track IDs and dwell
timestamps for accurate people counting and counter wait-time estimation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime


@dataclass
class TrackState:
    """Ephemeral in-memory object track (discarded on exit; zero personal identity)."""

    track_id: int
    label: str
    x_center: float
    y_center: float
    width: float
    height: float
    confidence: float
    prev_x_center: float | None = None
    prev_y_center: float | None = None
    first_seen_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    last_seen_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    missed_frames: int = 0


def compute_iou(
    ax: float,
    ay: float,
    aw: float,
    ah: float,
    bx: float,
    by: float,
    bw: float,
    bh: float,
) -> float:
    """Compute Intersection-over-Union between two normalized [0..1] center-format boxes."""
    ax1, ay1 = ax - aw / 2.0, ay - ah / 2.0
    ax2, ay2 = ax + aw / 2.0, ay + ah / 2.0
    bx1, by1 = bx - bw / 2.0, by - bh / 2.0
    bx2, by2 = bx + bw / 2.0, by + bh / 2.0

    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter <= 0.0:
        return 0.0
    union = max(1e-9, (aw * ah) + (bw * bh) - inter)
    return inter / union


class SimpleByteTracker:
    """Two-stage IoU tracker inspired by ByteTrack (MIT-safe, pure Python stdlib)."""

    license_id = "MIT"

    def __init__(
        self,
        *,
        high_conf_threshold: float = 0.50,
        low_conf_threshold: float = 0.20,
        iou_threshold: float = 0.25,
        max_lost_frames: int = 15,
    ) -> None:
        self.high_conf_threshold = high_conf_threshold
        self.low_conf_threshold = low_conf_threshold
        self.iou_threshold = iou_threshold
        self.max_lost_frames = max_lost_frames
        self._next_id = 1
        self._tracks: dict[int, TrackState] = {}

    def _match_stage(
        self,
        candidate_ids: list[int],
        detections: list[tuple[str, float, float, float, float, float]],
        now: datetime,
    ) -> tuple[set[int], list[int]]:
        """Greedy highest-IoU assignment between active tracks and detections of same label."""
        pairs: list[tuple[float, int, int]] = []
        for tid in candidate_ids:
            tr = self._tracks[tid]
            for d_idx, (lbl, x, y, w, h, _conf) in enumerate(detections):
                if tr.label != lbl:
                    continue
                iou = compute_iou(tr.x_center, tr.y_center, tr.width, tr.height, x, y, w, h)
                if iou >= self.iou_threshold:
                    pairs.append((iou, tid, d_idx))

        pairs.sort(key=lambda item: item[0], reverse=True)
        matched_tracks: set[int] = set()
        matched_dets: set[int] = set()

        for _iou, tid, d_idx in pairs:
            if tid in matched_tracks or d_idx in matched_dets:
                continue
            lbl, x, y, w, h, conf = detections[d_idx]
            tr = self._tracks[tid]
            tr.prev_x_center = tr.x_center
            tr.prev_y_center = tr.y_center
            tr.x_center = x
            tr.y_center = y
            tr.width = w
            tr.height = h
            tr.confidence = conf
            tr.last_seen_at = now
            tr.missed_frames = 0
            matched_tracks.add(tid)
            matched_dets.add(d_idx)

        unmatched_dets = [i for i in range(len(detections)) if i not in matched_dets]
        return matched_tracks, unmatched_dets

    def update(
        self,
        raw_detections: list[tuple[str, float, float, float, float, float]],
        *,
        captured_at: datetime | None = None,
    ) -> list[TrackState]:
        """Update track states with frame detections: (label, x, y, w, h, confidence)."""
        now = captured_at or datetime.now(UTC)
        high_dets = [d for d in raw_detections if d[5] >= self.high_conf_threshold]
        low_dets = [
            d for d in raw_detections if self.low_conf_threshold <= d[5] < self.high_conf_threshold
        ]

        all_track_ids = list(self._tracks.keys())
        matched_high, unmatched_high_idx = self._match_stage(all_track_ids, high_dets, now)

        remaining_track_ids = [tid for tid in all_track_ids if tid not in matched_high]
        matched_low, _ = self._match_stage(remaining_track_ids, low_dets, now)
        matched_all = matched_high | matched_low

        # Age unmatched tracks & prune expired ones
        for tid in list(self._tracks.keys()):
            if tid not in matched_all:
                self._tracks[tid].missed_frames += 1
                if self._tracks[tid].missed_frames > self.max_lost_frames:
                    del self._tracks[tid]

        # Initialize new tracks only from high-confidence unmatched detections
        for idx in unmatched_high_idx:
            lbl, x, y, w, h, conf = high_dets[idx]
            tid = self._next_id
            self._next_id += 1
            self._tracks[tid] = TrackState(
                track_id=tid,
                label=lbl,
                x_center=x,
                y_center=y,
                width=w,
                height=h,
                confidence=conf,
                first_seen_at=now,
                last_seen_at=now,
                missed_frames=0,
            )

        return [tr for tr in self._tracks.values() if tr.missed_frames == 0]

    def active_count(self) -> int:
        return len(self._tracks)
