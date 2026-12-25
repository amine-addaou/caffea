"use client";

import * as React from "react";
import { useTranslations } from "next-intl";
import { AlertTriangle, CheckCircle2, Loader2 } from "lucide-react";
import { Link } from "@/i18n/navigation";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { LocaleSwitcher } from "@/components/ui/locale-switcher";
import { ThemeToggle } from "@/components/ui/theme-provider";
import { cn } from "@/lib/utils";

const SWATCHES = [
  { name: "Oat Cream", hex: "#F3ECE1", className: "bg-cream text-obsidian border border-obsidian/15" },
  { name: "Mahogany Espresso", hex: "#4A190C", className: "bg-espresso text-cream" },
  { name: "Botanical Olive", hex: "#22311E", className: "bg-olive text-cream" },
  { name: "Burnished Brass", hex: "#C8924C", className: "bg-brass text-obsidian" },
  { name: "Porcelain", hex: "#FAF7F2", className: "bg-[#FAF7F2] text-obsidian border border-obsidian/15" },
  { name: "Roasted Obsidian", hex: "#110E0C", className: "bg-obsidian text-cream" },
  { name: "Sage Positive", hex: "#2D6F4E", className: "bg-sage text-white" },
  { name: "Terracotta Alert", hex: "#B93E2F", className: "bg-terracotta text-white" },
] as const;

export function DesignSystemGallery() {
  const t = useTranslations("designSystem");

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="sticky top-0 z-30 border-b border-border bg-card/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-5 sm:px-8">
          <div className="flex items-center gap-3">
            <Link
              href="/"
              className={cn(buttonVariants({ variant: "ghost", size: "sm" }))}
            >
              {t("backHome")}
            </Link>
            <Link
              href="/dashboard"
              className={cn(buttonVariants({ variant: "primary", size: "sm" }))}
            >
              {t("openDashboard")}
            </Link>
          </div>
          <div className="flex items-center gap-2.5">
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-12 px-5 py-12 sm:px-8">
        <section className="max-w-3xl space-y-4">
          <Badge variant="brass">{t("eyebrow")}</Badge>
          <h1 className="font-editorial text-4xl sm:text-6xl font-semibold tracking-tight">
            {t("title")}
          </h1>
          <p className="text-base text-muted-foreground leading-relaxed">
            {t("subtitle")}
          </p>
        </section>

        {/* Palette */}
        <section className="space-y-4">
          <h2 className="text-lg font-semibold tracking-tight">{t("sections.palette")}</h2>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            {SWATCHES.map((swatch) => (
              <div
                key={swatch.name}
                className={cn(
                  "flex h-28 flex-col justify-between rounded-2xl p-4 shadow-xs",
                  swatch.className
                )}
              >
                <span className="text-xs font-semibold tracking-wide">
                  {swatch.name}
                </span>
                <span className="font-mono text-xs opacity-80">{swatch.hex}</span>
              </div>
            ))}
          </div>
        </section>

        {/* Typography */}
        <section className="space-y-4">
          <h2 className="text-lg font-semibold tracking-tight">{t("sections.typography")}</h2>
          <Card>
            <CardContent className="grid grid-cols-1 gap-6 pt-6 md:grid-cols-2">
              <div className="space-y-3">
                <p className="text-xs font-mono uppercase tracking-widest text-muted-foreground">
                  Display Serif · Cormorant Garamond
                </p>
                <p className="font-editorial text-4xl font-semibold leading-tight">
                  Craft Meets Intelligence.
                </p>
                <p className="text-sm text-muted-foreground">
                  Plus Jakarta Sans — clean hospitality UI copy built for rapid operational clarity.
                </p>
              </div>
              <div className="space-y-3" dir="rtl">
                <p className="text-xs font-mono uppercase tracking-widest text-muted-foreground" dir="ltr">
                  Arabic & Darija · IBM Plex Sans Arabic (RTL)
                </p>
                <p className="text-3xl font-semibold leading-snug">
                  القهوة ديالك، بالذكاء الاصطناعي.
                </p>
                <p className="font-mono text-sm text-primary tabular-nums-clean" dir="ltr">
                  14,820.00 MAD · +18.4% · 286 Orders
                </p>
              </div>
            </CardContent>
          </Card>
        </section>

        {/* Components */}
        <section className="space-y-4">
          <h2 className="text-lg font-semibold tracking-tight">{t("sections.components")}</h2>
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Buttons & Badges</CardTitle>
                <CardDescription>Accessible focus rings, tactile elevation, logical icons</CardDescription>
              </CardHeader>
              <CardContent className="space-y-5">
                <div className="flex flex-wrap gap-2.5">
                  <Button variant="primary">Primary Action</Button>
                  <Button variant="gold">Gold Highlight</Button>
                  <Button variant="editorialSolid">Editorial Solid</Button>
                  <Button variant="editorial">Editorial Outline</Button>
                  <Button variant="secondary">Secondary</Button>
                  <Button variant="destructive">Remove Employee</Button>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Badge variant="default">Default</Badge>
                  <Badge variant="brass">AI Draft</Badge>
                  <Badge variant="sage">Actual Verified</Badge>
                  <Badge variant="terracotta">Low Stock</Badge>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Form Controls</CardTitle>
                <CardDescription>RTL-ready logical alignment and explicit labels</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <Input
                  label="Café name"
                  placeholder="Atelier Espresso — Casablanca"
                  hint="Visible on digital menus and customer QR receipts."
                />
                <Input
                  label="Default currency"
                  defaultValue="MAD"
                  hint="Stored with NUMERIC(12,2) precision in PostgreSQL."
                />
              </CardContent>
            </Card>
          </div>
        </section>

        {/* System States */}
        <section className="space-y-4">
          <h2 className="text-lg font-semibold tracking-tight">{t("sections.states")}</h2>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <Card className="p-6 text-center space-y-2">
              <CheckCircle2 className="mx-auto h-7 w-7 text-sage" aria-hidden="true" />
              <h3 className="text-sm font-semibold">{t("states.emptyTitle")}</h3>
              <p className="text-xs text-muted-foreground">{t("states.emptyBody")}</p>
            </Card>

            <Card className="p-6 text-center space-y-2">
              <Loader2 className="mx-auto h-7 w-7 animate-spin text-brass" aria-hidden="true" />
              <h3 className="text-sm font-semibold">{t("states.loadingTitle")}</h3>
              <p className="text-xs text-muted-foreground">{t("states.loadingBody")}</p>
            </Card>

            <Card className="p-6 text-center space-y-3 border-terracotta/35">
              <AlertTriangle className="mx-auto h-7 w-7 text-terracotta" aria-hidden="true" />
              <h3 className="text-sm font-semibold">{t("states.errorTitle")}</h3>
              <p className="text-xs text-muted-foreground">{t("states.errorBody")}</p>
              <Button size="sm" variant="secondary">
                {t("states.retry")}
              </Button>
            </Card>
          </div>
        </section>
      </main>
    </div>
  );
}
