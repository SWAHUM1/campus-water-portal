from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.ml.contracts import FEATURE_NAMES
from common import (
    read_manifest,
    split_by_asset_and_date,
    split_summary,
    write_metadata,
)

TARGET = "blocked_or_overflow_next_7d"
REQUIRED_COLUMNS = ("asset_id", "observed_at", TARGET, *FEATURE_NAMES)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train the 7-day blockage risk model")
    parser.add_argument(
        "--manifest", required=True, help="CSV with feature, target, and split columns"
    )
    parser.add_argument("--output-dir", default="ml/artifacts/risk_model")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--validation-fraction", type=float, default=0.15)
    parser.add_argument("--test-fraction", type=float, default=0.15)
    parser.add_argument("--min-positives", type=int, default=30)
    parser.add_argument("--min-negatives", type=int, default=50)
    parser.add_argument("--holdout-date", default=None)
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def read_rows(path: str) -> list[dict[str, float | int | str]]:
    raw = read_manifest(path, REQUIRED_COLUMNS)
    rows: list[dict[str, float | int | str]] = []
    for index, row in enumerate(raw, start=2):
        parsed: dict[str, float | int | str] = {
            "asset_id": row["asset_id"],
            "observed_at": row["observed_at"],
        }
        for column in (*FEATURE_NAMES, TARGET):
            try:
                parsed[column] = float(row[column])
            except ValueError as exc:
                raise ValueError(f"Row {index} column {column} is not numeric") from exc
        target = int(parsed[TARGET])
        if target not in (0, 1):
            raise ValueError(f"Row {index} target must be 0 or 1")
        parsed[TARGET] = target
        rows.append(parsed)
    return rows


def matrix(rows, *, target: bool):
    features = [[float(row[name]) for name in FEATURE_NAMES] for row in rows]
    if not target:
        return features
    return features, [int(row[TARGET]) for row in rows]


def top_decile_recall(rows, scores) -> float:
    if not rows:
        return 0.0
    latest: dict[str, tuple[str, int, float]] = {}
    for row, score in zip(rows, scores, strict=True):
        asset = str(row["asset_id"])
        observed = str(row["observed_at"])
        current = latest.get(asset)
        if current is None or observed > current[0]:
            latest[asset] = (observed, int(row[TARGET]), float(score))
    ranked = sorted(latest.values(), key=lambda item: item[2], reverse=True)
    top_count = max(1, round(len(ranked) * 0.1))
    positives = sum(item[1] for item in ranked)
    if positives == 0:
        return 0.0
    return sum(item[1] for item in ranked[:top_count]) / positives


def evaluate(rows, scores) -> dict[str, float]:
    from sklearn.metrics import (
        average_precision_score,
        f1_score,
        precision_score,
        recall_score,
        roc_auc_score,
    )

    targets = [int(row[TARGET]) for row in rows]
    predictions = [1 if score >= 0.5 else 0 for score in scores]
    return {
        "pr_auc": float(average_precision_score(targets, scores)),
        "roc_auc": float(roc_auc_score(targets, scores)),
        "accuracy": float(
            sum(a == b for a, b in zip(targets, predictions)) / len(targets)
        ),
        "macro_f1": float(
            f1_score(targets, predictions, average="macro", zero_division=0)
        ),
        "positive_precision": float(
            precision_score(targets, predictions, zero_division=0)
        ),
        "positive_recall": float(recall_score(targets, predictions, zero_division=0)),
        "top_10pct_asset_recall": top_decile_recall(rows, scores),
        "threshold": 0.5,
        "test_rows": len(rows),
        "test_assets": len({str(row["asset_id"]) for row in rows}),
    }


def fit_logistic(train_rows, validation_rows, test_rows):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    x_train, y_train = matrix(train_rows, target=True)
    model = make_pipeline(
        StandardScaler(),
        LogisticRegression(max_iter=2000, class_weight="balanced", random_state=42),
    )
    model.fit(x_train, y_train)
    validation_scores = model.predict_proba(matrix(validation_rows, target=False))[
        :, 1
    ].tolist()
    test_scores = model.predict_proba(matrix(test_rows, target=False))[:, 1].tolist()
    return (
        model,
        evaluate(validation_rows, validation_scores),
        evaluate(test_rows, test_scores),
    )


