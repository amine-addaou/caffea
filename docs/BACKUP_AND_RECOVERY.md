# Backup, Recovery & Incident Response — AI CAFÉ INTELLIGENCE

**Official Project Author:** Amine ADDAOU  
**Status:** Policy & Procedure Baseline (Automated cloud backup & restoration drills executed before Staging/Production launch in Phases 2 & 12)

## Backup Policy (Staging & Production)
- **Database:** Automated daily encrypted full backups + continuous Point-in-Time Recovery (PITR) WAL archiving on Managed PostgreSQL 18.
- **Object Storage:** Private bucket versioning & lifecycle retention policies for invoices and audit attachments.
- **Reliability Principle:** *No backup is considered reliable until a clean restoration drill into an isolated database has been executed and verified.*

## Recovery Objectives (Initial Commercial Baseline)
- **RPO (Recovery Point Objective):** ≤ 15 minutes (PITR).
- **RTO (Recovery Time Objective):** ≤ 2 hours for full service restoration.

## Incident Response Runbook Outline
1. **Contain:** Revoke compromised sessions/tokens, rotate `SECRET_KEY` / DB / third-party API credentials, isolate affected tenant or integration.
2. **Investigate:** Correlate `X-Request-ID`, immutable `audit_logs`, and structured JSON logs (never altering audit history).
3. **Notify & Remediate:** Communicate transparently to affected café owners and applicable authorities (including CNDP where legally required), deploy tested fix, record post-mortem.
