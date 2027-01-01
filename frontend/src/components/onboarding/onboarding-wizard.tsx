"use client";

import * as React from "react";
import { useLocale, useTranslations } from "next-intl";
import { Check, ImagePlus, ShieldCheck, Sparkles } from "lucide-react";
import { Link, useRouter } from "@/i18n/navigation";
import { Badge } from "@/components/ui/badge";
import { BrandLogo } from "@/components/ui/brand-logo";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { LocaleSwitcher } from "@/components/ui/locale-switcher";
import { ThemeToggle } from "@/components/ui/theme-provider";
import {
  completeOnboarding,
  createOrganization,
  type EquipmentChoice,
  type EquipmentQuestionnairePayload,
} from "@/lib/api";
import { apiErrorText, labelText } from "@/lib/ui-text";
import type { AppLocale } from "@/i18n/routing";
import { cn } from "@/lib/utils";

const EQUIPMENT_KEYS: Array<{
  key: keyof EquipmentQuestionnairePayload;
  label: string;
}> = [
  { key: "pos_system", label: "posTill" },
  { key: "cameras", label: "camerasOptional" },
  { key: "barcode_scanner", label: "barcodeScanner" },
  { key: "receipt_printer", label: "receiptPrinter" },
  { key: "kitchen_display", label: "kitchenDisplayKds" },
  { key: "payment_terminal", label: "paymentTerminalTpe" },
  { key: "refrigerator_sensors", label: "refrigeratorSensors" },
  { key: "coffee_machines", label: "coffeeMachines" },
  { key: "network_equipment", label: "networkWiFi" },
];

const DEFAULT_EQUIPMENT: EquipmentQuestionnairePayload = {
  pos_system: "none",
  cameras: "none",
  barcode_scanner: "none",
  receipt_printer: "none",
  kitchen_display: "none",
  payment_terminal: "none",
  refrigerator_sensors: "none",
  coffee_machines: "none",
  network_equipment: "none",
};

