"use client";

import * as React from "react";
import Image from "next/image";
import { cn } from "@/lib/utils";

export type HeroChapterImage =
  | "/images/hero/chapter-1-cream.jpg"
  | "/images/hero/chapter-2-espresso.jpg"
  | "/images/hero/chapter-3-olive.jpg"
  | "/images/hero/chapter-4-lounge.jpg";

interface WorkspaceBackdropProps {
  children: React.ReactNode;
  className?: string;
}

/**
 * Warm hospitality ambient canvas for authenticated workspaces:
 * subtle golden-crema light orbs + soft paper-linen gradient, zero distraction.
 */
export function WorkspaceBackdrop({ children, className }: WorkspaceBackdropProps) {
  return (
    <div
      className={cn(
        "relative min-h-screen overflow-x-clip bg-linear-to-br from-[#FBF8F3] via-[#F7F1E8] to-[#F2E9DC] dark:from-[#120E0C] dark:via-[#17120F] dark:to-[#110D0B] text-foreground",
        className
      )}
    >
      {/* Subtle Light-Mode Luminous Café Photography Backdrop */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 z-0 opacity-[0.16] dark:hidden"
      >
        <Image
          src="/images/hero/chapter-1-cream.jpg"
          alt=""
          fill
          sizes="100vw"
          className="object-cover object-center animate-ken-burns"
        />
      </div>
      {/* Subtle Dark-Mode Espresso Lounge Photography Backdrop */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 z-0 hidden opacity-[0.14] dark:block"
      >
        <Image
          src="/images/hero/chapter-4-lounge.jpg"
          alt=""
          fill
          sizes="100vw"
          className="object-cover object-center animate-ken-burns"
        />
      </div>
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 z-0 bg-linear-to-br from-[#FBF8F3]/82 via-[#F7F1E8]/76 to-[#F2E9DC]/84 dark:from-[#120E0C]/85 dark:via-[#17120F]/82 dark:to-[#110D0B]/88"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none fixed -top-32 end-[-6rem] z-0 h-[28rem] w-[28rem] rounded-full bg-brass/16 blur-3xl animate-ambient-orb"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none fixed bottom-[-8rem] start-[-6rem] z-0 h-[26rem] w-[26rem] rounded-full bg-sage/10 blur-3xl animate-ambient-orb-reverse"
      />
      <div className="relative z-10">{children}</div>
    </div>
  );
}

interface WorkspacePhotoBannerProps {
  imageSrc: HeroChapterImage;
  eyebrow: React.ReactNode;
  title: React.ReactNode;
  subtitle?: React.ReactNode;
  actions?: React.ReactNode;
  badges?: React.ReactNode;
  className?: string;
}

/**
 * Animated cinematic photographic header banner shared across the client portal.
 */
export function WorkspacePhotoBanner({
  imageSrc,
  eyebrow,
  title,
  subtitle,
  actions,
  badges,
  className,
}: WorkspacePhotoBannerProps) {
  return (
    <section
      className={cn(
        "group relative overflow-hidden rounded-[26px] border border-brass/45 bg-[#190A05] text-cream shadow-[0_24px_60px_rgba(26,10,5,0.22)] animate-hero-enter",
        className
      )}
    >
      <Image
        src={imageSrc}
        alt=""
        fill
        priority
        sizes="1200px"
        aria-hidden="true"
        className="object-cover object-center opacity-45 transition-transform duration-1000 ease-out group-hover:scale-105 animate-ken-burns"
      />
      <div
        aria-hidden="true"
        className="absolute inset-0 bg-linear-to-r from-[#140703]/92 via-[#230E06]/78 to-[#140703]/72"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-20 end-10 h-60 w-60 rounded-full bg-brass/25 blur-3xl animate-ambient-orb"
      />
      <div
        aria-hidden="true"
        className="relative z-10 h-[2px] w-full bg-linear-to-r from-espresso via-brass-soft to-espresso animate-gold-beam"
      />

      <div className="relative z-10 flex flex-col gap-5 p-6 sm:p-8 lg:flex-row lg:items-center lg:justify-between">
        <div className="space-y-2 max-w-2xl">
          <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono uppercase tracking-[0.18em] text-brass-soft">
            {eyebrow}
          </div>
          <h1 className="font-editorial text-3xl sm:text-4xl font-semibold tracking-tight text-cream drop-shadow-xs">
            {title}
          </h1>
          {subtitle ? (
            <p className="text-xs sm:text-sm leading-relaxed text-cream/85">{subtitle}</p>
          ) : null}
          {badges ? <div className="flex flex-wrap items-center gap-2 pt-1.5">{badges}</div> : null}
        </div>

        {actions ? (
          <div className="flex flex-wrap items-center gap-2.5 shrink-0">{actions}</div>
        ) : null}
      </div>
    </section>
  );
}
