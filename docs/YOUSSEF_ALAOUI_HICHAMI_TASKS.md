# Youssef ALAOUI HICHAMI — Pilotage Cloud, Sécurité & Commercialisation

**Collaborateur · Pôle Pilotage Cloud, Déploiement Production, Gouvernance Sécurité & Commercialisation**
**Projet :** CAFFÉA — Auteur officiel : Amine ADDAOU
**Source :** Notion — `07 · Répartition de l'Équipe & Tâches (5 Membres)` → page membre Youssef ALAOUI HICHAMI
**URL live :** https://caffea-ma.vercel.app

---

## 1. Missions & Principes Non Négociables

- Piloter l'infrastructure **100 % gratuite (0 €/mois)** sur Vercel Services + Neon PostgreSQL 18 jusqu'au premier café pilote, avec supervision 24h/24 · 7j/7.
- **Zéro secret dans Git :** toutes les clés API, mots de passe SMTP/Redis/R2 et secrets marchands sont stockés uniquement en variables **Sensitive** dans Vercel (Production + Preview).
- Préparer la commercialisation réelle au Maroc et à l'international sans inventer de faux prix ni stocker de données bancaires brutes.

---

## 2. Variables d'environnement Vercel à administrer

### Déjà configurées & actives

| Variable | Rôle |
| --- | --- |
| `NEXT_PUBLIC_API_BASE_URL=/api/v1` | Origine unique (frontend + backend) |
| `APP_ENV` | Environnement (`production` / `preview`) |
| `SESSION_COOKIE_SECURE=true` | Cookie de session HTTPS uniquement |
| `SECRET_KEY` | Clé de signature des sessions / tokens |
| `ALLOWED_HOSTS`, `BACKEND_CORS_ORIGINS` | Périmètre réseau |
| `DATABASE_URL` / `DATABASE_URL_UNPOOLED` | Neon PostgreSQL 18 (pooled / direct) |
| `APP_RUNTIME_DATABASE_URL` | Rôle `app_runtime` (`NOSUPERUSER`, `NOBYPASSRLS`) |
| `CRON_SECRET` | Authentifie `POST /api/v1/internal/scheduler/tick` (`*/15 * * * *`) |

### À renseigner (0 €/mois)

| Variable | Fournisseur | Statut |
| --- | --- | --- |
| `SMTP_HOST` (ou alias `MAIL_SERVER`) | Brevo `smtp-relay.brevo.com` (gratuit 300/jour) | **Configuré localement (`.env` non suivi)** — à poser sur Vercel |
| `SMTP_PORT` (ou alias `MAIL_PORT`) | `587` | Configuré localement |
| `SMTP_USERNAME` (ou alias `MAIL_USERNAME`) | Login SMTP Brevo (`…@smtp-brevo.com`) | À récupérer dans Brevo → SMTP & API |
| `SMTP_PASSWORD` (ou alias `MAIL_PASSWORD`) | Clé SMTP Brevo (Sensitive) | À récupérer dans Brevo → SMTP & API |
| `EMAIL_FROM` (ou alias `MAIL_DEFAULT_SENDER`) | `Caffea <expéditeur vérifié Brevo>` | Expéditeur à vérifier dans Brevo → Senders |
| `GEMINI_API_KEY` | Google AI Studio (gratuit) | Alternative — remplacé par OpenRouter ci-dessous |
| `AI_GATEWAY_PROVIDER` | `openai_compatible` (OpenRouter) | **Configuré localement** — à poser sur Vercel |
| `AI_GATEWAY_BASE_URL` | `https://openrouter.ai/api/v1` | **Configuré localement** — à poser sur Vercel |
| `AI_GATEWAY_API_KEY` | Clé OpenRouter (Sensitive) | **Directement dans Vercel** (hors Git) |
| `AI_GATEWAY_MODEL` | `google/gemini-2.5-flash-lite` | **Configuré** (~0,10 $/M entrée, 0,40 $/M sortie) |
| `AI_GATEWAY_COMPLEX_MODEL` | `gemini-2.5-pro` (optionnel) | Optionnel |
| `VALKEY_URL` | Upstash Redis Free (EU Frankfurt, `rediss://…`) | À créer |
| `S3_*` | Cloudflare R2 (bucket privé) | Optionnel |
| `SENTRY_DSN` | Sentry Free | À créer |

