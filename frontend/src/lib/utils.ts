import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

export function formatCurrency(
  amount: number,
  locale: string,
  currency: string = "MAD"
): string {
  const intlLocale = locale === "ary" ? "ar-MA" : locale === "ar" ? "ar-MA" : locale;
  return new Intl.NumberFormat(intlLocale, {
    style: "currency",
    currency,
    maximumFractionDigits: 2,
  }).format(amount);
}
