import type { PriceModifierInput, ProductData } from "@/lib/api";

/** Reads "Petit, Grand +6, Sans sucre -1" typed by the owner. */
export function parsePriceModifiers(text: string): PriceModifierInput[] {
  const seen = new Set<string>();
  return text
    .split(/[,،;\n]/)
    .map((part) => {
      const match = /^(.*?)(?:\s*([+-])\s*(\d+(?:\.\d{1,2})?))?$/.exec(part.trim());
      const amount = match?.[3] ? Number(match[3]) : 0;
      return {
        name: (match?.[1] ?? "").trim().slice(0, 80),
        price_delta: match?.[2] === "-" ? -amount : amount,
      };
    })
    .filter(({ name }) => {
      if (!name || seen.has(name)) return false;
      seen.add(name);
      return true;
    });
}

export function formatPriceModifiers(
  modifiers: Array<{ name: string; price_delta: string | number }>
): string {
  return modifiers
    .map(({ name, price_delta }) => {
      const delta = Number(price_delta);
      return delta === 0 ? name : `${name} ${delta > 0 ? "+" : "-"}${Math.abs(delta)}`;
    })
    .join(", ");
}

export interface CartLine {
  key: string;
  product: ProductData;
  variant: string | null;
  options: string[];
  quantity: number;
}

export const cartKey = (productId: string, variant: string | null, options: string[]) =>
  JSON.stringify([productId, variant, [...options].sort()]);

export const hasChoices = (p: ProductData) =>
  (p.variants?.length ?? 0) > 0 || (p.options?.length ?? 0) > 0;

/** Same rule as the server, which always recomputes the final price. */
export function unitPrice(p: ProductData, variant: string | null, options: string[]): number {
  const promo = p.promotion_price === null ? NaN : Number(p.promotion_price);
  const base = promo < Number(p.price) ? promo : Number(p.price);
  const delta = (list: ProductData["variants"] | undefined, name: string) =>
    Number(list?.find((m) => m.name === name)?.price_delta ?? 0);
  const extra = options.reduce((sum, name) => sum + delta(p.options, name), 0);
  return Math.max(0, base + (variant ? delta(p.variants, variant) : 0) + extra);
}
