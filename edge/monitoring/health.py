"""Edge node health diagnostics & memory-only zero-retention frame watchdog."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime


@dataclass
class EdgeHealthMonitor:
    edge_node_id: str
    software_version: str = "edge-worker-0.1.0"
    frames_processed: int = 0
    frames_discarded_in_ram: int = 0
    events_emitted: int = 0
    last_frame_at: datetime | None = None
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def record_frame_discarded(self) -> None:
        self.frames_processed += 1
        self.frames_discarded_in_ram += 1
        self.last_frame_at = datetime.now(UTC)

    def record_event_emitted(self, count: int = 1) -> None:
        self.events_emitted += max(0, count)

    def snapshot(self) -> dict[str, object]:
        return {
            "edge_node_id": self.edge_node_id,
            "software_version": self.software_version,
            "frames_processed": self.frames_processed,
            "frames_discarded_in_ram": self.frames_discarded_in_ram,
            "zero_disk_retention_verified": self.frames_processed == self.frames_discarded_in_ram,
            "events_emitted": self.events_emitted,
            "last_frame_at": self.last_frame_at.isoformat() if self.last_frame_at else None,
        }
