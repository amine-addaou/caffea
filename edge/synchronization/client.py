"""Privacy-scrubbed HTTPS telemetry publisher for local café edge nodes."""

from __future__ import annotations

import json
import logging
import sqlite3
import uuid
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

logger = logging.getLogger(__name__)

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

    def build_heartbeat_payload(
        self,
        *,
        software_version: str = "edge-worker-1.0.0",
        frames_processed: int = 0,
        pending_offline_events: int | None = None,
        zero_disk_retention_verified: bool = True,
    ) -> dict[str, object]:
        """Build a zero-PII 24/7 liveness heartbeat matching EdgeHeartbeatRequest."""
        return {
            "edge_node_id": self.config.edge_node_id,
            "edge_software_version": software_version,
            "frames_processed": max(0, frames_processed),
            "pending_offline_events": (
                self.pending_count()
                if pending_offline_events is None
                else max(0, pending_offline_events)
            ),
            "zero_disk_retention_verified": zero_disk_retention_verified,
        }

    def send_heartbeat(
        self,
        *,
        software_version: str = "edge-worker-1.0.0",
        frames_processed: int = 0,
        pending_offline_events: int = 0,
        zero_disk_retention_verified: bool = True,
        client: httpx.Client | None = None,
        timeout_seconds: float = 10.0,
    ) -> bool:
        """POST 24/7 camera liveness heartbeat to /vision/edge/heartbeat."""
        url = f"{self.config.api_base_url.rstrip('/')}/vision/edge/heartbeat"
        body = self.build_heartbeat_payload(
            software_version=software_version,
            frames_processed=frames_processed,
            pending_offline_events=pending_offline_events,
            zero_disk_retention_verified=zero_disk_retention_verified,
        )
        owns_client = client is None
        http = client or httpx.Client(timeout=timeout_seconds)
        try:
            resp = http.post(url, headers=self.build_headers(), json=body)
            return 200 <= resp.status_code < 300
        except httpx.HTTPError:
            logger.warning("Edge heartbeat failed due to transient network error.")
            return False
        finally:
            if owns_client:
                http.close()

    def flush_sqlite_once(
        self,
        buffer: SQLiteOfflineEventBuffer,
        *,
        batch_size: int = 25,
        client: httpx.Client | None = None,
        timeout_seconds: float = 10.0,
    ) -> dict[str, int]:
        """Drain up to batch_size anonymized events from SQLite to /vision/edge/ingest.

        - HTTP 200/201: ack & remove from SQLite outbox.
        - HTTP 400/422: quarantine (remove) invalid event so it never blocks valid telemetry.
        - HTTP 401/403/429/5xx or network error: retain safely in SQLite for automatic retry.
        """
        rows = buffer.peek_batch(limit=batch_size)
        if not rows:
            return {"sent": 0, "quarantined": 0, "retained": 0}

        url = f"{self.config.api_base_url.rstrip('/')}/vision/edge/ingest"
        headers = self.build_headers()
        ack_ids: list[int] = []
        sent = 0
        quarantined = 0
        retained = 0

        owns_client = client is None
        http = client or httpx.Client(timeout=timeout_seconds)
        try:
            for row_id, _idem_key, payload in rows:
                try:
                    safe_payload: dict[str, Any] = validate_privacy_safe_payload(payload)
                    resp = http.post(url, headers=headers, json=safe_payload)
                except PrivacyPolicyViolationError:
                    ack_ids.append(row_id)
                    quarantined += 1
                    continue
                except httpx.HTTPError:
                    retained += 1
                    break

                if 200 <= resp.status_code < 300:
                    ack_ids.append(row_id)
                    sent += 1
                elif resp.status_code in (400, 422):
                    logger.warning(
                        "Quarantining rejected telemetry payload (HTTP %d).",
                        resp.status_code,
                    )
                    ack_ids.append(row_id)
                    quarantined += 1
                else:
                    retained += 1
                    break
        finally:
            if owns_client:
                http.close()

        if ack_ids:
            buffer.ack_ids(ack_ids)
        return {"sent": sent, "quarantined": quarantined, "retained": retained}


class SQLiteOfflineEventBuffer:
    """Persistent local SQLite buffer ensuring zero event loss during café Internet outages.

    Stores strictly privacy-validated anonymized telemetry JSON (never raw frames or biometrics)
    with deterministic idempotency keys for safe 24/7 resynchronization.
    """

    def __init__(self, db_path: str | Path, *, edge_node_id: str) -> None:
        self.db_path = Path(db_path)
        self.edge_node_id = edge_node_id
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS edge_outbox (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.db_path))

    def enqueue(
        self, payload: dict[str, object], *, idempotency_key: str | None = None
    ) -> str:
        safe = dict(validate_privacy_safe_payload(payload))
        safe.setdefault("edge_node_id", self.edge_node_id)
        key = idempotency_key or f"{self.edge_node_id}:{uuid.uuid4().hex}"
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO edge_outbox (idempotency_key, payload_json, created_at)
                VALUES (?, ?, ?)
                """,
                (key, json.dumps(safe, default=str), datetime.now(UTC).isoformat()),
            )
        return key

    def pending_count(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) FROM edge_outbox").fetchone()
            return int(row[0]) if row else 0

    def peek_batch(self, limit: int = 25) -> list[tuple[int, str, dict[str, object]]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, idempotency_key, payload_json FROM edge_outbox "
                "ORDER BY id ASC LIMIT ?",
                (limit,),
            ).fetchall()
        return [(int(r[0]), str(r[1]), json.loads(str(r[2]))) for r in rows]

    def ack_ids(self, row_ids: list[int]) -> int:
        if not row_ids:
            return 0
        with self._connect() as conn:
            cur = conn.executemany(
                "DELETE FROM edge_outbox WHERE id = ?",
                [(int(rid),) for rid in row_ids],
            )
            return int(cur.rowcount)
