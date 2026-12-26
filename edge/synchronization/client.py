"""Privacy-scrubbed HTTPS telemetry publisher for local café edge nodes."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

PROHIBITED_KEYS: tuple[str, ...] = (
    "face",
    "facial",
    "biometric",
    "embedding",
    "identity",
    "person_name",
    "employee_id",
    "raw_frame",
    "image_base64",
    "video_blob",
)


class PrivacyPolicyViolationError(ValueError):
    """Raised when an edge payload accidentally includes prohibited biometric or raw frame keys."""


def validate_privacy_safe_payload(payload: dict[str, object]) -> dict[str, object]:
    """Ensure no prohibited biometric or raw video keys ever leave the café edge node."""

    def _inspect(obj: object) -> None:
        if isinstance(obj, dict):
            for key, val in obj.items():
                low = str(key).lower()
                for forbidden in PROHIBITED_KEYS:
                    if forbidden in low:
                        raise PrivacyPolicyViolationError(
                            f"Refusing to transmit prohibited field '{key}' from edge node."
                        )
                _inspect(val)
        elif isinstance(obj, list):
            for item in obj:
                _inspect(item)

    _inspect(payload)
    return payload


@dataclass(frozen=True)
class EdgeSyncConfig:
    api_base_url: str
    edge_ingest_token: str
    edge_node_id: str
    max_buffer_size: int = 500


class EdgeTelemetryPublisher:
    """Bounded in-memory buffer + validator sending structured JSON only over HTTPS."""

    def __init__(self, config: EdgeSyncConfig) -> None:
        self.config = config
        self._buffer: deque[dict[str, object]] = deque(maxlen=config.max_buffer_size)

    def enqueue(self, payload: dict[str, object]) -> dict[str, object]:
        safe_payload = dict(validate_privacy_safe_payload(payload))
        safe_payload.setdefault("edge_node_id", self.config.edge_node_id)
        self._buffer.append(safe_payload)
        return safe_payload

    def pending_count(self) -> int:
        return len(self._buffer)

    def drain_batch(self, max_items: int = 25) -> list[dict[str, object]]:
        batch: list[dict[str, object]] = []
        while self._buffer and len(batch) < max_items:
            batch.append(self._buffer.popleft())
        return batch

    def build_headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "X-Vision-Edge-Token": self.config.edge_ingest_token,
        }
