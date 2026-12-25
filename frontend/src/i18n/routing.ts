import { defineRouting } from "next-intl/routing";

export const routing = defineRouting({
  locales: ["fr", "en", "ar", "ary"],
  defaultLocale: "fr",
  localePrefix: "always",
});

export type AppLocale = (typeof routing.locales)[number];

export const RTL_LOCALES: ReadonlySet<string> = new Set(["ar", "ary"]);

export function isRTL(locale: string): boolean {
  return RTL_LOCALES.has(locale);
}

export const LOCALE_META: Record<
  AppLocale,
  { short: string; nativeName: string; dir: "ltr" | "rtl" }
> = {
  fr: { short: "FR", nativeName: "Français", dir: "ltr" },
  en: { short: "EN", nativeName: "English", dir: "ltr" },
  ar: { short: "AR", nativeName: "العربية", dir: "rtl" },
  ary: { short: "دارجة", nativeName: "الدارجة المغربية", dir: "rtl" },
};
