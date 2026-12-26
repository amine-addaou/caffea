/**
 * Pure hospitality financial & operational simulation engine.
 * Computes transparent P&L, Prime Cost, break-even day, value levers,
 * unit economics, and 12-month progressive profit projections strictly
 * from the owner's configured parameters.
 */

export type SimulatorCurrency = "MAD" | "EUR" | "USD";
export type SimulatorProfileId = "neighborhood" | "specialty" | "bistro" | "chain";
export type SimulatorScenario = "conservative" | "realistic" | "ambitious";
export type SimulatorChallengeKey =
  | "waste"
  | "rush"
  | "loyalty"
  | "margins"
  | "tables"
  | "suppliers";

export interface CurrencyConfig {
  code: SimulatorCurrency;
  symbol: string;
  /** Multiplier relative to MAD defaults */
  scaleFromMad: number;
  ticketMin: number;
  ticketMax: number;
  ticketStep: number;
  fixedMin: number;
  fixedMax: number;
  fixedStep: number;
}

export const CURRENCY_CONFIGS: Record<SimulatorCurrency, CurrencyConfig> = {
  MAD: {
    code: "MAD",
    symbol: "MAD",
    scaleFromMad: 1,
    ticketMin: 15,
    ticketMax: 220,
    ticketStep: 2,
    fixedMin: 5000,
    fixedMax: 120000,
    fixedStep: 1000,
  },
  EUR: {
    code: "EUR",
    symbol: "€",
    scaleFromMad: 0.1,
    ticketMin: 2,
    ticketMax: 35,
    ticketStep: 1,
    fixedMin: 800,
    fixedMax: 25000,
    fixedStep: 200,
  },
  USD: {
    code: "USD",
    symbol: "$",
    scaleFromMad: 0.1,
    ticketMin: 3,
    ticketMax: 40,
    ticketStep: 1,
    fixedMin: 1000,
    fixedMax: 28000,
    fixedStep: 250,
  },
};

export interface CafeSimulationInput {
  currency: SimulatorCurrency;
  branches: number;
  openDaysPerMonth: number;
  dailyOrdersPerBranch: number;
  avgTicket: number;
  tablesPerBranch: number;
  staffCount: number;
  foodCostPct: number;
  laborPct: number;
  fixedMonthlyCostPerBranch: number;
  wastePct: number;
  challenges: SimulatorChallengeKey[];
  scenario: SimulatorScenario;
  includeVision: boolean;
}

export interface ProfileTemplate {
  id: SimulatorProfileId;
  branches: number;
  openDaysPerMonth: number;
  dailyOrdersPerBranch: number;
  avgTicketMad: number;
  tablesPerBranch: number;
  staffCount: number;
  foodCostPct: number;
  laborPct: number;
  fixedMonthlyCostMad: number;
  wastePct: number;
  challenges: SimulatorChallengeKey[];
  includeVision: boolean;
}

export const CAFE_PROFILES: Record<SimulatorProfileId, ProfileTemplate> = {
  neighborhood: {
    id: "neighborhood",
    branches: 1,
    openDaysPerMonth: 30,
    dailyOrdersPerBranch: 165,
    avgTicketMad: 24,
    tablesPerBranch: 14,
    staffCount: 5,
    foodCostPct: 28,
    laborPct: 25,
    fixedMonthlyCostMad: 18000,
    wastePct: 5.5,
    challenges: ["waste", "rush"],
    includeVision: false,
  },
  specialty: {
    id: "specialty",
    branches: 1,
    openDaysPerMonth: 28,
    dailyOrdersPerBranch: 145,
    avgTicketMad: 52,
    tablesPerBranch: 18,
    staffCount: 7,
    foodCostPct: 31,
    laborPct: 27,
    fixedMonthlyCostMad: 28000,
    wastePct: 6.0,
    challenges: ["waste", "loyalty", "margins"],
    includeVision: false,
  },
  bistro: {
    id: "bistro",
    branches: 1,
    openDaysPerMonth: 30,
    dailyOrdersPerBranch: 210,
    avgTicketMad: 84,
    tablesPerBranch: 34,
    staffCount: 15,
    foodCostPct: 34,
    laborPct: 28,
    fixedMonthlyCostMad: 52000,
    wastePct: 6.8,
    challenges: ["waste", "rush", "tables", "suppliers"],
    includeVision: false,
  },
  chain: {
    id: "chain",
    branches: 3,
    openDaysPerMonth: 30,
    dailyOrdersPerBranch: 175,
    avgTicketMad: 48,
    tablesPerBranch: 20,
    staffCount: 24,
    foodCostPct: 30,
    laborPct: 26,
    fixedMonthlyCostMad: 30000,
    wastePct: 6.2,
    challenges: ["margins", "waste", "suppliers", "loyalty"],
    includeVision: false,
  },
};

