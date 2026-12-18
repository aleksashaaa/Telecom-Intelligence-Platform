# TelecomTS parquet — window EDA

EDA for the TelecomTS window-level feature table.

**Input:** `data/network/telecomts_chunks.parquet` (32,000 rows × 254 columns; built by `network/build_dataset.py`).
One row = one 128-step window (≈ 12.7 s at 10 Hz) from one of 33 captures. The parquet has summary statistics per window, **not** the raw 100 ms series.

**Run:** the notebook is self-contained and writes nothing to disk (all tables/figures are inline).
Build the parquet input first if it is missing, then run the notebook from `Telecom-Intelligence-Platform/`:

```bash
pip install -r requirements.txt
python -m network.build_dataset
jupyter nbconvert --to notebook --execute --inplace notebooks/network/02_window_eda.ipynb
```

## Files

```
Telecom-Intelligence-Platform/
├── network/build_dataset.py                # rebuilds the parquet from chunked.jsonl
├── notebooks/network/02_window_eda.ipynb   # self-contained executed notebook (markdown + outputs)
└── data/network/telecomts_chunks.parquet   # input data (32,000 × 254, 18.6 MB)
```

`02_window_eda.ipynb` is already executed: 15 code cells, 11 inline figures and tables inline, no errors.

## Inline outputs

Everything below is displayed inline in `02_window_eda.ipynb`; no output files are written. Names are
logical labels, not file paths.

### Figures

| Figure                            | Shows                                                                                                        |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| `fig_01_anomaly_types.png`        | Counts of 1,235 anomalous windows by 11 anomaly types                                                        |
| `fig_02_scenario_class_split.png` | Normal vs anomalous windows per scenario (log scale) — shows perfect class separation by file/scenario       |
| `fig_03_window_overlap.png`       | Distribution of start-time gaps; 3.2 s stride vs 12.7 s window                                               |
| `fig_04_anomaly_duration.png`     | Anomaly duration inside windows; full-window share by type                                                   |
| `fig_05_shift_heatmap.png`        | Robust z-shift of 16 KPI means per anomaly type vs normal                                                    |
| `fig_06_kpi_boxplots.png`         | KPI window-mean distributions by anomaly type (RSRP, DL_BLER, UL_SNR, TX_Bytes, UL_NPRB, DL_NumberOfPackets) |
| `fig_07_correlation.png`          | Correlation matrix of 16 KPI window means (normal windows)                                                   |
| `fig_08_protocol_shares.png`      | UL/DL protocol shares (TCP/UDP/other/missing) by class                                                       |
| `fig_09_dl_bler_glitch.png`       | `DL_BLER__max` distribution; 2,650 windows above 1.0                                                         |
| `fig_10_context_entanglement.png` | Anomaly type × zone counts (Jamming only in Zone A)                                                          |
| `fig_11_affected_kpis.png`        | % of windows per anomaly type listing each KPI in `affected_kpis`                                            |

### Tables

| Table                                        | Contents                                                                                                     |
| -------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| `column_catalog.csv`                         | Every column: dtype, unique count, missing, constant flag, group, `model_feature_allowed` flag, leakage note |
| `key_numbers.csv`                            | All scalar metrics used in the report                                                                        |
| `data_quality_issues.csv`                    | Out-of-range values, identical columns, naming mismatch, constant `zero_share` columns                       |
| `anomaly_types.csv`                          | Counts, share, median affected KPI count per type                                                            |
| `scenario_summary.csv`                       | Per scenario: files, windows, anomalous count, rate, types                                                   |
| `file_inventory.csv`                         | Per file: chunk count, span, median gap, Spearman(chunk, start_time), anomaly composition                    |
| `file_calendar.csv`                          | Synthetic calendar date range per file                                                                       |
| `start_time_gaps.csv`                        | Exact gap histogram between consecutive windows within files                                                 |
| `context_vs_anomaly.csv`                     | Anomaly rate for each file/scenario/split/zone/application/mobility/congestion value                         |
| `scenario_class_crosstab.csv`                | Normal vs anomalous counts per scenario                                                                      |
| `anomaly_type_by_zone.csv`                   | Anomaly type × zone count matrix                                                                             |
| `anomaly_duration_by_type.csv`               | Duration stats, full-window %, short anomalies per type                                                      |
| `affected_kpis_by_type.csv`                  | % of windows per anomaly type affecting each KPI                                                             |
| `ticket_summary.csv`, `ticket_templates.csv` | Ticket template counts and preview per anomaly type                                                          |
| `robust_shift_by_type.csv`                   | Median robust z-shift of KPI means per anomaly type                                                          |
| `zero_share_by_class.csv`                    | Mean zero-share per KPI by class                                                                             |
| `high_correlation_pairs.csv`                 | Feature pairs with \|r\| ≥ 0.98 (top 100)                                                                    |
| `protocol_share_by_class.csv`                | Protocol share means by class                                                                                |

