import { describe, expect, it } from "vitest";
import type { ProductData } from "@/lib/api";
import {
  cartKey,
  formatPriceModifiers,
  parsePriceModifiers,
  unitPrice,
} from "@/lib/product-choices";

const latte = {
  price: "30.00",
  promotion_price: "25.00",
  variants: [
    { name: "Petit", price_delta: "0.00" },
    { name: "Grand", price_delta: "6.00" },
  ],
  options: [{ name: "Vanille", price_delta: "5.00" }],
} as ProductData;

describe("product sizes and extras", () => {
  it("reads what the owner types, in Latin or Arabic punctuation", () => {
    expect(parsePriceModifiers("Petit, Grand +6, Sans sucre -1.50, , Grand +9")).toEqual([
      { name: "Petit", price_delta: 0 },
      { name: "Grand", price_delta: 6 },
      { name: "Sans sucre", price_delta: -1.5 },
    ]);
    expect(parsePriceModifiers("صغير، كبير +6")).toHaveLength(2);
    expect(parsePriceModifiers("")).toEqual([]);
  });

  it("survives an edit without changing prices", () => {
    const text = formatPriceModifiers(latte.variants);
    expect(text).toBe("Petit, Grand +6");
    expect(parsePriceModifiers(text)[1]).toEqual({ name: "Grand", price_delta: 6 });
    expect(parsePriceModifiers("Demi-écrémé +2")).toEqual([
      { name: "Demi-écrémé", price_delta: 2 },
    ]);
  });

  it("prices a line like the server does", () => {
    expect(unitPrice(latte, null, [])).toBe(25);
    expect(unitPrice(latte, "Grand", ["Vanille"])).toBe(36);
    expect(unitPrice({ ...latte, promotion_price: null }, "Petit", [])).toBe(30);
    expect(unitPrice({ ...latte, promotion_price: "40.00" }, "Petit", [])).toBe(30);
  });

  it("keeps one basket line per combination, whatever the click order", () => {
    expect(cartKey("1", "Grand", ["a", "b"])).toBe(cartKey("1", "Grand", ["b", "a"]));
    expect(cartKey("1", "Grand", [])).not.toBe(cartKey("1", "Petit", []));
  });
});
