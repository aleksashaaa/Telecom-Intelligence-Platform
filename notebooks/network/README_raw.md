# TelecomTS raw `metrics.csv` — EDA

EDA for the **continuous raw captures** (`data/TelecomTS/**/raw/metrics.csv`), separate from the
window-level parquet EDA in `README_windows.md`. Raw data lives in `data/TelecomTS/` and is ignored
by git; the notebook can also resolve it from `TELECOMTS_ROOT`.

**Input:** 33 raw captures, **1,139,967 rows**, **31.67 h** at 10 Hz (0.1 s step).
Each CSV has 19 columns; the 3 `anomalous/jammer` captures add a 20th `Jamming` column.
24 captures have 9,999 rows (16.7 min), 9 have 99,999 rows (2.78 h).

## Data dictionary: what one row and each column mean

**One row = one 0.1 s sample (10 Hz) from a single capture.** A capture is a continuous recording of one
5G testbed scenario (application, zone, mobility, congestion, anomaly class). Consecutive rows are 0.1 s
apart, so a 9,999-row capture lasts ~16.7 min and a 99,999-row capture ~2.78 h. A row contains `timestamp`,
16 numeric KPIs and 2 protocol labels; jammer captures also carry `Jamming`. Labels such as anomaly type,
zone, application, mobility and congestion are **not** in `metrics.csv` — they come from the path and from
window-level `chunked.jsonl`.

Machine-readable version: built and displayed inline in the notebook (observed ranges are computed from the raw data).

| Column                | Group               | Meaning                                                                                  | Unit / scale                  | Observed (raw rows)                     | Notes                                                                                              |
| --------------------- | ------------------- | ---------------------------------------------------------------------------------------- | ----------------------------- | --------------------------------------- | -------------------------------------------------------------------------------------------------- |
| `timestamp`           | time                | Timestamp of the sample; consecutive rows are 0.1 s apart (10 Hz).                       | datetime (0.1 s step)         | 2025-01-01 → 2037-04-08                 | Synthetic calendar per capture; only within-capture offsets matter.                                |
| `RSRP`                | radio               | Reference Signal Received Power — downlink signal strength at the user device.           | dBm                           | -141 … -48                              | Higher (less negative) = stronger signal; never zero.                                              |
| `DL_BLER`             | link quality        | Downlink Block Error Rate — fraction of failed downlink transport blocks.                | 0..1 fraction                 | 0 … 1.1816                              | Zero-inflated; out-of-range values > 1 occur.                                                      |
| `DL_MCS`              | link quality        | Downlink Modulation and Coding Scheme index (higher = more bits per symbol).             | MCS index (0–27)              | 0 … 11.61                               | Fractional index values occur.                                                                     |
| `UL_BLER`             | link quality        | Uplink Block Error Rate — fraction of failed uplink transport blocks.                    | 0..1 fraction                 | 0 … 1.0                                 | Zero-inflated.                                                                                     |
| `UL_MCS`              | link quality        | Uplink Modulation and Coding Scheme index.                                               | MCS index (0–27)              | 0 … 27                                  | Fractional index values occur.                                                                     |
| `UL_NPRB`             | resource allocation | Number of uplink Physical Resource Blocks (NPRB) allocated to the user.                  | PRB count                     | 0.09 … 106                              | Never zero.                                                                                        |
| `UL_SNR`              | radio               | Uplink Signal-to-Noise Ratio.                                                            | dB                            | -2.83 … 59.57                           | Never zero.                                                                                        |
| `TX_Bytes`            | traffic             | Bytes transmitted during the 0.1 s sample interval (TX side as recorded by the testbed). | bytes / sample                | 0 … 4.56e8                              | Zero-inflated, heavy-tailed.                                                                       |
| `RX_Bytes`            | traffic             | Bytes received during the 0.1 s sample interval (RX side as recorded by the testbed).    | bytes / sample                | 0 … 1.28e7                              | Zero-inflated, heavy-tailed.                                                                       |
| `Estimated_UL_Buffer` | traffic             | Estimated uplink buffer occupancy — backlog waiting to be transmitted.                   | KB (per dataset descriptions) | 0 … 207,501                             | Zero-inflated, heavy-tailed.                                                                       |
| `PRBs_DL_Current`     | resource allocation | Current number of downlink Physical Resource Blocks in use.                              | PRB count (0–106)             | 0 … 106                                 | Proxy for downlink load.                                                                           |
| `PRBs_UL_Current`     | resource allocation | Current number of uplink Physical Resource Blocks in use.                                | PRB count (0–106)             | 0 … 106                                 | Proxy for uplink load.                                                                             |
| `PRB_Utilization_DL`  | resource allocation | Downlink PRB utilization.                                                                | percentage-like (0–100)       | 0 … 100                                 | Equals `PRBs_DL_Current / 1.06` in normal/jammer captures; breaks in synthetic-anomalous captures. |
| `PRB_Utilization_UL`  | resource allocation | Uplink PRB utilization.                                                                  | percentage-like (0–100)       | 0 … 100                                 | Equals `PRBs_UL_Current / 1.06` in normal/jammer captures; breaks in synthetic-anomalous captures. |
| `UL_Protocol`         | transport           | Uplink transport protocol label for the sample.                                          | TCP / UDP / missing           | TCP 65.0%, UDP 1.29%, missing 33.71%    | Only TCP and UDP occur.                                                                            |
| `UL_NumberOfPackets`  | traffic             | Number of uplink packets observed in the sample interval.                                | packets / sample              | 0 … 10,647.1                            | Zero-inflated.                                                                                     |
| `DL_Protocol`         | transport           | Downlink transport protocol label for the sample.                                        | TCP / UDP / missing           | TCP 61.92%, UDP 1.31%, missing 36.77%   | Only TCP and UDP occur.                                                                            |
| `DL_NumberOfPackets`  | traffic             | Number of downlink packets observed in the sample interval.                              | packets / sample              | 0 … 10,423.4                            | Zero-inflated.                                                                                     |
| `Jamming`             | label               | Ground-truth jammer flag: 1 = jammer active, 0 = inactive.                               | 0 / 1                         | 0: 24,329; 1: 5,668 (3 jammer captures) | Only the 3 `anomalous/jammer` captures have this column (1,871–1,901 active steps each).           |

