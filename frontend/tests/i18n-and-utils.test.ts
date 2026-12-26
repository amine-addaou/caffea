import { describe, expect, it } from "vitest";
import { isRTL, LOCALE_META, routing } from "@/i18n/routing";
import {
  buildInputFromProfile,
  calculateCafeSimulation,
  formatSimulatorMoney,
} from "@/lib/cafe-simulator";
import { cn, formatCurrency } from "@/lib/utils";
import fr from "../messages/fr.json";
import en from "../messages/en.json";
import ar from "../messages/ar.json";
import ary from "../messages/ary.json";

describe("Multilingual routing & RTL rules", () => {
  it("supports all 4 mandatory locales with fr default", () => {
    expect(routing.locales).toEqual(["fr", "en", "ar", "ary"]);
    expect(routing.defaultLocale).toBe("fr");
  });

  it("identifies Arabic and Moroccan Darija as RTL and FR/EN as LTR", () => {
    expect(isRTL("fr")).toBe(false);
    expect(isRTL("en")).toBe(false);
    expect(isRTL("ar")).toBe(true);
    expect(isRTL("ary")).toBe(true);
    expect(LOCALE_META.ary.dir).toBe("rtl");
  });

  it("keeps top-level and critical nested message keys aligned across all 4 dictionaries", () => {
    const baseKeys = Object.keys(fr).sort();
    expect(Object.keys(en).sort()).toEqual(baseKeys);
    expect(Object.keys(ar).sort()).toEqual(baseKeys);
    expect(Object.keys(ary).sort()).toEqual(baseKeys);

    const collectPaths = (obj: unknown, prefix = ""): string[] => {
      if (!obj || typeof obj !== "object" || Array.isArray(obj)) return [prefix];
      return Object.entries(obj as Record<string, unknown>).flatMap(([k, v]) =>
        collectPaths(v, prefix ? `${prefix}.${k}` : k)
      );
    };

    for (const section of ["estimator", "auth", "dashboard", "profile"] as const) {
      const expected = collectPaths(fr[section]).sort();
      expect(collectPaths(en[section]).sort()).toEqual(expected);
      expect(collectPaths(ar[section]).sort()).toEqual(expected);
      expect(collectPaths(ary[section]).sort()).toEqual(expected);
    }
  });

  it("keeps Moroccan Darija distinct from Modern Standard Arabic", () => {
    expect(ary.hero.chapter1.headlineLine1).not.toBe(ar.hero.chapter1.headlineLine1);
    expect(ary.assistantPreview.prompts[0]?.question).not.toBe(
      ar.assistantPreview.prompts[0]?.question
    );
  });

  it("keeps commercial footer branding clean across all locales without exposing creator name publicly", () => {
    for (const dict of [fr, en, ar, ary]) {
      expect(dict.brand.name).toBe("CAFFÉA");
      expect(dict.footer.rights).toContain("CAFFÉA");
      expect(dict.footer.rights).not.toContain("Amine ADDAOU");
      expect(dict.brand.author).not.toContain("Amine ADDAOU");
    }
  });

  it("includes Phase 2, 3, and 4 auth, employee removal, and operations keys across all locales", () => {
    for (const dict of [fr, en, ar, ary]) {
      expect(dict.auth.register.submit.length).toBeGreaterThan(3);
      expect(dict.auth.login.submit.length).toBeGreaterThan(2);
      expect(dict.onboarding.equipmentNone.length).toBeGreaterThan(5);
      expect(dict.employees.removeAction.length).toBeGreaterThan(3);
      expect(dict.employees.removeModal.justificationLabel.length).toBeGreaterThan(5);
      expect(dict.operations.title.length).toBeGreaterThan(3);
      expect(dict.operations.publicMenu.submitOrder.length).toBeGreaterThan(3);
      expect(dict.inventory.title.length).toBeGreaterThan(3);
      expect(dict.inventory.portal.title.length).toBeGreaterThan(3);
      expect(dict.workforceEquipment.title.length).toBeGreaterThan(3);
      expect(dict.workforceEquipment.maintenanceDue.length).toBeGreaterThan(3);
      expect(dict.analytics.title.length).toBeGreaterThan(3);
      expect(dict.analytics.generateReport.length).toBeGreaterThan(3);
      expect(dict.aiAssistant.title.length).toBeGreaterThan(3);
      expect(dict.aiAssistant.approvalGate.length).toBeGreaterThan(3);
      expect(dict.automations.title.length).toBeGreaterThan(3);
      expect(dict.automations.dryRun.length).toBeGreaterThan(3);
      expect(dict.customers.title.length).toBeGreaterThan(3);
      expect(dict.customers.draftCopy.length).toBeGreaterThan(3);
      expect(dict.vision.title.length).toBeGreaterThan(3);
      expect(dict.vision.confirmCndp.length).toBeGreaterThan(3);
      expect(dict.billing.title.length).toBeGreaterThan(3);
      expect(dict.billing.switchPlan.length).toBeGreaterThan(3);
      expect(dict.ctaBanner.title.length).toBeGreaterThan(5);
      expect(dict.footer.columns.platform.items.length).toBeGreaterThanOrEqual(4);
      const serialized = JSON.stringify(dict);
      expect(serialized).not.toContain("Phase 1");
      expect(serialized).not.toContain("Aperçu synthétique");
      expect(serialized).not.toContain("Direction Artistique");
    }
    expect(ary.onboarding.equipmentNone).not.toBe(ar.onboarding.equipmentNone);
    expect(ary.employees.removeAction).not.toBe(ar.employees.removeAction);
    expect(ary.operations.title).not.toBe(ar.operations.title);
    expect(ary.operations.publicMenu.submitOrder).not.toBe(
      ar.operations.publicMenu.submitOrder
    );
    expect(ary.inventory.title).not.toBe(ar.inventory.title);
    expect(ary.inventory.portal.title).not.toBe(ar.inventory.portal.title);
    expect(ary.workforceEquipment.title).not.toBe(ar.workforceEquipment.title);
    expect(ary.analytics.title).not.toBe(ar.analytics.title);
    expect(ary.analytics.generateReport).not.toBe(ar.analytics.generateReport);
    expect(ary.aiAssistant.title).not.toBe(ar.aiAssistant.title);
    expect(ary.aiAssistant.approvalGate).not.toBe(ar.aiAssistant.approvalGate);
    expect(ary.automations.title).not.toBe(ar.automations.title);
    expect(ary.automations.dryRun).not.toBe(ar.automations.dryRun);
    expect(ary.customers.title).not.toBe(ar.customers.title);
    expect(ary.customers.draftCopy).not.toBe(ar.customers.draftCopy);
    expect(ary.vision.title).not.toBe(ar.vision.title);
    expect(ary.vision.confirmCndp).not.toBe(ar.vision.confirmCndp);
    expect(ary.billing.title).not.toBe(ar.billing.title);
    expect(ary.billing.switchPlan).not.toBe(ar.billing.switchPlan);
  });
});

