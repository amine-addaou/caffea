# CAFFÉA — Coffre à Secrets Équipe (5 Membres · 0 $/mois) & Synchronisation Vercel

**Auteur officiel du projet :** Amine ADDAOU  
**Objectif :** Permettre aux **5 membres de l'équipe** d'ajouter et de mettre à jour leurs clés API (SMTP, OpenRouter/Gemini, Upstash Redis, Cloudflare R2, WhatsApp, Sentry) directement vers **Vercel** à **0 $/mois**, **sans jamais commiter de fichier `.env` dans Git** et **sans jamais partager les identifiants Vercel du propriétaire**.

---

## 1. Pourquoi Infisical Cloud EU (`eu.infisical.com`) ?

| Critère | Vercel Hobby | Doppler Free | **Infisical Cloud Free (EU)** |
| --- | --- | --- | --- |
| Membres gratuits inclus | 1 seul (`OWNER`) | 3 max (+8 $/membre/mois ensuite) | **5 identités gratuites (0 $/mois)** |
| Sync natif vers Vercel | N/A | Oui | **Oui (10 Secret Syncs gratuits)** |
| Environnements inclus | Dev / Preview / Prod | 4 | **3 (`dev`, `staging`, `prod`)** |
| Hébergement | EU (`cdg1`) | US | **Europe (`eu.infisical.com`)** |

> **Règle importante du quota gratuit (5 identités) :** Infisical compte les utilisateurs humains **et** les *Machine Identities* dans la limite de 5. Pour rester à **0 $/mois** avec nos 5 membres, utilisez uniquement les **5 comptes humains** + la **synchronisation native OAuth Infisical → Vercel** (sans créer de *Machine Identity*).

---

## 2. Mise en place en 5 minutes (Par Amine ADDAOU — 1 seule fois)

