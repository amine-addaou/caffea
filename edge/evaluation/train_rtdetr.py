"""Commercial-safe Apache-2.0 RT-DETR training & ONNX export pipeline.

Official Project Author: Amine ADDAOU

Uses ONLY commercially permissive open datasets and weights:
- Base weights: `PekingU/rtdetr_r18vd` (Apache-2.0) pinned to verified immutable SHA
  `ac77a11ff0170a41b771c03264987f8ce2b0d753`.
- Open training datasets: COCO 2017 (CC-BY-4.0) curated via `dataset_builder.py` +
  authorized café footage annotated in CVAT (`till_interaction`).
- NEVER downloads random unlicensed web images and NEVER trains facial recognition.

Usage (on a Linux GPU workstation or Google Colab Free T4):
    pip install torch torchvision transformers pillow onnx onnxruntime
    # Option A — Immediate pretrained Apache-2.0 COCO export (person + cup_tray):
    python -m edge.evaluation.train_rtdetr --export-only \\
        --output edge/models/rtdetr-r18-apache2.onnx

    # Option B — Fine-tune on curated COCO-2017 CC-BY-4.0 + CVAT 3-class café dataset:
    python -m edge.evaluation.train_rtdetr --train \\
        --train-json edge/datasets/cafe_coco/train.json \\
        --val-json edge/datasets/cafe_coco/val.json \\
        --images-dir edge/datasets/cafe_coco/images \\
        --epochs 15 --batch-size 4 \\
        --output edge/models/caffea-rtdetr-r18-apache2.onnx
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any

from edge.evaluation.benchmark import (
    GroundTruthBox,
    PredictedBox,
    evaluate_vision_benchmark,
    save_benchmark_report,
)

logger = logging.getLogger("caffea.edge.train")

DEFAULT_MODEL_ID = "PekingU/rtdetr_r18vd"
# Verified immutable Hugging Face commit SHA (Apache-2.0 license)
DEFAULT_RTDETR_REVISION = "ac77a11ff0170a41b771c03264987f8ce2b0d753"

ALLOWED_LABELS: dict[int, str] = {
    0: "person",
    1: "cup_tray",
    2: "till_interaction",
}


def _validate_pinned_revision(revision: str) -> str:
    rev = revision.strip()
    if not rev or rev.lower() == "main" or len(rev) < 12:
        raise ValueError(
            "Supply-chain security requires pinning an explicit immutable Hugging Face "
            "commit SHA in --revision (never floating 'main')."
        )
    return rev


def export_model_to_onnx(
    model: Any,
    output_path: str | Path,
    *,
    image_size: int = 640,
) -> Path:
    """Export an in-memory PyTorch RT-DETR model to opset-17 ONNX for Edge deployment."""
    import inspect

    import torch  # type: ignore[import-not-found]

    class _RTDetrOnnxWrapper(torch.nn.Module):  # type: ignore[misc]
        def __init__(self, inner: Any) -> None:
            super().__init__()
            self.inner = inner

        def forward(self, pixel_values: Any) -> tuple[Any, Any]:
            outputs = self.inner(pixel_values=pixel_values)
            return outputs.logits, outputs.pred_boxes

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    model_cpu = model.to("cpu")
    model_cpu.eval()
    wrapper = _RTDetrOnnxWrapper(model_cpu)
    wrapper.eval()

    dummy_input = torch.randn(1, 3, image_size, image_size)
    export_kwargs: dict[str, Any] = {
        "input_names": ["pixel_values"],
        "output_names": ["logits", "pred_boxes"],
        "dynamic_axes": {
            "pixel_values": {0: "batch"},
            "logits": {0: "batch"},
            "pred_boxes": {0: "batch"},
        },
        "opset_version": 17,
        "do_constant_folding": True,
    }
    if "dynamo" in inspect.signature(torch.onnx.export).parameters:
        export_kwargs["dynamo"] = False

    with torch.no_grad():
        torch.onnx.export(wrapper, (dummy_input,), str(out), **export_kwargs)

    if not out.exists() or out.stat().st_size == 0:
        raise RuntimeError(f"ONNX export failed to produce a non-empty file at {out}")

    logger.info(
        "Exported Apache-2.0 ONNX model cleanly to %s (%.1f MB)",
        out,
        out.stat().st_size / (1024 * 1024),
    )
    return out


def export_pretrained_rtdetr_to_onnx(
    *,
    model_id: str = DEFAULT_MODEL_ID,
    revision: str = DEFAULT_RTDETR_REVISION,
    output_path: str | Path = "edge/models/rtdetr-r18-apache2.onnx",
    image_size: int = 640,
) -> Path:
    """Export the pinned pretrained Apache-2.0 RT-DETR checkpoint directly to ONNX."""
    from transformers import RTDetrForObjectDetection  # type: ignore[import-not-found]

    pinned = _validate_pinned_revision(revision)
    logger.info("Loading Apache-2.0 checkpoint '%s' (revision=%s)...", model_id, pinned)
    model = RTDetrForObjectDetection.from_pretrained(model_id, revision=pinned)
    return export_model_to_onnx(model, output_path, image_size=image_size)


def train_caffea_rtdetr(
    *,
    train_json: str | Path,
    val_json: str | Path,
    images_dir: str | Path,
    output_onnx: str | Path = "edge/models/caffea-rtdetr-r18-apache2.onnx",
    report_path: str | Path = "edge/models/benchmark_report.json",
    model_id: str = DEFAULT_MODEL_ID,
    revision: str = DEFAULT_RTDETR_REVISION,
    epochs: int = 15,
    batch_size: int = 4,
    learning_rate: float = 1e-4,
    image_size: int = 640,
) -> dict[str, Any]:
    """Fine-tune Apache-2.0 RT-DETR on curated 3-class CAFFÉA COCO JSON and export ONNX."""
    import torch
    from PIL import Image  # type: ignore[import-not-found]
    from torch.utils.data import DataLoader, Dataset  # type: ignore[import-not-found]
    from transformers import (
        RTDetrForObjectDetection,
        RTDetrImageProcessor,
    )

    pinned = _validate_pinned_revision(revision)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    logger.info("Training CAFFÉA RT-DETR (Apache-2.0) on device=%s", device)

    processor = RTDetrImageProcessor.from_pretrained(
        model_id,
        revision=pinned,
        size={"height": image_size, "width": image_size},
    )
    label2id = {v: k for k, v in ALLOWED_LABELS.items()}
    model = RTDetrForObjectDetection.from_pretrained(
        model_id,
        revision=pinned,
        id2label=ALLOWED_LABELS,
        label2id=label2id,
        ignore_mismatched_sizes=True,
    )
    model.to(device)

    img_root = Path(images_dir)

    class _CafeCocoDataset(Dataset):  # type: ignore[misc]
        def __init__(self, json_path: str | Path) -> None:
            raw = json.loads(Path(json_path).read_text(encoding="utf-8"))
            self.images: list[dict[str, Any]] = list(raw.get("images", []))
            self.anns_by_img: dict[int, list[dict[str, Any]]] = {}
            for ann in raw.get("annotations", []):
                self.anns_by_img.setdefault(int(ann["image_id"]), []).append(ann)

        def __len__(self) -> int:
            return len(self.images)

        def __getitem__(self, idx: int) -> dict[str, Any]:
            meta = self.images[idx]
            img_path = img_root / Path(str(meta["file_name"])).name
            image = Image.open(img_path).convert("RGB")
            anns = self.anns_by_img.get(int(meta["id"]), [])
            target = {"image_id": int(meta["id"]), "annotations": anns}
            enc = processor(images=image, annotations=target, return_tensors="pt")
            return {
                "pixel_values": enc["pixel_values"].squeeze(0),
                "labels": enc["labels"][0],
                "meta": meta,
                "raw_anns": anns,
            }

    def _collate(batch: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "pixel_values": torch.stack([b["pixel_values"] for b in batch]),
            "labels": [b["labels"] for b in batch],
            "metas": [b["meta"] for b in batch],
            "raw_anns": [b["raw_anns"] for b in batch],
        }

    train_loader = DataLoader(
        _CafeCocoDataset(train_json),
        batch_size=batch_size,
        shuffle=True,
        collate_fn=_collate,
    )
    val_loader = DataLoader(
        _CafeCocoDataset(val_json),
        batch_size=batch_size,
        shuffle=False,
        collate_fn=_collate,
    )

    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, epochs))

    for epoch in range(1, epochs + 1):
        model.train()
        running_loss = 0.0
        for batch in train_loader:
            pixel_values = batch["pixel_values"].to(device)
            labels = [{k: v.to(device) for k, v in lbl.items()} for lbl in batch["labels"]]
            outputs = model(pixel_values=pixel_values, labels=labels)
            loss = outputs.loss
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=0.5)
            optimizer.step()
            running_loss += float(loss.item())
        scheduler.step()
        avg_loss = running_loss / max(1, len(train_loader))
        logger.info("Epoch %d/%d — train_loss=%.4f", epoch, epochs, avg_loss)

    # Objective validation evaluation (mAP@50 & People Counting MAE)
    model.eval()
    gt_boxes: list[GroundTruthBox] = []
    pred_boxes: list[PredictedBox] = []
    with torch.no_grad():
        for batch in val_loader:
            pixel_values = batch["pixel_values"].to(device)
            outputs = model(pixel_values=pixel_values)
            probs = torch.sigmoid(outputs.logits)
            boxes = outputs.pred_boxes.cpu().tolist()
            scores, class_ids = probs.max(dim=-1)
            scores_list = scores.cpu().tolist()
            cls_list = class_ids.cpu().tolist()

            for meta, raw_anns, b_boxes, b_scores, b_cls in zip(
                batch["metas"],
                batch["raw_anns"],
                boxes,
                scores_list,
                cls_list,
                strict=True,
            ):
                fid = str(meta["id"])
                iw = max(1.0, float(meta["width"]))
                ih = max(1.0, float(meta["height"]))
                for ann in raw_anns:
                    x, y, w, h = ann["bbox"]
                    cname = ALLOWED_LABELS.get(int(ann["category_id"]))
                    if cname:
                        gt_boxes.append(
                            GroundTruthBox(
                                fid,
                                cname,
                                (x + w / 2) / iw,
                                (y + h / 2) / ih,
                                w / iw,
                                h / ih,
                            )
                        )
                for box, sc, cid in zip(b_boxes, b_scores, b_cls, strict=True):
                    if sc < 0.35:
                        continue
                    cname = ALLOWED_LABELS.get(int(cid))
                    if cname:
                        pred_boxes.append(
                            PredictedBox(fid, cname, box[0], box[1], box[2], box[3], float(sc))
                        )

    report = evaluate_vision_benchmark(gt_boxes, pred_boxes)
    save_benchmark_report(report, report_path)
    export_model_to_onnx(model, output_onnx, image_size=image_size)
    logger.info("Validation benchmark saved to %s: %s", report_path, json.dumps(report))
    return report


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="CAFFÉA Apache-2.0 RT-DETR Training & ONNX Export")
    parser.add_argument("--model-id", default=DEFAULT_MODEL_ID)
    parser.add_argument(
        "--revision",
        default=DEFAULT_RTDETR_REVISION,
        help="Pinned immutable Hugging Face commit SHA",
    )
    parser.add_argument("--output", default="edge/models/rtdetr-r18-apache2.onnx")
    parser.add_argument("--report", default="edge/models/benchmark_report.json")
    parser.add_argument("--image-size", type=int, default=640)
    parser.add_argument("--export-only", action="store_true")
    parser.add_argument("--train", action="store_true")
    parser.add_argument("--train-json", default="")
    parser.add_argument("--val-json", default="")
    parser.add_argument("--images-dir", default="")
    parser.add_argument("--epochs", type=int, default=15)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--lr", type=float, default=1e-4)
    args = parser.parse_args()

    if args.export_only:
        export_pretrained_rtdetr_to_onnx(
            model_id=args.model_id,
            revision=args.revision,
            output_path=args.output,
            image_size=args.image_size,
        )
    elif args.train:
        if not args.train_json or not args.val_json or not args.images_dir:
            raise SystemExit("--train requires --train-json, --val-json, and --images-dir.")
        train_caffea_rtdetr(
            train_json=args.train_json,
            val_json=args.val_json,
            images_dir=args.images_dir,
            output_onnx=args.output,
            report_path=args.report,
            model_id=args.model_id,
            revision=args.revision,
            epochs=args.epochs,
            batch_size=args.batch_size,
            learning_rate=args.lr,
            image_size=args.image_size,
        )
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
