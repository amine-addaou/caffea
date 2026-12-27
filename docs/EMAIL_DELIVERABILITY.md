# Email Deliverability Playbook — CAFFÉA

**Owner:** Youssef ALAOUI HICHAMI — Pilotage Cloud, Sécurité & Commercialisation
**Scope:** transactional email (verification codes, password resets, invitations, automation notifications) sent from `backend/app/services/email_service.py`.

---

## 1. How the backend sends email

The service resolves one provider automatically (`EMAIL_PROVIDER=auto`):

| Provider | Config | When to use |
| --- | --- | --- |
| `resend` | `RESEND_API_KEY` | High deliverability HTTPS API, 3,000 emails/month free (verify current quota) |
| `smtp` | `SMTP_HOST` / `SMTP_PORT` / `SMTP_USERNAME` / `SMTP_PASSWORD` / `SMTP_USE_TLS` | Gmail App Password (small pilots), Brevo, Amazon SES, Mailgun, Postmark |
| `disabled` | none | Local dev: `dev_bypass`, tokens returned via `dev_*_token` only in `development`/`test` |

Flask-Mail style aliases are also accepted: `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USE_TLS`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_DEFAULT_SENDER` (and `MAIL_REPLY_TO`).
`EMAIL_FROM` is the sender; `EMAIL_REPLY_TO` optionally overrides Reply-To (defaults to `EMAIL_FROM`).

Every SMTP message already includes the headers mailbox providers expect for transactional mail:

```
From: Caffea <sender@your-domain>
To: recipient@example.com
Subject: CAFFÉA — Vérifiez votre adresse e-mail
Date: <RFC 5322>
Message-ID: <unique@your-domain>
Reply-To: Caffea <sender@your-domain>
Auto-Submitted: auto-generated
X-Auto-Response-Suppress: All
MIME-Version: 1.0
Content-Type: multipart/alternative (plain text + HTML)
```

No links or attachments are placed in verification/reset emails — only a single-use code — which keeps them out of link-reputation filters.

---

## 2. Gmail SMTP — good for tests, not for volume

- Gmail SMTP uses a **Google App Password** (requires 2-Step Verification on the account): `smtp.gmail.com`, port `587`, `STARTTLS`, `SMTP_USE_TLS=true`.
- Sending limits (Google's own limits, check current values):
  - Gmail Free: ~**500 recipients / day** and roughly ~100–150 SMTP messages per hour.
  - Google Workspace: ~**2,000 recipients / day**.
- Gmail rewrites `From` to the authenticated Gmail address and signs with `gmail.com` DKIM/SPF — good for 1:1 tests, **not** for bulk or a branded domain.
- For anything beyond a pilot: move to an authenticated domain provider (Brevo, Resend, Amazon SES, Mailgun).

**To send a lot to the inbox:** configure SPF + DKIM + DMARC on `caffea.ma`, send from `no-reply@caffea.ma` via a transactional provider, warm up gradually, and keep hard bounces low.

---

## 3. Domain authentication (SPF / DKIM / DMARC) — the anti-spam core

Do this on the DNS zone of `caffea.ma` (or whichever domain signs the `From` address). Record values come from the provider dashboard — the examples below are the shapes, not final values.

```dns
; SPF — only the provider's servers may send for caffea.ma
caffea.ma.        TXT   "v=spf1 include:_spf.<provider>.com ~all"

; DKIM — example CNAMEs (some providers use TXT records instead)
<selector>._domainkey.caffea.ma.   CNAME   <selector>.dkim.<provider>.com

; DMARC — start in monitor mode, tighten after 2–4 weeks of clean reports
_dmarc.caffea.ma. TXT   "v=DMARC1; p=none; rua=mailto:dmarc@caffea.ma; adkim=s; aspf=s"
```

Then tighten `p=none` → `p=quarantine` → `p=reject`.

Verification: open a received message in Gmail → **Show original** → `SPF: PASS`, `DKIM: PASS`, `DMARC: PASS`. Also test at https://www.mail-tester.com (aim ≥ 9/10).

---

## 4. Inbox placement checklist

- [ ] SPF, DKIM, DMARC pass on the real sending domain (`p=quarantine` or `p=reject`).
- [ ] `From` uses the authenticated domain and a stable display name (`Caffea <no-reply@caffea.ma>`), never a free-mail address.
- [ ] `EMAIL_REPLY_TO` points to a monitored mailbox so replies do not bounce.
- [ ] Transactional only: no promotional wording, no ALL CAPS subjects, no fake Re:/Fwd:, no URL shorteners.
- [ ] Plain text + HTML parts (already handled), no remote images in the verification template.
- [ ] Registration is double opt-in: the account is only verified after the emailed code is entered.
- [ ] Resend/verification endpoints are rate-limited (already enforced in `auth.py`).
- [ ] Handle bounces and complaints: remove hard-bounced addresses, keep complaint rate < 0.1%.
- [ ] Warm up gradually: day 1–3 ~20–50 emails, then scale; avoid sudden jumps.
- [ ] For marketing mail (separate from transactional): `List-Unsubscribe` header + one-click unsubscribe + consent record.
- [ ] Use Resend for the HTTPS API path (no SMTP port issues on Vercel/serverless) or SMTP with port 587.

---

## 5. Switching provider (no code changes)

**Brevo (free 300/day, 300/day limit check current):**
```
EMAIL_PROVIDER=smtp
SMTP_HOST=smtp-relay.brevo.com
SMTP_PORT=587
SMTP_USERNAME=<brevo-smtp-login>
SMTP_PASSWORD=<brevo-smtp-key>
SMTP_USE_TLS=true
EMAIL_FROM=Caffea <no-reply@caffea.ma>
EMAIL_REPLY_TO=support@caffea.ma
```

**Resend:**
```
EMAIL_PROVIDER=resend
RESEND_API_KEY=<votre-cle-resend-sensitive>
EMAIL_FROM=Caffea <no-reply@caffea.ma>
EMAIL_REPLY_TO=support@caffea.ma
```

**Amazon SES (high volume, lowest unit cost):**
```
EMAIL_PROVIDER=smtp
SMTP_HOST=email-smtp.<region>.amazonaws.com
SMTP_PORT=587
SMTP_USERNAME=<SMTP credentials>
SMTP_PASSWORD=<SMTP credentials>
SMTP_USE_TLS=true
EMAIL_FROM=Caffea <no-reply@caffea.ma>
```
(SES requires moving out of the sandbox and verifying the domain with DKIM.)

All secrets go in **Vercel → Environment Variables → Sensitive** (Production + Preview) only — never in Git.

---

## 6. Local SMTP test

```bash
# from the repository root (reads caffea/.env)
python scripts/test_smtp.py recipient@example.com
```

Expected output ends with `delivery_status=sent`.
