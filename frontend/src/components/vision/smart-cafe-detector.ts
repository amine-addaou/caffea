"use client";

/**
 * Multi-Scale Long-Range Smart Café AI Detector (100% Client/Edge, Zero Facial Recognition).
 *
 * Key capabilities:
 * - Full MobileNetV2 COCO-SSD (much sharper at 5–12m than lite_mobilenet_v2)
 * - 2-Pass Adaptive Multi-Scale Tiling:
 *     Pass 1: Full-frame 640×360 (4× pixels vs legacy 320×180)
 *     Pass 2: Alternating Left-Far / Right-Far 2× zoomed crops on upper-mid depth band
 *       so distant guests, seated tables, cups, bottles & stock are detected reliably.
 * - Perspective-aware depth thresholds (far upper-half accepts smaller silhouettes down to 0.22% area)
 * - Spatial café semantics (zero biometrics): Clients Salle, Clients Comptoir, Personnel au Poste,
 *   Commandes/Boissons au Comptoir, Boissons en Salle, Contenants Stock, Tables en attente / à débarrasser.
 */

export type CafeEntityKind =
  | "client_room"
  | "client_counter"
  | "staff_counter"
  | "drink_counter"
  | "drink_room"
  | "stock_container"
  | "table_furniture";

export interface SmartCafeBox {
  /** Coordinates in 320×180 SVG viewBox space for crisp overlay rendering */
  x: number;
  y: number;
  w: number;
  h: number;
  /** Normalized [0..1] center */
  cx: number;
  cy: number;
  score: number;
  rawClass: string;
  kind: CafeEntityKind;
  zoneLabel: string;
  stroke: string;
}

export interface SmartCafeSceneSummary {
  personsTotal: number;
  clientsInRoom: number;
  clientsAtCounter: number;
  staffAtCounter: number;
  drinksOnCounter: number;
  drinksInRoom: number;
  tablesOccupiedVision: number;
  tablesWaitingService: number;
  tablesNeedingCleanup: number;
  stockContainersVisible: number;
  avgConfidence: number;
}

export interface SmartCafeDetectionResult {
  boxes: SmartCafeBox[];
  scene: SmartCafeSceneSummary;
}

export interface CocoSsdPrediction {
  bbox: [number, number, number, number];
  class: string;
  score: number;
}

export interface CocoSsdModelLike {
  detect: (
    img: HTMLCanvasElement,
    maxNumBoxes?: number,
    minScore?: number
  ) => Promise<CocoSsdPrediction[]>;
}

const ALLOWED_CLASSES = new Set([
  "person",
  "cup",
  "bottle",
  "wine glass",
  "bowl",
  "dining table",
  "chair",
]);

const DRINK_CLASSES = new Set(["cup", "wine glass", "bowl"]);

const FULL_W = 640;
const FULL_H = 360;
const TILE_W = 480;
const TILE_H = 270;
const VIEW_W = 320;
const VIEW_H = 180;

let cachedModelPromise: Promise<CocoSsdModelLike> | null = null;

export function loadSmartCafeModel(): Promise<CocoSsdModelLike> {
  if (!cachedModelPromise) {
    cachedModelPromise = (async () => {
      const tf = await import("@tensorflow/tfjs");
      await tf.ready();
      const cocoSsd = await import("@tensorflow-models/coco-ssd");
      try {
        const loaded = await cocoSsd.load({ base: "mobilenet_v2" });
        return loaded as unknown as CocoSsdModelLike;
      } catch {
        const fallback = await cocoSsd.load({ base: "lite_mobilenet_v2" });
        return fallback as unknown as CocoSsdModelLike;
      }
    })();
  }
  return cachedModelPromise;
}

export function pointInNormPolygon(x: number, y: number, polygon: number[][]): boolean {
  if (polygon.length < 3) return false;
  let inside = false;
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
    const xi = Number(polygon[i]?.[0] ?? 0);
    const yi = Number(polygon[i]?.[1] ?? 0);
    const xj = Number(polygon[j]?.[0] ?? 0);
    const yj = Number(polygon[j]?.[1] ?? 0);
    const intersect = yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi + 1e-9) + xi;
    if (intersect) inside = !inside;
  }
  return inside;
}

interface NormCandidate {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  score: number;
  rawClass: string;
}

function computeIoU(a: NormCandidate, b: NormCandidate): number {
  const ix1 = Math.max(a.x1, b.x1);
  const iy1 = Math.max(a.y1, b.y1);
  const ix2 = Math.min(a.x2, b.x2);
  const iy2 = Math.min(a.y2, b.y2);
  const iw = Math.max(0, ix2 - ix1);
  const ih = Math.max(0, iy2 - iy1);
  const inter = iw * ih;
  if (inter <= 0) return 0;
  const areaA = Math.max(1e-6, (a.x2 - a.x1) * (a.y2 - a.y1));
  const areaB = Math.max(1e-6, (b.x2 - b.x1) * (b.y2 - b.y1));
  return inter / (areaA + areaB - inter);
}

