# Known Limitations — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Current Phase:** Phase 2 — Security, Identity, Multi-Tenancy & Onboarding

1. **Remaining Operational Modules (Phases 3–12):** Employee directory/invitations/mandatory-justification removal (Phase 3), digital menu/QR ordering/tables/reservations (Phase 4), inventory/suppliers/procurement (Phase 5), workforce/maintenance (Phase 6), live BI (Phase 7), AI Gateway & agents (Phase 8), Automation Engine (Phase 9), CX/Marketing (Phase 10), Optional Vision (Phase 11), and Subscriptions/Billing (Phase 12) are not yet implemented.
2. **Dashboard Sales KPIs & AI Assistant Preview Use Synthetic Fixtures:** While authentication, organizations, branches, MFA, and append-only audit logs on `/dashboard` are backed by live PostgreSQL 18 + RLS, sales KPIs and the AI assistant preview remain labeled synthetic preview fixtures until Phases 4, 7, and 8.
3. **Email Delivery in Local Development:** No external transactional email provider (Resend/Brevo) is provisioned yet; in `development`/`test` mode only, verification and reset tokens are returned via `dev_verification_token` / `dev_reset_token` (strictly omitted in `staging`/`production`).
4. **Windows Smart App Control for Native Python Binary Wheels:** On Windows machines with strict Smart App Control (`os error 4551`), compiled Cython/mypyc wheels (`asyncpg`, `mypy`) may be blocked natively on the Windows host; running the backend via `docker compose --profile dev` executes natively on Linux with full PostgreSQL 18, Valkey 8, `asyncpg`, `mypy --strict`, and `pytest` parity.
5. **No Dedicated Local NVIDIA GPU:** Future Phase 11 computer-vision fine-tuning will require cloud GPUs or dedicated café edge hardware.
6. **External Services Not Provisioned:** Email, WhatsApp Business Cloud API, LLM APIs, payment gateways (CMI/Payzone/Stripe), and cloud hosting await their respective milestones and explicit owner approval.
