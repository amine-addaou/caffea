# Modèles WhatsApp pour le pilote CAFFÉA

Ces brouillons sont destinés aux propriétaires qui ont activé les notifications WhatsApp dans CAFFÉA. La catégorie proposée dans Meta Business Manager est **Utility**.

Le code envoie des modèles à texte fixe, sans paramètres. Les détails du rapport, du stock ou de l’achat restent consultables dans CAFFÉA.

## Rapport quotidien

Renseigner le nom proposé `caffea_rapport_quotidien` dans `WHATSAPP_DAILY_REPORT_TEMPLATE`.

- **Français (`fr`)** — Votre rapport quotidien est disponible. Connectez-vous à CAFFÉA pour consulter le bilan de votre établissement.
- **Arabe (`ar`)** — تقريركم اليومي جاهز. سجّلوا الدخول إلى CAFFÉA للاطّلاع على ملخّص نشاط منشأتكم.
- **Darija · brouillon** — التقرير اليومي ديالكم واجد. دخلو لـ CAFFÉA باش تشوفو ملخّص النشاط ديال المحل.

## Alerte de stock critique

Renseigner le nom proposé `caffea_stock_critique` dans `WHATSAPP_CRITICAL_STOCK_TEMPLATE`.

- **Français (`fr`)** — Un article de votre établissement a atteint un niveau de stock critique. Connectez-vous à CAFFÉA pour consulter l’alerte et vérifier le stock.
- **Arabe (`ar`)** — وصل مخزون أحد الأصناف في منشأتكم إلى مستوى حرج. سجّلوا الدخول إلى CAFFÉA للاطّلاع على التنبيه والتحقّق من المخزون.
- **Darija · brouillon** — شي منتوج فالمحل ديالكم قرب يسالي. دخلو لـ CAFFÉA باش تشوفو التنبيه وتراجعو الستوك.

## Demande d’approbation d’achat

Renseigner le nom proposé `caffea_approbation_achat` dans `WHATSAPP_PURCHASE_APPROVAL_TEMPLATE`.

- **Français (`fr`)** — Une demande d’achat attend votre décision. Connectez-vous à CAFFÉA pour consulter la demande et prendre votre décision.
- **Arabe (`ar`)** — هناك طلب شراء بانتظار قراركم. سجّلوا الدخول إلى CAFFÉA للاطّلاع على الطلب واتّخاذ القرار.
- **Darija · brouillon** — كاين طلب ديال الشرا كيتسنى القرار ديالكم. دخلو لـ CAFFÉA باش تشوفو الطلب وتاخدو القرار.

Le code sélectionne actuellement la variante Meta `ar` pour les préférences CAFFÉA `ar` et `ary`. Les brouillons en darija sont à relire. Le choix d’une variante dédiée dépend des langues disponibles pour le compte Meta du projet.

## Validation dans un environnement de test

1. Déployer la branche dans un environnement de test accessible à Meta, avec une base distincte. Créer un café fictif et activer les notifications WhatsApp sur le compte propriétaire avec le numéro de test autorisé.
2. Renseigner les identifiants Meta et les noms des modèles approuvés dans Infisical pour cet environnement. Utiliser les réglages WhatsApp listés dans [`.env.example`](../.env.example).
3. Configurer le webhook Meta sur `/api/v1/webhooks/whatsapp`, puis déclencher les trois scénarios dans CAFFÉA. Vérifier la réception sur le téléphone et le statut `delivered` dans les notifications.

[Documentation Meta sur les modèles](https://developers.facebook.com/docs/graph-api/reference/whats-app-business-account/message_templates/)
