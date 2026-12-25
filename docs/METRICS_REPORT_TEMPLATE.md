# Metrics report template

Use this template for any project report. Fill only values you actually measured on a
held-out campus test set split by asset/date. Leave unavailable rows as "not measured";
never substitute synthetic, demo, or fixture numbers.

## 1. Data and split

| Item | Value |
|---|---|
| Campuses / assets in dataset | |
| Labelled photos | |
| Train / validation / test split | assets: __ / __ / __ |
| Holdout date range (if used) | |
| Dataset sources and licences | |

## 2. Photo classifier (held-out test set)

| Metric | Value |
|---|---|
| Overall accuracy | |
| Macro-F1 | |
| `blocked` recall | |
| `overflow` recall | |
| PR-AUC (blocked) | |
| PR-AUC (overflow) | |
| Confusion matrix | |
| ONNX model version / hash | |

## 3. Risk model

| Metric | Value |
|---|---|
| Model version (`rules-v1` or LightGBM) | |
| Positive / negative rows | |
| PR-AUC | |
| Recall in top 10% risk-ranked assets | |
| Calibration note | |
| Provenance / weather data quality | |

## 4. Operational outcomes

| Metric | Baseline | Current |
|---|---|---|
| Ticket acknowledgement time | | |
| Ticket resolution time | | |
| Assets logged (%) | | |
| Geotags within 5 m (%) | | |

## 5. Unavailable / not verified

List anything that was not measured, for example: live SMTP, live Open-Meteo, duplicate
review precision, hotspot usefulness, backup/restore rehearsal, multi-worker rate limiting.

## 6. Demo and synthetic data

State explicitly that `scripts/seed_demo.py` data is synthetic and excluded from every
metric above.
