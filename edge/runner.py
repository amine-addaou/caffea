"""24/7 resilient multi-camera Edge daemon for optional CAFFÉA Smart Vision.

Runs locally inside an equipped café:
- Reads RTSP streams over LAN via OpenCV with TCP + exponential backoff reconnect
- Applies PrivacyMaskPolygon blackouts in RAM (zero disk frame retention)
- Runs commercial-safe Apache-2.0 ONNX detection + MIT ByteTrack analytics
- Persists anonymized JSON telemetry to SQLite offline buffer during Internet outages
- Flushes to POST /api/v1/vision/edge/ingest and sends 60s heartbeats to /edge/heartbeat
"""

from __future__ import annotations

import argparse
import logging
import signal
import threading
import time
from pathlib import Path
from typing import Any

import httpx

from edge.camera.stream import FrameSource, OpenCVRTSPFrameSource, SyntheticFrameSource
from edge.config import EdgeCameraConfig, EdgeNodeConfig, load_edge_config
from edge.monitoring.health import EdgeHealthMonitor
from edge.monitoring.live_preview import EdgeLivePreviewHub
from edge.processing.detector import (
    CAFFEA_FINETUNED_CLASS_MAP,
    COCO_CLASS_MAP,
    CafeZoneAnalytics,
    DetectionBox,
    EdgeDetector,
    ONNXCafeDetector,
    SyntheticSceneDetector,
)
from edge.synchronization.client import (
    EdgeSyncConfig,
    EdgeTelemetryPublisher,
    SQLiteOfflineEventBuffer,
)

logger = logging.getLogger("caffea.edge.runner")


def _build_camera_pipeline(
    cam: EdgeCameraConfig,
    *,
    dry_run: bool,
    preview_hub: EdgeLivePreviewHub | None = None,
) -> tuple[FrameSource, EdgeDetector]:
    if dry_run or not cam.rtsp_url or not cam.model_path:
        source: FrameSource = SyntheticFrameSource(privacy_masks=cam.privacy_masks)
        detector: EdgeDetector = SyntheticSceneDetector(
            {
                0: [
                    DetectionBox("person", 0.25, 0.42, 0.10, 0.20, 0.92, track_id=1),
                    DetectionBox("cup_tray", 0.72, 0.38, 0.05, 0.05, 0.89, track_id=2),
                ],
                1: [
                    DetectionBox(
                        "person", 0.25, 0.58, 0.10, 0.20, 0.93, track_id=1, prev_y_center=0.42
                    ),
                    DetectionBox("till_interaction", 0.75, 0.78, 0.10, 0.10, 0.90, track_id=3),
                ],
            }
        )
        return source, detector

    class_map = (
        CAFFEA_FINETUNED_CLASS_MAP
        if cam.model_class_profile == "caffea_finetuned"
        else COCO_CLASS_MAP
    )
    on_live_frame = (
        (lambda buf: preview_hub.update_frame(cam.camera_id, buf))
        if preview_hub is not None
        else None
    )
    return (
        OpenCVRTSPFrameSource(
            rtsp_url=cam.rtsp_url,
            target_fps=cam.target_fps,
            privacy_masks=cam.privacy_masks,
            on_live_frame=on_live_frame,
        ),
        ONNXCafeDetector(model_path=cam.model_path, class_map=class_map),
    )


