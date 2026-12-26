# Optional Edge Vision Worker — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Status:** Modular Edge Blueprint & Dry-Run Verified Pipeline (Strictly Optional)

> Every café can run the complete AI CAFÉ INTELLIGENCE SaaS platform with **zero cameras**. This edge package is only deployed on local café hardware (Linux mini-PC / Jetson) when a café explicitly opts into Smart Vision and completes Morocco Law 09-08 / CNDP review.

## Commercial-Safe Open-Source Stack
- **Video I/O & Privacy Masking:** OpenCV (`Apache-2.0`) — optional runtime dependency on edge nodes.
- **Object Detection:** `RF-DETR` / `RT-DETR` (`Apache-2.0`) — avoiding AGPL-3.0 licensing constraints.
- **Multi-Object Tracking:** `ByteTrack` (`MIT`).
- **Dataset Annotation:** `CVAT` (`MIT`) for café-specific real-footage evaluation.

## Privacy-by-Design Guarantees
1. **Zero Facial Recognition:** No face detection, recognition, or biometric embeddings exist anywhere in this codebase.
2. **Zero Cloud Video Streaming:** Frames are decoded in RAM on the café's local network, privacy-masked, counted, and discarded immediately (`retention_days = 0`).
3. **Structured Telemetry Only:** `edge/synchronization/client.py` transmits only anonymized counts/dwell metrics over HTTPS using a single-camera `X-Vision-Edge-Token` and strips/rejects any prohibited biometric or raw-frame fields before sending.
4. **Real-Footage Validation Gate:** Synthetic dry-run tests verify pipeline contracts only; production deployments require evaluation on authorized café footage across lighting, angle, and occlusion conditions.
