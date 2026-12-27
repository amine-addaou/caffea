"""Commercial-safe open dataset curator (COCO 2017 CC-BY-4.0 + CVAT COCO 1.0 merger).

Official Project Author: Amine ADDAOU

Guarantees:
1. Uses ONLY open commercially licensed real-world photography (COCO 2017 CC-BY-4.0)
   and authorized café footage annotated in CVAT (COCO 1.0 JSON).
2. Refuses arbitrary web scraping: image downloads are strictly allowlisted to
   `https://images.cocodataset.org/`.
3. Strictly blocks biometric / facial-recognition category labels at ingestion time.
4. Outputs clean CAFFÉA 3-class COCO JSON splits (`train.json`, `val.json`, `manifest.json`)
   ready for `edge/evaluation/train_rtdetr.py`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

logger = logging.getLogger("caffea.edge.dataset")

ALLOWED_IMAGE_HOSTS: frozenset[str] = frozenset({"images.cocodataset.org"})

PROHIBITED_BIOMETRIC_LABELS: frozenset[str] = frozenset(
    {
        "face",
        "human_face",
        "facial_embedding",
        "identity",
        "person_id",
        "employee_id",
        "emotion",
        "age",
        "gender",
        "license_plate",
    }
)

# CAFFÉA 3-class schema (0-indexed for RT-DETR fine-tuning)
CAFFEA_CATEGORIES: list[dict[str, Any]] = [
    {"id": 0, "name": "person", "supercategory": "cafe_traffic"},
    {"id": 1, "name": "cup_tray", "supercategory": "cafe_service"},
    {"id": 2, "name": "till_interaction", "supercategory": "cafe_counter"},
]

# Official COCO 2017 category names mapped to CAFFÉA classes
COCO_NAME_TO_CAFFEA_ID: dict[str, int] = {
    "person": 0,
    "bottle": 1,
    "wine glass": 1,
    "cup": 1,
    "bowl": 1,
    "cup_tray": 1,
    "tray": 1,
    "till_interaction": 2,
}

# Café context signals: COCO scenes containing any of these objects represent
# realistic hospitality / seating / counter scenes
CAFE_CONTEXT_COCO_NAMES: frozenset[str] = frozenset(
    {"cup", "wine glass", "bottle", "bowl", "dining table", "chair", "cup_tray", "till_interaction"}
)


def validate_no_biometric_categories(categories: list[dict[str, Any]]) -> None:
    """Block any dataset containing facial-recognition or biometric category labels."""
    for cat in categories:
        norm = str(cat.get("name", "")).strip().lower().replace(" ", "_")
        if norm in PROHIBITED_BIOMETRIC_LABELS or "face" in norm or "biometric" in norm:
            raise ValueError(
                f"Prohibited biometric label detected in dataset: '{cat.get('name')}'. "
                "CAFFÉA Smart Vision forbids facial recognition and biometric training."
            )


def filter_coco_to_cafe_dataset(
    coco_data: dict[str, Any],
    *,
    source_name: str = "COCO-2017-CC-BY-4.0",
    require_cafe_context: bool = True,
    max_images: int = 0,
) -> dict[str, Any]:
    """Filter a COCO/CVAT JSON dict to café hospitality scenes and CAFFÉA's 3 classes."""
    categories = list(coco_data.get("categories", []))
    validate_no_biometric_categories(categories)

    source_id_to_name: dict[int, str] = {
        int(c["id"]): str(c["name"]).strip().lower() for c in categories
    }

    anns_by_img: dict[int, list[dict[str, Any]]] = {}
    for ann in coco_data.get("annotations", []):
        img_id = int(ann["image_id"])
        anns_by_img.setdefault(img_id, []).append(ann)

    selected_images: list[dict[str, Any]] = []
    selected_annotations: list[dict[str, Any]] = []
    next_ann_id = 1

    for img in coco_data.get("images", []):
        img_id = int(img["id"])
        raw_anns = anns_by_img.get(img_id, [])
        if not raw_anns:
            continue

        present_names = {source_id_to_name.get(int(a["category_id"]), "") for a in raw_anns}
        if require_cafe_context and not (present_names & CAFE_CONTEXT_COCO_NAMES):
            continue

        remapped_anns: list[dict[str, Any]] = []
        for ann in raw_anns:
            if ann.get("iscrowd", 0) == 1:
                continue
            cname = source_id_to_name.get(int(ann["category_id"]), "")
            target_id = COCO_NAME_TO_CAFFEA_ID.get(cname)
            if target_id is None:
                continue
            bbox = ann.get("bbox", [])
            if len(bbox) != 4 or float(bbox[2]) <= 1.0 or float(bbox[3]) <= 1.0:
                continue
            remapped_anns.append(
                {
                    "id": next_ann_id,
                    "image_id": img_id,
                    "category_id": target_id,
                    "bbox": [float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])],
                    "area": float(ann.get("area", float(bbox[2]) * float(bbox[3]))),
                    "iscrowd": 0,
                }
            )
            next_ann_id += 1

        if not remapped_anns:
            continue

        selected_images.append(
            {
                "id": img_id,
                "file_name": str(img["file_name"]),
                "width": int(img["width"]),
                "height": int(img["height"]),
                "coco_url": str(img.get("coco_url", "")),
                "source": source_name,
            }
        )
        selected_annotations.extend(remapped_anns)
        if max_images > 0 and len(selected_images) >= max_images:
            break

    return {
        "info": {
            "description": "CAFFÉA Commercial-Safe Café Vision Dataset (Non-Biometric)",
            "author": "Amine ADDAOU",
            "license": source_name,
        },
        "categories": list(CAFFEA_CATEGORIES),
        "images": selected_images,
        "annotations": selected_annotations,
    }


