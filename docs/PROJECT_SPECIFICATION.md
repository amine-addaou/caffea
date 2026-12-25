# Project Specification Summary — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Status:** Phase 1 Foundation implemented; Phases 2–12 planned.

## Product Objective
AI CAFÉ INTELLIGENCE is a multi-tenant, modular, multilingual SaaS operating platform for cafés, coffee shops, restaurants with café operations, and multi-branch hospitality businesses.

## Non-Negotiable Core Principles
1. **Zero Hardware Lock-In:** Every café can run the entire core platform (digital menu, QR ordering, tables, reservations, inventory, suppliers, workforce, equipment maintenance, analytics, AI Owner Assistant, automations) without buying cameras or edge AI hardware.
2. **Strict Multi-Tenant Isolation:** Every tenant-owned record belongs to an `organization_id` (and `branch_id` where relevant), enforced by backend RBAC + PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY` with non-superuser `app_runtime` role).
3. **Entity Separation:** User Accounts, Organizations, Branches, Employee Profiles, Memberships, Roles, and Permissions are strictly separate entities.
4. **Mandatory-Justification Employee Removal:** Removing an employee requires a written non-empty justification, step-up authentication, immediate membership & session revocation, last-owner protection, historical record preservation, and an immutable audit entry.
5. **Multilingual Native Support:** French (`fr`), English (`en`), Modern Standard Arabic (`ar`), and natural Moroccan Darija (`ary`), with full RTL rendering and independent UI vs AI language preferences.
6. **Human Control Over Sensitive Actions:** AI agents advise, summarize verified records, and prepare drafts; owners retain explicit approval over purchases, refunds, campaigns, removals, and configuration changes.
7. **Privacy-First Optional Vision:** Computer vision (Phase 11) is strictly optional, edge-first, non-biometric (no facial recognition), never automates employee disciplinary scoring, and requires Morocco Law 09-08 / CNDP review before real deployments.