export function buildInputFromProfile(
  profileId: SimulatorProfileId,
  currency: SimulatorCurrency,
  scenario: SimulatorScenario = "realistic"
): CafeSimulationInput {
  const tpl = CAFE_PROFILES[profileId];
  const cfg = CURRENCY_CONFIGS[currency];
  const scaledTicket = clampToStep(
    tpl.avgTicketMad * cfg.scaleFromMad,
    cfg.ticketMin,
    cfg.ticketMax,
    cfg.ticketStep
  );
  const scaledFixed = clampToStep(
    tpl.fixedMonthlyCostMad * cfg.scaleFromMad,
    cfg.fixedMin,
    cfg.fixedMax,
    cfg.fixedStep
  );

  return {
    currency,
    branches: tpl.branches,
    openDaysPerMonth: tpl.openDaysPerMonth,
    dailyOrdersPerBranch: tpl.dailyOrdersPerBranch,
    avgTicket: scaledTicket,
    tablesPerBranch: tpl.tablesPerBranch,
    staffCount: tpl.staffCount,
    foodCostPct: tpl.foodCostPct,
    laborPct: tpl.laborPct,
    fixedMonthlyCostPerBranch: scaledFixed,
    wastePct: tpl.wastePct,
    challenges: [...tpl.challenges],
    scenario,
    includeVision: tpl.includeVision,
  };
}

export function clampToStep(value: number, min: number, max: number, step: number): number {
  const clamped = Math.min(max, Math.max(min, value));
  return Math.round(clamped / step) * step;
}

export interface MonthlyProjectionPoint {
  monthIndex: number;
  label: string;
  currentCumulative: number;
  optimizedCumulative: number;
  cumulativeDelta: number;
}

export type PrimeCostStatus = "healthy" | "watch" | "critical";
export type RecommendedTierId = "solo" | "pro" | "multi";

export interface CafeSimulationResult {
  // Current monthly P&L
  monthlyOrders: number;
  monthlyRevenue: number;
  monthlyFoodCost: number;
  monthlyLaborCost: number;
  totalFixedCosts: number;
  currentWasteLoss: number;
  currentNetProfit: number;
  currentNetMarginPct: number;

  // Hospitality financial health benchmarks
  primeCostPct: number;
  primeCostStatus: PrimeCostStatus;
  fixedCostRatioPct: number;
  healthScore: number;

  // Break-even intelligence
  breakEvenDailyOrdersPerBranch: number;
  breakEvenDayOfMonth: number;
  optimizedBreakEvenDay: number;

  // Value levers (net bottom-line impact + top-line revenue lift)
  monthlyWasteSavings: number;
  monthlyBasketRevenueLift: number;
  monthlyBasketNetGain: number;
  monthlyThroughputRevenueLift: number;
  monthlyThroughputNetGain: number;
  totalMonthlyRevenueLift: number;
  totalMonthlyNetGain: number;
  totalAnnualNetGain: number;

  // Optimized P&L
  optimizedMonthlyRevenue: number;
  optimizedNetProfit: number;
  optimizedNetMarginPct: number;
  marginPointGain: number;

  // Time & Unit Economics
  monthlyHoursSaved: number;
  equivalentWorkDaysSaved: number;
  rentMonthsRecoveredPerYear: number;
  revenuePerTablePerDay: number;
  revenuePerStaffPerMonth: number;
  recommendedTier: RecommendedTierId;

  // 12-Month progressive curve
  projection12m: MonthlyProjectionPoint[];
}

const SCENARIO_MULTIPLIERS: Record<SimulatorScenario, number> = {
  conservative: 0.72,
  realistic: 1.0,
  ambitious: 1.28,
};

