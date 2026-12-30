# Youssef ALAOUI HICHAMI — Pilotage Cloud, Sécurité & Commercialisation

**Collaborateur · Pôle Pilotage Cloud, Déploiement Production, Gouvernance Sécurité & Commercialisation**
**Projet :** CAFFÉA — Auteur officiel : Amine ADDAOU
**Source :** Notion — `07 · Répartition de l'Équipe & Tâches (5 Membres)` → page membre Youssef ALAOUI HICHAMI
**URL live :** https://caffea-ma.vercel.app — **Dernière mise à jour :** 30/12/2026

---

## 0. Protocole Secrets & Action Immédiate (26/12/2026)

- **Vercel Hobby = 1 seul compte OWNER (Amine).** Les 4 collaborateurs n'ont pas besoin d'accès direct Vercel : leurs clés passent par le coffre gratuit **Infisical Cloud EU** (`https://eu.infisical.com`), projet `caffea-platform`, dossier **`/integrations`**, puis synchronisation non-destructive vers Vercel Preview & Production. Guide complet : [`docs/TEAM_SECRETS_VAULT.md`](./TEAM_SECRETS_VAULT.md).
- **Rotation des anciennes clés :** le fichier `.env` de la PR #1 a été purgé de l'historique `main` (`01fb943`), mais deux clés avaient été exposées. L'ancienne clé OpenRouter est révoquée et OpenRouter n'est plus utilisé. **Reste à révoquer l'ancien Gmail App Password** (https://myaccount.google.com/apppasswords).
- **Ne jamais coller de secret dans un commit, une PR, un ticket ou une capture d'écran.** `.env` reste gitignored ; la CI bloque tout `.env` (Secret Scanning & Zero-Env Guard, Gitleaks, Push Protection).

---

## 1. Missions & Principes Non Négociables

