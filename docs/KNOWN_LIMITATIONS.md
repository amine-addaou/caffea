# Known Limitations — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Current Phase:** Phase 1 — Foundation

1. **No Business Persistence or Authentication Yet:** Phase 1 establishes the verified foundation, security primitives, RLS helpers, and Design System only. Login, registration, organizations, RBAC, and tenant tables begin in Phase 2; employee management and mandatory-justification removal begin in Phase 3.
2. **Dashboard & Assistant Use Synthetic Preview Fixtures:** All KPIs, chart data, pending approvals, and assistant answers shown in `/dashboard` and the landing preview drawer are explicitly marked synthetic Phase 1 preview fixtures.
3. **Local Docker Desktop Offline During Phase 1 Verification:** `docker-compose.yml` and `01_init_roles.sh` are validated, but live container startup (`docker compose up -d postgres valkey`) requires starting Docker Desktop on the local Windows machine.
4. **Windows Smart App Control & `mypy` Compiled Extension:** Windows Application Control (`os error 4551`) blocked loading `mypy`'s compiled `.pyd` (`mypyc`) wheel locally on Windows. Backend code is fully annotated for `mypy --strict`, validated locally by `ruff` + `bandit` + `pytest`, and checked by `mypy --strict` on Ubuntu in `.github/workflows/ci.yml`.
5. **No Dedicated Local NVIDIA GPU:** The local development laptop uses integrated Intel Iris Xe graphics; future Phase 11 vision model fine-tuning will require on-demand cloud GPUs or dedicated edge hardware.
6. **External Services Not Provisioned:** Email, WhatsApp Business Cloud API, LLM APIs, payment gateways (CMI/Payzone/Stripe), and cloud hosting are intentionally unprovisioned until their respective milestones and explicit owner approval.
