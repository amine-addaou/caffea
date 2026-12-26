"""Unit tests verifying the optional edge-first Smart Vision pipeline & privacy guards."""

from __future__ import annotations

from pathlib import Path
import secrets

import pytest
from edge.camera.stream import (
    PrivacyMaskPolygon,
    RTSPReconnectPolicy,
    SyntheticFrameSource,
    point_in_polygon,
)
from edge.monitoring.health import EdgeHealthMonitor
from edge.processing.detector import (
    CafeZoneAnalytics,
    DetectionBox,
    OperationalZone,
    SyntheticSceneDetector,
)
from edge.synchronization.client import (
    EdgeSyncConfig,
    EdgeTelemetryPublisher,
    PrivacyPolicyViolationError,
    SQLiteOfflineEventBuffer,
)


def test_point_in_polygon_and_privacy_mask_flow() -> None:
    square = ((0.1, 0.1), (0.6, 0.1), (0.6, 0.6), (0.1, 0.6))
    assert point_in_polygon(0.3, 0.3, square) is True
    assert point_in_polygon(0.9, 0.9, square) is False


def test_synthetic_edge_pipeline_zero_retention_and_privacy_guard() -> None:
    mask = PrivacyMaskPolygon(
        mask_id="street_mask_1",
        reason="Block public sidewalk outside café window",
        points=((0.0, 0.0), (1.0, 0.0), (1.0, 0.15), (0.0, 0.15)),
    )
    source = SyntheticFrameSource(privacy_masks=(mask,))
    zones = (
        OperationalZone(
            zone_id="z_terrace",
            name="Terrace Seating",
            zone_type="seating_area",
            polygon=((0.0, 0.2), (0.5, 0.2), (0.5, 0.9), (0.0, 0.9)),
            capacity=10,
        ),
        OperationalZone(
            zone_id="z_pickup",
            name="Pickup Counter",
            zone_type="counter_pickup",
            polygon=((0.55, 0.2), (0.95, 0.2), (0.95, 0.6), (0.55, 0.6)),
        ),
        OperationalZone(
            zone_id="z_till",
            name="Cash Register Area",
            zone_type="till_zone",
            polygon=((0.55, 0.65), (0.95, 0.65), (0.95, 0.95), (0.55, 0.95)),
        ),
    )

    detector = SyntheticSceneDetector(
        {
            0: [
                DetectionBox("person", 0.25, 0.55, 0.1, 0.2, 0.94, track_id=101),
                DetectionBox("person", 0.35, 0.45, 0.1, 0.2, 0.92, track_id=102),
                DetectionBox("cup_tray", 0.75, 0.40, 0.05, 0.05, 0.89),
                DetectionBox("till_interaction", 0.75, 0.80, 0.1, 0.1, 0.91),
                DetectionBox("till_interaction", 0.78, 0.82, 0.1, 0.1, 0.88),
            ]
        }
    )
    assert detector.license_id == "Apache-2.0"
    assert detector.facial_recognition_enabled is False

    analytics = CafeZoneAnalytics(zones=zones, model_name=detector.model_name)
    publisher = EdgeTelemetryPublisher(
        EdgeSyncConfig(
            api_base_url="https://api.example.local",
            edge_ingest_token=f"vis_{secrets.token_urlsafe(16)}",
            edge_node_id="jetson-casablanca-01",
        )
    )
    health = EdgeHealthMonitor(edge_node_id="jetson-casablanca-01")

    for frame in source.iter_frames(max_frames=1):
        dets = detector.detect(frame)
        occ_events = analytics.analyze_occupancy(frame, dets)
        pc_event = analytics.analyze_people_crossing(frame, dets)
        ce_events = analytics.analyze_counter_eye(frame, dets, avg_wait_seconds=185)
        till_event = analytics.build_smart_till_event(frame, dets, window_minutes=15)

        for ev in [*occ_events, *ce_events]:
            publisher.enqueue(ev)
        if pc_event:
            publisher.enqueue(pc_event)
        if till_event:
            publisher.enqueue(till_event)

        health.record_frame_discarded()
        health.record_event_emitted(publisher.pending_count())

    batch = publisher.drain_batch()
    assert len(batch) == 4
    by_type = {item["event_type"]: item for item in batch}
    assert by_type["occupancy_snapshot"]["occupancy_count"] == 2
    assert by_type["people_count"]["people_in"] == 1
    assert by_type["people_count"]["people_out"] == 1
    assert by_type["counter_eye"]["queue_length"] == 1
    assert by_type["smart_till_check"]["observed_till_interactions"] == 2
    assert health.snapshot()["zero_disk_retention_verified"] is True

    # Prohibited biometric or raw frame fields MUST be blocked before leaving edge node
    with pytest.raises(PrivacyPolicyViolationError):
        publisher.enqueue({"event_type": "people_count", "face_embedding": [0.12, 0.45]})
    with pytest.raises(PrivacyPolicyViolationError):
        publisher.enqueue({"event_type": "people_count", "metadata_json": {"raw_frame_b64": "abc"}})


def test_edge_24x7_reconnect_backoff_and_sqlite_offline_buffer(tmp_path: Path) -> None:
    policy = RTSPReconnectPolicy(
        initial_delay_seconds=1.0, max_delay_seconds=30.0, backoff_multiplier=2.0
    )
    assert policy.delay_for_attempt(1) == 1.0
    assert policy.delay_for_attempt(2) == 2.0
    assert policy.delay_for_attempt(4) == 8.0
    assert policy.delay_for_attempt(10) == 30.0

    buf = SQLiteOfflineEventBuffer(tmp_path / "outbox.sqlite3", edge_node_id="edge-casa-01")
    k1 = buf.enqueue(
        {"event_type": "people_count", "people_in": 3, "people_out": 1},
        idempotency_key="evt-001",
    )
    # Duplicate idempotency key is safely deduplicated offline
    buf.enqueue(
        {"event_type": "people_count", "people_in": 3, "people_out": 1},
        idempotency_key="evt-001",
    )
    assert k1 == "evt-001"
    assert buf.pending_count() == 1

    batch = buf.peek_batch(limit=10)
    assert len(batch) == 1
    assert batch[0][1] == "evt-001"
    assert batch[0][2]["edge_node_id"] == "edge-casa-01"
    assert buf.ack_ids([batch[0][0]]) == 1
    assert buf.pending_count() == 0

    with pytest.raises(PrivacyPolicyViolationError):
        buf.enqueue({"event_type": "people_count", "facial_hash": "forbidden"})
