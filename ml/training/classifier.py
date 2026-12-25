from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.ml.contracts import CLASS_NAMES, IMAGE_SIZE
from common import (
    read_manifest,
    split_by_asset_and_date,
    split_summary,
    write_metadata,
)

REQUIRED_COLUMNS = ("path", "label", "asset_id", "observed_at")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Train the EfficientNet-B0 photo classifier"
    )
    parser.add_argument(
        "--manifest", required=True, help="CSV with path,label,asset_id,observed_at"
    )
    parser.add_argument("--output-dir", default="ml/artifacts/photo_classifier")
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--learning-rate", type=float, default=3e-4)
    parser.add_argument("--weight-decay", type=float, default=1e-4)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument(
        "--holdout-date",
        default=None,
        help="Optional YYYY-MM-DD cutoff; assets with rows on/after it form the test set",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Validate and print the split only"
    )
    return parser.parse_args()


def validate_rows(rows: list[dict[str, str]]) -> None:
    labels = {row["label"] for row in rows}
    unknown = labels - set(CLASS_NAMES)
    if unknown:
        raise ValueError(
            f"Unknown labels {sorted(unknown)}; expected {list(CLASS_NAMES)}"
        )
    missing = [row["path"] for row in rows if not Path(row["path"]).is_file()]
    if missing:
        preview = ", ".join(missing[:5])
        raise FileNotFoundError(f"{len(missing)} image paths do not exist: {preview}")


def build_model():
    from torch import nn
    from torchvision.models import EfficientNet_B0_Weights, efficientnet_b0

    model = efficientnet_b0(weights=EfficientNet_B0_Weights.IMAGENET1K_V1)
    model.classifier[1] = nn.Linear(model.classifier[1].in_features, len(CLASS_NAMES))
    return model


def build_transforms():
    from torchvision import transforms

    normalize = transforms.Normalize(
        mean=(0.485, 0.456, 0.406),
        std=(0.229, 0.224, 0.225),
    )
    train = transforms.Compose(
        [
            transforms.RandomResizedCrop(IMAGE_SIZE, scale=(0.7, 1.0)),
            transforms.RandomHorizontalFlip(),
            transforms.ColorJitter(brightness=0.15, contrast=0.15, saturation=0.1),
            transforms.ToTensor(),
            normalize,
        ]
    )
    evaluate = transforms.Compose(
        [
            transforms.Resize(256),
            transforms.CenterCrop(IMAGE_SIZE),
            transforms.ToTensor(),
            normalize,
        ]
    )
    return train, evaluate


class ManifestDataset:
    def __init__(self, rows, transform):
        self.rows = rows
        self.transform = transform

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, index):
        from PIL import Image

        row = self.rows[index]
        with Image.open(row["path"]) as image:
            tensor = self.transform(image.convert("RGB"))
        return tensor, CLASS_NAMES.index(row["label"])


def evaluate(model, loader, device):
    import numpy as np
    import torch
    from sklearn.metrics import accuracy_score, classification_report, confusion_matrix

    model.eval()
    predictions: list[int] = []
    targets: list[int] = []
    with torch.no_grad():
        for images, labels in loader:
            logits = model(images.to(device))
            predictions.extend(torch.argmax(logits, dim=1).cpu().tolist())
            targets.extend(labels.tolist())
    report = classification_report(
        targets,
        predictions,
        labels=list(range(len(CLASS_NAMES))),
        target_names=list(CLASS_NAMES),
        output_dict=True,
        zero_division=0,
    )
    return {
        "accuracy": float(accuracy_score(targets, predictions)),
        "macro_f1": float(report["macro avg"]["f1-score"]),
        "per_class": {
            name: {
                "precision": float(report[name]["precision"]),
                "recall": float(report[name]["recall"]),
                "f1": float(report[name]["f1-score"]),
                "support": int(report[name]["support"]),
            }
            for name in CLASS_NAMES
        },
        "confusion_matrix": confusion_matrix(
            targets,
            predictions,
            labels=list(range(len(CLASS_NAMES))),
        ).tolist(),
        "class_order": list(CLASS_NAMES),
        "prediction_count": int(np.asarray(predictions).size),
    }