- Piloter l'infrastructure **100 % gratuite (0 €/mois)** sur Vercel Services + Neon PostgreSQL 18 jusqu'au premier café pilote, avec supervision 24h/24 · 7j/7.
- **Zéro secret dans Git :** toutes les clés API, mots de passe SMTP/Redis/B2 et secrets marchands sont stockés dans **Infisical Cloud EU (`/integrations`)** puis synchronisés en variables **Sensitive** Vercel (Production + Preview).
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
| `SMTP_HOST` (ou alias `MAIL_SERVER`) | **Brevo** `smtp-relay.brevo.com` (gratuit 300/jour) | **Active en production** |
| `SMTP_PORT` (ou alias `MAIL_PORT`) | `587` | **Active en production** |
| `SMTP_USE_TLS` | `true` | **Active en production** |
| `SMTP_USERNAME` (ou alias `MAIL_USERNAME`) | Identifiant SMTP Brevo | **Active en production** |
| `SMTP_PASSWORD` (ou alias `MAIL_PASSWORD`) | Clé SMTP Brevo `xsmtpsib-…` (**Sensitive**) | **Active en production** |
| `EMAIL_PROVIDER` | `smtp` | **Active en production** |
| `EMAIL_FROM` (ou alias `MAIL_DEFAULT_SENDER`) | Expéditeur vérifié dans Brevo | **Active en production** |
| `EMAIL_REPLY_TO` | boîte de réponse surveillée (optionnel) | Optionnel |
| `ASSISTANT_GEMINI_API_KEY` | API Gemini de Google (https://aistudio.google.com/apikey) | **Active en production** — clé de l'assistant |
| `GEMINI_API_KEY` | API Gemini de Google | Absente d'Infisical Production — utilisée par les autres agents IA |
| `AI_GATEWAY_PROVIDER` | `gemini` | **Active en production** |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Valeur par défaut du code, rien à renseigner |
| `AI_GATEWAY_COMPLEX_MODEL` | `gemini-3.5-flash` (optionnel) | Optionnel |
| `VALKEY_URL` | Upstash Redis Free (Francfort, `rediss://…`) | Base créée — valeur à enregistrer dans Infisical Production |
| `S3_*` | Backblaze B2 (bucket privé) | Development seulement, fichiers fictifs — test réel par Ilyas |
| `SENTRY_DSN` | Sentry Free | Code backend en production — projet Sentry à créer |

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
- [x] **Identifiants Brevo opérationnels et testés** : `smtp-relay.brevo.com:587` + STARTTLS ; envois réels `delivery_status=sent` vers deux adresses de test.
- [x] **Expéditeur vérifié** dans Brevo → Senders.
- [x] **Variables Brevo actives en production (confirmé par Youssef — 27/12/2026)** : les e-mails transactionnels partent et arrivent. Variables utilisées (Vercel admin ou Infisical Cloud EU → `/integrations`) :
  ```
  EMAIL_PROVIDER=smtp
  SMTP_HOST=smtp-relay.brevo.com
  SMTP_PORT=587
  SMTP_USE_TLS=true
  SMTP_USERNAME=<identifiant SMTP Brevo>
  SMTP_PASSWORD=<clé SMTP Brevo — Sensitive>
  EMAIL_FROM=Caffea <expéditeur vérifié dans Brevo>
  ```
  (ou les équivalents `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USE_TLS`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_DEFAULT_SENDER`).
- [x] **Synchronisation / configuration Vercel Preview & Production** effectuée (e-mails reçus en production).
- [x] **Cycle complet en production validé** : `/fr/register` → réception de l'e-mail de vérification Brevo → activation du compte (confirmé le 27/12/2026).

> **Volume & délivrabilité (anti-spam) :** le service ajoute `Date`, `Message-ID`, `Reply-To`, `Auto-Submitted: auto-generated`, `X-Auto-Response-Suppress: All` et le multipart texte + HTML. Brevo gratuit = 300 e-mails/jour ; pour envoyer beaucoup et atterrir en boîte principale, authentifier un domaine (`caffea.ma` : SPF + DKIM + DMARC) puis passer à Resend / Amazon SES. Procédure complète : [`docs/EMAIL_DELIVERABILITY.md`](./EMAIL_DELIVERABILITY.md).

### 3.2 Assistant IA — API Gemini de Google (`gemini-3.5-flash-lite`)

- [x] **Actif en production** avec `AI_GATEWAY_PROVIDER=gemini` et `ASSISTANT_GEMINI_API_KEY`. OpenRouter n'est plus utilisé ; son ancienne clé est révoquée.
- [x] **Fiabilité améliorée (PR #29)** : un nouvel essai après une erreur temporaire (500, 502, 503, 504), délai porté de 12 à 20 s, langue de réponse mieux respectée, cause des échecs visible dans les logs.
- [x] **Retest en production le 30/12/2026** : 8 demandes sur 9 ont abouti en FR / EN / AR / Darija, contre 3 sur 6 avant le correctif.
- [ ] **Expliquer la réponse interrompue** (arabe, vers 17:06 UTC) : chercher `ai_gateway_gemini_stream_failed` dans les logs Vercel. Les réponses en arabe contiennent encore de la darija.

### 3.3 Connecter Upstash Redis, Auto-Déploiement GitHub & Monitoring 24/7

- [x] **Déploiement automatique vérifié** : chaque push sur `main` par `amine-addaou` déclenche `CI - Quality, Security & Build` puis `Deploy - Neon Migrations & Vercel Production` — run `05bf4c2` terminé `success`.
- [x] **Santé production vérifiée (26/12/2026)** : `GET https://caffea-ma.vercel.app/api/v1/health/ready` → `200 OK`, `role=app_runtime`, `rls_enforced=true`.
- [x] Base **Upstash Redis Free** créée (Francfort).
- [ ] Enregistrer `VALKEY_URL` (Sensitive) dans Infisical Production `/integrations`, synchroniser, puis redéployer.
- [x] **UptimeRobot Free** actif sur `https://caffea-ma.vercel.app/api/v1/health/ready` (toutes les 5 min, alerte par e-mail).
- [x] **Code Sentry du backend en production (PR #31)**, sans envoi de données client ; inactif sans `SENTRY_DSN`.
- [ ] Créer le projet Sentry et enregistrer `SENTRY_DSN` dans Infisical Production. Le frontend n'est pas encore couvert.
- [x] **Stockage de test Backblaze B2 préparé** : bucket privé, clé limitée à ce bucket, variables `S3_*` dans Infisical Development. Fichiers fictifs uniquement ; région UE prévue en production.
- [x] **Test S3 autorisé sur un serveur distant confirmé (PR #30)** ; le test réel sur Backblaze reste à lancer par Ilyas.

---

## 4. P2 — Sauvegardes, Tarification MAD, Paiements & Premier Café Pilote

### 4.1 Valider les tarifs finaux MAD & Passerelle de paiement Maroc/International

- [x] Étude préliminaire du marché faite le 30/12/2026 (Notion).
- [ ] Estimer les coûts puis valider les prix mensuels en MAD (`backend/app/schemas/phase12.py` — `monthly_price_mad: Decimal | None = None` → valeur validée ; aucun prix n'est inventé d'ici là).
- [ ] Demander un devis à **CMI** et **Payzone** (frais, délais, paiement récurrent). **Stripe** ne prend pas en charge le Maroc.
- [ ] Ouvrir le compte marchand validé et renseigner les clés (`CMI_MERCHANT_ID`, `PAYZONE_MERCHANT_ID`, `BILLING_WEBHOOK_SECRET`) dans Infisical/Vercel admin — aucun stockage de carte bancaire (rejet `422` sur PAN/CVV).

### 4.2 Restauration Neon, Domaine `caffea.ma` & 1er Café Pilote

- [x] **Restauration locale PostgreSQL 18 validée** (`scripts/verify_backup_restore.sh` : 58/58 tables, 53/53 `FORCE RLS`, 64/64 policies — voir `docs/BACKUP_AND_RECOVERY.md`).
- [x] **Restauration Neon Cloud testée le 30/12/2026** par Amine sur une branche isolée : 61/61 tables, 56/56 `FORCE RLS`, 73/73 policies (voir `docs/BACKUP_AND_RECOVERY.md`).
- [ ] Avant le café pilote : prévoir une sauvegarde au-delà des 6 h d'historique de Neon Free, puis refaire le test avec des lignes fictives supprimées.
- [ ] Relier le nom de domaine final `caffea.ma`, passer `APP_ENV=production` et vérifier `SESSION_COOKIE_SECURE=true`.
- [ ] Sélectionner le 1er café pilote (2 à 4 semaines), consolider les retours avant l'ouverture publique.

---

## 5. Critères de validation (Definition of Done)

- [x] `GET https://caffea-ma.vercel.app/api/v1/health/ready` → `200 OK` avec `rls_enforced=true` (vérifié le 30/12/2026), surveillé par UptimeRobot.
- [x] Inscription + e-mail réel Brevo vérifiés en production (confirmé le 27/12/2026).
- [x] Gemini répond en production (`provider_used=gemini`, vérifié le 30/12/2026).
- [ ] Réponse Gemini interrompue expliquée (1 sur 9).
- [x] Exercice de restauration Neon Cloud validé et documenté (30/12/2026).
- [x] `.env` purgé de l'historique Git, gitignored, CI anti-`.env` + Gitleaks + Push Protection actifs.
- [ ] Rotation des anciennes clés exposées : OpenRouter [x] révoquée ; Gmail App Password [ ] à révoquer sur https://myaccount.google.com/apppasswords.

---

## 6. Commandes utiles

```bash
# --- Infisical Cloud EU (recommandé : aucun secret sur disque) ---
npm install -g @infisical/cli
infisical login --domain https://eu.infisical.com/api
# Test SMTP réel en injectant les secrets Infisical (/integrations, env dev)
infisical run --env=dev --path=/integrations -- python scripts/test_smtp.py destinataire@example.com

# --- Test réel SMTP local via caffea/.env (fallback pilote, .env gitignored) ---
cd caffea
uv run --project backend --frozen python scripts/test_smtp.py destinataire@example.com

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
