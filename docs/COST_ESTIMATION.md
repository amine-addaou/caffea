# Cost Estimation — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Basis:** Verified late-2026 market rates (planning estimates; final SaaS subscription pricing must be set after pilot telemetry).

## Monthly Recurring Infrastructure & API Estimates

| Stage | Target Scale | Fixed Infrastructure / mo | Variable AI & Messaging / mo | Estimated Total / mo |
| :--- | :--- | :---: | :---: | :---: |
| **Stage 0: Local Dev & Preview** | Phases 1–4 | $0 – $25 | $0 – $10 | **$0 – $35** |
| **Stage 1: Staging + Pilot** | 1–5 Pilot Cafés | $50 – $110 | $15 – $60 | **$65 – $170** |
| **Stage 2: Early Commercial** | 10–30 Cafés | $130 – $280 | $80 – $300 | **$210 – $580** |
| **Stage 3: Growth** | 100+ Cafés | $350 – $900 | $400 – $1,500+ | **$750 – $2,400+** |

## Key Reference Unit Rates
- **Frontend (Vercel):** Hobby $0 (non-commercial) / Pro $20/mo per seat.
- **Backend/Workers (Railway or Hetzner EU):** Railway Hobby $5/mo, Pro $20/mo + metered compute; Hetzner Cloud CPX from ~€5.49/mo.
- **Managed PostgreSQL 18 (Neon):** Free tier for preview; paid metered ~$0.106/CU-hr + $0.35/GB-mo storage.
- **Object Storage (Cloudflare R2):** 10 GB free, ~$0.015–$0.0185/GB-mo, $0 egress.
- **Transactional Email:** Resend Free (3k/mo) / Pro $20/mo (50k/mo); Brevo Starter from $9/mo.
- **WhatsApp Business Cloud API (Morocco):** Utility/Auth ~$0.023/msg; Marketing ~$0.0414/msg.
- **LLM APIs (Tiered Gateway):** Lightweight models ~$0.10–$0.25 / 1M input tokens; flagship reasoning ~$2.00–$8.00 / 1M input tokens (with caching & batch discounts).

## One-Time & Optional Costs (Later Milestones)
- Domain registration: ~$12–$20 / year.
- Morocco CMI merchant onboarding (Phase 12): ~2,500–4,000 MAD + 1.5%–2.5% transaction fees (custom recurring billing integration required if automated card renewals are offered in MAD).
- Optional café edge vision hardware (Phase 11, opt-in cafés only): ~$250–$600 per café (zero detector royalties with Apache-2.0 stack).
- External Moroccan Law 09-08 / CNDP legal review prior to commercial/camera deployment.
