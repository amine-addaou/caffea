"""Comprehensive tests for CAFFÉA 24/7 Edge Smart Vision pipeline, tracker, runner & benchmark."""

from __future__ import annotations

import json
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from edge.camera.stream import (
    FramePacket,
    PrivacyMaskPolygon,
    RTSPReconnectPolicy,
    SyntheticFrameSource,
    point_in_polygon,
)
from edge.config import EdgeCameraConfig, EdgeNodeConfig, load_edge_config
from edge.evaluation.benchmark import (
    GroundTruthBox,
    PredictedBox,
    evaluate_vision_benchmark,
)
from edge.evaluation.dataset_builder import (
    filter_coco_to_cafe_dataset,
    merge_and_split_datasets,
    validate_safe_coco_url,
)
from edge.evaluation.endurance_harness import run_endurance_benchmark
from edge.monitoring.health import EdgeHealthMonitor
from edge.processing.detector import (
    CAFFEA_FINETUNED_CLASS_MAP,
    CafeZoneAnalytics,
    DetectionBox,
    ONNXCafeDetector,
    OperationalZone,
    SyntheticSceneDetector,
)
from edge.processing.tracker import SimpleByteTracker
from edge.runner import run_edge_node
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

    with pytest.raises(PrivacyPolicyViolationError):
        publisher.enqueue({"event_type": "people_count", "face_embedding": [0.12, 0.45]})
    with pytest.raises(PrivacyPolicyViolationError):
        publisher.enqueue({"event_type": "people_count", "metadata_json": {"raw_frame_b64": "abc"}})


def test_bytetrack_continuity_and_calibrated_modules() -> None:
    tracker = SimpleByteTracker(high_conf_threshold=0.5, low_conf_threshold=0.2)
    t0 = datetime(2026, 12, 26, 10, 0, 0, tzinfo=UTC)
    t1 = t0 + timedelta(seconds=12)
    t2 = t0 + timedelta(seconds=24)

    tr0 = tracker.update([("person", 0.30, 0.40, 0.12, 0.22, 0.90)], captured_at=t0)
    assert len(tr0) == 1
    tid = tr0[0].track_id

    # Low-confidence occlusion recovery keeps the exact same track_id (ByteTrack stage 2)
    tr1 = tracker.update([("person", 0.31, 0.44, 0.12, 0.22, 0.32)], captured_at=t1)
    assert len(tr1) == 1
    assert tr1[0].track_id == tid

    # Oriented line crossing & Counter Eye real dwell-time calculation
    zones = (
        OperationalZone(
            zone_id="z_seat",
            name="Lounge",
            zone_type="seating_area",
            polygon=((0.0, 0.2), (0.5, 0.2), (0.5, 0.9), (0.0, 0.9)),
            capacity=12,
        ),
        OperationalZone(
            zone_id="z_pick",
            name="Pickup",
            zone_type="counter_pickup",
            polygon=((0.55, 0.2), (0.95, 0.2), (0.95, 0.6), (0.55, 0.6)),
        ),
    )
    analytics = CafeZoneAnalytics(zones=zones, model_name="rtdetr-r18-apache2")

    f0 = FramePacket(0, t0, 1280, 720)
    f1 = FramePacket(1, t1, 1280, 720)
    f2 = FramePacket(2, t2, 1280, 720)

    # Track 10 starts above line (0.40 -> 0.48 jitter -> 0.56 crossed!)
    assert (
        analytics.analyze_people_crossing(
            f0, [DetectionBox("person", 0.25, 0.40, 0.1, 0.2, 0.9, track_id=10, prev_y_center=0.39)]
        )
        is None
    )
    crossed = analytics.analyze_people_crossing(
        f1, [DetectionBox("person", 0.25, 0.56, 0.1, 0.2, 0.9, track_id=10, prev_y_center=0.40)]
    )
    assert crossed is not None and crossed["people_in"] == 1
    # Never double-counts same track_id
    assert (
        analytics.analyze_people_crossing(
            f2, [DetectionBox("person", 0.25, 0.60, 0.1, 0.2, 0.9, track_id=10, prev_y_center=0.56)]
        )
        is None
    )

    # Counter Eye dwell time grows from 0s -> 12s
    ce0 = analytics.analyze_counter_eye(
        f0, [DetectionBox("person", 0.70, 0.40, 0.1, 0.2, 0.9, track_id=77)]
    )
    ce1 = analytics.analyze_counter_eye(
        f1, [DetectionBox("person", 0.70, 0.40, 0.1, 0.2, 0.9, track_id=77)]
    )
    assert ce0[0]["avg_wait_seconds"] == 0
    assert ce1[0]["avg_wait_seconds"] == 12


