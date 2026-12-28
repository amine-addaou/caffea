"""Loopback-only in-RAM MJPEG live preview server for CAFFÉA Edge cameras.

Strict Law 09-08 / CNDP compliance:
- Frames stay 100% in RAM (zero disk writes, zero cloud video uploads).
- Receives frames AFTER PrivacyMaskPolygon blackouts have already been applied.
- Draws anonymous RT-DETR person bounding boxes (zero facial recognition).
- Bound strictly to host loopback (127.0.0.1:8765 via Docker port mapping).
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from statistics import median
from typing import Any

logger = logging.getLogger("caffea.edge.live_preview")


class EdgeLivePreviewHub:
    """Thread-safe in-RAM JPEG frame store + loopback MJPEG HTTP server."""

    def __init__(
        self,
        *,
        entry_confirm_seconds: float = 1.5,
        exit_grace_seconds: float = 5.0,
    ) -> None:
        self._lock = threading.Lock()
        self._latest_jpeg: bytes | None = None
        self._latest_by_cam: dict[str, bytes] = {}
        self._latest_dets_by_cam: dict[str, list[Any]] = {}
        self._latest_dets_ts_by_cam: dict[str, float] = {}
        self._entry_confirm_seconds = entry_confirm_seconds
        self._exit_grace_seconds = exit_grace_seconds

        # Airtight occupancy-invariant counter:
        # entries_total - exits_total == committed_occupancy >= 0 ALWAYS
        self._raw_window: deque[int] = deque(maxlen=5)
        self._committed_occupancy: int = 0
        self._pending_target: int | None = None
        self._pending_since: float = 0.0
        self._counter_since: float | None = None
        self._till_active: bool = False

        self._entries_total: int = 0
        self._exits_total: int = 0
        self._till_interactions_total: int = 0
        self._latest_stats: dict[str, Any] = {
            "persons_now": 0,
            "entries_total": 0,
            "exits_total": 0,
            "counter_queue": 0,
            "avg_wait_seconds": 0,
            "till_interactions": 0,
            "confidence": 0.0,
            "model_name": "rtdetr-r18-apache2-onnx",
            "updated_at": 0.0,
        }
        self._server: ThreadingHTTPServer | None = None

    def update_detections(self, camera_id: str, detections: list[Any]) -> None:
        """Update mathematically consistent occupancy, entries, exits & counter wait."""
        now = time.monotonic()
        persons = [d for d in detections if str(getattr(d, "label", "")) == "person"]
        instant_count = len(persons)
        avg_conf = (
            round(
                sum(float(getattr(d, "confidence", 0.0)) for d in persons) / instant_count,
                3,
            )
            if instant_count > 0
            else 0.0
        )

        counter_now = 0
        till_now = 0
        for det in persons:
            xc = float(getattr(det, "x_center", 0.0))
            yc = float(getattr(det, "y_center", 0.0))
            if xc >= 0.58 and yc <= 0.58:
                counter_now += 1
            elif xc >= 0.58 and yc > 0.58:
                till_now += 1

        with self._lock:
            self._latest_dets_by_cam[camera_id] = list(detections)
            self._latest_dets_ts_by_cam[camera_id] = now

            self._raw_window.append(instant_count)
            stable_count = round(float(median(self._raw_window)))

            if stable_count == self._committed_occupancy:
                self._pending_target = None
                self._pending_since = 0.0
            else:
                if self._pending_target != stable_count:
                    self._pending_target = stable_count
                    self._pending_since = now
                elapsed = now - self._pending_since
                if (
                    stable_count > self._committed_occupancy
                    and elapsed >= self._entry_confirm_seconds
                ):
                    delta = stable_count - self._committed_occupancy
                    self._entries_total += delta
                    self._committed_occupancy = stable_count
                    self._pending_target = None
                elif (
                    stable_count < self._committed_occupancy
                    and elapsed >= self._exit_grace_seconds
                ):
                    delta = self._committed_occupancy - stable_count
                    self._exits_total += delta
                    self._committed_occupancy = stable_count
                    self._pending_target = None

            # Counter wait timer & till interaction pulse
            if counter_now > 0:
                if self._counter_since is None:
                    self._counter_since = now
                avg_wait = round(now - self._counter_since)
            else:
                self._counter_since = None
                avg_wait = 0

            if till_now > 0 and not self._till_active:
                self._till_active = True
                self._till_interactions_total += 1
            elif till_now == 0:
                self._till_active = False

            self._latest_stats = {
                "persons_now": self._committed_occupancy,
                "entries_total": self._entries_total,
                "exits_total": self._exits_total,
                "counter_queue": counter_now,
                "avg_wait_seconds": avg_wait,
                "till_interactions": self._till_interactions_total,
                "confidence": avg_conf,
                "model_name": "rtdetr-r18-apache2-onnx",
                "updated_at": time.time(),
            }

    def get_stats(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._latest_stats)

    def update_frame(
        self,
        camera_id: str,
        raw_buffer: Any,
        detections: list[Any] | None = None,
    ) -> None:
        if raw_buffer is None:
            return
        try:
            import cv2  # type: ignore[import-not-found]
        except Exception:
            return

        if detections is not None:
            self.update_detections(camera_id, detections)
        now_m = time.monotonic()
        with self._lock:
            det_age = now_m - self._latest_dets_ts_by_cam.get(camera_id, 0.0)
            active_dets = (
                list(self._latest_dets_by_cam.get(camera_id, ())) if det_age <= 1.5 else []
            )

        try:
            canvas = raw_buffer.copy()
            h, w = canvas.shape[:2]
            if w > 640:
                scale = 640.0 / float(w)
                canvas = cv2.resize(canvas, (640, max(1, int(h * scale))))
                h, w = canvas.shape[:2]

            for det in active_dets:
                label = str(getattr(det, "label", "person"))
                conf = float(getattr(det, "confidence", 0.0))
                xc = float(getattr(det, "x_center", 0.0))
                yc = float(getattr(det, "y_center", 0.0))
                bw = float(getattr(det, "width", 0.0))
                bh = float(getattr(det, "height", 0.0))
                x1 = max(0, int((xc - bw / 2.0) * w))
                y1 = max(0, int((yc - bh / 2.0) * h))
                x2 = min(w - 1, int((xc + bw / 2.0) * w))
                y2 = min(h - 1, int((yc + bh / 2.0) * h))
                color = (128, 222, 74) if label == "person" else (74, 179, 234)
                cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)
                raw_tid = getattr(det, "track_id", None)
                tid_suffix = f" #{raw_tid}" if raw_tid is not None else ""
                tag = f"{'Client' if label == 'person' else label}{tid_suffix} {int(conf * 100)}%"
                cv2.rectangle(
                    canvas,
                    (x1, max(0, y1 - 22)),
                    (min(w - 1, x1 + 145), y1),
                    (13, 11, 10),
                    -1,
                )
                cv2.putText(
                    canvas,
                    tag,
                    (x1 + 5, max(14, y1 - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    color,
                    1,
                    cv2.LINE_AA,
                )

            ok, encoded = cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 65])
            if not ok:
                return
            jpg_bytes = bytes(encoded.tobytes())
            with self._lock:
                self._latest_jpeg = jpg_bytes
                self._latest_by_cam[camera_id] = jpg_bytes
        except Exception:
            logger.debug("Skipping live preview frame encode error", exc_info=True)

    def get_latest(self, camera_id: str | None = None) -> bytes | None:
        with self._lock:
            if camera_id and camera_id in self._latest_by_cam:
                return self._latest_by_cam[camera_id]
            return self._latest_jpeg

    def start_background(self, *, port: int = 8765) -> None:
        if self._server is not None:
            return
        host = os.getenv("CAFFEA_EDGE_PREVIEW_HOST", "127.0.0.1")
        hub = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _send_cors_headers(self) -> None:
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Cross-Origin-Resource-Policy", "cross-origin")
                self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")

            def do_GET(self) -> None:
                path = self.path.split("?")[0]
                if path == "/health":
                    body = b'{"status":"ok","mode":"loopback_mjpeg"}'
                    self.send_response(200)
                    self._send_cors_headers()
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return

                if path == "/stats.json":
                    body = json.dumps(hub.get_stats()).encode("utf-8")
                    self.send_response(200)
                    self._send_cors_headers()
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return

                if path == "/snapshot.jpg":
                    jpg = hub.get_latest()
                    if not jpg:
                        self.send_response(503)
                        self._send_cors_headers()
                        self.end_headers()
                        return
                    self.send_response(200)
                    self._send_cors_headers()
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Content-Length", str(len(jpg)))
                    self.end_headers()
                    self.wfile.write(jpg)
                    return

                if path == "/live.mjpg":
                    self.send_response(200)
                    self._send_cors_headers()
                    self.send_header(
                        "Content-Type", "multipart/x-mixed-replace; boundary=frame"
                    )
                    self.end_headers()
                    try:
                        while True:
                            jpg = hub.get_latest()
                            if jpg:
                                header = (
                                    b"--frame\r\n"
                                    b"Content-Type: image/jpeg\r\n"
                                    + f"Content-Length: {len(jpg)}\r\n\r\n".encode("ascii")
                                )
                                self.wfile.write(header + jpg + b"\r\n")
                                self.wfile.flush()
                            time.sleep(0.032)
                    except OSError:
                        return

                self.send_response(404)
                self._send_cors_headers()
                self.end_headers()

        try:
            self._server = ThreadingHTTPServer((host, port), _Handler)
            thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            thread.start()
            logger.info("Local loopback live preview ready on http://127.0.0.1:%d/live.mjpg", port)
        except OSError as exc:
            logger.warning("Could not start local live preview server on port %d: %s", port, exc)

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
