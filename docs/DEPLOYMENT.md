# Deployment Architecture — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Status:** Full Phases 0–12 Application & Hardened Docker Compose Ready; Preview/Staging/Production Cloud Provisioning Awaits Owner Approval & Accounts.

## Pre-Production Commercial Launch Checklist
1. **Secrets & Environment Separation:** Generate unique 64+ char `SECRET_KEY`, `BILLING_WEBHOOK_SECRET`, and distinct DB/Valkey credentials per environment (`preview`, `staging`, `production`); verify `SESSION_COOKIE_SECURE=true` and strict `ALLOWED_HOSTS`/`BACKEND_CORS_ORIGINS`.
2. **Database Role & Backup Readiness:** Run `infrastructure/docker/postgres/01_init_roles.sh`, verify `/api/v1/health/ready` confirms `app_runtime` (`rolsuper=false`, `rolbypassrls=false`), enable Managed PostgreSQL 18 PITR, and execute `scripts/verify_backup_restore.sh` on Staging.
3. **External Provider Activation (Owner Approved):** Configure CMI / Payzone / Stripe merchant keys & webhook endpoint (`/api/v1/billing/webhooks`), Resend/Brevo transactional email, Official WhatsApp Business Cloud API, and optional LLM API keys.
4. **Pilot Café Validation & Legal Review:** Run supervised pilot on Staging with synthetic/pilot data, finalize commercial MAD pricing from real telemetry, and complete formal Morocco Law 09-08 / CNDP review before enabling optional Smart Vision in any public café.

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