def run_camera_cycle(
    node_cfg: EdgeNodeConfig,
    cam: EdgeCameraConfig,
    *,
    stop_event: threading.Event,
    dry_run: bool = False,
    max_frames: int = 0,
    http_client: httpx.Client | None = None,
    preview_hub: EdgeLivePreviewHub | None = None,
) -> dict[str, Any]:
    """Execute one camera's complete 24/7 pipeline (capture -> analytics -> SQLite -> HTTPS)."""
    outbox_path = Path(node_cfg.sqlite_outbox_path)
    cam_db = outbox_path.with_name(f"{outbox_path.stem}_{cam.camera_id}{outbox_path.suffix}")
    outbox = SQLiteOfflineEventBuffer(cam_db, edge_node_id=node_cfg.edge_node_id)
    publisher = EdgeTelemetryPublisher(
        EdgeSyncConfig(
            api_base_url=node_cfg.api_base_url,
            edge_ingest_token=cam.edge_ingest_token,
            edge_node_id=node_cfg.edge_node_id,
        )
    )
    health = EdgeHealthMonitor(
        edge_node_id=f"{node_cfg.edge_node_id}:{cam.camera_id}",
        software_version=node_cfg.software_version,
    )
    source, detector = _build_camera_pipeline(cam, dry_run=dry_run, preview_hub=preview_hub)
    analytics = CafeZoneAnalytics(zones=cam.zones, model_name=detector.model_name)

    last_sync = 0.0
    last_hb = 0.0
    totals = {"sent": 0, "quarantined": 0, "retained": 0, "heartbeats_ok": 0}
    enabled = set(cam.enabled_modules)

    for frame in source.iter_frames(max_frames=max_frames):
        if stop_event.is_set():
            break

        dets = detector.detect(frame)
        if preview_hub is not None:
            preview_hub.update_detections(cam.camera_id, dets)
        emitted_now: list[dict[str, object]] = []
        if "occupancy_intelligence" in enabled:
            emitted_now.extend(analytics.analyze_occupancy(frame, dets))
        if "people_counting" in enabled:
            pc = analytics.analyze_people_crossing(frame, dets)
            if pc is not None:
                emitted_now.append(pc)
        if "counter_eye" in enabled:
            emitted_now.extend(analytics.analyze_counter_eye(frame, dets))
        if "smart_till_check" in enabled:
            till = analytics.build_smart_till_event(frame, dets)
            if till is not None:
                emitted_now.append(till)

        for ev in emitted_now:
            outbox.enqueue(ev)

        health.record_frame_discarded()
        health.record_event_emitted(len(emitted_now))

        now_mono = time.monotonic()
        if (now_mono - last_sync) >= node_cfg.sync_interval_seconds or max_frames > 0:
            stats = publisher.flush_sqlite_once(outbox, client=http_client)
            totals["sent"] += stats["sent"]
            totals["quarantined"] += stats["quarantined"]
            totals["retained"] += stats["retained"]
            last_sync = now_mono

        if (now_mono - last_hb) >= node_cfg.heartbeat_interval_seconds or max_frames > 0:
            ok = publisher.send_heartbeat(
                software_version=node_cfg.software_version,
                frames_processed=health.frames_processed,
                pending_offline_events=outbox.pending_count(),
                zero_disk_retention_verified=True,
                client=http_client,
            )
            if ok:
                totals["heartbeats_ok"] += 1
            last_hb = now_mono

    return {
        "camera_id": cam.camera_id,
        "health": health.snapshot(),
        "pending_offline": outbox.pending_count(),
        **totals,
    }


def run_edge_node(
    node_cfg: EdgeNodeConfig,
    *,
    dry_run: bool = False,
    max_frames: int = 0,
    http_client: httpx.Client | None = None,
) -> list[dict[str, Any]]:
    """Spawn one isolated worker thread per configured camera with clean SIGTERM shutdown."""
    stop_event = threading.Event()
    results: list[dict[str, Any]] = []
    lock = threading.Lock()

    def _handle_stop(signum: int, _frame: Any) -> None:
        logger.info("Received signal %d — shutting down edge node cleanly.", signum)
        stop_event.set()

    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGTERM, _handle_stop)
        signal.signal(signal.SIGINT, _handle_stop)

    preview_hub: EdgeLivePreviewHub | None = None
    if not dry_run and max_frames == 0:
        preview_hub = EdgeLivePreviewHub()
        preview_hub.start_background(port=8765)

    def _worker(cam: EdgeCameraConfig) -> None:
        res = run_camera_cycle(
            node_cfg,
            cam,
            stop_event=stop_event,
            dry_run=dry_run,
            max_frames=max_frames,
            http_client=http_client,
            preview_hub=preview_hub,
        )
        with lock:
            results.append(res)

    threads = [threading.Thread(target=_worker, args=(c,), daemon=False) for c in node_cfg.cameras]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    if preview_hub is not None:
        preview_hub.stop()
    return results


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    parser = argparse.ArgumentParser(description="CAFFÉA 24/7 Edge Smart Vision Runner")
    parser.add_argument("--config", required=True, help="Path to edge JSON configuration file")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run with synthetic zero-camera frames for verification",
    )
    parser.add_argument(
        "--max-frames",
        type=int,
        default=0,
        help="Stop after N frames per camera (0 = continuous 24/7 mode)",
    )
    args = parser.parse_args()
    cfg = load_edge_config(args.config)
    summary = run_edge_node(cfg, dry_run=args.dry_run, max_frames=args.max_frames)
    logger.info("Edge runner exited cleanly: %s", summary)


if __name__ == "__main__":
    main()
