"use client";

import * as React from "react";
import { useLocale, useTranslations } from "next-intl";
import { usePathname, useRouter } from "@/i18n/navigation";
import { LOCALE_META, routing, type AppLocale } from "@/i18n/routing";
import { cn } from "@/lib/utils";

export function LocaleSwitcher({ className }: { className?: string }) {
  const activeLocale = useLocale() as AppLocale;
  const tx = useTranslations("ui");
  const pathname = usePathname();
  const router = useRouter();
  const [isPending, startTransition] = React.useTransition();

  const onSelect = (nextLocale: AppLocale) => {
    if (nextLocale === activeLocale) return;
    startTransition(() => {
      // Keep the query: it carries the table QR code on the customer menu.
      router.replace(`${pathname}${window.location.search}`, { locale: nextLocale });
    });
  };

  return (
    <div
      role="group"
      aria-label={tx("language")}
      className={cn(
        "inline-flex items-center rounded-full border border-current/20 bg-current/5 p-0.5 backdrop-blur-sm",
        className
      )}
    >
      {routing.locales.map((code) => {
        const isActive = code === activeLocale;
        return (
          <button
            key={code}
            type="button"
            disabled={isPending}
            onClick={() => onSelect(code)}
            title={LOCALE_META[code].nativeName}
            aria-pressed={isActive}
            className={cn(
              "rounded-full px-2.5 py-1 text-[11px] font-semibold tracking-wide transition-all cursor-pointer",
              isActive
                ? "bg-brass text-obsidian shadow-xs"
                : "text-current/75 hover:text-current"
            )}
          >
            {LOCALE_META[code].short}
          </button>
        );
      })}
    </div>
  );
}
