"""Unit tests for the 24/7 Edge camera heartbeat schema and authentication guard."""

from __future__ import annotations

from httpx import AsyncClient

from app.schemas.phase11 import EdgeHeartbeatRequest


def test_edge_heartbeat_request_validation() -> None:
    req = EdgeHeartbeatRequest(
        edge_node_id="edge-anfa-01",
        edge_software_version="edge-worker-1.0.0",
        frames_processed=180,
        pending_offline_events=0,
        zero_disk_retention_verified=True,
    )
    assert req.edge_node_id == "edge-anfa-01"
    assert req.zero_disk_retention_verified is True


async def test_edge_heartbeat_rejects_missing_token(api_client: AsyncClient) -> None:
    resp = await api_client.post(
        "/api/v1/vision/edge/heartbeat",
        json={"edge_node_id": "edge-test-01", "frames_processed": 10},
    )
    assert resp.status_code == 401
