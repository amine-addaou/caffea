"""Typed JSON configuration loader for 24/7 CAFFÉA Edge Camera Nodes.

Resolves `${ENV_VAR}` placeholders cleanly at runtime so RTSP credentials and
`X-Vision-Edge-Token` secrets never appear in plain text config files.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from edge.camera.stream import PrivacyMaskPolygon
from edge.processing.detector import OperationalZone

_ENV_PATTERN = re.compile(r"\$\{([A-Z0-9_]+)\}")


def _expand_env_vars(value: Any) -> Any:
    if isinstance(value, str):
        return _ENV_PATTERN.sub(lambda m: os.environ.get(m.group(1), ""), value)
    if isinstance(value, list):
        return [_expand_env_vars(item) for item in value]
    if isinstance(value, dict):
        return {k: _expand_env_vars(v) for k, v in value.items()}
    return value


@dataclass(frozen=True)
class EdgeCameraConfig:
    camera_id: str
    name: str
    rtsp_url: str
    edge_ingest_token: str
    enabled_modules: tuple[str, ...] = ("people_counting", "occupancy_intelligence")
    target_fps: float = 3.0
    model_path: str | None = None
    model_class_profile: Literal["coco", "caffea_finetuned"] = "coco"
    zones: tuple[OperationalZone, ...] = field(default_factory=tuple)
    privacy_masks: tuple[PrivacyMaskPolygon, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class EdgeNodeConfig:
    api_base_url: str
    edge_node_id: str
    sqlite_outbox_path: str = "/var/lib/caffea-edge/outbox.sqlite3"
    sync_interval_seconds: float = 5.0
    heartbeat_interval_seconds: float = 60.0
    software_version: str = "edge-worker-1.0.0"
    cameras: tuple[EdgeCameraConfig, ...] = field(default_factory=tuple)


def load_edge_config(path: str | Path) -> EdgeNodeConfig:
    """Load and validate an EdgeNodeConfig JSON file with ${ENV_VAR} expansion."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    data = _expand_env_vars(raw)

    cameras: list[EdgeCameraConfig] = []
    for cam in data.get("cameras", []):
        zones = tuple(
            OperationalZone(
                zone_id=str(z["zone_id"]),
                name=str(z["name"]),
                zone_type=z["zone_type"],
                polygon=tuple((float(p[0]), float(p[1])) for p in z.get("polygon", [])),
                capacity=int(z["capacity"]) if z.get("capacity") is not None else None,
            )
            for z in cam.get("zones", [])
        )
        masks = tuple(
            PrivacyMaskPolygon(
                mask_id=str(m["mask_id"]),
                reason=str(m.get("reason", "privacy_mask")),
                points=tuple((float(p[0]), float(p[1])) for p in m.get("points", [])),
            )
            for m in cam.get("privacy_masks", [])
        )
        cameras.append(
            EdgeCameraConfig(
                camera_id=str(cam["camera_id"]),
                name=str(cam.get("name", cam["camera_id"])),
                rtsp_url=str(cam.get("rtsp_url", "")),
                edge_ingest_token=str(cam.get("edge_ingest_token", "")),
                enabled_modules=tuple(cam.get("enabled_modules", ("people_counting",))),
                target_fps=float(cam.get("target_fps", 3.0)),
                model_path=str(cam["model_path"]) if cam.get("model_path") else None,
                model_class_profile=(
                    "caffea_finetuned"
                    if cam.get("model_class_profile") == "caffea_finetuned"
                    else "coco"
                ),
                zones=zones,
                privacy_masks=masks,
            )
        )

    return EdgeNodeConfig(
        api_base_url=str(data.get("api_base_url", "https://caffea-ma.vercel.app/api/v1")),
        edge_node_id=str(data.get("edge_node_id", "edge-cafe-01")),
        sqlite_outbox_path=str(
            data.get("sqlite_outbox_path", "/var/lib/caffea-edge/outbox.sqlite3")
        ),
        sync_interval_seconds=float(data.get("sync_interval_seconds", 5.0)),
        heartbeat_interval_seconds=float(data.get("heartbeat_interval_seconds", 60.0)),
        software_version=str(data.get("software_version", "edge-worker-1.0.0")),
        cameras=tuple(cameras),
    )