function classAwareNms(candidates: NormCandidate[], iouThreshold = 0.45): NormCandidate[] {
  const sorted = [...candidates].sort((a, b) => b.score - a.score);
  const kept: NormCandidate[] = [];
  for (const cand of sorted) {
    const duplicate = kept.some((k) => {
      const sameGroup =
        k.rawClass === cand.rawClass ||
        (DRINK_CLASSES.has(k.rawClass) && DRINK_CLASSES.has(cand.rawClass));
      if (!sameGroup) return false;
      return computeIoU(k, cand) >= iouThreshold;
    });
    if (!duplicate) kept.push(cand);
  }
  return kept;
}

function paintPrivacyMasks(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  masks: number[][][]
): void {
  ctx.fillStyle = "#000000";
  for (const poly of masks) {
    if (poly.length < 3) continue;
    ctx.beginPath();
    poly.forEach((pt, idx) => {
      const px = Number(pt[0]) * width;
      const py = Number(pt[1]) * height;
      if (idx === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    });
    ctx.closePath();
    ctx.fill();
  }
}

export interface MultiScaleWorkspace {
  fullCanvas: HTMLCanvasElement;
  tileCanvas: HTMLCanvasElement;
  passCounter: number;
  cachedLeftFar: NormCandidate[];
  cachedRightFar: NormCandidate[];
}

export function createMultiScaleWorkspace(): MultiScaleWorkspace {
  const fullCanvas = document.createElement("canvas");
  fullCanvas.width = FULL_W;
  fullCanvas.height = FULL_H;
  const tileCanvas = document.createElement("canvas");
  tileCanvas.width = TILE_W;
  tileCanvas.height = TILE_H;
  return {
    fullCanvas,
    tileCanvas,
    passCounter: 0,
    cachedLeftFar: [],
    cachedRightFar: [],
  };
}

export interface CafeZonePolygons {
  seatingPoly: number[][];
  pickupPoly: number[][];
  tillPoly: number[][];
  maskPolys: number[][][];
}

function passesPerspectiveFilter(c: NormCandidate): boolean {
  const bw = Math.max(0, c.x2 - c.x1);
  const bh = Math.max(0, c.y2 - c.y1);
  const area = bw * bh;
  const cy = (c.y1 + c.y2) / 2;

  if (c.rawClass === "person") {
    // Far depth (upper half of camera view): detect people 5–12 meters away cleanly
    if (cy < 0.52) {
      return c.score >= 0.3 && area >= 0.0022;
    }
    // Foreground: keep slightly stricter threshold to avoid phantom triggers
    return c.score >= 0.4 && area >= 0.006;
  }

  if (c.rawClass === "bottle" || DRINK_CLASSES.has(c.rawClass)) {
    return c.score >= 0.27 && area >= 0.0006;
  }

  if (c.rawClass === "dining table" || c.rawClass === "chair") {
    return c.score >= 0.32 && area >= 0.0035;
  }

  return false;
}

function extractPolysFromRawMasks(rawMasks: Array<Record<string, unknown>>): number[][][] {
  const out: number[][][] = [];
  for (const m of rawMasks) {
    const poly = (m.polygon ?? m.points) as number[][] | undefined;
    if (Array.isArray(poly) && poly.length >= 3) {
      out.push(poly);
    }
  }
  return out;
}

export function buildCafeZonePolygons(
  rawZones: Array<Record<string, unknown>>,
  rawMasks: Array<Record<string, unknown>>
): CafeZonePolygons {
  const seatingZone = rawZones.find((z) => String(z.zone_type ?? "") === "seating_area");
  const pickupZone = rawZones.find((z) => String(z.zone_type ?? "") === "counter_pickup");
  const tillZone = rawZones.find((z) => String(z.zone_type ?? "") === "till_zone");

  const seatingPoly = ((seatingZone?.polygon ?? seatingZone?.points ?? [
    [0.04, 0.16],
    [0.56, 0.16],
    [0.56, 0.94],
    [0.04, 0.94],
  ]) as number[][]);

  const pickupPoly = ((pickupZone?.polygon ?? pickupZone?.points ?? [
    [0.58, 0.18],
    [0.96, 0.18],
    [0.96, 0.56],
    [0.58, 0.56],
  ]) as number[][]);

  const tillPoly = ((tillZone?.polygon ?? tillZone?.points ?? [
    [0.58, 0.58],
    [0.96, 0.58],
    [0.96, 0.95],
    [0.58, 0.95],
  ]) as number[][]);

  return {
    seatingPoly,
    pickupPoly,
    tillPoly,
    maskPolys: extractPolysFromRawMasks(rawMasks),
  };
}

export async function runMultiScaleCafeInference(
  source: HTMLVideoElement | HTMLImageElement,
  model: CocoSsdModelLike,
  workspace: MultiScaleWorkspace,
  polys: CafeZonePolygons
): Promise<SmartCafeDetectionResult> {
  const fullCtx = workspace.fullCanvas.getContext("2d", { willReadFrequently: true });
  const tileCtx = workspace.tileCanvas.getContext("2d", { willReadFrequently: true });
  if (!fullCtx || !tileCtx) {
    return {
      boxes: [],
      scene: {
        personsTotal: 0,
        clientsInRoom: 0,
        clientsAtCounter: 0,
        staffAtCounter: 0,
        drinksOnCounter: 0,
        drinksInRoom: 0,
        tablesOccupiedVision: 0,
        tablesWaitingService: 0,
        tablesNeedingCleanup: 0,
        stockContainersVisible: 0,
        avgConfidence: 0.85,
      },
    };
  }

  // Pass 1: Full-frame HD 640×360 with Law 09-08 privacy mask applied BEFORE inference
  fullCtx.drawImage(source, 0, 0, FULL_W, FULL_H);
  paintPrivacyMasks(fullCtx, FULL_W, FULL_H, polys.maskPolys);

  const fullPreds = await model.detect(workspace.fullCanvas, 35, 0.24);
  const candidates: NormCandidate[] = [];

  for (const p of fullPreds) {
    if (!ALLOWED_CLASSES.has(p.class)) continue;
    const [bx, by, bw, bh] = p.bbox;
    const cand: NormCandidate = {
      x1: Math.max(0, bx / FULL_W),
      y1: Math.max(0, by / FULL_H),
      x2: Math.min(1, (bx + bw) / FULL_W),
      y2: Math.min(1, (by + bh) / FULL_H),
      score: p.score,
      rawClass: p.class,
    };
    if (passesPerspectiveFilter(cand)) {
      candidates.push(cand);
    }
  }

  // Pass 2: Far-Field 2× Zoom Tile (alternating Left-Far & Right-Far upper-mid depth band)
  // Captures people 5–12 meters away + small cups/bottles/tables in the back of the café!
  const isLeftPass = workspace.passCounter % 2 === 0;
  workspace.passCounter += 1;

  const cropXNorm = isLeftPass ? 0.0 : 0.42;
  const cropYNorm = 0.12;
  const cropWNorm = 0.58;
  const cropHNorm = 0.58;

  tileCtx.drawImage(
    workspace.fullCanvas,
    cropXNorm * FULL_W,
    cropYNorm * FULL_H,
    cropWNorm * FULL_W,
    cropHNorm * FULL_H,
    0,
    0,
    TILE_W,
    TILE_H
  );

  const tilePreds = await model.detect(workspace.tileCanvas, 25, 0.26);
  const tileMapped: NormCandidate[] = [];
  for (const p of tilePreds) {
    if (!ALLOWED_CLASSES.has(p.class)) continue;
    const [bx, by, bw, bh] = p.bbox;
    const x1 = cropXNorm + (bx / TILE_W) * cropWNorm;
    const y1 = cropYNorm + (by / TILE_H) * cropHNorm;
    const x2 = cropXNorm + ((bx + bw) / TILE_W) * cropWNorm;
    const y2 = cropYNorm + ((by + bh) / TILE_H) * cropHNorm;
    const cand: NormCandidate = {
      x1: Math.max(0, x1),
      y1: Math.max(0, y1),
      x2: Math.min(1, x2),
      y2: Math.min(1, y2),
      score: p.score,
      rawClass: p.class,
    };
    if (passesPerspectiveFilter(cand)) {
      tileMapped.push(cand);
    }
  }

  if (isLeftPass) {
    workspace.cachedLeftFar = tileMapped;
  } else {
    workspace.cachedRightFar = tileMapped;
  }

  const merged = classAwareNms(
    [...candidates, ...workspace.cachedLeftFar, ...workspace.cachedRightFar],
    0.45
  );

  let clientsInRoom = 0;
  let clientsAtCounter = 0;
  let staffAtCounter = 0;
  let drinksOnCounter = 0;
  let drinksInRoom = 0;
  let stockContainersVisible = 0;
  let personScoreSum = 0;
  let personsTotal = 0;

  const roomClientPts: Array<{ x: number; y: number }> = [];
  const roomDrinkPts: Array<{ x: number; y: number }> = [];
  const boxes: SmartCafeBox[] = [];

  for (const c of merged) {
    const cx = (c.x1 + c.x2) / 2;
    const cy = (c.y1 + c.y2) / 2;

    // Never emit anything centered inside a Law 09-08 privacy mask
    if (polys.maskPolys.some((mp) => pointInNormPolygon(cx, cy, mp))) {
      continue;
    }

    const inTill = pointInNormPolygon(cx, cy, polys.tillPoly);
    const inPickup = pointInNormPolygon(cx, cy, polys.pickupPoly);
    const inSeating = pointInNormPolygon(cx, cy, polys.seatingPoly);

    let kind: CafeEntityKind;
    let zoneLabel: string;
    let stroke: string;

    if (c.rawClass === "person") {
      personsTotal += 1;
      personScoreSum += c.score;
      if (inTill) {
        staffAtCounter += 1;
        kind = "staff_counter";
        zoneLabel = "Personnel / Caisse";
        stroke = "#38bdf8";
      } else if (inPickup) {
        clientsAtCounter += 1;
        kind = "client_counter";
        zoneLabel = "Client Comptoir";
        stroke = "#f59e0b";
      } else {
        clientsInRoom += 1;
        roomClientPts.push({ x: cx, y: cy });
        kind = "client_room";
        zoneLabel = inSeating ? "Client Salle" : "Client";
        stroke = "#4ade80";
      }
    } else if (c.rawClass === "bottle") {
      if (inPickup || inTill) {
        stockContainersVisible += 1;
        drinksOnCounter += 1;
        kind = "stock_container";
        zoneLabel = "Stock / Bouteille";
        stroke = "#c084fc";
      } else {
        drinksInRoom += 1;
        roomDrinkPts.push({ x: cx, y: cy });
        kind = "drink_room";
        zoneLabel = "Boisson Table";
        stroke = "#22d3ee";
      }
    } else if (DRINK_CLASSES.has(c.rawClass)) {
      if (inPickup || inTill) {
        drinksOnCounter += 1;
        kind = "drink_counter";
        zoneLabel = "Commande Prête";
        stroke = "#eab308";
      } else {
        drinksInRoom += 1;
        roomDrinkPts.push({ x: cx, y: cy });
        kind = "drink_room";
        zoneLabel = "Boisson Table";
        stroke = "#22d3ee";
      }
    } else {
      kind = "table_furniture";
      zoneLabel = c.rawClass === "dining table" ? "Table" : "Place";
      stroke = "#94a3b8";
    }

    boxes.push({
      x: c.x1 * VIEW_W,
      y: c.y1 * VIEW_H,
      w: (c.x2 - c.x1) * VIEW_W,
      h: (c.y2 - c.y1) * VIEW_H,
      cx,
      cy,
      score: c.score,
      rawClass: c.rawClass,
      kind,
      zoneLabel,
      stroke,
    });
  }

  // Spatial table intelligence: cluster room clients into occupied tables & check drink proximity
  const clusters: Array<{ x: number; y: number; count: number }> = [];
  for (const pt of roomClientPts) {
    const existing = clusters.find((cl) => Math.hypot(cl.x - pt.x, cl.y - pt.y) < 0.16);
    if (existing) {
      existing.x = (existing.x * existing.count + pt.x) / (existing.count + 1);
      existing.y = (existing.y * existing.count + pt.y) / (existing.count + 1);
      existing.count += 1;
    } else {
      clusters.push({ x: pt.x, y: pt.y, count: 1 });
    }
  }

  let tablesWaitingService = 0;
  for (const cl of clusters) {
    const hasDrinkNearby = roomDrinkPts.some((dp) => Math.hypot(dp.x - cl.x, dp.y - cl.y) < 0.2);
    if (!hasDrinkNearby) {
      tablesWaitingService += 1;
    }
  }

  // Cups/bottles sitting in dining room with zero client nearby -> table needs cleanup!
  const orphanDrinkClusters: Array<{ x: number; y: number }> = [];
  for (const dp of roomDrinkPts) {
    const hasClientNearby = roomClientPts.some((cp) => Math.hypot(cp.x - dp.x, cp.y - dp.y) < 0.22);
    if (!hasClientNearby) {
      const grouped = orphanDrinkClusters.some((od) => Math.hypot(od.x - dp.x, od.y - dp.y) < 0.16);
      if (!grouped) orphanDrinkClusters.push(dp);
    }
  }

  const avgConfidence =
    personsTotal > 0 ? Number((personScoreSum / personsTotal).toFixed(2)) : 0.85;

  return {
    boxes,
    scene: {
      personsTotal,
      clientsInRoom,
      clientsAtCounter,
      staffAtCounter,
      drinksOnCounter,
      drinksInRoom,
      tablesOccupiedVision: clusters.length,
      tablesWaitingService,
      tablesNeedingCleanup: orphanDrinkClusters.length,
      stockContainersVisible,
      avgConfidence,
    },
  };
}
