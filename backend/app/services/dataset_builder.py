"""Builds YOLO-format datasets from expert-annotated task photos."""
import logging
import shutil
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)


def build_yolo_dataset(
    photos: list[dict],
    dataset_name: str,
    output_dir: Path,
    class_names: list[str],
    split: float = 0.9,
) -> dict:
    """
    Generate a YOLO-format dataset from annotated photos.

    Each photo dict: {id, file_path, original_name, auto_detections: [{class_id, conf, bbox: [x, y, w, h]}]}
    bbox expected as normalized [x_center, y_center, width, height] 0..1

    Creates standard YOLO directory structure:
      dataset_name/
        train/images/00000.jpg
        train/labels/00000.txt
        val/images/00001.jpg
        val/labels/00001.txt
        data.yaml

    Returns: {dataset_yaml_path, total_images, train_count, val_count}
    """
    src_dir = output_dir / dataset_name
    # Remove stale dataset if exists to avoid leftover files
    if src_dir.exists():
        shutil.rmtree(src_dir)

    # Standard YOLO directory structure:
    #   dataset_name/
    #     train/images/00000.jpg
    #     train/labels/00000.txt
    #     val/images/00001.jpg
    #     val/labels/00001.txt
    #     data.yaml
    train_images = src_dir / "train" / "images"
    train_labels = src_dir / "train" / "labels"
    val_images = src_dir / "val" / "images"
    val_labels = src_dir / "val" / "labels"
    for d in (train_images, train_labels, val_images, val_labels):
        d.mkdir(parents=True, exist_ok=True)

    # Pre-scan photos to determine which are valid and compute split point
    valid_photos = []
    for i, photo in enumerate(photos):
        src = Path(photo["file_path"])
        if not src.exists():
            logger.warning("Missing image %s, skipping", photo["file_path"])
            continue
        valid_photos.append((i, photo))

    if not valid_photos:
        raise ValueError("No valid images found in selected tasks")

    split_idx = max(1, int(len(valid_photos) * split))
    train_entries = valid_photos[:split_idx]
    val_entries = valid_photos[split_idx:]

    def _write_entry(photo_idx: int, photo: dict, img_dir: Path, lbl_dir: Path, seq: int):
        src = Path(photo["file_path"])
        ext = src.suffix or ".jpg"
        file_name = f"{seq:05d}{ext}"
        label_name = f"{seq:05d}.txt"

        detections = photo.get("expert_detections") or photo.get("auto_detections") or []
        label_text = ""
        for det in detections:
            bbox = det.get("bbox", [])
            if len(bbox) != 4:
                continue
            class_id = det.get("class_id", 0)
            label_text += f"{class_id} {bbox[0]:.6f} {bbox[1]:.6f} {bbox[2]:.6f} {bbox[3]:.6f}\n"

        shutil.copy2(str(src), str(img_dir / file_name))
        (lbl_dir / label_name).write_text(label_text)

    for seq, (_, photo) in enumerate(train_entries):
        _write_entry(0, photo, train_images, train_labels, seq)
    for seq, (_, photo) in enumerate(val_entries):
        _write_entry(0, photo, val_images, val_labels, seq)

    # Generate data.yaml with relative paths (standard YOLO format)
    # YOLO resolves relative paths relative to the YAML file's directory
    # YAML at dataset-vfire/data.yaml → "train/images" resolves to dataset-vfire/train/images
    yaml_path = src_dir / "data.yaml"
    yaml_data = {
        "train": "train/images",
        "val": "val/images",
        "nc": len(class_names),
        "names": class_names,
    }
    with open(yaml_path, "w") as f:
        yaml.dump(yaml_data, f, default_flow_style=False, allow_unicode=True)

    total = len(train_entries) + len(val_entries)
    logger.info(
        "Dataset %s: %d images (%d train, %d val), yaml=%s",
        dataset_name, total, len(train_entries), len(val_entries), yaml_path,
    )

    return {
        "dataset_yaml_path": str(yaml_path),
        "total_images": total,
        "train_count": len(train_entries),
        "val_count": len(val_entries),
    }
