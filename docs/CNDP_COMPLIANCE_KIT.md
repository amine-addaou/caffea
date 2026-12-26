# CAFFÉA — Kit de Conformité Loi 09-08 / CNDP & Installation Caméras Edge (Optionnel)

**Auteur officiel du projet :** Amine ADDAOU  
**Portée :** Applicable **uniquement** aux cafés choisissant d'activer le module optionnel **Smart Vision**. Les cafés sans caméras ne sont soumis à aucune obligation de vidéosurveillance.

> **Avis important :** Ce document constitue un guide technique et opérationnel de préparation. Avant tout déploiement commercial réel avec caméras au Maroc (ou dans une autre juridiction), le propriétaire du café (responsable de traitement) doit effectuer une revue juridique formelle et, le cas échéant, sa déclaration auprès de la **CNDP** (Commission Nationale de contrôle de la protection des Données à caractère Personnel — Loi n° 09-08).

---

## 1. Garanties Techniques Intégrées par Conception (Privacy by Design)

1. **Zéro reconnaissance faciale / zéro biométrie :** verrouillé par contrainte SQL permanente (`CHECK (facial_recognition_disabled = TRUE)`), par validateur Pydantic (`PROHIBITED_BIOMETRIC_KEYWORDS`) et par le filtre Edge (`validate_privacy_safe_payload()`).
2. **Zéro conservation de vidéo brute (`retention_days = 0`) :** les images RTSP sont lues en RAM sur le boîtier local, masquées via `PrivacyMaskPolygon` (`cv2.fillPoly`) avant inférence, puis immédiatement détruites en mémoire. Aucune photo ni vidéo n'est envoyée dans le cloud CAFFÉA.
3. **Télémetrie strictement anonymisée :** seuls des compteurs agrégés (`people_in`, `people_out`, `occupancy_count`, `queue_length`, `avg_wait_seconds`, `observed_till_interactions`) quittent le boîtier Edge en HTTPS (`X-Vision-Edge-Token`).
4. **Aucune accusation automatique d'employé :** *Smart Till Check* corrèle les interactions caisse observées avec les commandes POS/QR et crée uniquement une alerte `pending_human_review` destinée à une vérification comptable humaine.

---

## 2. Check-list Obligatoire Avant Activation d'une Caméra dans `/vision`

- [ ] **Finalité documentée :** statistiques anonymes d'affluence, gestion des temps d'attente au comptoir et réconciliation comptable assistée.
- [ ] **Masques de confidentialité configurés :** la voie publique (trottoir/rue), les écrans de caisse/TPE (codes PIN) et les espaces privés hors zone de service sont noircis via `privacy_mask_zones`.
- [ ] **Affichage visible en salle installé** (voir modèle FR / AR ci-dessous).
- [ ] **Attestation enregistrée dans CAFFÉA** : validation de `POST /api/v1/vision/cameras/{id}/cndp-acknowledge` (`cndp_review_acknowledged = true`, `public_signage_confirmed = true`, référence CNDP si applicable).
- [ ] **Information claire des employés** sur la finalité du système (aucune notation automatisée ni sanction automatisée).

---

## 3. Modèle d'Affiche Légale Prête à Imprimer (Français / العربية)

### Version Française (à placer à l'entrée du café)
> **INFORMATION — ANALYSE ANONYME D'AFFLUENCE & QUALITÉ DE SERVICE**  
> Cet établissement utilise des capteurs optiques fonctionnant localement (sans enregistrement vidéo dans le cloud et **sans reconnaissance faciale**) afin de mesurer l'affluence et améliorer les temps d'attente.  
> **Responsable de traitement :** `[Nom du Café & Adresse]`  
> **Contact :** `[E-mail / Téléphone du Responsable]`  
> Conformément à la **Loi n° 09-08** relative à la protection des personnes physiques à l'égard du traitement des données à caractère personnel, vous disposez d'un droit d'accès, de rectification et d'opposition auprès du responsable ci-dessus.  
> **Référence CNDP :** `[Numéro de récépissé CNDP]`

### النسخة العربية (تُعلّق بوضوح عند مدخل المقهى)
> **إشعار — قياس الإقبال وجودة الخدمة بشكل مجهول الهوية**  
> يستعمل هذا المقهى مستشعرات بصرية تشتغل محلياً (بدون إرسال أي فيديو إلى السحابة و**بدون أي تقنية للتعرف على الوجوه**) بهدف قياس نسبة الإقبال وتحسين سرعة الخدمة وأوقات الانتظار.  
> **المسؤول عن المعالجة:** `[اسم المقهى والعنوان]`  
> **للتواصل:** `[البريد الإلكتروني / رقم الهاتف]`  
> طبقاً للقانون رقم **09-08** المتعلق بحماية الأشخاص الذاتيين تجاه معالجة المعطيات ذات الطابع الشخصي، يمكنكم ممارسة حقوقكم في الولوج والتصحيح والتعرض لدى المسؤول المذكور أعلاه.  
> **مرجع اللجنة الوطنية (CNDP):** `[رقم وصل الإيداع]`

---

## 4. Guide Matériel & Installation Physique (Pour Cafés Équipés)

| Taille du café | Matériel Edge recommandé (achat 1× côté café) | Capacité recommandée (3 FPS) |
| --- | --- | --- |
| **1 à 3 caméras** | Mini-PC Linux Intel N100 / N150 (8–16 Go RAM, SSD 128 Go) | RT-DETR / YOLOX ONNX CPU (~150–200 €) |
| **4 à 8 caméras** | NVIDIA Jetson Orin Nano 8 Go (TensorRT) | RT-DETR TensorRT GPU (~250–300 €) |

- **Placement optimal :** hauteur `2,6 m – 3,5 m`, inclinaison `30° – 45°` en plongée, connexion Ethernet câblée vers le switch PoE local (éviter le Wi-Fi pour les flux RTSP 24/7).
- **Déploiement en 1 commande :** `docker compose -f edge/docker-compose.edge.yml up -d --build`.
