# Optional Computer Vision Architecture — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Status:** Implemented (Phase 11 — Backend RLS Tables, Edge Ingestion Contract, Modular `edge/` Blueprint & Optional `/vision` UI; Real-Footage Validation & CNDP Legal Review Mandatory Before Live Pilot)

## Core Non-Requirement
No café is ever required to purchase cameras or vision hardware to use AI CAFÉ INTELLIGENCE. All core management, analytics, AI Owner Assistant, and automation modules function independently of this module.

## Commercial-Safe Edge-First Technical Stack
- **Processing Topology:** Local Café Edge Node (Linux mini-PC / Jetson) consumes local RTSP camera streams over the café's LAN and sends **only anonymized structured JSON telemetry** (`vision_events`) over TLS to the SaaS API. Raw video is not continuously streamed to cloud storage.
- **Licensing Strategy:**
  - Video/frame processing: **OpenCV** (Apache-2.0)
  - Object detection: **RF-DETR (Nano–Large)** or native **RT-DETR** (**Apache-2.0**) — deliberately avoiding Ultralytics YOLO AGPL-3.0 copyleft contamination unless an Enterprise License is explicitly purchased.
  - Multi-object tracking: **ByteTrack** (**MIT**)
  - Dataset labeling & evaluation: **CVAT** (MIT)

## Planned Vision Capabilities
1. **People Counting:** Aggregate entry/exit traffic counts (zero individual identification).
2. **Occupancy Intelligence:** Zone/seating occupancy estimates.
3. **Counter Eye:** Operational prep/ready/pickup queue dwell metrics.
4. **Smart Till Check:** Correlates POS events with visual till observations to generate **human-review alerts only** (never automated employee accusation or disciplinary decisions).

## Privacy & Morocco Law 09-08 / CNDP Mandatory Gate
- **Prohibited:** Facial recognition, biometric identification, audio surveillance by default, filming of prohibited spaces (restrooms, break rooms, locker rooms, continuous employee workstation targeting), or public street capture without privacy masks.
- **Retention Cap:** Hard technical cap ≤ 90 days (recommended analytics mode: 0-day frame discard in memory).
- **Legal Gate:** Prior CNDP declaration/authorization, on-site public signage, and formal Moroccan legal compliance review are mandatory before any live café pilot.
