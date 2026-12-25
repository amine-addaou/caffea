# Deployment Architecture — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Status:** Local Docker Compose configured (Phase 1); Preview/Staging/Production deployments planned for subsequent approved milestones.

## Four Target Environments
1. **Local Development:** Docker Compose (`postgres:18-alpine`, `valkey:8-alpine`, optional `minio`), Next.js on `localhost:3000`, FastAPI on `localhost:8000`, synthetic data only.
2. **Preview:** Vercel Preview URLs + EU preview API + Neon database branch (synthetic data) for owner UI/workflow review.
3. **Staging:** Production-parity environment validating registration, onboarding, employee removal, RLS isolation, backups, and integrations before release.
4. **Production (Approved Launch Only):** HTTPS/TLS 1.3 via Cloudflare WAF, EU-hosted frontend & non-root backend/workers (low ~25–45 ms latency to Morocco), Managed PostgreSQL 18 with PITR & encrypted backups, Managed Valkey, Private Cloudflare R2/S3 bucket, Sentry & OpenTelemetry alerting.

## Container Hardening Standards
- Multi-stage minimal images (`python:3.14-slim`, `node:26-alpine`).
- Dedicated non-root runtime UID `10001`.
- `read_only: true`, `no-new-privileges:true`, local-only `127.0.0.1` port bindings in development.
- Zero secrets baked into images or committed to version control.