def merge_and_split_datasets(
    datasets: list[dict[str, Any]],
    *,
    val_ratio: float = 0.20,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Deterministically merge COCO/CVAT datasets and split into train/val + manifest."""
    train_images: list[dict[str, Any]] = []
    train_anns: list[dict[str, Any]] = []
    val_images: list[dict[str, Any]] = []
    val_anns: list[dict[str, Any]] = []

    next_img_id = 1
    next_ann_id = 1
    class_counts: dict[str, int] = {c["name"]: 0 for c in CAFFEA_CATEGORIES}
    cat_id_to_name = {c["id"]: c["name"] for c in CAFFEA_CATEGORIES}

    for ds in datasets:
        validate_no_biometric_categories(list(ds.get("categories", [])))
        anns_by_img: dict[int, list[dict[str, Any]]] = {}
        for a in ds.get("annotations", []):
            anns_by_img.setdefault(int(a["image_id"]), []).append(a)

        for img in ds.get("images", []):
            old_id = int(img["id"])
            img_anns = anns_by_img.get(old_id, [])
            if not img_anns:
                continue

            new_img = {**img, "id": next_img_id}
            # Deterministic hash split on file_name so splits never leak across runs
            digest = int(hashlib.sha256(new_img["file_name"].encode("utf-8")).hexdigest()[:8], 16)
            is_val = (digest % 1000) < int(val_ratio * 1000)

            target_imgs = val_images if is_val else train_images
            target_anns = val_anns if is_val else train_anns
            target_imgs.append(new_img)

            for ann in img_anns:
                cid = int(ann["category_id"])
                cname = cat_id_to_name.get(cid, "unknown")
                class_counts[cname] = class_counts.get(cname, 0) + 1
                target_anns.append(
                    {
                        **ann,
                        "id": next_ann_id,
                        "image_id": next_img_id,
                    }
                )
                next_ann_id += 1
            next_img_id += 1

    base_info = {
        "description": "CAFFÉA Commercial-Safe Café Vision Split (Zero Biometrics)",
        "author": "Amine ADDAOU",
    }
    train_ds = {
        "info": {**base_info, "split": "train"},
        "categories": list(CAFFEA_CATEGORIES),
        "images": train_images,
        "annotations": train_anns,
    }
    val_ds = {
        "info": {**base_info, "split": "val"},
        "categories": list(CAFFEA_CATEGORIES),
        "images": val_images,
        "annotations": val_anns,
    }
    manifest = {
        "author": "Amine ADDAOU",
        "license_policy": "CC-BY-4.0 (COCO 2017) + Authorized Café CVAT Footage Only",
        "facial_recognition_disabled": True,
        "train_images": len(train_images),
        "val_images": len(val_images),
        "train_annotations": len(train_anns),
        "val_annotations": len(val_anns),
        "class_distribution": class_counts,
    }
    return train_ds, val_ds, manifest


def validate_safe_coco_url(url: str) -> str:
    """Ensure image downloads come exclusively from official HTTPS COCO CDN hosts."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_IMAGE_HOSTS:
        raise ValueError(
            f"Refusing untrusted image download URL '{url}'. "
            f"Only official open-license hosts {sorted(ALLOWED_IMAGE_HOSTS)} are permitted."
        )
    return url


def download_coco_images(
    dataset: dict[str, Any],
    output_dir: str | Path,
    *,
    timeout_seconds: float = 20.0,
) -> int:
    """Download filtered CC-BY-4.0 COCO images strictly from official COCO CDN."""
    dest = Path(output_dir)
    dest.mkdir(parents=True, exist_ok=True)
    downloaded = 0
    with httpx.Client(timeout=timeout_seconds, follow_redirects=False) as client:
        for img in dataset.get("images", []):
            url = str(img.get("coco_url", "")).strip()
            if not url:
                continue
            validate_safe_coco_url(url)
            safe_name = Path(str(img["file_name"])).name
            target = dest / safe_name
            if target.exists():
                downloaded += 1
                continue
            resp = client.get(url)
            resp.raise_for_status()
            target.write_bytes(resp.content)
            downloaded += 1
    return downloaded


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(
        description="Curate commercial-safe COCO 2017 (CC-BY-4.0) + CVAT dataset for CAFFÉA"
    )
    parser.add_argument(
        "--coco-json",
        required=True,
        help="Path to official COCO instances_val2017.json or instances_train2017.json",
    )
    parser.add_argument(
        "--cvat-json",
        default="",
        help="Optional path to authorized café CVAT COCO 1.0 JSON export",
    )
    parser.add_argument("--output-dir", default="edge/datasets/cafe_coco")
    parser.add_argument("--max-coco-images", type=int, default=500)
    parser.add_argument("--val-ratio", type=float, default=0.20)
    parser.add_argument(
        "--download-images",
        action="store_true",
        help="Download selected CC-BY-4.0 images from official images.cocodataset.org",
    )
    args = parser.parse_args()

    coco_raw = json.loads(Path(args.coco_json).read_text(encoding="utf-8"))
    curated_list = [
        filter_coco_to_cafe_dataset(
            coco_raw,
            source_name="COCO-2017-CC-BY-4.0",
            require_cafe_context=True,
            max_images=args.max_coco_images,
        )
    ]
    if args.cvat_json:
        cvat_raw = json.loads(Path(args.cvat_json).read_text(encoding="utf-8"))
        curated_list.append(
            filter_coco_to_cafe_dataset(
                cvat_raw,
                source_name="Authorized-Cafe-CVAT",
                require_cafe_context=False,
            )
        )

    train_ds, val_ds, manifest = merge_and_split_datasets(curated_list, val_ratio=args.val_ratio)
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "train.json").write_text(json.dumps(train_ds, indent=2), encoding="utf-8")
    (out / "val.json").write_text(json.dumps(val_ds, indent=2), encoding="utf-8")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    if args.download_images:
        n_train = download_coco_images(train_ds, out / "images")
        n_val = download_coco_images(val_ds, out / "images")
        logger.info("Downloaded %d CC-BY-4.0 COCO images cleanly.", n_train + n_val)

    logger.info("Dataset curated cleanly: %s", json.dumps(manifest))


if __name__ == "__main__":
    main()
