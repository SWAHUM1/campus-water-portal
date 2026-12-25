from __future__ import annotations

import csv
import json
import random
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class DatasetSplit:
    train: list[dict[str, Any]]
    validation: list[dict[str, Any]]
    test: list[dict[str, Any]]

    def asset_ids(self) -> dict[str, set[str]]:
        return {
            "train": {str(row["asset_id"]) for row in self.train},
            "validation": {str(row["asset_id"]) for row in self.validation},
            "test": {str(row["asset_id"]) for row in self.test},
        }

    def assert_asset_disjoint(self) -> None:
        groups = self.asset_ids()
        overlap = (
            (groups["train"] & groups["validation"])
            | (groups["train"] & groups["test"])
            | (groups["validation"] & groups["test"])
        )
        if overlap:
            raise ValueError(f"Assets leak across splits: {sorted(overlap)}")


def read_manifest(
    path: str | Path, required_columns: Iterable[str]
) -> list[dict[str, str]]:
    manifest = Path(path)
    if not manifest.is_file():
        raise FileNotFoundError(f"Manifest not found: {manifest}")
    with manifest.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("Manifest is empty")
        missing = [
            column for column in required_columns if column not in reader.fieldnames
        ]
        if missing:
            raise ValueError(f"Manifest is missing required columns: {missing}")
        rows = [dict(row) for row in reader]
    if not rows:
        raise ValueError("Manifest has no data rows")
    return rows


def _split_assets(
    asset_ids: list[str],
    *,
    seed: int,
    validation_fraction: float,
    test_fraction: float,
) -> tuple[set[str], set[str], set[str]]:
    shuffled = sorted(asset_ids)
    random.Random(seed).shuffle(shuffled)
    total = len(shuffled)
    minimum = 3 if test_fraction > 0 else 2
    if total < minimum:
        raise ValueError(
            f"At least {minimum} distinct assets are required for this asset-disjoint split"
        )
    test_count = max(1, round(total * test_fraction)) if test_fraction > 0 else 0
    validation_count = max(1, round(total * validation_fraction))
    if test_count + validation_count >= total:
        validation_count = 1
        test_count = 1 if test_fraction > 0 else 0
    if total - validation_count - test_count < 1:
        raise ValueError("Not enough assets for a non-empty training split")
    train = set(shuffled[: total - validation_count - test_count])
    validation = set(
        shuffled[total - validation_count - test_count : total - test_count]
    )
    test = set(shuffled[total - test_count :])
    return train, validation, test


def split_by_asset(
    rows: list[dict[str, Any]],
    *,
    seed: int = 42,
    validation_fraction: float = 0.15,
    test_fraction: float = 0.15,
) -> DatasetSplit:
    assets = sorted({str(row["asset_id"]) for row in rows})
    train_ids, validation_ids, test_ids = _split_assets(
        assets,
        seed=seed,
        validation_fraction=validation_fraction,
        test_fraction=test_fraction,
    )
    split = DatasetSplit(
        train=[row for row in rows if str(row["asset_id"]) in train_ids],
        validation=[row for row in rows if str(row["asset_id"]) in validation_ids],
        test=[row for row in rows if str(row["asset_id"]) in test_ids],
    )
    split.assert_asset_disjoint()
    return split


def split_by_asset_and_date(
    rows: list[dict[str, Any]],
    *,
    date_column: str = "observed_at",
    holdout_date: str | None = None,
    seed: int = 42,
    validation_fraction: float = 0.15,
    test_fraction: float = 0.15,
) -> DatasetSplit:
    if not holdout_date:
        return split_by_asset(
            rows,
            seed=seed,
            validation_fraction=validation_fraction,
            test_fraction=test_fraction,
        )
    cutoff = date.fromisoformat(holdout_date)
    test_asset_ids = {
        str(row["asset_id"])
        for row in rows
        if date.fromisoformat(str(row[date_column])[:10]) >= cutoff
    }
    if not test_asset_ids:
        raise ValueError(f"No rows on or after holdout date {holdout_date}")
    remaining = [row for row in rows if str(row["asset_id"]) not in test_asset_ids]
    if not remaining:
        raise ValueError("Holdout date leaves no training or validation rows")
    train_val = split_by_asset(
        remaining,
        seed=seed,
        validation_fraction=validation_fraction,
        test_fraction=0.0,
    )
    split = DatasetSplit(
        train=train_val.train,
        validation=train_val.validation,
        test=[row for row in rows if str(row["asset_id"]) in test_asset_ids],
    )
    split.assert_asset_disjoint()
    return split


def split_summary(split: DatasetSplit) -> dict[str, Any]:
    groups = split.asset_ids()
    return {
        "rows": {
            "train": len(split.train),
            "validation": len(split.validation),
            "test": len(split.test),
        },
        "assets": {name: len(values) for name, values in groups.items()},
    }


def write_metadata(artifact_path: str | Path, metadata: dict[str, Any]) -> Path:
    artifact = Path(artifact_path)
    sidecar = artifact.with_suffix(artifact.suffix + ".json")
    sidecar.write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return sidecar
