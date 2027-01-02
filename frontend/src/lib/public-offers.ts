import type { PublicLoyaltyLookupData, PublicOfferSummaryData } from "@/lib/api";

const OPEN_SEGMENTS = new Set(["all_opted_in", "all"]);

export interface OfferCustomer {
  loyalty: PublicLoyaltyLookupData | null;
  identifier: string;
  joinLoyalty: boolean;
}

function segmentOf(offer: PublicOfferSummaryData): string {
  return (offer.target_segment || "all_opted_in").trim().toLowerCase();
}

function codeOf(offer: PublicOfferSummaryData): string {
  return (offer.promo_code ?? "").trim().toUpperCase();
}

export function offerPercent(offer: PublicOfferSummaryData): number {
  return Math.max(0, Math.min(100, Math.round(Number(offer.discount_percent ?? 0))));
}

export function isOpenToEveryone(offer: PublicOfferSummaryData): boolean {
  return OPEN_SEGMENTS.has(segmentOf(offer));
}

export function isNewCustomerOffer(offer: PublicOfferSummaryData): boolean {
  return segmentOf(offer) === "new_customers";
}

/** A written condition cannot be checked online, so the staff applies these offers. */
export function needsCounter(offer: PublicOfferSummaryData): boolean {
  return Boolean(offer.conditions_note?.trim());
}

function isReachable(identifier: string): boolean {
  return identifier.includes("@") || identifier.replace(/\D/g, "").length >= 6;
}

function isEligible(offer: PublicOfferSummaryData, customer: OfferCustomer): boolean {
  if (isOpenToEveryone(offer)) return true;
  const { loyalty, identifier, joinLoyalty } = customer;
  if (loyalty?.found) return (loyalty.offer_segments ?? []).includes(segmentOf(offer));
  // Someone joining with this order becomes a member with no visit yet.
  return (
    isNewCustomerOffer(offer) && loyalty !== null && joinLoyalty && isReachable(identifier)
  );
}

/** Preview of the server rule: the single best offer this customer can have. */
export function bestOffer(
  offers: PublicOfferSummaryData[],
  promoCode: string,
  customer: OfferCustomer
): { name: string | null; percent: number } {
  const entered = promoCode.trim().toUpperCase();
  let best: { name: string | null; percent: number } = { name: null, percent: 0 };
  for (const offer of offers) {
    const code = codeOf(offer);
    if (code && code !== entered) continue;
    if (needsCounter(offer) || !isEligible(offer, customer)) continue;
    const percent = offerPercent(offer);
    if (percent > best.percent) best = { name: offer.name, percent };
  }
  return best;
}
