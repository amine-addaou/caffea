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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

logger = logging.getLogger("caffea.edge.live_preview")


class EdgeLivePreviewHub:
    """Thread-safe in-RAM JPEG frame store + loopback MJPEG HTTP server."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._latest_jpeg: bytes | None = None
        self._latest_by_cam: dict[str, bytes] = {}
        self._latest_dets_by_cam: dict[str, list[Any]] = {}
        self._prev_person_count: int = 0
        self._entries_total: int = 0
        self._exits_total: int = 0
        self._latest_stats: dict[str, Any] = {
            "persons_now": 0,
            "entries_total": 0,
            "exits_total": 0,
            "confidence": 0.0,
            "model_name": "rtdetr-r18-apache2-onnx",
            "updated_at": 0.0,
        }
        self._server: ThreadingHTTPServer | None = None

    def update_detections(self, camera_id: str, detections: list[Any]) -> None:
        """Cache latest RT-DETR detections and live counts for 30 FPS overlay & /stats.json."""
        persons = [d for d in detections if str(getattr(d, "label", "")) == "person"]
        count = len(persons)
        avg_conf = (
            round(
                sum(float(getattr(d, "confidence", 0.0)) for d in persons) / count,
                3,
            )
            if count > 0
            else 0.0
        )
        with self._lock:
            self._latest_dets_by_cam[camera_id] = list(detections)
            if count > self._prev_person_count:
                self._entries_total += count - self._prev_person_count
            elif count < self._prev_person_count:
                self._exits_total += self._prev_person_count - count
            self._prev_person_count = count
            self._latest_stats = {
                "persons_now": count,
                "entries_total": self._entries_total,
                "exits_total": self._exits_total,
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
        with self._lock:
            active_dets = list(self._latest_dets_by_cam.get(camera_id, ()))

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
                tag = f"{'Personne' if label == 'person' else label} {int(conf * 100)}%"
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