export function OnboardingWizard() {
  const tx = useTranslations("ui");
  const t = useTranslations("onboarding");
  const tBrand = useTranslations("brand");
  const locale = useLocale() as AppLocale;
  const router = useRouter();

  const [step, setStep] = React.useState<1 | 2 | 3 | 4>(1);
  const [cafeName, setCafeName] = React.useState("");
  const [category, setCategory] = React.useState("specialty_cafe");
  const [city, setCity] = React.useState("Casablanca");
  const [country, setCountry] = React.useState("MA");
  const [currency, setCurrency] = React.useState("MAD");
  const [taxRate, setTaxRate] = React.useState("20");
  const [tableCapacity, setTableCapacity] = React.useState("16");
  const [branchName, setBranchName] = React.useState(tx("mainBranch"));
  const [address, setAddress] = React.useState("");
  const [cafeLogoUrl, setCafeLogoUrl] = React.useState<string | null>(null);
  const [openTime, setOpenTime] = React.useState("07:00");
  const [closeTime, setCloseTime] = React.useState("23:00");
  const [equipment, setEquipment] =
    React.useState<EquipmentQuestionnairePayload>(DEFAULT_EQUIPMENT);
  const [modules, setModules] = React.useState<Record<string, boolean>>({
    digital_menu: true,
    qr_ordering: true,
    tables: true,
    reservations: true,
    inventory: true,
    suppliers: true,
    employees: true,
    equipment_maintenance: true,
    analytics: true,
    ai_assistant: true,
    automation_engine: true,
    multi_branch: false,
    smart_vision: false,
  });

  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const setEquipmentChoice = (
    key: keyof EquipmentQuestionnairePayload,
    val: EquipmentChoice
  ) => {
    setEquipment((prev) => ({ ...prev, [key]: val }));
    if (key === "cameras") {
      setModules((prev) => ({ ...prev, smart_vision: val !== "none" }));
    }
  };

  const toggleModule = (key: string) => {
    if (key === "smart_vision" && equipment.cameras === "none") return;
    setModules((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const handleLogoUpload = (file: File | undefined) => {
    if (!file || !["image/png", "image/jpeg", "image/webp"].includes(file.type)) return;
    const img = new Image();
    const url = URL.createObjectURL(file);
    img.onload = () => {
      const maxDim = 280;
      const scale = Math.min(1, maxDim / Math.max(img.width, img.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(64, Math.round(img.width * scale));
      canvas.height = Math.max(64, Math.round(img.height * scale));
      const ctx = canvas.getContext("2d");
      if (ctx) {
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        setCafeLogoUrl(canvas.toDataURL("image/webp", 0.85));
      }
      URL.revokeObjectURL(url);
    };
    img.src = url;
  };

  const handleFinish = async () => {
    setError(null);
    setLoading(true);
    const defaultHours = {
      mon: { open: openTime, close: closeTime, closed: false },
      tue: { open: openTime, close: closeTime, closed: false },
      wed: { open: openTime, close: closeTime, closed: false },
      thu: { open: openTime, close: closeTime, closed: false },
      fri: { open: openTime, close: closeTime, closed: false },
      sat: { open: openTime, close: closeTime, closed: false },
      sun: { open: openTime, close: closeTime, closed: false },
    };
    try {
      await createOrganization({
        name: cafeName.trim() || tx("myCafe"),
        business_category: category,
        country,
        city,
        address: address.trim() || undefined,
        currency,
        timezone: "Africa/Casablanca",
        reporting_language: locale,
        tax_rate_percent: Number(taxRate) || 0,
        table_capacity: Number(tableCapacity) || 0,
        first_branch_name: branchName.trim() || tx("mainBranch"),
        opening_hours: defaultHours,
        logo_data_url: cafeLogoUrl,
      });
      await completeOnboarding({
        equipment,
        opening_hours: defaultHours,
        desired_modules: {
          ...modules,
          smart_vision: equipment.cameras !== "none" && Boolean(modules.smart_vision),
          pos_connector: equipment.pos_system !== "none",
        },
      });
      router.push("/dashboard");
    } catch (err) {
      setError(
        apiErrorText(err, tx, tx("pleaseSignInFirstBeforeCompleting"))
      );
    } finally {
      setLoading(false);
    }
  };

  const stepLabels = [
    t("steps.profile"),
    t("steps.branch"),
    t("steps.equipment"),
    t("steps.launch"),
  ];

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="border-b border-border bg-card/80 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-5xl items-center justify-between px-5">
          <Link href="/">
            <BrandLogo size="sm" title={tBrand("name")} />
          </Link>
          <div className="flex items-center gap-2">
            <LocaleSwitcher />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-4xl px-5 py-10 space-y-8">
        <div className="space-y-3">
          <Badge variant="brass">{t("eyebrow")}</Badge>
          <h1 className="font-editorial text-4xl sm:text-5xl font-semibold">
            {t("title")}
          </h1>
          <p className="text-sm text-muted-foreground max-w-2xl">{t("subtitle")}</p>
        </div>

        {/* Stepper */}
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {stepLabels.map((label, idx) => {
            const num = (idx + 1) as 1 | 2 | 3 | 4;
            const active = step === num;
            const done = step > num;
            return (
              <button
                key={label}
                type="button"
                onClick={() => setStep(num)}
                className={cn(
                  "rounded-xl border px-3 py-2.5 text-start text-xs font-semibold transition-colors cursor-pointer",
                  active
                    ? "border-brass bg-brass/12 text-foreground"
                    : done
                      ? "border-sage/35 bg-sage/10 text-sage"
                      : "border-border bg-card text-muted-foreground"
                )}
              >
                {label}
              </button>
            );
          })}
        </div>

        {error ? (
          <div
            role="alert"
            className="rounded-xl border border-terracotta/40 bg-terracotta/10 px-4 py-3 text-sm text-terracotta"
          >
            {error}
          </div>
        ) : null}

        <Card>
          <CardHeader>
            <CardTitle>{stepLabels[step - 1]}</CardTitle>
            <CardDescription>{t("subtitle")}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            {step === 1 ? (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center gap-4 rounded-2xl border border-brass/35 bg-muted/30 p-4">
                  {cafeLogoUrl ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={cafeLogoUrl}
                      alt={tx("cafeLogo")}
                      className="h-14 w-14 rounded-xl border border-border object-cover"
                    />
                  ) : (
                    <span className="inline-flex h-14 w-14 items-center justify-center rounded-xl border border-dashed border-brass/60 text-muted-foreground">
                      <ImagePlus className="h-5 w-5" />
                    </span>
                  )}
                  <div className="flex-1 min-w-[180px]">
                    <p className="text-xs font-semibold text-foreground">{tx("cafeLogoOptional")}</p>
                    <p className="text-[11px] text-muted-foreground">
                      {tx("shownOnYourCustomerQrMenu")}
                    </p>
                  </div>
                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full bg-brass px-4 py-2 text-xs font-semibold text-obsidian hover:bg-brass-soft">
                    <ImagePlus className="h-3.5 w-3.5" />
                    <span>{cafeLogoUrl ? tx("change") : tx("chooseALogo")}</span>
                    <input
                      type="file"
                      accept="image/png,image/jpeg,image/webp"
                      className="hidden"
                      onChange={(e) => handleLogoUpload(e.target.files?.[0])}
                    />
                  </label>
                </div>

                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <Input
                    label={t("cafeName")}
                    required
                    value={cafeName}
                    onChange={(e) => setCafeName(e.target.value)}
                    placeholder="Atelier Espresso — Anfa"
                  />
                  <Input
                    label={t("category")}
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                  />
                  <Input
                    label={t("city")}
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                  />
                  <Input
                    label={t("currency")}
                    maxLength={3}
                    value={currency}
                    onChange={(e) => setCurrency(e.target.value.toUpperCase())}
                  />
                  <Input
                    label={tx("usualOpeningTime")}
                    type="time"
                    value={openTime}
                    onChange={(e) => setOpenTime(e.target.value)}
                  />
                  <Input
                    label={tx("usualClosingTime")}
                    type="time"
                    value={closeTime}
                    onChange={(e) => setCloseTime(e.target.value)}
                  />
                  <Input
                    label={t("taxRate")}
                    type="number"
                    value={taxRate}
                    onChange={(e) => setTaxRate(e.target.value)}
                  />
                  <Input
                    label={t("tableCapacity")}
                    type="number"
                    value={tableCapacity}
                    onChange={(e) => setTableCapacity(e.target.value)}
                  />
                </div>
              </div>
            ) : null}

            {step === 2 ? (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <Input
                  label={t("branchName")}
                  value={branchName}
                  onChange={(e) => setBranchName(e.target.value)}
                />
                <Input
                  label={t("address")}
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  placeholder="Boulevard d'Anfa, Casablanca"
                />
                <Input
                  label={tx("countryIso")}
                  maxLength={2}
                  value={country}
                  onChange={(e) => setCountry(e.target.value.toUpperCase())}
                />
              </div>
            ) : null}

            {step === 3 ? (
              <div className="space-y-6">
                <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2">
                  {EQUIPMENT_KEYS.map((item) => (
                    <div
                      key={item.key}
                      className="rounded-xl border border-border bg-background p-4 space-y-2.5"
                    >
                      <p className="text-sm font-semibold text-foreground">{labelText(tx, item.label)}</p>
                      <div className="flex flex-wrap gap-1.5">
                        {(
                          [
                            { value: "none", label: t("equipmentNone") },
                            { value: "basic", label: t("equipmentBasic") },
                            { value: "connected", label: t("equipmentConnected") },
                          ] as const
                        ).map((opt) => {
                          const selected = equipment[item.key] === opt.value;
                          return (
                            <button
                              key={opt.value}
                              type="button"
                              onClick={() => setEquipmentChoice(item.key, opt.value)}
                              className={cn(
                                "rounded-full px-3 py-1 text-xs font-medium transition-colors cursor-pointer",
                                selected
                                  ? "bg-primary text-primary-foreground"
                                  : "border border-border bg-card text-muted-foreground hover:text-foreground"
                              )}
                            >
                              {opt.label}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>

                <div className="rounded-xl border border-brass/30 bg-brass/5 p-4 space-y-3">
                  <div>
                    <p className="text-sm font-semibold text-foreground">
                      {tx("n247ModulesAutomationsThatFit")}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {tx("turnOnOnlyWhatYourCafe")}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {(
                      [
                        { key: "digital_menu", label: tx("digitalMenu") },
                        { key: "qr_ordering", label: tx("qrOrders") },
                        { key: "tables", label: tx("floorPlanTables") },
                        { key: "reservations", label: tx("bookings") },
                        { key: "inventory", label: tx("stockSuppliers") },
                        { key: "employees", label: tx("teamAudit") },
                        { key: "equipment_maintenance", label: tx("equipmentMaintenance") },
                        { key: "ai_assistant", label: tx("n247AiAdvisor") },
                        { key: "automation_engine", label: tx("n247Automations") },
                        { key: "multi_branch", label: tx("severalBranches") },
                        {
                          key: "smart_vision",
                          label:
                            equipment.cameras !== "none"
                              ? tx("smartVisionCamerasOptInCndp")
                              : tx("smartVisionNeedsCameras"),
                        },
                      ] as const
                    ).map((m) => {
                      const disabled =
                        m.key === "smart_vision" && equipment.cameras === "none";
                      const active = !disabled && Boolean(modules[m.key]);
                      return (
                        <button
                          key={m.key}
                          type="button"
                          disabled={disabled}
                          onClick={() => toggleModule(m.key)}
                          className={cn(
                            "inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition-all",
                            disabled
                              ? "border border-border bg-muted/40 text-muted-foreground/50 cursor-not-allowed"
                              : active
                                ? "border border-brass bg-brass/20 text-foreground cursor-pointer"
                                : "border border-border bg-card text-muted-foreground hover:text-foreground cursor-pointer"
                          )}
                        >
                          {active ? (
                            <Check className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                          ) : null}
                          <span>{m.label}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>
            ) : null}

            {step === 4 ? (
              <div className="space-y-4">
                <div className="rounded-xl border border-sage/35 bg-sage/10 p-4 flex items-start gap-3">
                  <ShieldCheck className="h-5 w-5 text-sage shrink-0 mt-0.5" aria-hidden="true" />
                  <div className="text-sm space-y-1">
                    <p className="font-semibold text-foreground">
                      {cafeName || tx("myCafe")} · {branchName} ({currency})
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {tx("privateIsolatedSpaceTeamRolesAnd")}
                    </p>
                  </div>
                </div>

                <div className="flex flex-wrap gap-2">
                  {[
                    modules.digital_menu ? tx("digitalMenu") : null,
                    modules.qr_ordering ? tx("qrOrders") : null,
                    modules.tables ? tx("floorPlan") : null,
                    modules.reservations ? tx("bookings") : null,
                    modules.inventory ? tx("stockSuppliers") : null,
                    modules.employees ? tx("teamAudit") : null,
                    modules.ai_assistant ? tx("n247AiAdvisor") : null,
                    modules.automation_engine ? tx("n247Automations") : null,
                    equipment.pos_system !== "none" ? tx("posConnector") : null,
                    equipment.cameras !== "none" && modules.smart_vision
                      ? tx("smartVision247OptIn")
                      : tx("noCameraModeNoHardwareNeeded"),
                  ]
                    .filter((x): x is string => x !== null)
                    .map((mod) => (
                      <span
                        key={mod}
                        className="inline-flex items-center gap-1.5 rounded-full border border-brass/35 bg-brass/10 px-3 py-1 text-xs font-medium"
                      >
                        <Check className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                        {mod}
                      </span>
                    ))}
                </div>
              </div>
            ) : null}

            <div className="flex items-center justify-between pt-4 border-t border-border">
              <Button
                variant="secondary"
                disabled={step === 1 || loading}
                onClick={() => setStep((s) => Math.max(1, s - 1) as 1 | 2 | 3 | 4)}
              >
                {t("back")}
              </Button>
              {step < 4 ? (
                <Button
                  variant="primary"
                  onClick={() => setStep((s) => Math.min(4, s + 1) as 1 | 2 | 3 | 4)}
                >
                  {t("next")}
                </Button>
              ) : (
                <Button variant="gold" disabled={loading} onClick={handleFinish}>
                  <Sparkles className="h-4 w-4" aria-hidden="true" />
                  <span>{t("finish")}</span>
                </Button>
              )}
            </div>
          </CardContent>
        </Card>
      </main>
    </div>
  );
}
