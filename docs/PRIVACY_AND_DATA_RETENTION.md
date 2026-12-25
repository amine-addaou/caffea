# Privacy & Data Retention Policy — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Status:** Engineering Baseline (Formal Moroccan Law 09-08 / CNDP legal review required prior to commercial & vision deployment)

## Core Privacy Controls
- **Data Minimization:** Collect only operational data required to deliver café management services.
- **Entity Separation on Employee Removal:** Revoking an employee from Café A preserves accounting/audit records and never deletes their global user account if still legitimately active in Café B.
- **Confidential Justifications:** Mandatory employee-removal justifications are stored in append-only `employee_removal_records` visible solely to authorized roles.
- **AI Privacy Boundary:** Strip unnecessary customer/employee personal identifiers before external LLM calls.
- **Camera Privacy (Phase 11 Optional):** No facial recognition, edge-only frame processing, prohibited zones excluded, ≤ 90-day retention cap (default 0-day analytics frame discard), and mandatory CNDP prior declaration before live café use.

## Retention Schedule (Initial Policy)
- **Active sessions & verification tokens:** Short TTL (minutes to hours), purged after expiry.
- **Financial orders, invoices & audit logs:** Retained per applicable Moroccan commercial/tax law (never silently deleted on subscription expiration or employee removal).
- **Expired Subscriptions:** Defined grace-period and export window; customer business records are never silently wiped upon expiry.