export function calculateCafeSimulation(input: CafeSimulationInput): CafeSimulationResult {
  const branches = Math.max(1, input.branches);
  const openDays = Math.max(1, input.openDaysPerMonth);
  const dailyOrders = Math.max(1, input.dailyOrdersPerBranch);
  const avgTicket = Math.max(1, input.avgTicket);
  const tables = Math.max(1, input.tablesPerBranch);
  const staff = Math.max(1, input.staffCount);
  const foodPct = Math.min(60, Math.max(10, input.foodCostPct));
  const laborPct = Math.min(55, Math.max(8, input.laborPct));
  const wastePct = Math.min(18, Math.max(1, input.wastePct));
  const multiplier = SCENARIO_MULTIPLIERS[input.scenario];
  const grossMarginRatio = Math.max(0.25, 1 - foodPct / 100);

  // 1. Current P&L
  const monthlyOrders = branches * dailyOrders * openDays;
  const monthlyRevenue = Math.round(monthlyOrders * avgTicket);
  const monthlyFoodCost = Math.round(monthlyRevenue * (foodPct / 100));
  const monthlyLaborCost = Math.round(monthlyRevenue * (laborPct / 100));
  const totalFixedCosts = Math.round(branches * input.fixedMonthlyCostPerBranch);
  const currentWasteLoss = Math.round(monthlyFoodCost * (wastePct / 100));
  const currentNetProfit = monthlyRevenue - monthlyFoodCost - monthlyLaborCost - totalFixedCosts;
  const currentNetMarginPct =
    monthlyRevenue > 0 ? Number(((currentNetProfit / monthlyRevenue) * 100).toFixed(1)) : 0;

  // 2. Hospitality Benchmarks (Prime Cost + Health Score)
  const primeCostPct = Number((foodPct + laborPct).toFixed(1));
  const primeCostStatus: PrimeCostStatus =
    primeCostPct <= 60 ? "healthy" : primeCostPct <= 66 ? "watch" : "critical";
  const fixedCostRatioPct =
    monthlyRevenue > 0 ? Number(((totalFixedCosts / monthlyRevenue) * 100).toFixed(1)) : 0;

  const primeScore = Math.max(0, Math.min(35, 35 - Math.max(0, primeCostPct - 56) * 2.1));
  const wasteScore = Math.max(0, Math.min(25, 25 - Math.max(0, wastePct - 2.5) * 3.1));
  const fixedScore = Math.max(0, Math.min(20, 20 - Math.max(0, fixedCostRatioPct - 15) * 1.1));
  const marginScore = Math.max(0, Math.min(20, Math.max(0, currentNetMarginPct) * 0.9));
  const healthScore = Math.round(
    Math.min(98, Math.max(18, primeScore + wasteScore + fixedScore + marginScore))
  );

  // 3. Break-even analysis (monthly committed overhead / contribution per order)
  const contributionPerOrder = Math.max(1, avgTicket * grossMarginRatio);
  const committedOverhead = totalFixedCosts + monthlyLaborCost;
  const breakEvenMonthlyOrders = Math.ceil(committedOverhead / contributionPerOrder);
  const breakEvenDailyOrdersPerBranch = Math.ceil(breakEvenMonthlyOrders / (branches * openDays));
  const breakEvenDayOfMonth = Math.min(
    openDays + 1,
    Math.max(1, Math.ceil(breakEvenMonthlyOrders / (branches * dailyOrders)))
  );

  // 4. Transparent Optimization Levers (bottom-line contribution!)
  // Lever A: Stock waste reduction + supplier purchasing discipline
  const wasteCaptureRate = input.challenges.includes("waste") ? 0.56 : 0.44;
  const supplierRate = input.challenges.includes("suppliers") ? 0.014 : 0.006;
  const monthlyWasteSavings = Math.round(
    (currentWasteLoss * wasteCaptureRate + monthlyFoodCost * supplierRate) * multiplier
  );

  // Lever B: Digital QR Menu + loyalty basket size uplift (converted to net profit after food cost!)
  const basketLiftRate = input.challenges.includes("loyalty") ? 0.052 : 0.036;
  const monthlyBasketRevenueLift = Math.round(monthlyRevenue * basketLiftRate * multiplier);
  const monthlyBasketNetGain = Math.round(monthlyBasketRevenueLift * grossMarginRatio);

  // Lever C: Rush-hour speed, table turnover & optional footfall peak staffing
  const rushBaseRate =
    input.challenges.includes("rush") || input.challenges.includes("tables") ? 0.042 : 0.024;
  const visionExtra = input.includeVision ? 0.012 : 0;
  const monthlyThroughputRevenueLift = Math.round(
    monthlyRevenue * (rushBaseRate + visionExtra) * multiplier
  );
  const monthlyThroughputNetGain = Math.round(monthlyThroughputRevenueLift * grossMarginRatio);

  const totalMonthlyRevenueLift = monthlyBasketRevenueLift + monthlyThroughputRevenueLift;
  const totalMonthlyNetGain =
    monthlyWasteSavings + monthlyBasketNetGain + monthlyThroughputNetGain;
  const totalAnnualNetGain = totalMonthlyNetGain * 12;

  const optimizedMonthlyRevenue = monthlyRevenue + totalMonthlyRevenueLift;
  const optimizedNetProfit = currentNetProfit + totalMonthlyNetGain;
  const optimizedNetMarginPct =
    optimizedMonthlyRevenue > 0
      ? Number(((optimizedNetProfit / optimizedMonthlyRevenue) * 100).toFixed(1))
      : 0;
  const marginPointGain = Number((optimizedNetMarginPct - currentNetMarginPct).toFixed(1));

  // Optimized break-even day
  const optimizedMonthlyContribution =
    optimizedMonthlyRevenue * grossMarginRatio + monthlyWasteSavings;
  const optimizedDailyContribution = Math.max(1, optimizedMonthlyContribution / openDays);
  const optimizedBreakEvenDay = Math.min(
    openDays + 1,
    Math.max(1, Math.ceil(committedOverhead / optimizedDailyContribution))
  );

  // 5. Time & Unit Economics
  const monthlyHoursSaved = Math.round(
    (branches * 18 + Math.min(36, staff * 1.45) + Math.min(18, dailyOrders / 20)) *
      (0.85 + 0.15 * multiplier)
  );
  const equivalentWorkDaysSaved = Number((monthlyHoursSaved / 8).toFixed(1));
  const rentMonthsRecoveredPerYear =
    totalFixedCosts > 0 ? Number((totalAnnualNetGain / totalFixedCosts).toFixed(1)) : 0;
  const revenuePerTablePerDay = Math.round((dailyOrders * avgTicket) / tables);
  const revenuePerStaffPerMonth = Math.round(monthlyRevenue / staff);

  const recommendedTier: RecommendedTierId =
    branches >= 3 ? "multi" : branches >= 2 || dailyOrders >= 180 ? "pro" : "solo";

  // 6. 12-Month Cumulative Net Profit Curve (progressive adoption ramp M1=55%, M2=80%, M3+=100%)
  const projection12m: MonthlyProjectionPoint[] = [];
  let runningCurrent = 0;
  let runningOptimized = 0;
  for (let m = 1; m <= 12; m += 1) {
    const adoptionFactor = m === 1 ? 0.55 : m === 2 ? 0.8 : 1.0;
    runningCurrent += currentNetProfit;
    runningOptimized += currentNetProfit + Math.round(totalMonthlyNetGain * adoptionFactor);
    projection12m.push({
      monthIndex: m,
      label: `M${m}`,
      currentCumulative: runningCurrent,
      optimizedCumulative: runningOptimized,
      cumulativeDelta: runningOptimized - runningCurrent,
    });
  }

  return {
    monthlyOrders,
    monthlyRevenue,
    monthlyFoodCost,
    monthlyLaborCost,
    totalFixedCosts,
    currentWasteLoss,
    currentNetProfit,
    currentNetMarginPct,
    primeCostPct,
    primeCostStatus,
    fixedCostRatioPct,
    healthScore,
    breakEvenDailyOrdersPerBranch,
    breakEvenDayOfMonth,
    optimizedBreakEvenDay,
    monthlyWasteSavings,
    monthlyBasketRevenueLift,
    monthlyBasketNetGain,
    monthlyThroughputRevenueLift,
    monthlyThroughputNetGain,
    totalMonthlyRevenueLift,
    totalMonthlyNetGain,
    totalAnnualNetGain,
    optimizedMonthlyRevenue,
    optimizedNetProfit,
    optimizedNetMarginPct,
    marginPointGain,
    monthlyHoursSaved,
    equivalentWorkDaysSaved,
    rentMonthsRecoveredPerYear,
    revenuePerTablePerDay,
    revenuePerStaffPerMonth,
    recommendedTier,
    projection12m,
  };
}

export function formatSimulatorMoney(
  amount: number,
  currency: SimulatorCurrency,
  locale: string
): string {
  const numLocale = locale === "en" ? "en-US" : "fr-FR";
  const formatted = new Intl.NumberFormat(numLocale, {
    maximumFractionDigits: 0,
  }).format(Math.round(amount));
  if (currency === "EUR") return `${formatted} €`;
  if (currency === "USD") return `$${formatted}`;
  return `${formatted} MAD`;
}
