"use client";

import * as React from "react";
import Image from "next/image";
import { cn } from "@/lib/utils";

interface BrandLogoProps {
  size?: "sm" | "md" | "lg";
  title?: string;
  subtitle?: string;
  showWordmark?: boolean;
  onDark?: boolean;
  className?: string;
}

const SIZE_MAP = {
  sm: { box: "h-9 w-9", px: 36, title: "text-xs tracking-[0.18em]" },
  md: { box: "h-11 w-11", px: 44, title: "text-sm tracking-[0.18em]" },
  lg: { box: "h-14 w-14", px: 56, title: "text-base tracking-[0.18em]" },
} as const;

export function BrandLogo({
  size = "md",
  title,
  subtitle,
  showWordmark = true,
  onDark = false,
  className,
}: BrandLogoProps) {
  const cfg = SIZE_MAP[size];
  return (
    <span className={cn("group inline-flex items-center gap-3 select-none", className)}>
      <span
        className={cn(
          "relative inline-flex shrink-0 overflow-hidden rounded-full border border-brass/50 bg-[#240B05] shadow-[0_6px_20px_rgba(24,10,5,0.4)] transition-all duration-300 ease-[cubic-bezier(0.34,1.56,0.64,1)] group-hover:scale-105 group-hover:border-brass group-hover:shadow-[0_10px_28px_rgba(200,146,76,0.45)]",
          cfg.box
        )}
      >
        <Image
          src="/images/brand-logo.jpg"
          alt={title ?? "AI CAFÉ INTELLIGENCE"}
          width={cfg.px}
          height={cfg.px}
          priority
          className="h-full w-full scale-[1.34] object-cover"
        />
        <span
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 -translate-x-full bg-linear-to-r from-transparent via-white/35 to-transparent transition-transform duration-700 group-hover:translate-x-full"
        />
      </span>
      {showWordmark && title ? (
        <span className="flex flex-col text-start">
          <span
            className={cn(
              "font-semibold uppercase leading-tight transition-colors",
              cfg.title,
              onDark ? "text-cream" : "text-foreground"
            )}
          >
            {title}
          </span>
          {subtitle ? (
            <span
              className={cn(
                "text-[11px] font-normal tracking-normal",
                onDark ? "text-cream/70" : "text-muted-foreground"
              )}
            >
              {subtitle}
            </span>
          ) : null}
        </span>
      ) : null}
    </span>
  );
}
