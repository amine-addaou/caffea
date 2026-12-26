# Import des ventes de caisse

Dans **Opérations → Commandes**, sélectionnez le site et indiquez une référence stable pour la caisse qui a produit le fichier. Téléchargez le modèle CSV, renseignez les ventes déjà encaissées, puis utilisez **Vérifier le fichier**. L’aperçu présente les tickets valides, les doublons et les erreurs. **Importer les tickets valides** écrit uniquement les ventes admissibles.

## Format du fichier

Utilisez un CSV UTF-8 délimité par des virgules ou des points-virgules. Inscrivez une ligne par article et répétez les champs du ticket sur toutes ses lignes. Un fichier peut contenir jusqu’à 1 000 lignes et occuper 1 Mio.

| Colonne | Valeur attendue |
|---|---|
| `sale_id` | Identifiant permanent du ticket dans cette caisse |
| `line_id` | Identifiant permanent et unique de la ligne dans ce ticket |
| `sold_at` | Date et heure de l’encaissement avec fuseau, par exemple `2026-03-04T10:30:00+01:00` |
| `currency` | Code de la devise de l’organisation en majuscules |
| `payment_method` | `cash` ou `card` |
| `payment_status` | `paid` |
| `order_mode` | `dine_in`, `takeaway` ou `delivery` |
| `product_name` | Libellé historique de l’article |
| `quantity` | Quantité entière positive |
| `unit_price_excl_tax` | Prix unitaire hors taxe avec un point décimal si nécessaire |
| `tax_amount` | Taxe totale du ticket, répétée sur chaque ligne |
| `total_amount` | Total TTC du ticket, répété sur chaque ligne |

La somme des lignes hors taxe et de la taxe doit correspondre au total TTC. Une erreur sur une ligne rejette le ticket entier. Réutilisez la même référence de caisse et les mêmes identifiants pour chaque export. Un ticket identique est ignoré. Un ticket déjà importé avec des données différentes est signalé et conserve son montant d’origine.

Les tickets rejoignent l’historique des commandes au jour de vente. L’import ne facture pas le client, ne recalcule pas le prix selon le catalogue et ne déplace pas le stock. N’incluez pas une vente déjà enregistrée manuellement dans CAFFÉA. Les remboursements doivent rester gérés par la caisse d’origine.

## Connecteur direct

Le contrat `backend/app/integrations/pos_base.py` définit le format de vente, l’authentification, la lecture paginée et les webhooks vérifiés du fournisseur. Le connecteur doit utiliser une association site et caisse configurée côté serveur, reprendre les mêmes identifiants que le CSV et traduire les erreurs d’authentification, de quota et d’indisponibilité. Le premier adaptateur dépend du fournisseur et du modèle du café pilote.
