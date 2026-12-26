"""Objective computer-vision benchmark evaluator (Precision, Recall, AP@50, Counting MAE).

Evaluates real detector predictions against CVAT / COCO ground-truth annotations so
accuracy is measured empirically before declaring any camera capability production-ready.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from edge.processing.tracker import compute_iou


@dataclass(frozen=True)
class GroundTruthBox:
    frame_id: str
    label: str
    x_center: float
    y_center: float
    width: float
    height: float


@dataclass(frozen=True)
class PredictedBox:
    frame_id: str
    label: str
    x_center: float
    y_center: float
    width: float
    height: float
    confidence: float


def compute_class_metrics(
    gt_boxes: list[GroundTruthBox],
    pred_boxes: list[PredictedBox],
    *,
    target_label: str,
    iou_threshold: float = 0.50,
) -> dict[str, float]:
    """Compute Precision, Recall, F1, and AP@IoU for one allowed class."""
    gts = [g for g in gt_boxes if g.label == target_label]
    preds = sorted(
        (p for p in pred_boxes if p.label == target_label),
        key=lambda b: b.confidence,
        reverse=True,
    )
    if not gts:
        return {"precision": 1.0 if not preds else 0.0, "recall": 1.0, "f1": 1.0, "ap50": 1.0}
    if not preds:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0, "ap50": 0.0}

    matched_gt: set[int] = set()
    tp_flags: list[int] = []
    fp_flags: list[int] = []

    for pred in preds:
        best_iou = 0.0
        best_idx = -1
        for idx, gt in enumerate(gts):
            if idx in matched_gt or gt.frame_id != pred.frame_id:
                continue
            iou = compute_iou(
                pred.x_center,
                pred.y_center,
                pred.width,
                pred.height,
                gt.x_center,
                gt.y_center,
                gt.width,
                gt.height,
            )
            if iou > best_iou:
                best_iou = iou
                best_idx = idx
        if best_iou >= iou_threshold and best_idx >= 0:
            matched_gt.add(best_idx)
            tp_flags.append(1)
            fp_flags.append(0)
        else:
            tp_flags.append(0)
            fp_flags.append(1)

    cum_tp = 0
    cum_fp = 0
    precisions: list[float] = []
    recalls: list[float] = []
    for tp, fp in zip(tp_flags, fp_flags, strict=True):
        cum_tp += tp
        cum_fp += fp
        precisions.append(cum_tp / max(1, cum_tp + cum_fp))
        recalls.append(cum_tp / len(gts))

    # 11-point interpolated AP
    ap = 0.0
    for r_thresh in [i / 10.0 for i in range(11)]:
        valid_p = [p for p, r in zip(precisions, recalls, strict=True) if r >= r_thresh]
        ap += (max(valid_p) if valid_p else 0.0) / 11.0

    final_p = precisions[-1]
    final_r = recalls[-1]
    f1 = (2 * final_p * final_r / (final_p + final_r)) if (final_p + final_r) > 0 else 0.0
    return {
        "precision": round(final_p, 4),
        "recall": round(final_r, 4),
        "f1": round(f1, 4),
        "ap50": round(ap, 4),
    }


def compute_counting_mae(
    gt_counts_by_frame: dict[str, int], pred_counts_by_frame: dict[str, int]
) -> float:
    """Compute Mean Absolute Error (MAE) for people/occupancy counting across frames."""
    frame_ids = sorted(set(gt_counts_by_frame) | set(pred_counts_by_frame))
    if not frame_ids:
        return 0.0
    abs_err = sum(
        abs(gt_counts_by_frame.get(fid, 0) - pred_counts_by_frame.get(fid, 0))
        for fid in frame_ids
    )
    return round(abs_err / len(frame_ids), 4)


def evaluate_vision_benchmark(
    gt_boxes: list[GroundTruthBox],
    pred_boxes: list[PredictedBox],
    *,
    classes: tuple[str, ...] = ("person", "cup_tray", "till_interaction"),
) -> dict[str, Any]:
    """Produce a complete reproducible Vision evaluation summary."""
    per_class = {
        cls: compute_class_metrics(gt_boxes, pred_boxes, target_label=cls) for cls in classes
    }
    map50 = round(sum(m["ap50"] for m in per_class.values()) / max(1, len(per_class)), 4)

    gt_people: dict[str, int] = {}
    pred_people: dict[str, int] = {}
    for g in gt_boxes:
        if g.label == "person":
            gt_people[g.frame_id] = gt_people.get(g.frame_id, 0) + 1
    for p in pred_boxes:
        if p.label == "person":
            pred_people[p.frame_id] = pred_people.get(p.frame_id, 0) + 1

    return {
        "mAP50": map50,
        "people_counting_mae": compute_counting_mae(gt_people, pred_people),
        "per_class": per_class,
        "frames_evaluated": len(set(gt_people) | set(pred_people)),
    }


def save_benchmark_report(report: dict[str, Any], output_path: str | Path) -> None:
    Path(output_path).write_text(json.dumps(report, indent=2), encoding="utf-8")