---

## 3. P0 — Activation Immédiate Cloud Gratuit (15 min · 0 €)

### 3.1 Activer l'envoi réel d'e-mails sur Vercel

- [x] **Support des alias `MAIL_*` ajouté au backend** (`backend/app/core/config.py`) :
  - `MAIL_SERVER` → `smtp_host`, `MAIL_PORT` → `smtp_port`, `MAIL_USE_TLS` → `smtp_use_tls` ;
  - `MAIL_USERNAME` → `smtp_username`, `MAIL_PASSWORD` → `smtp_password`, `MAIL_DEFAULT_SENDER` → `email_from`.
  - Les noms canoniques `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_USE_TLS`, `EMAIL_FROM` restent prioritaires et inchangés.
- [x] **Décision (26/12/2026) : Brevo** (gratuit 300 e-mails/jour, sans domaine requis — il suffit de vérifier l'adresse expéditrice dans Brevo → Senders). Gmail a été abandonné après le refus `534 5.7.9 WebLoginRequired` (test réel vers `alaouihichamiyoussef@gmail.com` : non envoyé).
- [x] **`.env` retiré du suivi Git** (`git rm --cached` + `.gitignore`) : les secrets (clé OpenRouter, clé SMTP Brevo) vivent dans Vercel → Environment Variables, jamais dans le dépôt. ⚠️ L'ancienne clé OpenRouter reste dans l'historique Git : **la révoquer et en créer une nouvelle** dans OpenRouter → Keys, puis poser la nouvelle dans Vercel.
- [x] **Script de validation SMTP** : `scripts/test_smtp.py <destinataire>` envoie un e-mail transactionnel réel et retourne `delivery_status=sent`.
- [x] **Tests unitaires ajoutés** (`backend/tests/test_email_service.py`) : résolution `auto → smtp` via `MAIL_*`, STARTTLS, login et expédition.
- [ ] **Récupérer dans Brevo** (https://app.brevo.com) : Senders → ajouter et vérifier l'adresse expéditrice ; SMTP & API → onglet SMTP → générer le login SMTP + la clé.
- [ ] **Vercel → Settings → Environment Variables (Production + Preview, marquer Sensitive)** :
  ```
  EMAIL_PROVIDER=smtp
  SMTP_HOST=smtp-relay.brevo.com
  SMTP_PORT=587
  SMTP_USE_TLS=true
  SMTP_USERNAME=<login SMTP Brevo>
  SMTP_PASSWORD=<clé SMTP Brevo — Sensitive>
  EMAIL_FROM=Caffea <adresse expéditrice vérifiée>
  ```
  (ou les équivalents `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USE_TLS`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_DEFAULT_SENDER`).
- [ ] **Redéployer** puis valider un cycle complet : `/fr/register` → réception de l'e-mail de vérification → saisie du code → compte activé.
- [ ] Test local : renseigner `MAIL_USERNAME` / `MAIL_PASSWORD` dans `caffea/.env`, puis `uv run --project backend --frozen python scripts/test_smtp.py alaouihichamiyoussef@gmail.com` (attendu : `delivery_status=sent`).

> **Volume & délivrabilité (anti-spam) :** le service ajoute `Date`, `Message-ID`, `Reply-To`, `Auto-Submitted: auto-generated`, `X-Auto-Response-Suppress: All` et le multipart texte + HTML. Brevo gratuit = 300 e-mails/jour ; pour envoyer beaucoup et atterrir en boîte principale, authentifier un domaine (`caffea.ma` : SPF + DKIM + DMARC) puis passer à Resend / Amazon SES. Procédure complète : [`docs/EMAIL_DELIVERABILITY.md`](./EMAIL_DELIVERABILITY.md).

### 3.2 Activer le LLM (OpenRouter — `google/gemini-2.5-flash-lite`)

- [x] **Clé OpenRouter configurée localement** dans `caffea/.env` (non commitée) :
  ```
  AI_GATEWAY_PROVIDER=openai_compatible
  AI_GATEWAY_BASE_URL=https://openrouter.ai/api/v1
  AI_GATEWAY_API_KEY=<clé OpenRouter — Sensitive sur Vercel>
  AI_GATEWAY_MODEL=google/gemini-2.5-flash-lite
  ```
- [x] **Modèle choisi** : `google/gemini-2.5-flash-lite` — testé sur OpenRouter (réponse Darija correcte en 1,7 s, ~0,00004 $/requête), ~0,10 $/M tokens entrée et ~0,40 $/M sortie. Alternatives testées : DeepSeek V4.1 Flash (0,02 $/0,10 $) et Qwen4-35B-A3B (0,02 $/0,15 $) — coupées par la limite de tokens en mode raisonnement ; Mistral 5 Nano idem.
- [x] **Gateway** : en-têtes OpenRouter `HTTP-Referer` + `X-Title` ajoutés dans `backend/app/ai/gateway.py` ; alias `OPENROUTER_API_KEY` accepté dans `backend/app/core/config.py`.
- [ ] Ajouter `AI_GATEWAY_PROVIDER`, `AI_GATEWAY_BASE_URL`, `AI_GATEWAY_API_KEY` (Sensitive) et `AI_GATEWAY_MODEL` dans Vercel (Production + Preview).
- [ ] Vérifier les réponses multilingues (`FR` / `EN` / `AR` / `Darija`) sur `/fr/assistant`.
- [ ] Alternative gratuite : `GEMINI_API_KEY` sur https://aistudio.google.com/apikey (provider `gemini`).

### 3.3 Connecter Upstash Redis, Auto-Déploiement GitHub & Monitoring 24/7

- [ ] Créer une base **Upstash Redis Free** (EU Frankfurt) → ajouter `VALKEY_URL` (`rediss://…`, Sensitive) sur Vercel.
- [ ] Autoriser `amine-addaou/caffea` dans GitHub → Settings → Applications → **Vercel** (redéploiement automatique à chaque push sur `main`).
- [ ] Configurer **UptimeRobot Free** sur `https://caffea-ma.vercel.app/api/v1/health/ready` (ping toutes les 5 min).
- [ ] Configurer **Sentry Free** (`SENTRY_DSN`) pour le backend et le frontend.

---

## 4. P2 — Sauvegardes, Tarification MAD, Paiements & Premier Café Pilote

### 4.1 Valider les tarifs finaux MAD & Passerelle de paiement Maroc/International

- [ ] Réaliser l'étude coûts/marché puis valider les prix mensuels en MAD (`backend/app/services/billing_service.py` — `monthly_price_mad: null` → valeur validée).
- [ ] Vérifier l'éligibilité, les frais et les délais de règlement de **CMI Maroc**, **Payzone Maroc** et **Stripe**.
- [ ] Ouvrir le compte marchand validé et renseigner les clés dans Vercel (`CMI_MERCHANT_ID`, `PAYZONE_MERCHANT_ID`, `STRIPE_SECRET_KEY`, `BILLING_WEBHOOK_SECRET`) — aucun stockage de carte bancaire (rejet `422` sur PAN/CVV).

### 4.2 Restauration Neon, Domaine `caffea.ma` & 1er Café Pilote

- [ ] Effectuer un test réel de restauration **Neon** sur une branche isolée et consigner le résultat dans `docs/BACKUP_AND_RECOVERY.md`.
- [ ] Relier le nom de domaine final `caffea.ma`, passer `APP_ENV=production` et vérifier `SESSION_COOKIE_SECURE=true`.
- [ ] Sélectionner le 1er café pilote (2 à 4 semaines), consolider les retours avant l'ouverture publique.

---

## 5. Critères de validation (Definition of Done)

- [ ] `GET https://caffea-ma.vercel.app/api/v1/health/ready` → `200 OK` avec `rls_enforced=true`, monitoré 24/7.
- [ ] Inscription + e-mail réel + Gemini 2.5 Flash vérifiés en production.
- [ ] Exercice de restauration Neon validé et documenté.
- [ ] Aucun secret dans Git (variables Vercel en Sensitive uniquement ; `.env` gitignored ; Gitleaks CI vert).

---

## 6. Commandes utiles

```bash
# Test réel SMTP depuis le dépôt (utilise caffea/.env)
python scripts/test_smtp.py destinataire@example.com

# Tests unitaires du service e-mail
cd backend && pytest tests/test_email_service.py -q

# Vérifier que .env n'est jamais suivi par Git
git check-ignore -v .env
```
