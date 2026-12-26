# Known Limitations — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Current Phase:** Phase 10 — Customer Intelligence, Loyalty Ledger, Feedback Triage & Consent Marketing

1. **Remaining Operational Modules (Phases 11–12):** Optional Edge-First Smart Vision (Phase 11) and Subscriptions/Entitlements/Billing (Phase 12) are not yet implemented.
2. **External Notification & Campaign Delivery Channels Unprovisioned by Default:** In-app notifications and approval-gated social copy drafts operate live immediately; external Email, Official WhatsApp Business Cloud API, SMS, and Push channels honestly record `queued_external_unconfigured` until approved provider credentials are configured by the owner.
3. **External LLM Providers Optional & Unprovisioned by Default:** The AI Gateway runs out-of-the-box in zero-cost, zero-hallucination `deterministic_local` grounded mode; optional external LLM adapters (`openai_compatible` / `gemini`) require owner-supplied API keys in `.env` and automatically fall back to `deterministic_local` on outage.
4. **Online Payment Settlement Deferred to Phase 12:** QR and staff orders currently support `pay_at_counter`, `card_terminal`, and `online_pending` status tracking; live online card settlement awaits approved payment provider integration (CMI / Payzone / Stripe) in Phase 12. Raw card data is never stored.
5. **Email Delivery in Local Development:** No external transactional email provider (Resend/Brevo) is provisioned yet; in `development`/`test` mode only, verification, reset, and invitation tokens are returned via `dev_*_token` fields (strictly omitted in `staging`/`production`).
6. **Windows Smart App Control for Native Python Binary Wheels:** On Windows machines with strict Smart App Control (`os error 4551`), compiled Cython/mypyc wheels (`asyncpg`, `mypy`) may be blocked natively on the Windows host; running the backend via `docker compose --profile dev` executes natively on Linux with full PostgreSQL 18, Valkey 8, `asyncpg`, `mypy --strict`, and `pytest` parity.
7. **No Dedicated Local NVIDIA GPU:** Future Phase 11 computer-vision fine-tuning will require cloud GPUs or dedicated café edge hardware.
8. **External Services Not Provisioned:** Email, WhatsApp Business Cloud API, LLM APIs, payment gateways (CMI/Payzone/Stripe), and cloud hosting await their respective milestones and explicit owner approval.
