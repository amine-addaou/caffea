import { ApiClientError } from "@/lib/api";

/** The part of a `useTranslations("ui")` translator these helpers need. */
export interface UiTranslator {
  (key: string, values?: Record<string, string>): string;
  has: (key: string) => boolean;
}

const ERROR_KEYS: Record<string, string> = {
  pos_import_too_many_tickets: "posImportTooManyTickets",
  invalid_promo_code: "invalidPromoCodeErr",
  offer_segment_ineligible: "offerSegmentIneligibleErr",
  offer_needs_counter: "offerNeedsCounterErr",
  invalid_telegram_chat_id: "invalidTelegramChatIdErr",
  invalid_telegram_username: "invalidTelegramUsernameErr",
  table_qr_required: "scanTheQrCodeOnYour",
  order_too_large: "thisOrderIsTooLargePlease",
  insufficient_stock: "oneProductDoesNotHaveEnough",
  invalid_order_transition: "thisOrderCannotMoveToThat",
  invalid_payment_transition: "thisPaymentCannotBeChangedThat",
  reservation_in_past: "chooseATimeInTheFuture",
  reservation_outside_hours: "theCafeIsClosedAtThat",
  table_too_small: "thisTableIsTooSmallFor",
  table_already_reserved: "thisTableIsAlreadyBookedAt",
  reservation_full: "theCafeIsFullAtThat",
  table_not_found: "tableNotFound",
  receipt_exceeds_order: "theReceivedQuantityIsMoreThan",
  pos_price_missing: "oneLineHasNoPrice",
  shift_overlap: "thisEmployeeAlreadyHasAShift",
  already_clocked_out: "clockOutIsAlreadyRecorded",
  permission_denied: "youDoNotHavePermissionTo",
  rate_limit_exceeded: "tooManyRequestsWaitALittle",
  validation_error: "checkTheInformationYouEntered",
};

/** Translate a server error by its stable code, then fall back to the server text. */
export function apiErrorText(err: unknown, tx: UiTranslator, fallback: string): string {
  if (!(err instanceof ApiClientError)) return fallback;
  const key = ERROR_KEYS[err.code];
  if (key) return tx(key);
  if (err.status >= 500) return tx("serviceIsNotAvailableRightNow");
  return err.detail;
}

/** Constant tables store message keys next to brand names, which stay as they are. */
export function labelText(tx: UiTranslator, value: string): string {
  return tx.has(value) ? tx(value) : value;
}

// These values are saved and compared as they are; only what people see is translated.
const PRESET_KEYS: Record<string, string> = {
  Serveur: "waiter",
  Barista: "barista",
  Caissier: "cashier",
  "Chef de rang": "headWaiter",
  Manager: "manager",
  Cuisinier: "cook",
  "Salle Principale": "mainRoom",
  Terrasse: "terrace",
  Comptoir: "counter3",
  "Salon VIP": "vipLounge",
  Cuisine: "kitchen",
  Étage: "upstairsZone",
};

export function presetText(tx: UiTranslator, value: string): string {
  const key = PRESET_KEYS[value];
  return key ? tx(key) : value;
}

/** The server sends this status in French; rebuild it in the customer's language. */
export function cafeStatusText(
  tx: UiTranslator,
  label: string,
  isOpen: boolean | undefined
): string {
  const time = label.match(/\d{2}:\d{2}/)?.[0];
  if (!time) return tx("closedToday");
  return tx(isOpen ? "openClosesAt" : "closedOpensAt", { v0: time });
}

/**
 * Some server sentences are written in one language only. Each pattern maps one
 * of them to a translated message; anything unknown is shown as the server sent it.
 */
