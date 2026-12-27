# Youssef ALAOUI HICHAMI — Pilotage Cloud, Sécurité & Commercialisation

**Collaborateur · Pôle Pilotage Cloud, Déploiement Production, Gouvernance Sécurité & Commercialisation**
**Projet :** CAFFÉA — Auteur officiel : Amine ADDAOU
**Source :** Notion — `07 · Répartition de l'Équipe & Tâches (5 Membres)` → page membre Youssef ALAOUI HICHAMI
**URL live :** https://caffea-ma.vercel.app — **Dernière mise à jour :** 27/12/2026

---

## 0. Protocole Secrets & Action Immédiate (26/12/2026)

- **Vercel Hobby = 1 seul compte OWNER (Amine).** Les 4 collaborateurs n'ont pas besoin d'accès direct Vercel : leurs clés passent par le coffre gratuit **Infisical Cloud EU** (`https://eu.infisical.com`), projet `caffea-platform`, dossier **`/integrations`**, puis synchronisation non-destructive vers Vercel Preview & Production. Guide complet : [`docs/TEAM_SECRETS_VAULT.md`](./TEAM_SECRETS_VAULT.md).
- **Rotation urgente requise :** le fichier `.env` de la PR #1 a été purgé de l'historique `main` (`01fb943`), mais l'ancienne clé OpenRouter et l'ancien Gmail App Password ont été exposés. **Révoquer l'ancienne clé OpenRouter** (https://openrouter.ai/keys) et **l'ancien Gmail App Password** (https://myaccount.google.com/apppasswords), puis générer les nouveaux et les saisir uniquement dans Infisical.
- **Ne jamais coller de secret dans un commit, une PR, un ticket ou une capture d'écran.** `.env` reste gitignored ; la CI bloque tout `.env` (Secret Scanning & Zero-Env Guard, Gitleaks, Push Protection).

---

## 1. Missions & Principes Non Négociables

- Piloter l'infrastructure **100 % gratuite (0 €/mois)** sur Vercel Services + Neon PostgreSQL 18 jusqu'au premier café pilote, avec supervision 24h/24 · 7j/7.
- **Zéro secret dans Git :** toutes les clés API, mots de passe SMTP/Redis/R2 et secrets marchands sont stockés dans **Infisical Cloud EU (`/integrations`)** puis synchronisés en variables **Sensitive** Vercel (Production + Preview).
- Préparer la commercialisation réelle au Maroc et à l'international sans inventer de faux prix ni stocker de données bancaires brutes.

---

## 2. Variables d'environnement à administrer

### Déjà configurées & actives (Vercel Admin)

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

### À renseigner via Infisical EU → `/integrations` (0 €/mois)