Helper columns added by `load_raw()` in the notebook (not in the CSV): `file` (relative capture path), `scenario`
(scenario path), `split` (`normal`/`anomalous`), `application_dir` (`File`/`Twitch`/`YouTube`),
`capture_class` (`normal`/`anomalous`) and `has_jamming_flag` (`True` for the 3 jammer captures). They exist
only for grouping/filtering in the analysis.

**Run:**

Open `notebooks/network/01_raw_eda.ipynb` in VS Code/Jupyter and run all cells, or headless from
`Telecom-Intelligence-Platform/`:

```bash
pip install -r requirements.txt
jupyter nbconvert --to notebook --execute --inplace notebooks/network/01_raw_eda.ipynb
```

Takes ~35 s. The notebook is self-contained (no helper module), displays every table and figure inline,
and writes nothing to disk. Set `TELECOMTS_ROOT` if the raw dataset is outside `data/TelecomTS/`.

## Files

```
Telecom-Intelligence-Platform/
├── data/TelecomTS/                     # raw captures (ignored by git)
└── notebooks/network/01_raw_eda.ipynb  # self-contained executed notebook (markdown + outputs)
```

The notebook is already executed: 11 code cells, markdown data dictionary at the top, 10 inline figures and
all tables inline, no errors.

## Inline outputs

Everything below is displayed inline in `01_raw_eda.ipynb`; no output files are written. Names are logical
labels, not file paths.

### Figures

| Figure                          | Shows                                                      |
| ------------------------------- | ---------------------------------------------------------- |
| `fig_01_file_inventory.png`     | Rows per capture (log scale), normal vs anomalous          |
| `fig_02_protocol_missing.png`   | UL/DL protocol missingness by scenario                     |
| `fig_03_zero_share.png`         | Share of raw zeros per KPI, normal vs anomalous            |
| `fig_04_kpi_distributions.png`  | Distributions of 6 key KPIs by capture class               |
| `fig_05_correlation_raw.png`    | Median per-file correlation matrix (normal and anomalous)  |
| `fig_06_autocorrelation.png`    | Median ACF at lag 1 and lag 32 by KPI                      |
| `fig_07_jamming_kpi_shift.png`  | Robust z-shift of KPI medians during jamming               |
| `fig_08_jammer_timeline.png`    | Jammer capture RSRP/DL_BLER timeline with active intervals |
| `fig_09_jammer_bursts.png`      | Zoom on 2 s bursts repeating every ~10 s                   |
| `fig_10_long_capture_drift.png` | 60 s rolling means inside the longest normal capture       |

### Tables