const SERVER_SENTENCES: ReadonlyArray<readonly [RegExp, string]> = [
  [/^Commande (\S+) \((\w+)\) en attente depuis (\d+) min — Serveur : (.+)\.$/, "srvOrderWaiting"],
  [/^Retard livraison — Table (.+)$/, "srvTableLate"],
  [/^Stock critique — (.+)$/, "srvStockCritical"],
  [/^Stock bas — (.+)$/, "srvStockLow"],
  [/^Il reste (\S+) (\S+) \(~(\S+) paquets\) pour un seuil min de (\S+) \S+\.$/, "srvStockLeft"],
  [/^Reste estimé : (\S+) (\S+) \(~(\S+) paquets\), consommé aujourd'hui : (\S+) \S+\.$/, "srvStockUsed"],
  [/^Pointage en attente — (.+)$/, "srvClockInMissing"],
  [/^Shift (.+) prévu à (\S+) \(\+(\d+) min sans pointage\)\.$/, "srvShiftLate"],
  [/^Comptoir sans personnel en direct$/, "srvCounterEmpty"],
  [/^(\d+) client\(s\) détecté\(s\) au comptoir sans personnel visible au poste\.$/, "srvCounterClients"],
  [/^(\d+) boisson\(s\) prête\(s\) au comptoir$/, "srvDrinksReady"],
  [/^Boissons\/tasses repérées sur la zone retrait comptoir — prêtes à servir\.$/, "srvDrinksSeen"],
  [/^(\d+) table\(s\) en attente de service$/, "srvTablesWaiting"],
  [/^Clients installés en salle sans boisson détectée sur la table — envoyer un serveur prendre la commande\.$/, "srvSendWaiter"],
  [/^(\d+) table\(s\) à débarrasser$/, "srvTablesToClear"],
  [/^Tasses ou bouteilles détectées sans client à proximité — table libre à nettoyer\.$/, "srvCupsLeft"],
  [/^Auto-calibration IA Caméra recommandée$/, "srvCalibrationAdvised"],
  [/^Écart de (\S+) % détecté entre l'IA Caméra \((\d+)\) et le POS \((\d+) commandes\)\. .*$/, "srvCalibrationGap"],
  [/^Écart de (\S+) % observé entre les passages salle \((\d+)\) et les tickets caisse \((\d+)\)\. .*$/, "srvCalDrift"],
  [/^IA Caméra alignée à (\d+) % avec votre POS et vos stocks \(facteur x(\S+)\)\. .*$/, "srvCalibrationOk"],
  [/^Suivi salle aligné à (\d+) % avec votre caisse et votre stock \(facteur x(\S+)\)\.$/, "srvCalAligned"],
  [/^Suivi prêt — la synchronisation automatique démarrera .*$/, "srvCalReady"],
  [/^Suivi actif \((\d+) commande\(s\), (\d+) passage\(s\) caméra\)\. .*$/, "srvCalActive"],
  [/^(\d+) passages caméra détectés aujourd'hui\. .*$/, "srvCalibrationNoPos"],
  [/^En attente des premières détections caméras .*$/, "srvCalibrationWaiting"],
  [/^Découvrez notre (.+) à -15 % cette semaine !$/, "srvPromo15"],
  [/^Offre découverte : -10 % sur (.+)$/, "srvPromo10"],
  [/^Clients très réguliers à panier élevé venus ces 30 derniers jours\.$/, "srvRfmChampions"],
  [/^Offrir une avant-première ou un espresso signature offert\.$/, "srvRfmChampionsDo"],
  [/^Clients fidèles \(3\+ visites\) qui maintiennent la fréquentation\.$/, "srvRfmLoyal"],
  [/^Proposer une offre duo ou bonus points fidélité x2\.$/, "srvRfmLoyalDo"],
  [/^Premières visites récentes \(1 à 2 passages\) à fidéliser\.$/, "srvRfmNew"],
  [/^Envoyer une remise de bienvenue -10 % sur la prochaine commande\.$/, "srvRfmNewDo"],
  [/^Clients déjà venus mais absents depuis plus de 30 jours\.$/, "srvRfmRisk"],
  [/^Lancer une campagne de retour avec code promo -15 %\.$/, "srvRfmRiskDo"],
  [/^Anciens clients sans visite récente\.$/, "srvRfmGone"],
  [/^Campagne douce « On vous a manqué » réservée aux opt-in\.$/, "srvRfmGoneDo"],
  [/^Sales revenue, tax, procurement POs, waste, and maintenance costs are actual recorded ledger sums; only paid orders count as sales\.$/, "srvFinActual"],
  [/^Estimated operating margin = .*$/, "srvFinMargin"],
  [/^Payroll, rent, utilities, and recipe-level COGS are excluded .*$/, "srvFinExcluded"],
  [/^Manual B2B Invoice \/ Bank Transfer \(RIB\)$/, "srvPayManual"],
  [/^Always available fallback for pilot cafés and annual B2B hospitality contracts\.$/, "srvPayManualNote"],
  [/^Requires .*(?:credentials|secrets)\.$/, "srvPayNeedsSetup"],
  [/^Morocco & International$/, "srvRegionBoth"],
  [/^Morocco \(Local Cards\)$/, "srvRegionLocal"],
  [/^Morocco \(Local & International Cards\)$/, "srvRegionLocalIntl"],
  [/^International$/, "srvRegionIntl"],
];

export function serverText(tx: UiTranslator, text: string): string {
  for (const [pattern, key] of SERVER_SENTENCES) {
    const match = pattern.exec(text);
    if (match) {
      return tx(key, Object.fromEntries(match.slice(1).map((value, i) => [`v${i}`, value ?? ""])));
    }
  }
  return text;
}
