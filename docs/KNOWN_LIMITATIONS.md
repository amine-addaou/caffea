# Known Limitations — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Current Phase:** Phase 7 — Deterministic Business Intelligence & Financial/Operational Reporting

1. **Remaining Operational Modules (Phases 8–12):** AI Gateway & specialized agents (Phase 8), Automation Engine (Phase 9), CX/Marketing (Phase 10), Optional Smart Vision (Phase 11), and Subscriptions/Billing (Phase 12) are not yet implemented.
2. **Online Payment Settlement Deferred to Phase 12:** QR and staff orders currently support `pay_at_counter`, `card_terminal`, and `online_pending` status tracking; live online card settlement awaits approved payment provider integration (CMI / Payzone / Stripe) in Phase 12. Raw card data is never stored.
3. **AI Assistant Preview & Unauthenticated Dashboard Mode:** Authenticated users now view live Phase 7 PostgreSQL KPIs and full BI on `/dashboard` and `/analytics`; unauthenticated visitors see clearly badged preview data on `/dashboard`, and the AI assistant preview awaits Phase 8.
4. **Email Delivery in Local Development:** No external transactional email provider (Resend/Brevo) is provisioned yet; in `development`/`test` mode only, verification, reset, and invitation tokens are returned via `dev_*_token` fields (strictly omitted in `staging`/`production`).
5. **Windows Smart App Control for Native Python Binary Wheels:** On Windows machines with strict Smart App Control (`os error 4551`), compiled Cython/mypyc wheels (`asyncpg`, `mypy`) may be blocked natively on the Windows host; running the backend via `docker compose --profile dev` executes natively on Linux with full PostgreSQL 18, Valkey 8, `asyncpg`, `mypy --strict`, and `pytest` parity.
6. **No Dedicated Local NVIDIA GPU:** Future Phase 11 computer-vision fine-tuning will require cloud GPUs or dedicated café edge hardware.
7. **External Services Not Provisioned:** Email, WhatsApp Business Cloud API, LLM APIs, payment gateways (CMI/Payzone/Stripe), and cloud hosting await their respective milestones and explicit owner approval.
