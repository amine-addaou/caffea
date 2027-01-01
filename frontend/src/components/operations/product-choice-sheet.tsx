"use client";

import * as React from "react";
import { X } from "lucide-react";
import { useTranslations } from "next-intl";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import type { ProductData } from "@/lib/api";
import { unitPrice } from "@/lib/product-choices";

// The API accepts at most ten options per line.
const MAX_OPTIONS = 10;

export function ProductChoiceSheet({
  product,
  currency,
  onClose,
  onAdd,
}: {
  product: ProductData;
  currency: string;
  onClose: () => void;
  onAdd: (variant: string | null, options: string[]) => void;
}) {
  const t = useTranslations("operations.publicMenu");
  const [variant, setVariant] = React.useState<string | null>(product.variants[0]?.name ?? null);
  const [options, setOptions] = React.useState<string[]>([]);

  const priceTag = (delta: string) => {
    const amount = Number(delta);
    return amount === 0 ? "" : `${amount > 0 ? "+" : "-"}${Math.abs(amount).toFixed(2)}`;
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-obsidian/65 p-3 backdrop-blur-xs sm:items-center sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-label={product.name}
    >
      <Card className="max-h-[92vh] w-full max-w-md space-y-4 overflow-y-auto p-5 sm:p-6">
        <div className="flex items-center justify-between gap-2">
          <h3 className="font-editorial text-2xl font-semibold">{product.name}</h3>
          <Button variant="ghost" size="icon" onClick={onClose} aria-label={t("close")}>
            <X className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>

        {product.variants.length > 0 ? (
          <fieldset className="space-y-2">
            <legend className="text-sm font-semibold">{t("chooseSize")}</legend>
            {product.variants.map((v) => (
              <label
                key={v.name}
                className="flex min-h-11 cursor-pointer items-center gap-3 rounded-xl border border-border px-3 text-sm"
              >
                <input
                  type="radio"
                  name="variant"
                  checked={variant === v.name}
                  onChange={() => setVariant(v.name)}
                />
                <span className="flex-1">{v.name}</span>
                <span className="font-mono text-xs" dir="ltr">
                  {priceTag(v.price_delta)}
                </span>
              </label>
            ))}
          </fieldset>
        ) : null}

        {product.options.length > 0 ? (
          <fieldset className="space-y-2">
            <legend className="text-sm font-semibold">{t("chooseOptions")}</legend>
            {product.options.map((o) => (
              <label
                key={o.name}
                className="flex min-h-11 cursor-pointer items-center gap-3 rounded-xl border border-border px-3 text-sm"
              >
                <input
                  type="checkbox"
                  checked={options.includes(o.name)}
                  disabled={!options.includes(o.name) && options.length >= MAX_OPTIONS}
                  onChange={(e) =>
                    setOptions((prev) =>
                      e.target.checked ? [...prev, o.name] : prev.filter((n) => n !== o.name)
                    )
                  }
                />
                <span className="flex-1">{o.name}</span>
                <span className="font-mono text-xs" dir="ltr">
                  {priceTag(o.price_delta)}
                </span>
              </label>
            ))}
          </fieldset>
        ) : null}

        <Button
          variant="gold"
          size="lg"
          className="w-full justify-between"
          onClick={() => onAdd(variant, options)}
        >
          <span>{t("addToOrder")}</span>
          <span className="font-mono">
            {unitPrice(product, variant, options).toFixed(2)} {currency}
          </span>
        </Button>
      </Card>
    </div>
  );
}
