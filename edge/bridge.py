"""CAFFÉA Bridge — Zero-Docker native daemon for café CCTV / IP cameras (Hikvision, Dahua, NVR).

Designed for non-technical café owners:
- ZERO Docker, ZERO .env files, ZERO config.json editing, ZERO vis_... token copy-paste.
- Pairs ONCE using a 6-digit code displayed on https://caffea-ma.vercel.app/fr/vision.
- Automatically discovers Hikvision/Dahua/Tapo/Uniview cameras via ONVIF on the café LAN.
- Automatically syncs added, updated, or deleted cameras from the cloud every 20 seconds.
- Runs commercial-safe Apache-2.0 RT-DETR locally (0 video uploaded to cloud, Law 09-08 compliant).
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import sys
import threading
import time
from pathlib import Path
from typing import Any

import httpx

from edge.camera.stream import OpenCVRTSPFrameSource, PrivacyMaskPolygon
from edge.monitoring.live_preview import EdgeLivePreviewHub
from edge.onvif_discovery import discover_onvif_cameras
from edge.processing.detector import COCO_CLASS_MAP, ONNXCafeDetector

logger = logging.getLogger("caffea.bridge")

DEFAULT_API_BASE = "https://caffea-ma.vercel.app/api/v1"
BRIDGE_VERSION = "caffea-bridge-1.0.0"


def _default_state_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.getenv("LOCALAPPDATA") or Path.home())
        return base / "CAFFEA-Bridge"
    return Path.home() / ".caffea-bridge"


def _load_state(state_file: Path) -> dict[str, Any]:
    if not state_file.exists():
        return {}
    try:
        return dict(json.loads(state_file.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}


def _save_state(state_file: Path, data: dict[str, Any]) -> None:
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _resolve_model_path() -> Path | None:
    candidates = [
        Path.cwd() / "edge" / "models" / "rtdetr-r18-apache2.onnx",
        Path.cwd() / "models" / "rtdetr-r18-apache2.onnx",
        _default_state_dir() / "models" / "rtdetr-r18-apache2.onnx",
    ]
    for p in candidates:
        if p.exists():
            return p
    return None


def _pair_with_code(api_base: str, pairing_code: str) -> dict[str, Any]:
    url = f"{api_base.rstrip('/')}/vision/bridge/pair"
    resp = httpx.post(
        url,
        json={"pairing_code": pairing_code.strip(), "software_version": BRIDGE_VERSION},
        timeout=20.0,
    )
    resp.raise_for_status()
    return dict(resp.json())


def _parse_masks(raw_masks: list[dict[str, Any]]) -> tuple[PrivacyMaskPolygon, ...]:
    result: list[PrivacyMaskPolygon] = []
    for idx, m in enumerate(raw_masks):
        raw_pts = m.get("polygon") or m.get("points") or []
        pts = tuple((float(p[0]), float(p[1])) for p in raw_pts if len(p) >= 2)
        if len(pts) >= 3:
            result.append(
                PrivacyMaskPolygon(
                    mask_id=str(m.get("mask_id") or f"mask_{idx}"),
                    reason=str(m.get("reason") or "Law 09-08 mask"),
                    points=pts,
                )
            )
    return tuple(result)


class _ManagedCameraWorker:
    """Runs one café IP camera stream with zero-lag preview + RT-DETR + cloud telemetry."""

    def __init__(
        self,
        *,
        api_base: str,
        bridge_token: str,
        cam_spec: dict[str, Any],
        model_path: Path | None,
        preview_hub: EdgeLivePreviewHub,
    ) -> None:
        self.api_base = api_base.rstrip("/")
        self.bridge_token = bridge_token
        self.cam_spec = cam_spec
        self.camera_id = str(cam_spec["camera_id"])
        self.rtsp_url = str(cam_spec.get("rtsp_url") or "")
        self.model_path = model_path
        self.preview_hub = preview_hub
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()

    def _run(self) -> None:
        if not self.rtsp_url:
            return
        masks = _parse_masks(list(self.cam_spec.get("privacy_mask_zones") or []))
        source = OpenCVRTSPFrameSource(
            rtsp_url=self.rtsp_url,
            target_fps=4.0,
            privacy_masks=masks,
            on_live_frame=lambda buf: self.preview_hub.update_frame(self.camera_id, buf),
        )
        detector = (
            ONNXCafeDetector(model_path=self.model_path, class_map=COCO_CLASS_MAP)
            if self.model_path is not None
            else None
        )
        enabled = set(self.cam_spec.get("enabled_modules") or [])
        last_sent = 0.0
        prev_entries = 0
        prev_exits = 0
        prev_till = 0

        with httpx.Client(timeout=15.0) as client:
            for frame in source.iter_frames(max_frames=0):
                if self.stop_event.is_set():
                    break
                dets = detector.detect(frame) if detector is not None else []
                self.preview_hub.update_detections(self.camera_id, dets)

                now_m = time.monotonic()
                if now_m - last_sent < 10.0:
                    continue
                last_sent = now_m
                stats = self.preview_hub.get_stats()
                in_delta = max(0, int(stats["entries_total"]) - prev_entries)
                out_delta = max(0, int(stats["exits_total"]) - prev_exits)
                till_delta = max(0, int(stats["till_interactions"]) - prev_till)
                prev_entries = int(stats["entries_total"])
                prev_exits = int(stats["exits_total"])
                prev_till = int(stats["till_interactions"])

                headers = {"X-Vision-Bridge-Token": self.bridge_token}
                ingest_url = f"{self.api_base}/vision/bridge/cameras/{self.camera_id}/ingest"
                payloads: list[dict[str, object]] = []
                if "occupancy_intelligence" in enabled:
                    payloads.append(
                        {
                            "event_type": "occupancy_snapshot",
                            "zone_id": "z_seating_main",
                            "zone_name": "Salle Principale",
                            "occupancy_count": int(stats["persons_now"]),
                            "occupancy_capacity": 24,
                            "confidence": float(stats["confidence"] or 0.85),
                            "model_name": str(stats["model_name"]),
                            "edge_node_id": f"bridge-{self.camera_id[:8]}",
                        }
                    )
                if "people_counting" in enabled and (in_delta > 0 or out_delta > 0):
                    payloads.append(
                        {
                            "event_type": "people_count",
                            "zone_id": "z_seating_main",
                            "zone_name": "Salle Principale",
                            "people_in": in_delta,
                            "people_out": out_delta,
                            "confidence": float(stats["confidence"] or 0.85),
                            "model_name": str(stats["model_name"]),
                            "edge_node_id": f"bridge-{self.camera_id[:8]}",
                        }
                    )
                if "counter_eye" in enabled:
                    payloads.append(
                        {
                            "event_type": "counter_eye",
                            "zone_id": "z_pickup",
                            "zone_name": "Retrait Comptoir",
                            "counter_stage": "pickup",
                            "queue_length": int(stats["counter_queue"]),
                            "avg_wait_seconds": int(stats["avg_wait_seconds"]),
                            "confidence": float(stats["confidence"] or 0.85),
                            "model_name": str(stats["model_name"]),
                            "edge_node_id": f"bridge-{self.camera_id[:8]}",
                        }
                    )
                if "smart_till_check" in enabled and till_delta > 0:
                    payloads.append(
                        {
                            "event_type": "smart_till_check",
                            "zone_id": "z_till",
                            "zone_name": "Zone Caisse",
                            "observed_till_interactions": till_delta,
                            "window_minutes": 5,
                            "confidence": float(stats["confidence"] or 0.85),
                            "model_name": str(stats["model_name"]),
                            "edge_node_id": f"bridge-{self.camera_id[:8]}",
                        }
                    )
                for p in payloads:
                    try:
                        client.post(ingest_url, json=p, headers=headers)
                    except httpx.HTTPError:
                        logger.debug("Transient bridge ingest error for %s", self.camera_id)


def run_bridge(*, api_base: str, pairing_code: str | None = None) -> None:
    """Main Zero-Docker CAFFÉA Bridge loop (ONVIF auto-discovery + cloud camera sync)."""
    state_file = _default_state_dir() / "bridge_state.json"
    state = _load_state(state_file)

    if pairing_code or not state.get("bridge_token"):
        code = pairing_code or input(
            "Entrez le code d'appairage a 6 chiffres affiche dans CAFFEA (/fr/vision) : "
        ).strip()
        paired = _pair_with_code(api_base, code)
        state = {
            "api_base_url": paired.get("api_base_url", api_base),
            "bridge_id": paired["bridge_id"],
            "branch_id": paired["branch_id"],
            "bridge_name": paired["bridge_name"],
            "bridge_token": paired["bridge_token"],
        }
        _save_state(state_file, state)
        logger.info("CAFFEA Bridge connecte avec succes (%s) !", state["bridge_name"])

    active_api = str(state.get("api_base_url") or api_base).rstrip("/")
    bridge_token = str(state["bridge_token"])
    headers = {"X-Vision-Bridge-Token": bridge_token}

    preview_hub = EdgeLivePreviewHub()
    preview_hub.start_background(port=8765)
    model_path = _resolve_model_path()
    workers: dict[str, tuple[str, _ManagedCameraWorker]] = {}
    stop_event = threading.Event()

    def _on_stop(_sig: int, _frame: Any) -> None:
        stop_event.set()

    signal.signal(signal.SIGINT, _on_stop)
    signal.signal(signal.SIGTERM, _on_stop)

    last_onvif = 0.0
    try:
        with httpx.Client(timeout=20.0) as client:
            while not stop_event.is_set():
                now_m = time.monotonic()
                # 1. Auto-discover ONVIF cameras on café LAN every 60s
                if now_m - last_onvif >= 60.0:
                    last_onvif = now_m
                    found = discover_onvif_cameras(timeout_seconds=2.5)
                    try:
                        client.post(
                            f"{active_api}/vision/bridge/discovered",
                            json={
                                "cameras": [c.to_payload() for c in found],
                                "software_version": BRIDGE_VERSION,
                            },
                            headers=headers,
                        )
                    except httpx.HTTPError:
                        logger.debug("Could not report ONVIF discovery; will retry.")

                # 2. Fetch desired cameras from cloud (auto-sync adds/edits/deletes!)
                try:
                    resp = client.get(
                        f"{active_api}/vision/bridge/desired-state", headers=headers
                    )
                    if resp.status_code == 200:
                        desired = resp.json().get("cameras", [])
                        desired_ids: set[str] = set()
                        for cam in desired:
                            cid = str(cam["camera_id"])
                            desired_ids.add(cid)
                            sig = json.dumps(
                                {
                                    "rtsp_url": cam.get("rtsp_url"),
                                    "enabled_modules": cam.get("enabled_modules"),
                                },
                                sort_keys=True,
                            )
                            existing = workers.get(cid)
                            if existing is not None and existing[0] == sig:
                                continue
                            if existing is not None:
                                existing[1].stop()
                            worker = _ManagedCameraWorker(
                                api_base=active_api,
                                bridge_token=bridge_token,
                                cam_spec=cam,
                                model_path=model_path,
                                preview_hub=preview_hub,
                            )
                            worker.start()
                            workers[cid] = (sig, worker)
                            logger.info(
                                "Camera active synchronisee depuis CAFFEA : %s", cam["name"]
                            )

                        for old_cid in list(workers.keys()):
                            if old_cid not in desired_ids:
                                workers.pop(old_cid)[1].stop()
                                logger.info("Camera retiree a distance : %s", old_cid)
                except httpx.HTTPError:
                    logger.debug("Transient cloud sync error; retrying in 20s.")

                stop_event.wait(20.0)
    finally:
        for _, w in workers.values():
            w.stop()
        preview_hub.stop()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    parser = argparse.ArgumentParser(description="CAFFÉA Bridge (Zero-Docker CCTV Connector)")
    parser.add_argument("--api", default=DEFAULT_API_BASE, help="CAFFÉA API base URL")
    parser.add_argument("--code", default=None, help="6-digit pairing code from /fr/vision")
    args = parser.parse_args()
    run_bridge(api_base=args.api, pairing_code=args.code)


if __name__ == "__main__":
    main()
