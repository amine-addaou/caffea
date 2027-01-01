import { NextIntlClientProvider } from "next-intl";
import * as React from "react";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  buildEdgeConfigJson,
  buildLinuxOneClickInstaller,
  buildWindowsOneClickInstaller,
  CndpSignagePrintModal,
  DEFAULT_CAFE_ZONES,
  DEFAULT_STREET_PRIVACY_MASK,
} from "@/components/vision/vision-edge-tools";
import type { CameraDeviceData } from "@/lib/api";
import messages from "../messages/fr.json";

const SAMPLE_CAMERA: CameraDeviceData = {
  id: "11111111-2222-3333-4444-555555555555",
  organization_id: "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
  branch_id: "99999999-8888-7777-6666-555555555555",
  name: "Entrée Principale",
  location_label: "Façade",
  camera_role: "entrance",
  rtsp_host_masked: "rtsp://***@192.168.1.50:554/stream1",
  ingest_token_prefix: "vis_abc123",
  zones: DEFAULT_CAFE_ZONES,
  enabled_modules: ["people_counting", "occupancy_intelligence"],
  privacy_mask_zones: DEFAULT_STREET_PRIVACY_MASK,
  retention_days: 0,
  facial_recognition_disabled: true,
  cndp_review_acknowledged: true,
  cndp_acknowledged_at: "2026-12-26T12:00:00Z",
  cndp_declaration_reference: "CNDP-MA-2026-001",
  public_signage_confirmed: true,
  status: "active",
  edge_software_version: "edge-worker-1.0.0",
  last_heartbeat_at: new Date().toISOString(),
  created_at: "2026-12-26T10:00:00Z",
  updated_at: "2026-12-26T12:00:00Z",
};

describe("Vision Edge Tools & CNDP Print Modal", () => {
  it("exports valid edge config.json using env placeholders and zero plaintext secrets", () => {
    const raw = buildEdgeConfigJson(SAMPLE_CAMERA);
    const parsed = JSON.parse(raw) as {
      api_base_url: string;
      cameras: Array<{
        camera_id: string;
        rtsp_url: string;
        edge_ingest_token: string;
        privacy_masks: unknown[];
        zones: unknown[];
      }>;
    };
    expect(parsed.api_base_url).toBe("https://caffea-ma.vercel.app/api/v1");
    expect(parsed.cameras).toHaveLength(1);
    expect(parsed.cameras[0]?.camera_id).toBe(SAMPLE_CAMERA.id);
    expect(parsed.cameras[0]?.rtsp_url).toBe("${CAM_1_RTSP_URL}");
    expect(parsed.cameras[0]?.edge_ingest_token).toBe("${CAM_1_EDGE_TOKEN}");
    expect(parsed.cameras[0]?.privacy_masks).toHaveLength(1);
    expect(parsed.cameras[0]?.zones).toHaveLength(3);
  });

  it("renders bilingual French and Arabic Morocco Law 09-08 CNDP notice", () => {
    render(
      <NextIntlClientProvider locale="fr" messages={messages}>
        <CndpSignagePrintModal
          open={true}
          onClose={() => undefined}
          cafeName="Café Atlas Casablanca"
          cndpReference="CNDP-MA-2026-001"
        />
      </NextIntlClientProvider>
    );
    expect(screen.getByText(/Loi marocaine n° 09-08/i)).toBeInTheDocument();
    expect(screen.getByText(/بدون أي تقنية للتعرف على الوجوه/)).toBeInTheDocument();
    expect(screen.getAllByText(/CNDP-MA-2026-001/)).toHaveLength(2);
  });

  it("generates zero-secret 1-click Windows and Linux camera installers", () => {
    const winScript = buildWindowsOneClickInstaller(SAMPLE_CAMERA);
    const linuxScript = buildLinuxOneClickInstaller(SAMPLE_CAMERA);

    expect(winScript).toContain("config.json");
    expect(winScript).toContain("CAM_1_EDGE_TOKEN=");
    expect(winScript).not.toContain("vis_abc123");

    expect(linuxScript).toContain("#!/usr/bin/env bash");
    expect(linuxScript).toContain(SAMPLE_CAMERA.id);
    expect(linuxScript).toContain("chmod 600 .env.edge");
    expect(linuxScript).not.toContain("vis_abc123");
  });
});