| Variable | Fournisseur | Statut |
| --- | --- | --- |
| `SMTP_HOST` (ou alias `MAIL_SERVER`) | **Brevo** `smtp-relay.brevo.com` (gratuit 300/jour) | **Testé OK en local** — à pousser via Infisical `/integrations` |
| `SMTP_PORT` (ou alias `MAIL_PORT`) | `587` | **Testé OK en local** |
| `SMTP_USE_TLS` | `true` | **Testé OK en local** |
| `SMTP_USERNAME` (ou alias `MAIL_USERNAME`) | `caed7f001@smtp-brevo.com` | **Testé OK en local** (non secret) |
| `SMTP_PASSWORD` (ou alias `MAIL_PASSWORD`) | Clé SMTP Brevo `xsmtpsib-…` (**Sensitive**) | **Testé OK en local** — à stocker dans Infisical uniquement |
| `EMAIL_PROVIDER` | `smtp` | **Testé OK en local** |
| `EMAIL_FROM` (ou alias `MAIL_DEFAULT_SENDER`) | `Caffea <hichamiyoussefalaoui7@gmail.com>` | **Vérifié dans Brevo → Senders + testé OK** |
| `EMAIL_REPLY_TO` | boîte de réponse surveillée (optionnel) | Optionnel |
| `GEMINI_API_KEY` | **Google AI Studio Free** (https://aistudio.google.com/apikey) — gratuit, sans carte | **Clé créée + testée OK en local (27/12/2026)** — Sensitive, à pousser via Infisical |
| `AI_GATEWAY_PROVIDER` | `gemini` | **Testé OK en local** — à pousser via Infisical |
| `AI_GATEWAY_MODEL` | `gemini-3.5-flash-lite` (gratuit) | **Testé OK en local** — à pousser via Infisical |
| `AI_GATEWAY_COMPLEX_MODEL` | `gemini-3.5-flash` (optionnel) | Optionnel |
| `VALKEY_URL` | Upstash Redis Free (EU Frankfurt, `rediss://…`) | À créer |
| `S3_*` | Cloudflare R2 (bucket privé) | Optionnel (pôle Ilyas) |
| `SENTRY_DSN` | Sentry Free | À créer |

---

## 3. P0 — Activation Immédiate Cloud Gratuit (15 min · 0 €)

### 3.1 Activer l'envoi réel d'e-mails (Brevo — validé localement)

- [x] **Support des alias `MAIL_*` ajouté au backend** (`backend/app/core/config.py`) :
  - `MAIL_SERVER` → `smtp_host`, `MAIL_PORT` → `smtp_port`, `MAIL_USE_TLS` → `smtp_use_tls` ;
  - `MAIL_USERNAME` → `smtp_username`, `MAIL_PASSWORD` → `smtp_password`, `MAIL_DEFAULT_SENDER` → `email_from`.
  - Les noms canoniques `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_USE_TLS`, `EMAIL_FROM` restent prioritaires et inchangés.
- [x] **Politique Zéro Secret dans Git renforcée :** `.env` purgé de l'historique `main`, bloqué par `.gitignore`, `.vercelignore`, CI anti-`.env` et Gitleaks.
- [x] **Script de validation SMTP** : `scripts/test_smtp.py <destinataire>` envoie un e-mail transactionnel réel et retourne `delivery_status=sent`.
- [x] **Tests unitaires ajoutés** (`backend/tests/test_email_service.py`) : résolution `auto → smtp` via `MAIL_*`, STARTTLS, login et expédition.
- [x] **Fournisseur choisi : Brevo** (gratuit 300 e-mails/jour). Gmail abandonné après refus `534 5.7.9 WebLoginRequired`.
- [x] **Identifiants Brevo opérationnels et testés** : `smtp-relay.brevo.com:587` + STARTTLS, login `caed7f001@smtp-brevo.com`, clé SMTP `xsmtpsib-…` ; envois réels `delivery_status=sent` vers `alaouihichamiyoussef@gmail.com` et `hichamiyoussefalaoui7@gmail.com`.
- [x] **Expéditeur vérifié** : `Caffea <hichamiyoussefalaoui7@gmail.com>` confirmé dans Brevo → Senders.
- [x] **Variables Brevo actives en production (confirmé par Youssef — 27/12/2026)** : les e-mails transactionnels partent et arrivent. Variables utilisées (Vercel admin ou Infisical Cloud EU → `/integrations`) :
  ```
  EMAIL_PROVIDER=smtp
  SMTP_HOST=smtp-relay.brevo.com
  SMTP_PORT=587
  SMTP_USE_TLS=true
  SMTP_USERNAME=caed7f001@smtp-brevo.com
  SMTP_PASSWORD=<clé SMTP Brevo — Sensitive>
  EMAIL_FROM=Caffea <hichamiyoussefalaoui7@gmail.com>
  ```
  (ou les équivalents `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USE_TLS`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_DEFAULT_SENDER`).
- [x] **Synchronisation / configuration Vercel Preview & Production** effectuée (e-mails reçus en production).
- [x] **Cycle complet en production validé** : `/fr/register` → réception de l'e-mail de vérification Brevo → activation du compte (confirmé le 27/12/2026).

> **Volume & délivrabilité (anti-spam) :** le service ajoute `Date`, `Message-ID`, `Reply-To`, `Auto-Submitted: auto-generated`, `X-Auto-Response-Suppress: All` et le multipart texte + HTML. Brevo gratuit = 300 e-mails/jour ; pour envoyer beaucoup et atterrir en boîte principale, authentifier un domaine (`caffea.ma` : SPF + DKIM + DMARC) puis passer à Resend / Amazon SES. Procédure complète : [`docs/EMAIL_DELIVERABILITY.md`](./EMAIL_DELIVERABILITY.md).

### 3.2 Activer le LLM — Gemini API Free (`gemini-3.5-flash-lite`, 0 €)

- [x] **Clé gratuite Google AI Studio créée** (https://aistudio.google.com/apikey — compte Google, aucune carte bancaire) et placée uniquement dans le `.env` local gitignored.
- [x] **Gateway testé en local avec le vrai modèle** (27/12/2026) via `scripts/test_ai_gateway.py` :
  - `ai_gateway_provider=gemini`, `model=gemini-3.5-flash-lite`, `key_len=53`
  - `provider_name=gemini`, `model_name=gemini-3.5-flash-lite`, `fallback_used=False`, `latency_ms≈825`
  - `status=ok external_ai_provider_active` (exit 0)
  ```
  AI_GATEWAY_PROVIDER=gemini
  GEMINI_API_KEY=<clé AI Studio — Sensitive Infisical/Vercel>
  AI_GATEWAY_MODEL=gemini-3.5-flash-lite
  ```
- [x] **Modèle gratuit validé** : `gemini-3.5-flash-lite` (Free tier, 1M contexte, multilingue). Les modèles `gemini-2.5-flash*` renvoient `404 — no longer available to new users` pour les nouveaux comptes ; le défaut `DEFAULT_GEMINI_MODEL` de `backend/app/ai/gateway.py` a été mis à jour vers `gemini-3.5-flash-lite`.
- [x] **Ancienne clé OpenRouter révoquée** : `GET https://openrouter.ai/api/v1/auth/key` → `401 {"error":{"message":"User not found.","code":401}}`. OpenRouter n'est plus nécessaire pour le mode gratuit.
- [ ] **Ajouter les variables dans Infisical `/integrations` (staging + prod) / Vercel** puis redéployer :
  ```
  AI_GATEWAY_PROVIDER=gemini
  GEMINI_API_KEY=<clé AI Studio — Sensitive>
  AI_GATEWAY_MODEL=gemini-3.5-flash-lite
  ```
  Supprimer les anciennes variables OpenRouter (`AI_GATEWAY_API_KEY`, `AI_GATEWAY_BASE_URL`) si présentes dans Vercel.
- [ ] **Vérifier en production** : sur `/fr/assistant`, le badge `provider_used` doit afficher `gemini` (et non `deterministic_local`) ; `model_used=gemini-3.5-flash-lite`, `fallback_used=false`. Tester les réponses multilingues (`FR` / `EN` / `AR` / `Darija`).
- **Sécurité :** la clé a été transmise en chat pour le test ; la rotation dans AI Studio est recommandée après la mise en prod (mettre la nouvelle valeur dans Infisical/Vercel, ne jamais la coller dans Git).

### 3.3 Connecter Upstash Redis, Auto-Déploiement GitHub & Monitoring 24/7

- [x] **Déploiement automatique vérifié** : chaque push sur `main` par `amine-addaou` déclenche `CI - Quality, Security & Build` puis `Deploy - Neon Migrations & Vercel Production` — run `05bf4c2` terminé `success`.
- [x] **Santé production vérifiée (26/12/2026)** : `GET https://caffea-ma.vercel.app/api/v1/health/ready` → `200 OK`, `role=app_runtime`, `rls_enforced=true`.
- [ ] Créer une base **Upstash Redis Free** (EU Frankfurt) → ajouter `VALKEY_URL` (`rediss://…`, Sensitive) dans Infisical `/integrations`.
- [ ] Configurer **UptimeRobot Free** sur `https://caffea-ma.vercel.app/api/v1/health/ready` (ping toutes les 5 min).
- [ ] Configurer **Sentry Free** (`SENTRY_DSN`) pour le backend et le frontend via Infisical.

---

## 4. P2 — Sauvegardes, Tarification MAD, Paiements & Premier Café Pilote

### 4.1 Valider les tarifs finaux MAD & Passerelle de paiement Maroc/International

- [ ] Réaliser l'étude coûts/marché puis valider les prix mensuels en MAD (`backend/app/schemas/phase12.py` — `monthly_price_mad: Decimal | None = None` → valeur validée ; aucun prix n'est inventé d'ici là).
- [ ] Vérifier l'éligibilité, les frais et les délais de règlement de **CMI Maroc**, **Payzone Maroc** et **Stripe**.
- [ ] Ouvrir le compte marchand validé et renseigner les clés (`CMI_MERCHANT_ID`, `PAYZONE_MERCHANT_ID`, `STRIPE_SECRET_KEY`, `BILLING_WEBHOOK_SECRET`) dans Infisical/Vercel admin — aucun stockage de carte bancaire (rejet `422` sur PAN/CVV).

### 4.2 Restauration Neon, Domaine `caffea.ma` & 1er Café Pilote

- [x] **Restauration locale PostgreSQL 18 validée** (`scripts/verify_backup_restore.sh` : 58/58 tables, 53/53 `FORCE RLS`, 64/64 policies — voir `docs/BACKUP_AND_RECOVERY.md`).
- [ ] Effectuer un test réel de restauration **Neon Cloud** sur une branche isolée et consigner le résultat dans `docs/BACKUP_AND_RECOVERY.md`.
- [ ] Relier le nom de domaine final `caffea.ma`, passer `APP_ENV=production` et vérifier `SESSION_COOKIE_SECURE=true`.
- [ ] Sélectionner le 1er café pilote (2 à 4 semaines), consolider les retours avant l'ouverture publique.

---

## 5. Critères de validation (Definition of Done)

- [x] `GET https://caffea-ma.vercel.app/api/v1/health/ready` → `200 OK` avec `rls_enforced=true` (vérifié le 26/12/2026) — reste à ajouter le monitoring UptimeRobot 24/7.
- [x] Inscription + e-mail réel Brevo vérifiés en production (confirmé le 27/12/2026).
- [x] LLM réel vérifié **en local** avec la clé gratuite Gemini (`gemini-3.5-flash-lite`, `fallback_used=false`, `status=ok external_ai_provider_active`).
- [ ] LLM réel vérifié **en production** — ajouter `AI_GATEWAY_PROVIDER=gemini`, `GEMINI_API_KEY` et `AI_GATEWAY_MODEL=gemini-3.5-flash-lite` dans Infisical/Vercel puis redéployer.
- [ ] Exercice de restauration Neon Cloud validé et documenté (local PG18 : [x]).
- [x] `.env` purgé de l'historique Git, gitignored, CI anti-`.env` + Gitleaks + Push Protection actifs.
- [ ] Rotation des anciennes clés exposées : OpenRouter [x] révoquée ; Gmail App Password [ ] à révoquer sur https://myaccount.google.com/apppasswords.

---

## 6. Commandes utiles

```bash
# --- Infisical Cloud EU (recommandé : aucun secret sur disque) ---
npm install -g @infisical/cli
infisical login --domain https://eu.infisical.com/api
# Test SMTP réel en injectant les secrets Infisical (/integrations, env dev)
infisical run --env=dev --path=/integrations -- python scripts/test_smtp.py alaouihichamiyoussef@gmail.com

# --- Test réel SMTP local via caffea/.env (fallback pilote, .env gitignored) ---
cd caffea
uv run --project backend --frozen python scripts/test_smtp.py alaouihichamiyoussef@gmail.com

# --- Test réel du gateway IA (Gemini free) ---
uv run --project backend --frozen python scripts/test_ai_gateway.py

# --- Tests unitaires du service e-mail ---
cd backend && uv run --frozen pytest tests/test_email_service.py -q

# --- Vérifier que .env n'est jamais suivi par Git ---
git check-ignore -v .env
git ls-files | Select-String "^\.env$"   # doit ne rien retourner

# --- Vérifier la santé production ---
curl -s https://caffea-ma.vercel.app/api/v1/health/ready
```
