# ML training workspace

This directory trains and exports the two advisory models the API serves. It does
not contain datasets or trained artifacts. Until a real labelled campus dataset is
available, `/api/v1/ai/models` reports the classifier as unavailable and risk
scoring uses `rules-v1`.

## Install

```sh
colima start
backend/.venv/bin/pip install -r ml/requirements.txt
```

`ml/requirements.txt` includes the backend runtime requirements plus PyTorch,
torchvision, and ONNX for training/export. On macOS, LightGBM also needs the
OpenMP runtime: `brew install libomp`. Linux containers generally provide it.

## Photo classifier

The manifest is a CSV with `path,label,asset_id,observed_at`. Labels must be
exactly `blocked`, `clear`, `overflow`, `partial` and paths must exist.

```sh
PYTHONPATH=backend backend/.venv/bin/python ml/training/classifier.py \
  --manifest data/photo_manifest.csv \
  --output-dir ml/artifacts/photo_classifier
```

- Splits are asset-disjoint by default. `--holdout-date YYYY-MM-DD` moves every
  asset with rows on/after the cutoff into the test set and excludes it from
  training/validation.
- `--dry-run` validates paths and prints split counts without training.
- The export is `photo_classifier.onnx` with `photo_classifier.onnx.json`
  metadata. Metrics include per-class recall for `blocked` and `overflow`,
  macro-F1, accuracy, and the canonical class order.
- Set `PHOTO_CLASSIFIER_ONNX_PATH` to the `.onnx` file and restart the API (or
  call `POST /api/v1/ai/reload` as an admin).

## Risk model

The manifest has `asset_id,observed_at,blocked_or_overflow_next_7d` plus the
canonical feature columns:

```text
days_since_inspect,blocked_count_90d,last_status_code,rain_3d_mm,rain_7d_mm,asset_type_code
```

```sh
PYTHONPATH=backend backend/.venv/bin/python ml/training/risk.py \
  --manifest data/risk_rows.csv \
  --output-dir ml/artifacts/risk_model
```

- The script refuses to train below `--min-positives 30` and
  `--min-negatives 50`; use `rules-v1` until then.
- It compares a logistic baseline with LightGBM and reports PR-AUC, ROC-AUC,
  positive recall, macro-F1, and recall in the top 10% of risk-ranked assets
  (latest row per test asset).
- The export is `risk_model.txt` plus `risk_model.txt.json`; the baseline is
  `risk_baseline.joblib`.
- Set `RISK_MODEL_PATH` to the `.txt` file and restart/reload.

## Honesty rules

- Never report synthetic smoke-test rows as model results.
- Never split by photo; that leaks assets and inflates metrics.
- Keep the canonical class order in training, export, and serving.
- Blur faces/number plates before storage; the API also applies best-effort blur.