def fit_lightgbm(train_rows, validation_rows, test_rows, seed: int):
    import lightgbm as lgb

    x_train, y_train = matrix(train_rows, target=True)
    model = lgb.LGBMClassifier(
        objective="binary",
        n_estimators=400,
        learning_rate=0.03,
        num_leaves=31,
        min_child_samples=20,
        subsample=0.8,
        colsample_bytree=0.8,
        class_weight="balanced",
        random_state=seed,
        n_jobs=2,
        verbosity=-1,
    )
    model.fit(
        x_train,
        y_train,
        feature_name=list(FEATURE_NAMES),
        eval_set=[
            (
                matrix(validation_rows, target=False),
                [int(row[TARGET]) for row in validation_rows],
            )
        ],
        eval_metric="average_precision",
        callbacks=[lgb.early_stopping(50, verbose=False)],
    )
    validation_scores = model.predict_proba(matrix(validation_rows, target=False))[
        :, 1
    ].tolist()
    test_scores = model.predict_proba(matrix(test_rows, target=False))[:, 1].tolist()
    return (
        model,
        evaluate(validation_rows, validation_scores),
        evaluate(test_rows, test_scores),
    )


def main() -> None:
    args = parse_args()
    rows = read_rows(args.manifest)
    positives = sum(int(row[TARGET]) for row in rows)
    negatives = len(rows) - positives
    if positives < args.min_positives or negatives < args.min_negatives:
        raise ValueError(
            f"Not enough labelled rows: {positives} positives and {negatives} negatives; "
            f"need at least {args.min_positives} and {args.min_negatives}. "
            "Use rules-v1 until the labelled dataset is sufficient."
        )
    split = split_by_asset_and_date(
        rows,
        date_column="observed_at",
        holdout_date=args.holdout_date,
        seed=args.seed,
        validation_fraction=args.validation_fraction,
        test_fraction=args.test_fraction,
    )
    summary = split_summary(split)
    counts = {
        name: {
            "rows": len(part),
            "positives": sum(int(row[TARGET]) for row in part),
            "assets": len({str(row["asset_id"]) for row in part}),
        }
        for name, part in (
            ("train", split.train),
            ("validation", split.validation),
            ("test", split.test),
        )
    }
    print(json.dumps({"split": summary, "target_counts": counts}, indent=2))
    if args.dry_run:
        return

    for name, part in (
        ("train", split.train),
        ("validation", split.validation),
        ("test", split.test),
    ):
        if not part:
            raise ValueError(f"{name} split is empty")
        classes = {int(row[TARGET]) for row in part}
        if len(classes) < 2:
            raise ValueError(f"{name} split needs both target classes for evaluation")

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    baseline, baseline_validation, baseline_test = fit_logistic(
        split.train, split.validation, split.test
    )
    baseline_path = output_dir / "risk_baseline.joblib"
    import joblib

    joblib.dump(baseline, baseline_path)

    model, validation_metrics, test_metrics = fit_lightgbm(
        split.train,
        split.validation,
        split.test,
        args.seed,
    )
    artifact = output_dir / "risk_model.txt"
    model.booster_.save_model(str(artifact))

    metadata = {
        "kind": "risk_model",
        "version": f"risk-lightgbm-{datetime.now(UTC):%Y%m%d%H%M%S}",
        "demo": False,
        "provenance": {
            "manifest": str(Path(args.manifest).resolve()),
            "holdout_date": args.holdout_date,
            "seed": args.seed,
            "split": summary,
            "target": TARGET,
            "label_note": "Target is a real future 7-day outcome derived from confirmed logs.",
        },
        "feature_names": list(FEATURE_NAMES),
        "metrics": {
            "validation": validation_metrics,
            "test": test_metrics,
            "baseline_logistic_validation": baseline_validation,
            "baseline_logistic_test": baseline_test,
            "notes": (
                "Asset-disjoint split. top_10pct_asset_recall uses each test asset's "
                "latest row. Synthetic rows must never be reported as these metrics."
            ),
        },
        "trained_at": datetime.now(UTC).isoformat(),
    }
    sidecar = write_metadata(artifact, metadata)
    (output_dir / "metrics.json").write_text(
        json.dumps(metadata["metrics"], indent=2), encoding="utf-8"
    )
    print(f"Wrote {artifact}, {baseline_path}, and {sidecar}")
    print("Test metrics:")
    print(json.dumps(test_metrics, indent=2))


if __name__ == "__main__":
    main()