### Étape 1 — Créer l'organisation et le projet sur Infisical EU
1. Ouvrir [https://eu.infisical.com](https://eu.infisical.com) et créer un compte gratuit (Admin : **Amine ADDAOU**).
2. Créer une organisation **`CAFFÉA`** puis un projet **`caffea-platform`** (type *Secrets Management*).
3. Dans les environnements du projet (`dev`, `staging`, `prod`), créer un dossier dédié :
   - **`/integrations`** → réservé aux clés applicatives que les 4 collaborateurs configurent.

### Étape 2 — Inviter les 4 collaborateurs (5/5 comptes gratuits)
Dans **Organization Settings → Access Control → Users → Invite**, inviter :
1. **Abderrahmane BENHADDOU** — rôle `Member` / `Developer` (IA / LLM : `AI_GATEWAY_*`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`)
2. **ILYAS BOUFELSS** — rôle `Member` / `Developer` (Automatisations, R2, WhatsApp : `S3_*`, `WHATSAPP_CLOUD_API_TOKEN`)
3. **Hatim ACHERKOUK** — rôle `Member` / `Developer` (Tests / QA / Portails : variables `dev` & `staging`)
4. **Youssef ALAOUI HICHAMI** — rôle `Member` / `Developer` (Cloud / SMTP / Monitoring : `SMTP_*` / `MAIL_*`, `RESEND_API_KEY`, `VALKEY_URL`, `SENTRY_DSN`)

*(Amine ADDAOU reste unique **Admin** et garde le contrôle exclusif des variables cœur de production dans Vercel : `SECRET_KEY`, `APP_RUNTIME_DATABASE_URL`, `DATABASE_URL`, `CRON_SECRET`.)*

### Étape 3 — Connecter la synchronisation automatique vers Vercel (Mode Non-Destructif !)
1. Dans Infisical : ouvrir le projet `caffea-platform` → **Integrations → App Connections → Add Connection → Vercel**.
2. Autoriser la connexion OAuth avec le compte Vercel d'Amine (aucun mot de passe partagé avec l'équipe !).
3. Créer **2 Secret Syncs** (un vers **Preview**, un vers **Production**) :
   - **Source :** Environnement `staging` (pour Preview) et `prod` (pour Production), dossier **`/integrations`**.
   - **Destination :** Projet Vercel **`caffea`**, cible **`Preview`** (ou **`Production`**).
   - **Option de sécurité CRUCIALE :** **Désactiver `Disable Auto-Delete` / activer le mode non-destructif** (ne **JAMAIS** supprimer les variables Vercel non gérées par Infisical) afin que les variables Neon (`DATABASE_URL`, `POSTGRES_*`, `PG*`), `APP_RUNTIME_DATABASE_URL`, `SECRET_KEY` et `CRON_SECRET` restent 100 % intactes sur Vercel !
   - Cocher **Sensitive** (variables chiffrées en écriture seule sur Vercel) autant que supporté.

---

## 3. Matrice des clés autorisées par membre (dans `/integrations`)

| Membre | Variables à renseigner dans Infisical (`/integrations`) |
| --- | --- |
| **Youssef ALAOUI HICHAMI** | `EMAIL_PROVIDER`, `SMTP_HOST` / `MAIL_SERVER`, `SMTP_PORT` / `MAIL_PORT`, `SMTP_USERNAME` / `MAIL_USERNAME`, `SMTP_PASSWORD` / `MAIL_PASSWORD`, `EMAIL_FROM` / `MAIL_DEFAULT_SENDER`, `EMAIL_REPLY_TO`, `RESEND_API_KEY`, `VALKEY_URL`, `SENTRY_DSN` |
| **Abderrahmane BENHADDOU** | `AI_GATEWAY_PROVIDER`, `AI_GATEWAY_BASE_URL`, `AI_GATEWAY_API_KEY` / `OPENROUTER_API_KEY`, `GEMINI_API_KEY`, `AI_GATEWAY_MODEL`, `AI_GATEWAY_COMPLEX_MODEL` |
| **ILYAS BOUFELSS** | `S3_ENDPOINT_URL`, `S3_REGION`, `S3_BUCKET_NAME`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `WHATSAPP_CLOUD_API_TOKEN` |
| **Hatim ACHERKOUK** | Variables de test / QA dans `dev` et `staging` uniquement |
| **Amine ADDAOU (Admin)** | Variables cœur **uniquement dans Vercel** : `SECRET_KEY`, `APP_RUNTIME_DATABASE_URL`, `DATABASE_URL_UNPOOLED`, `CRON_SECRET`, `APP_ENV`, `ALLOWED_HOSTS`, `BACKEND_CORS_ORIGINS` |

---

## 4. Utilisation locale par les développeurs (Zéro fichier `.env` sur disque)

Au lieu de copier des mots de passe dans un `.env` local risquant d'être commité par erreur :

```bash
# 1. Installer la CLI Infisical (une seule fois)
# macOS / Linux : brew install infisical/get-cli/infisical
# Windows (Scoop / npm) : npm install -g @infisical/cli

# 2. Se connecter avec son compte personnel EU
infisical login --domain https://eu.infisical.com/api

# 3. Lancer le backend ou un script en injectant les secrets en RAM (aucun .env écrit !)
infisical run --env=dev --path=/integrations -- python scripts/test_smtp.py destinataire@example.com
```

---

## 5. Règles de Sécurité Non Négociables (Appliquées Automatiquement)

1. **Zéro `.env` dans Git :** bloqué simultanément par `.gitignore`, `.vercelignore`, la garde CI bloquante `Secret Scanning & Zero-Env Guard`, **Gitleaks**, **GitHub Branch Protection** sur `main` et **GitHub Push Protection**.
2. **Rotation immédiate en cas de fuite :** toute clé exposée même 10 secondes dans un commit ou une capture d'écran est immédiatement révoquée chez le fournisseur et remplacée via Infisical.
3. **Principe du moindre privilège :** les secrets de base de données (`APP_RUNTIME_DATABASE_URL`), de session (`SECRET_KEY`) et du Cron 24/7 (`CRON_SECRET`) restent exclusivement en mode **Sensitive** côté Vercel Admin.
