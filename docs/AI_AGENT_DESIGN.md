# AI Agent Team Architecture — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Status:** Architectural Design (Implementation scheduled for Phase 8; UI Preview Drawer available in Phase 1)

## Coordinated Orchestration (Not Disconnected Chatbots)
An **AI Orchestrator** routes requests from the **AI Owner Assistant** to specialized domain agents executing strictly allowlisted backend tools:
- **Sales Analyst** & **Finance Agent** (verified deterministic revenue, margin, basket, and expense calculators)
- **Inventory Agent** & **Procurement Agent** (low-stock detection, waste trends, supplier price comparisons, PO drafts)
- **Workforce Agent** & **Operations Agent** (shift summaries, maintenance reminders, operational checklists — never automated disciplinary scoring)
- **Customer Experience Agent** & **Marketing Agent** (review themes, loyalty & campaign drafts)
- **Forecasting Agent** (trend/demand forecasts only when sufficient historical data exists; explicit uncertainty markers)
- **Optional Vision Agent** (Phase 11 opt-in telemetry interpretation)
- **Automation Orchestrator** (Phase 9 approval-gated workflow execution)

## Mandatory Agent Security Invariants
- Inherit the exact caller's `user_id`, `organization_id`, `branch_ids`, and granular permissions from verified backend context.
- Every tool call is recorded in `ai_tool_executions`.
- Zero direct arbitrary SQL access.
- External/user text is strictly isolated as untrusted data.
- **Human Approval Gate:** Agents may only read verified data and prepare drafts; they can never autonomously approve purchases, process refunds, initiate payments, remove employees, or send unapproved mass communications.
