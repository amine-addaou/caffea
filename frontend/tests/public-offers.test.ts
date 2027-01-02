import { describe, expect, it } from "vitest";
import type { PublicLoyaltyLookupData, PublicOfferSummaryData } from "@/lib/api";
import { bestOffer, needsCounter } from "@/lib/public-offers";

const offer = (percent: number, extra: Partial<PublicOfferSummaryData> = {}) =>
  ({
    name: `Offer ${percent}`,
    promo_code: null,
    discount_percent: String(percent),
    target_segment: "all_opted_in",
    conditions_note: null,
    ...extra,
  }) as PublicOfferSummaryData;

const guest = { loyalty: null, identifier: "", joinLoyalty: false };
const member = (...segments: string[]) => ({
  ...guest,
  identifier: "0600000001",
  loyalty: { found: true, offer_segments: segments } as PublicLoyaltyLookupData,
});

describe("QR menu discount preview", () => {
  it("keeps the better offer when a smaller code is entered", () => {
    const offers = [offer(20), offer(10, { promo_code: "TEN" }), offer(30, { promo_code: "BIG" })];
    expect(bestOffer(offers, "", guest).percent).toBe(20);
    expect(bestOffer(offers, "ten", guest).percent).toBe(20);
    expect(bestOffer(offers, " big ", guest)).toEqual({ name: "Offer 30", percent: 30 });
  });

  it("gives the new customer offer only to someone joining with a real contact", () => {
    const offers = [offer(30, { target_segment: "new_customers" })];
    const unknown = { found: false } as PublicLoyaltyLookupData;
    const joining = { loyalty: unknown, identifier: "0600000001", joinLoyalty: true };
    expect(bestOffer(offers, "", guest).percent).toBe(0);
    expect(bestOffer(offers, "", { ...joining, joinLoyalty: false }).percent).toBe(0);
    expect(bestOffer(offers, "", { ...joining, identifier: "abc" }).percent).toBe(0);
    expect(bestOffer(offers, "", joining).percent).toBe(30);
    expect(bestOffer(offers, "", member()).percent).toBe(0);
  });

  it("trusts the server for returning customers, with or without a code", () => {
    const offers = [offer(25, { target_segment: "inactive_30d", promo_code: "BACK" })];
    expect(bestOffer(offers, "BACK", member()).percent).toBe(0);
    expect(bestOffer(offers, "BACK", member("inactive_30d")).percent).toBe(25);
  });

  it("never deducts an offer with a condition", () => {
    const conditional = offer(50, { conditions_note: "Pastries only", promo_code: "CAKE" });
    expect(needsCounter(conditional)).toBe(true);
    expect(bestOffer([conditional, offer(50, { conditions_note: "x" })], "CAKE", guest).percent).toBe(0);
    expect(needsCounter(offer(20, { conditions_note: "  " }))).toBe(false);
  });
});