def train(args, split):
    import torch
    from torch import nn
    from torch.utils.data import DataLoader

    train_transform, evaluate_transform = build_transforms()
    train_dataset = ManifestDataset(split.train, train_transform)
    validation_dataset = ManifestDataset(split.validation, evaluate_transform)
    test_dataset = ManifestDataset(split.test, evaluate_transform)
    train_loader = DataLoader(
        train_dataset,
        batch_size=args.batch_size,
        shuffle=True,
        num_workers=args.workers,
    )
    validation_loader = DataLoader(
        validation_dataset,
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=args.workers,
    )
    test_loader = DataLoader(
        test_dataset,
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=args.workers,
    )

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = build_model().to(device)
    counts = Counter(row["label"] for row in split.train)
    weights = torch.tensor(
        [
            len(split.train) / (len(CLASS_NAMES) * max(1, counts.get(name, 0)))
            for name in CLASS_NAMES
        ],
        dtype=torch.float32,
        device=device,
    )
    criterion = nn.CrossEntropyLoss(weight=weights)
    optimizer = torch.optim.AdamW(
        model.parameters(),
        lr=args.learning_rate,
        weight_decay=args.weight_decay,
    )
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=args.epochs)
    best_val_loss = float("inf")
    best_state = None
    history = []
    for epoch in range(1, args.epochs + 1):
        model.train()
        running_loss = 0.0
        seen = 0
        for images, labels in train_loader:
            images = images.to(device)
            labels = labels.to(device)
            optimizer.zero_grad(set_to_none=True)
            logits = model(images)
            loss = criterion(logits, labels)
            loss.backward()
            optimizer.step()
            running_loss += float(loss.item()) * labels.size(0)
            seen += labels.size(0)
        scheduler.step()
        model.eval()
        validation_loss = 0.0
        validation_seen = 0
        with torch.no_grad():
            for images, labels in validation_loader:
                images = images.to(device)
                labels = labels.to(device)
                validation_loss += float(
                    criterion(model(images), labels).item()
                ) * labels.size(0)
                validation_seen += labels.size(0)
        entry = {
            "epoch": epoch,
            "train_loss": running_loss / max(1, seen),
            "validation_loss": validation_loss / max(1, validation_seen),
        }
        history.append(entry)
        print(json.dumps(entry))
        if entry["validation_loss"] < best_val_loss:
            best_val_loss = entry["validation_loss"]
            best_state = {
                key: value.detach().cpu() for key, value in model.state_dict().items()
            }

    if best_state is None:
        raise RuntimeError("Training produced no checkpoint")
    model.load_state_dict(best_state)
    validation_metrics = evaluate(model, validation_loader, device)
    test_metrics = evaluate(model, test_loader, device)
    return model, history, validation_metrics, test_metrics, device


def export_onnx(model, path: Path, device):
    import torch

    model.eval()
    dummy = torch.zeros(1, 3, IMAGE_SIZE, IMAGE_SIZE, device=device)
    torch.onnx.export(
        model,
        dummy,
        path,
        input_names=["images"],
        output_names=["logits"],
        dynamic_axes={"images": {0: "batch"}, "logits": {0: "batch"}},
        opset_version=17,
    )


def main() -> None:
    args = parse_args()
    rows = read_manifest(args.manifest, REQUIRED_COLUMNS)
    validate_rows(rows)
    split = split_by_asset_and_date(
        rows,
        date_column="observed_at",
        holdout_date=args.holdout_date,
        seed=args.seed,
    )
    summary = split_summary(split)
    print(json.dumps({"split": summary, "class_order": list(CLASS_NAMES)}, indent=2))
    if args.dry_run:
        return
    if not split.train or not split.validation or not split.test:
        raise ValueError("Every split needs at least one row")

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    model, history, validation_metrics, test_metrics, device = train(args, split)
    artifact = output_dir / "photo_classifier.onnx"
    export_onnx(model, artifact, device)
    version = f"photo-classifier-{datetime.now(UTC):%Y%m%d%H%M%S}"
    metadata = {
        "kind": "photo_classifier",
        "version": version,
        "demo": False,
        "provenance": {
            "manifest": str(Path(args.manifest).resolve()),
            "holdout_date": args.holdout_date,
            "seed": args.seed,
            "split": summary,
            "backbone": "efficientnet_b0",
            "pretraining": "imagenet",
            "input": "RGB 224x224 center crop, ImageNet normalization",
        },
        "metrics": {
            "validation": validation_metrics,
            "test": test_metrics,
            "notes": "Asset-disjoint split; per-class recall includes blocked and overflow.",
        },
        "history": history,
        "trained_at": datetime.now(UTC).isoformat(),
    }
    sidecar = write_metadata(artifact, metadata)
    (output_dir / "metrics.json").write_text(
        json.dumps(metadata["metrics"], indent=2), encoding="utf-8"
    )
    print(f"Wrote {artifact} and {sidecar}")
    print("Test metrics:")
    print(json.dumps(test_metrics, indent=2))


if __name__ == "__main__":
    main()