| Table                              | Contents                                                                               |
| ---------------------------------- | -------------------------------------------------------------------------------------- |
| `dictionary`                       | Column meanings, units, observed ranges and notes                                      |
| `file_inventory.csv`               | Per file: scenario, rows, duration, step stats, gaps, Jamming flag, chunk coverage     |
| `missingness_by_column.csv`        | Missing count/share per column                                                         |
| `protocol_counts.csv`              | Value counts of `UL_Protocol` / `DL_Protocol` (TCP, UDP, missing)                      |
| `protocol_missing_by_scenario.csv` | Protocol missingness % per scenario                                                    |
| `kpi_by_class.csv`                 | Mean/std/quantiles/zero-share of 16 KPIs for normal vs anomalous                       |
| `prb_derived_check.csv`            | Per-file deviation of `PRB_Utilization_*` from `PRBs_*_Current / 1.06`                 |
| `data_quality_issues.csv`          | Out-of-range BLER, protocol missingness, label absence, heterogeneity, derived columns |
| `correlation_normal.csv`           | Median per-file KPI correlation matrix, normal captures                                |
| `correlation_anomalous.csv`        | Median per-file KPI correlation matrix, anomalous captures                             |
| `correlation_top_pairs.csv`        | Top 60 KPI pairs by \|median r\| per class                                             |
| `autocorrelation_per_file.csv`     | ACF per file × KPI × lag (1, 2, 5, 10, 20, 32, 64, 128)                                |
| `autocorrelation_median.csv`       | Median ACF per KPI × lag × class                                                       |
| `jamming_intervals.csv`            | Every `Jamming=1` block: start, end, duration                                          |
| `jamming_summary.csv`              | Per jammer file: blocks, active seconds, median/min/max block length, active span      |
| `jamming_kpi_shift.csv`            | Active vs inactive means/p95 and robust median shift per KPI                           |
| `jamming_chunk_vs_raw.csv`         | Raw `Jamming` steps vs chunk-level Jamming labels in `chunked.jsonl`                   |
| `drift_first_vs_last_10pct.csv`    | First vs last 10% mean shift per file × KPI, normalized by class p05–p95 range         |
| `drift_top15.csv`                  | 15 largest drift shifts                                                                |
| `raw_vs_chunked.csv`               | Chunked windows, possible stride-32 windows, coverage % per file                       |
| `key_numbers.csv`                  | Scalar metrics used in the report                                                      |

## Findings

1. **Clean 10 Hz series** — 33 captures, 1,139,967 rows, 31.67 h; 0 gaps above 0.1 s, 0 duplicate
   timestamps, 0 numeric NaN, 0 inf. Timestamps span 2025-01-01 → 2037-04-08 (synthetic calendar; only
   within-capture offsets are meaningful).
2. **Protocol-only missingness** — UL 33.71%, DL 36.77% of rows; observed values are only TCP (~62–65%)
   and UDP (~1.3%). Missingness by scenario is 32.0–37.7% (UL) and 34.4–43.2% (DL).
3. **`DL_BLER` > 1** in **41,153 rows (3.61%)**, max 1.1816 — same glitch as in window aggregates.
4. **`PRB_Utilization_*` is not always derived** — `PRB_Utilization_* = PRBs_*_Current / 1.06` holds in all
   normal and jammer captures (deviation ≤ 0.005, tolerance 0.01), but breaks in **28,768 rows (2.52%)**
   across the 9 `anomalous/synthetic` files (19.5–46.7% of rows per file, max diff 89.2). Do not drop one
   side of the pair without checking use case.
5. **Zero-inflation** — BLER, bytes, packet counts and buffer are heavily zero-inflated; `RSRP`, `UL_SNR`,
   `UL_NPRB` are never zero (`kpi_by_class.csv`).
6. **Weak per-file correlations** — pooled median \|r\| ≈ 0.10 (per-pair median 0.07 normal / 0.06
   anomalous); only 9 normal and 12 anomalous pairs exceed \|r\| = 0.5. Strongest pairs are the PRB
   duplicates (median r = 1.00 normal / 0.74 anomalous) and `TX_Bytes ↔ PRB_Utilization_DL` (~0.96 normal).
7. **Temporal persistence** — lag-1 ACF is high for RSRP, MCS, BLER and TX_Bytes (0.68–0.99 median) but low
   for `UL_SNR` in normal captures (0.26) and ~0.3–0.4 for `RX_Bytes` / `DL_NumberOfPackets`; ACF decays
   within seconds for most KPIs.
8. **`Jamming` flag** — only in 3 jammer captures; 285 blocks, 566.8 s active (18.9% of jammer rows),
   median block 2.0 s, repeating roughly every 10 s. Active-vs-inactive medians barely change (bursts are
   diluted), so raw resolution is required for localization. Chunk-level Jamming labels overstate active
   time by **22,428 steps** (union of chunk-labeled windows vs raw active steps).
9. **Drift inside captures** — 9 / 528 file-KPI first-vs-last-10% shifts exceed one class p05–p95 range
   (max 12.99); largest shifts are in synthetic-anomalous files (Estimated_UL_Buffer, DL_BLER,
   PRB_Utilization_UL, packet counts).
10. **Raw vs chunked** — 32,000 chunked windows total. Normal captures cover a median 100% of possible
    stride-32 windows; anomalous captures only ~31% (selected anomaly windows).

## Modeling implications

- Use raw `metrics.csv` for anomaly localization; 128-step window aggregates dilute 2 s jamming bursts.
- Never pool captures blindly: timestamps are synthetic and scenario baselines differ.
- Only jammer captures have raw labels; synthetic anomaly labels exist only in `chunked.jsonl`.
- Treat protocol missingness explicitly (missing category/indicator or drop), clip/validate `DL_BLER`,
  and verify the PRB utilization/current relationship before removing either column.
- Split by capture/scenario and keep sequence order; window-mean-only models lose short-lag persistence.