describe("Utility helpers", () => {
  it("merges tailwind classes without duplicates", () => {
    expect(cn("px-4 py-2", "px-6")).toBe("py-2 px-6");
  });

  it("formats MAD currency safely across locales", () => {
    const formatted = formatCurrency(14820.5, "fr", "MAD");
    expect(formatted).toContain("MAD");
  });

  it("computes consistent café P&L, break-even, Prime Cost, and ordered scenarios", () => {
    const conservative = calculateCafeSimulation(
      buildInputFromProfile("specialty", "MAD", "conservative")
    );
    const realistic = calculateCafeSimulation(
      buildInputFromProfile("specialty", "MAD", "realistic")
    );
    const ambitious = calculateCafeSimulation(
      buildInputFromProfile("specialty", "MAD", "ambitious")
    );

    expect(realistic.monthlyRevenue).toBeGreaterThan(0);
    expect(realistic.primeCostPct).toBeGreaterThan(0);
    expect(realistic.breakEvenDayOfMonth).toBeGreaterThanOrEqual(1);
    expect(realistic.optimizedNetProfit).toBeGreaterThan(realistic.currentNetProfit);
    expect(conservative.totalMonthlyNetGain).toBeLessThan(realistic.totalMonthlyNetGain);
    expect(realistic.totalMonthlyNetGain).toBeLessThan(ambitious.totalMonthlyNetGain);
    expect(realistic.projection12m).toHaveLength(12);
    expect(formatSimulatorMoney(12500, "EUR", "fr")).toContain("€");
    expect(formatSimulatorMoney(12500, "USD", "en")).toContain("$");
  });
});