def test_edge_24x7_reconnect_backoff_sqlite_flush_and_runner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    policy = RTSPReconnectPolicy(
        initial_delay_seconds=1.0, max_delay_seconds=30.0, backoff_multiplier=2.0
    )
    assert policy.delay_for_attempt(1) == 1.0
    assert policy.delay_for_attempt(4) == 8.0
    assert policy.delay_for_attempt(10) == 30.0

    # Test SQLite offline resilience across 503 outage -> recovery 201 -> 422 quarantine
    buf = SQLiteOfflineEventBuffer(tmp_path / "outbox.sqlite3", edge_node_id="edge-casa-01")
    buf.enqueue({"event_type": "people_count", "people_in": 3}, idempotency_key="evt-1")
    buf.enqueue({"event_type": "people_count", "people_in": 3}, idempotency_key="evt-1")
    buf.enqueue({"event_type": "people_count", "people_in": 1}, idempotency_key="evt-2")
    assert buf.pending_count() == 2

    sample_token = f"vis_{secrets.token_urlsafe(12)}"
    pub = EdgeTelemetryPublisher(
        EdgeSyncConfig(
            api_base_url="https://caffea-ma.vercel.app/api/v1",
            edge_ingest_token=sample_token,
            edge_node_id="edge-casa-01",
        )
    )

    # Simulate outage (503) -> events MUST remain safely in SQLite
    outage_client = httpx.Client(
        transport=httpx.MockTransport(lambda _req: httpx.Response(503))
    )
    res_outage = pub.flush_sqlite_once(buf, client=outage_client)
    assert res_outage["retained"] == 1
    assert buf.pending_count() == 2

    # Simulate recovery (201 + 422) -> first sent, second quarantined, queue empty
    statuses = iter([201, 422])
    recovery_client = httpx.Client(
        transport=httpx.MockTransport(lambda _req: httpx.Response(next(statuses)))
    )
    res_rec = pub.flush_sqlite_once(buf, client=recovery_client)
    assert res_rec == {"sent": 1, "quarantined": 1, "retained": 0}
    assert buf.pending_count() == 0

    # Test env-expanded config loader + full runner dry-run against mock HTTPS backend
    env_token = f"vis_{secrets.token_urlsafe(12)}"
    monkeypatch.setenv("TEST_CAM_TOKEN", env_token)
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(
        json.dumps(
            {
                "api_base_url": "https://caffea-ma.vercel.app/api/v1",
                "edge_node_id": "edge-dryrun-01",
                "sqlite_outbox_path": str(tmp_path / "runner.sqlite3"),
                "cameras": [
                    {
                        "camera_id": "cam1",
                        "name": "Main",
                        "rtsp_url": "",
                        "edge_ingest_token": "${TEST_CAM_TOKEN}",
                        "enabled_modules": ["people_counting", "occupancy_intelligence"],
                        "zones": [
                            {
                                "zone_id": "z1",
                                "name": "Salle",
                                "zone_type": "seating_area",
                                "capacity": 10,
                                "polygon": [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
                            }
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    loaded = load_edge_config(cfg_file)
    assert isinstance(loaded, EdgeNodeConfig)
    assert isinstance(loaded.cameras[0], EdgeCameraConfig)
    assert loaded.cameras[0].edge_ingest_token == env_token

    seen_paths: list[str] = []

    def _mock_handler(request: httpx.Request) -> httpx.Response:
        seen_paths.append(request.url.path)
        assert request.headers.get("X-Vision-Edge-Token") == env_token
        return httpx.Response(201 if request.url.path.endswith("/ingest") else 200)

    mock_http = httpx.Client(transport=httpx.MockTransport(_mock_handler))
    results = run_edge_node(loaded, dry_run=True, max_frames=2, http_client=mock_http)
    assert len(results) == 1
    assert results[0]["sent"] >= 2
    assert results[0]["heartbeats_ok"] == 2
    assert results[0]["pending_offline"] == 0
    assert "/api/v1/vision/edge/ingest" in seen_paths
    assert "/api/v1/vision/edge/heartbeat" in seen_paths


def test_vision_benchmark_metrics() -> None:
    gt = [
        GroundTruthBox("f1", "person", 0.3, 0.5, 0.1, 0.2),
        GroundTruthBox("f1", "cup_tray", 0.7, 0.4, 0.05, 0.05),
    ]
    preds = [
        PredictedBox("f1", "person", 0.305, 0.502, 0.1, 0.2, 0.95),
        PredictedBox("f1", "cup_tray", 0.701, 0.401, 0.05, 0.05, 0.88),
    ]
    report = evaluate_vision_benchmark(gt, preds, classes=("person", "cup_tray"))
    assert report["mAP50"] == 1.0
    assert report["people_counting_mae"] == 0.0


def test_onnx_decoder_supports_rtdetr_and_post_nms_layouts() -> None:
    # Layout A: Hugging Face RT-DETR 2-output (logits [1, Q, C], pred_boxes [1, Q, 4])
    det_rtdetr = ONNXCafeDetector(
        model_path="nonexistent.onnx",
        conf_threshold=0.45,
        class_map=CAFFEA_FINETUNED_CLASS_MAP,
    )
    logits = [[
        [3.0, -4.0, -4.0],   # class 0 (person), sigmoid(3.0) ~= 0.952
        [-4.0, 2.2, -4.0],   # class 1 (cup_tray), sigmoid(2.2) ~= 0.900
        [-4.0, -4.0, -3.0],  # low score -> filtered out
    ]]
    pred_boxes = [[
        [0.35, 0.50, 0.12, 0.24],
        [0.72, 0.40, 0.06, 0.08],
        [0.10, 0.10, 0.05, 0.05],
    ]]
    decoded_a = det_rtdetr.decode_outputs([logits, pred_boxes])
    assert len(decoded_a) == 2
    assert decoded_a[0][0] == "person"
    assert decoded_a[0][5] > 0.90
    assert decoded_a[1][0] == "cup_tray"

    # Layout B: Post-NMS 1-output (1, N, 6) [x1, y1, x2, y2, score, class_id]
    det_nms = ONNXCafeDetector(model_path="nonexistent.onnx", input_size=640, conf_threshold=0.40)
    nms_out = [[[64.0, 128.0, 192.0, 384.0, 0.88, 0.0]]]
    decoded_b = det_nms.decode_outputs([nms_out])
    assert len(decoded_b) == 1
    assert decoded_b[0][0] == "person"
    assert abs(decoded_b[0][1] - 0.20) < 0.01


def test_commercial_safe_dataset_builder_filters_and_privacy_gates() -> None:
    fake_coco = {
        "categories": [
            {"id": 1, "name": "person"},
            {"id": 47, "name": "cup"},
            {"id": 62, "name": "chair"},
            {"id": 3, "name": "car"},
        ],
        "images": [
            {
                "id": 10,
                "file_name": "000000000010.jpg",
                "width": 640,
                "height": 480,
                "coco_url": "https://images.cocodataset.org/val2017/000000000010.jpg",
            },
            {
                "id": 20,
                "file_name": "000000000020.jpg",
                "width": 640,
                "height": 480,
                "coco_url": "https://images.cocodataset.org/val2017/000000000020.jpg",
            },
        ],
        "annotations": [
            {"id": 1, "image_id": 10, "category_id": 1, "bbox": [10, 20, 100, 200], "iscrowd": 0},
            {"id": 2, "image_id": 10, "category_id": 47, "bbox": [300, 220, 40, 50], "iscrowd": 0},
            # Image 20 has only a car -> excluded by require_cafe_context=True
            {"id": 3, "image_id": 20, "category_id": 3, "bbox": [5, 5, 200, 100], "iscrowd": 0},
        ],
    }
    curated = filter_coco_to_cafe_dataset(fake_coco, require_cafe_context=True)
    assert len(curated["images"]) == 1
    assert len(curated["annotations"]) == 2
    assert {a["category_id"] for a in curated["annotations"]} == {0, 1}

    train_ds, val_ds, manifest = merge_and_split_datasets([curated], val_ratio=0.2)
    assert len(train_ds["categories"]) == 3
    assert len(val_ds["categories"]) == 3
    assert manifest["facial_recognition_disabled"] is True
    assert manifest["train_images"] + manifest["val_images"] == 1
    assert manifest["class_distribution"]["person"] == 1
    assert manifest["class_distribution"]["cup_tray"] == 1

    # Privacy gate MUST block facial recognition / biometric category names
    with pytest.raises(ValueError, match="Prohibited biometric"):
        filter_coco_to_cafe_dataset(
            {"categories": [{"id": 1, "name": "human_face"}], "images": [], "annotations": []}
        )

    # Host allowlist MUST reject arbitrary web scraping URLs
    assert validate_safe_coco_url("https://images.cocodataset.org/val2017/0001.jpg").startswith(
        "https://images.cocodataset.org/"
    )
    with pytest.raises(ValueError, match="Refusing untrusted"):
        validate_safe_coco_url("https://random-copyrighted-site.example/cafe.jpg")


def test_multi_camera_endurance_harness_outage_recovery_and_zero_disk_writes() -> None:
    report = run_endurance_benchmark(
        num_cameras=2,
        frames_per_camera=15,
        outage_every_requests=10,
        outage_duration_requests=3,
    )
    assert report["passed"] is True
    assert report["total_frames_processed"] == 30
    assert report["injected_http_503_outages"] > 0
    assert report["events_delivered"] > 0
    assert report["events_quarantined"] == 0
    assert report["zero_disk_media_files_verified"] is True
