"""Phase 11 live PostgreSQL 18 integration, privacy, CNDP gate & RLS security tests."""

from __future__ import annotations

import os
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.dependencies import reset_rate_limiter
from app.database.session import dispose_engine, tenant_scoped_session
from app.main import app

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(
        os.getenv("RUN_PG_TESTS") != "1",
        reason="Set RUN_PG_TESTS=1 against a migrated PostgreSQL 18 instance to run live DB tests.",
    ),
]


async def _register_owner_and_org(
    client: AsyncClient, *, email: str, cafe_name: str
) -> dict[str, str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": f"Owner {cafe_name}",
            "email": email,
            "password": "StrongPassword!2026#Vision",
            "preferred_locale": "fr",
            "country": "MA",
            "timezone": "Africa/Casablanca",
        },
    )
    assert reg.status_code == 201, reg.text
    verify = await client.post(
        "/api/v1/auth/verify-email",
        json={"token": reg.json()["dev_verification_token"]},
    )
    assert verify.status_code == 200

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword!2026#Vision"},
    )
    assert login.status_code == 200
    csrf = login.json()["csrf_token"]

    org_resp = await client.post(
        "/api/v1/organizations",
        json={
            "name": cafe_name,
            "primary_branch_name": f"{cafe_name} Main",
            "primary_branch_code": "MAIN",
            "country": "MA",
            "city": "Casablanca",
            "currency": "MAD",
            "timezone": "Africa/Casablanca",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert org_resp.status_code == 201, org_resp.text
    org_id = org_resp.json()["id"]

    branches = await client.get("/api/v1/branches")
    assert branches.status_code == 200
    branch_id = branches.json()[0]["id"]
    return {"csrf": csrf, "org_id": org_id, "branch_id": branch_id}


async def test_phase11_optional_vision_cndp_gate_smart_till_and_rls() -> None:
    reset_rate_limiter()
    await dispose_engine()
    suffix = uuid.uuid4().hex[:8]
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://localhost") as owner_a:
        ctx_a = await _register_owner_and_org(
            owner_a, email=f"vision_a_{suffix}@example.com", cafe_name=f"Cafe Vision A {suffix}"
        )
        headers_a = {"X-CSRF-Token": ctx_a["csrf"]}

        # 1. Zero-camera core guarantee: works cleanly with 0 cameras
        ov0 = await owner_a.get("/api/v1/vision/overview")
        assert ov0.status_code == 200, ov0.text
        ov0_data = ov0.json()
        assert ov0_data["camera_required"] is False
        assert ov0_data["module_enabled"] is False
        assert ov0_data["facial_recognition_allowed"] is False
        assert ov0_data["total_cameras"] == 0

        # 2. Invalid non-RTSP URL rejected & retention > 90 days rejected
        bad_rtsp = await owner_a.post(
            "/api/v1/vision/cameras",
            json={
                "branch_id": ctx_a["branch_id"],
                "name": "Bad Scheme Cam",
                "location_label": "Door",
                "rtsp_url": "file:///etc/passwd",
            },
            headers=headers_a,
        )
        assert bad_rtsp.status_code == 422

        bad_retention = await owner_a.post(
            "/api/v1/vision/cameras",
            json={
                "branch_id": ctx_a["branch_id"],
                "name": "Over Retention Cam",
                "location_label": "Door",
                "retention_days": 120,
            },
            headers=headers_a,
        )
        assert bad_retention.status_code == 422

        # 3. Register camera with RTSP credentials — verify encrypted at rest & masked in response
        secret_rtsp_pw = "UltraSecretCamPass99!"
        cam_create = await owner_a.post(
            "/api/v1/vision/cameras",
            json={
                "branch_id": ctx_a["branch_id"],
                "name": "Counter & Entrance Cam",
                "location_label": "Espresso Bar",
                "camera_role": "multi_purpose",
                "rtsp_url": f"rtsp://admin:{secret_rtsp_pw}@192.168.10.42:554/h264/ch1",
                "enabled_modules": [
                    "people_counting",
                    "occupancy_intelligence",
                    "smart_till_check",
                ],
                "zones": [
                    {
                        "zone_id": "z_till",
                        "name": "Main Till",
                        "zone_type": "till_zone",
                        "polygon": [[0.5, 0.5], [0.9, 0.5], [0.9, 0.9], [0.5, 0.9]],
                    }
                ],
                "retention_days": 0,
            },
            headers=headers_a,
        )
        assert cam_create.status_code == 201, cam_create.text
        cam_body = cam_create.json()
        camera_id = cam_body["camera"]["id"]
        edge_token_1 = cam_body["edge_ingest_token"]
        assert secret_rtsp_pw not in cam_create.text
        assert cam_body["camera"]["rtsp_host_masked"] == "rtsp://***@192.168.10.42:554/***"
        assert cam_body["camera"]["facial_recognition_disabled"] is True
        assert cam_body["camera"]["status"] == "configured"

        # Verify encrypted RTSP in DB does NOT contain plaintext password & facial CHECK holds
        async with tenant_scoped_session(uuid.UUID(ctx_a["org_id"])) as db:
            enc_val = (
                await db.execute(
                    text("SELECT rtsp_url_encrypted FROM camera_devices WHERE id = :cid"),
                    {"cid": camera_id},
                )
            ).scalar_one()
            assert enc_val is not None
            assert secret_rtsp_pw not in enc_val

            with pytest.raises(SQLAlchemyError):
                await db.execute(
                    text(
                        "UPDATE camera_devices SET facial_recognition_disabled = FALSE "
                        "WHERE id = :cid"
                    ),
                    {"cid": camera_id},
                )

        # 4. CNDP / Law 09-08 legal gate blocks activation until acknowledged + signage confirmed
        premature_activate = await owner_a.patch(
            f"/api/v1/vision/cameras/{camera_id}",
            json={"status": "active"},
            headers=headers_a,
        )
        assert premature_activate.status_code == 422
        assert premature_activate.json()["code"] == "vision_cndp_gate_required"

        # Edge ingest while camera is not active is rejected (403)
        async with AsyncClient(transport=transport, base_url="http://localhost") as edge_client:
            inactive_ingest = await edge_client.post(
                "/api/v1/vision/edge/ingest",
                json={"event_type": "people_count", "people_in": 3, "people_out": 1},
                headers={"X-Vision-Edge-Token": edge_token_1},
            )
            assert inactive_ingest.status_code == 403

        # Confirm Morocco Law 09-08 / CNDP review & signage, then activate camera
        cndp_ack = await owner_a.post(
            f"/api/v1/vision/cameras/{camera_id}/cndp-acknowledge",
            json={
                "cndp_review_acknowledged": True,
                "public_signage_confirmed": True,
                "cndp_declaration_reference": "CNDP-MA-2026-DEMO-01",
            },
            headers=headers_a,
        )
        assert cndp_ack.status_code == 200, cndp_ack.text
        assert cndp_ack.json()["cndp_review_acknowledged"] is True

        activated = await owner_a.patch(
            f"/api/v1/vision/cameras/{camera_id}",
            json={"status": "active"},
            headers=headers_a,
        )
        assert activated.status_code == 200
        assert activated.json()["status"] == "active"

        # 5. Edge ingestion tests: auth failure, biometric rejection, disabled module, valid events
        async with AsyncClient(transport=transport, base_url="http://localhost") as edge_client:
            no_tok = await edge_client.post(
                "/api/v1/vision/edge/ingest",
                json={"event_type": "people_count", "people_in": 2, "people_out": 0},
            )
            assert no_tok.status_code == 401

            # Prohibited biometric/face metadata rejected with 422
            biometric_attempt = await edge_client.post(
                "/api/v1/vision/edge/ingest",
                json={
                    "event_type": "people_count",
                    "people_in": 1,
                    "metadata_json": {"face_embedding": [0.1, 0.2]},
                },
                headers={"X-Vision-Edge-Token": edge_token_1},
            )
            assert biometric_attempt.status_code == 422

            # Disabled module (`counter_eye`) rejected with 403
            disabled_mod = await edge_client.post(
                "/api/v1/vision/edge/ingest",
                json={"event_type": "counter_eye", "counter_stage": "pickup", "queue_length": 3},
                headers={"X-Vision-Edge-Token": edge_token_1},
            )
            assert disabled_mod.status_code == 403

            # Valid People Counting & Occupancy telemetry
            pc_ok = await edge_client.post(
                "/api/v1/vision/edge/ingest",
                json={"event_type": "people_count", "people_in": 7, "people_out": 3},
                headers={"X-Vision-Edge-Token": edge_token_1},
            )
            assert pc_ok.status_code == 201, pc_ok.text
            pc_event_id = pc_ok.json()["event_id"]

            occ_ok = await edge_client.post(
                "/api/v1/vision/edge/ingest",
                json={
                    "event_type": "occupancy_snapshot",
                    "zone_id": "z_terrace",
                    "zone_name": "Terrace",
                    "occupancy_count": 14,
                    "occupancy_capacity": 20,
                },
                headers={"X-Vision-Edge-Token": edge_token_1},
            )
            assert occ_ok.status_code == 201

            # 6. Smart Till Check: 0 POS orders vs 4 observed interactions -> human review alert
            till_ok = await edge_client.post(
                "/api/v1/vision/edge/ingest",
                json={
                    "event_type": "smart_till_check",
                    "zone_id": "z_till",
                    "zone_name": "Main Till",
                    "observed_till_interactions": 4,
                    "window_minutes": 15,
                    "confidence": "0.910",
                },
                headers={"X-Vision-Edge-Token": edge_token_1},
            )
            assert till_ok.status_code == 201, till_ok.text
            till_ack = till_ok.json()
            assert till_ack["review_alert_created"] is True
            # Minimal ack leaks ZERO internal POS figures back to the edge device
            assert "pos_orders_matched" not in till_ack
            assert "discrepancy_delta" not in till_ack

        # 7. Token rotation immediately revokes old token
        rotated = await owner_a.post(
            f"/api/v1/vision/cameras/{camera_id}/rotate-token", headers=headers_a
        )
        assert rotated.status_code == 200
        edge_token_2 = rotated.json()["edge_ingest_token"]
        assert edge_token_2 != edge_token_1

        async with AsyncClient(transport=transport, base_url="http://localhost") as edge_client:
            old_rejected = await edge_client.post(
                "/api/v1/vision/edge/ingest",
                json={"event_type": "people_count", "people_in": 1, "people_out": 0},
                headers={"X-Vision-Edge-Token": edge_token_1},
            )
            assert old_rejected.status_code == 401

            new_ok = await edge_client.post(
                "/api/v1/vision/edge/ingest",
                json={"event_type": "people_count", "people_in": 2, "people_out": 1},
                headers={"X-Vision-Edge-Token": edge_token_2},
            )
            assert new_ok.status_code == 201

            # 7b. 24/7 Edge heartbeat: old rotated token rejected (401), new token accepted (200)
            old_hb = await edge_client.post(
                "/api/v1/vision/edge/heartbeat",
                json={"edge_node_id": "edge-casa-01", "frames_processed": 120},
                headers={"X-Vision-Edge-Token": edge_token_1},
            )
            assert old_hb.status_code == 401

            new_hb = await edge_client.post(
                "/api/v1/vision/edge/heartbeat",
                json={
                    "edge_node_id": "edge-casa-01",
                    "edge_software_version": "edge-worker-1.0.0",
                    "frames_processed": 360,
                    "pending_offline_events": 0,
                    "zero_disk_retention_verified": True,
                },
                headers={"X-Vision-Edge-Token": edge_token_2},
            )
            assert new_hb.status_code == 200, new_hb.text
            assert new_hb.json()["camera_status"] == "active"

        # 8. Owner inspects overview, events & completes human review of Smart Till Check alert
        ov1 = await owner_a.get("/api/v1/vision/overview")
        assert ov1.status_code == 200
        ov1_data = ov1.json()
        assert ov1_data["active_cameras"] == 1
        assert ov1_data["people_in_24h"] == 9
        assert ov1_data["people_out_24h"] == 4
        assert ov1_data["latest_occupancy_count"] == 14
        assert ov1_data["pending_human_reviews"] == 1

        reviews = await owner_a.get("/api/v1/vision/reviews")
        assert reviews.status_code == 200
        assert len(reviews.json()) == 1
        review_id = reviews.json()[0]["id"]
        assert "Human POS reconciliation required" in reviews.json()[0]["summary"]

        # Short blank note rejected
        bad_note = await owner_a.post(
            f"/api/v1/vision/reviews/{review_id}/decision",
            json={"status": "pos_sync_gap", "reviewer_notes": "   "},
            headers=headers_a,
        )
        assert bad_note.status_code == 422

        # Valid human decision recorded
        good_dec = await owner_a.post(
            f"/api/v1/vision/reviews/{review_id}/decision",
            json={
                "status": "pos_sync_gap",
                "reviewer_notes": "Verified manual cash drawer open for coin change; POS balanced.",
            },
            headers=headers_a,
        )
        assert good_dec.status_code == 200
        assert good_dec.json()["status"] == "pos_sync_gap"

        # 9. Verify vision_events append-only immutability at SQL level
        async with tenant_scoped_session(uuid.UUID(ctx_a["org_id"])) as db:
            with pytest.raises(SQLAlchemyError):
                await db.execute(
                    text("UPDATE vision_events SET people_in = 999 WHERE id = :eid"),
                    {"eid": pc_event_id},
                )
        async with tenant_scoped_session(uuid.UUID(ctx_a["org_id"])) as db:
            with pytest.raises(SQLAlchemyError):
                await db.execute(
                    text("DELETE FROM vision_events WHERE id = :eid"),
                    {"eid": pc_event_id},
                )

        # 10. RBAC check: General Manager (without vision.manage) is strictly blocked (403)
        inv = await owner_a.post(
            "/api/v1/invitations",
            json={
                "email": f"gm_vision_{suffix}@example.com",
                "full_name": "GM Staff",
                "role_slug": "general_manager",
                "all_branches": True,
            },
            headers=headers_a,
        )
        assert inv.status_code == 201, inv.text
        inv_token = inv.json()["dev_invitation_token"]

        async with AsyncClient(transport=transport, base_url="http://localhost") as gm_client:
            gm_email = f"gm_vision_{suffix}@example.com"
            gm_pw = "StrongPassword!2026#GM"
            assert (
                await gm_client.post(
                    "/api/v1/auth/register",
                    json={"full_name": "GM Staff", "email": gm_email, "password": gm_pw},
                )
            ).status_code == 201
            gm_login = await gm_client.post(
                "/api/v1/auth/login",
                json={"email": gm_email, "password": gm_pw},
            )
            assert gm_login.status_code == 200
            csrf_gm = str(gm_login.json()["csrf_token"])
            acc = await gm_client.post(
                "/api/v1/invitations/accept",
                json={"token": inv_token},
                headers={"X-CSRF-Token": csrf_gm},
            )
            assert acc.status_code == 200, acc.text
            assert (await gm_client.get("/api/v1/vision/cameras")).status_code == 403
            assert (await gm_client.get("/api/v1/vision/reviews")).status_code == 403

        # 11. Cross-tenant RLS & IDOR isolation: Café B sees 0 Café A cameras/events/reviews
        async with AsyncClient(transport=transport, base_url="http://localhost") as owner_b:
            ctx_b = await _register_owner_and_org(
                owner_b,
                email=f"vision_b_{suffix}@example.com",
                cafe_name=f"Cafe Vision B {suffix}",
            )
            headers_b = {"X-CSRF-Token": ctx_b["csrf"]}
            assert (await owner_b.get("/api/v1/vision/cameras")).json() == []
            assert (await owner_b.get("/api/v1/vision/events")).json() == []
            assert (await owner_b.get("/api/v1/vision/reviews")).json() == []
            assert (
                await owner_b.patch(
                    f"/api/v1/vision/cameras/{camera_id}",
                    json={"name": "Hijacked"},
                    headers=headers_b,
                )
            ).status_code == 404
            assert (
                await owner_b.post(
                    f"/api/v1/vision/reviews/{review_id}/decision",
                    json={"status": "dismissed", "reviewer_notes": "Cross tenant attempt"},
                    headers=headers_b,
                )
            ).status_code == 404

    await dispose_engine()