## Findings

### From the guide, verified in the script

1. **Heavy imbalance** — 1,235 / 32,000 windows anomalous = **3.86%** (normal:anomalous ≈ 24.9:1).
2. **75% window overlap** — most common gap between consecutive windows within a file is 3.2 s (30,610 of 31,967 pairs = 95.75%) against a 12.7 s window → stride 32 of 128 steps. 99.77% of consecutive pairs overlap in time. Random train/test splits leak.
3. **`chunk` is not time order** — mean Spearman(chunk, start_time) per file = **-0.0091**. Sort by `start_time` within a file.
4. **Synthetic calendar** — `start_time` spans 2025-01-01 → 2037-04-08 across 32 distinct dates (different date per capture). Only relative offsets inside a file are meaningful.
5. **Label/context entanglement** — all `anomalous/*` scenarios contain 0 normal windows and all `normal/*` scenarios contain 0 anomalous windows (perfect separation by file/scenario). Jamming exists only in Zone A.
6. **Tickets are templates** — each of the 11 anomaly types has exactly 1 unique ticket text. `troubleshooting_ticket` is a label in disguise, never a feature.
7. **Partial-window anomalies** — only 593 / 1,235 (48.0%) span all 128 steps; 61 windows have duration ≤ 10 steps; median duration 121 steps. Window-level statistics dilute short anomalies (e.g. Antenna Failure full-window share is only 16.8%, Faulty Handover 12.5%).
8. **Range and naming glitches** — `DL_BLER__max` > 1 in 2,650 windows (max 1.1816); `application` says `Youtube` while paths say `YouTube`; `anomaly_present` == `anomaly_exists`; `RSRP__zero_share`, `UL_NPRB__zero_share`, `UL_SNR__zero_share` are constant 0. Also: 3 identical `*__zero_share` columns, 100 feature pairs with |r| ≥ 0.98, 5 constant columns total.

### Additional points computed here

- Windows per file range 66–3,007 (median 309); six `normal/stationary/*/no_congestion` files dominate the dataset.
- Zone distribution: unlike Jamming (Zone A only), every synthetic anomaly type appears in all three zones (inline table `anomaly_type_by_zone` and figure `fig_10_context_entanglement`).
- Protocol channels are mostly TCP + `other`, with ~1% UDP. Missing-value share is much higher on anomalous windows (7.3% UL / 7.8% DL) than normal (~0.1%) — inspect whether this is a dataset artifact before treating it as a feature (`protocol_share_by_class.csv`).
- `zero_share` is informative for `DL_BLER` (~half of raw values are 0) but constant 0 for `RSRP`, `UL_NPRB`, `UL_SNR`.

## Modeling implications

- **Split by file/scenario**, not random windows. For an unseen-anomaly claim, hold out entire anomaly types/scenarios.
- **Never feed as features:** `fragment_id`, `dataset_id`, `file`, `split`, `scenario`, `chunk`, `start_time`, `end_time`, `sampling_rate`, `application`, `zone`, `mobility`, `congestion`, `anomaly_*`, `duration_*`, `affected_kpis`, `troubleshooting_ticket`.
- **Use `column_catalog.csv` `model_feature_allowed`** (229 candidates, excludes constants); then drop near-duplicate/collinear features.
- **Metrics:** PR-AUC, per-class recall, confusion matrix; accuracy is meaningless at 3.86% positives.
- **Scaling:** fit inside the pipeline on training-normal data only. Raw KPI scales differ by ~10⁶×; `log1p` bytes/packets/buffer, robust scaling for the rest.
- **Short anomalies:** window statistics dilute 52% of anomalies; add boundary/order features or use raw 128-step windows for reconstruction/localization models.
- **Waveforms:** not in the parquet; read them from `TelecomTS/<file>` (the matching `processed/chunked.jsonl`), record line `chunk`, field `KPIs`.
