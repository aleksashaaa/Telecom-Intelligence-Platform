#!/usr/bin/env python3
"""Build the final flat EDA table from TelecomTS chunked.jsonl files.

Scans all 33 `TelecomTS/**/processed/chunked.jsonl` captures and writes a single
parquet file with one row per 128-step window (32,000 rows).

Output: data/network/telecomts_chunks.parquet (from Telecom-Intelligence-Platform/)

Columns:
    id         fragment_id (unique per window), file, scenario, chunk,
               start_time, end_time
    context    application, zone, mobility, congestion (from record labels)
    anomaly    anomaly_exists, anomaly_type, duration_start, duration_end,
               duration_len, n_affected_kpis, affected_kpis
    stats      <KPI>__mean, __trend, __periodicity  (shipped stats)
    computed   <KPI>__std, __min, __p05, __p50, __p95, __max, __range,
               __zero_share, __first, __last  (computed from the 128 raw values)
    protocol   UL/DL protocol share columns: TCP, UDP, other, missing

Feature KPI subset: PRBs_DL_Current and PRBs_UL_Current are excluded because
they duplicate PRB_Utilization_DL / PRB_Utilization_UL (EDA Stage 7: Spearman
0.98-1.00 on window means and 0.95-1.00 across all derived features).
Shipped `variance` is omitted because `std` is computed with ddof=1 and matches
sqrt(variance) from the same 128 raw values. The constant zero-share columns
for RSRP, UL_NPRB and UL_SNR are omitted. `anomaly_exists`, `anomaly_type`,
`file`, `scenario`, timing and context columns are metadata, not model features;
`split` was dropped because it equals the target folder and is not a train/test
split. For inference use only the numeric feature columns (`*__mean`,
`*__std`, ..., protocol shares).

Waveforms are not stored in the parquet. Use `file` + `chunk` (or
`fragment_id`) to reload the raw 128 steps from the matching `chunked.jsonl`
record.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = REPO_ROOT / "data" / "network" / "telecomts_chunks.parquet"


def _default_root() -> Path:
    env = os.environ.get("TELECOMTS_ROOT")
    if env:
        return Path(env).expanduser()
    candidates = [REPO_ROOT / "data" / "TelecomTS"]
    return candidates[0]


ROOT = _default_root()
DATASET_ID = "TELECOMTS_V1"

NUMERIC_KPIS = [
    "RSRP",
    "DL_BLER",
    "DL_MCS",
    "UL_BLER",
    "UL_MCS",
    "UL_NPRB",
    "UL_SNR",
    "TX_Bytes",
    "RX_Bytes",
    "Estimated_UL_Buffer",
    "PRBs_DL_Current",
    "PRBs_UL_Current",
    "PRB_Utilization_DL",
    "PRB_Utilization_UL",
    "UL_NumberOfPackets",
    "DL_NumberOfPackets",
]
PROTOCOL_KPIS = ["UL_Protocol", "DL_Protocol"]
REDUNDANT_KPIS = ["PRBs_DL_Current", "PRBs_UL_Current"]
FEATURE_KPIS = [kpi for kpi in NUMERIC_KPIS if kpi not in REDUNDANT_KPIS]
CONSTANT_ZERO_SHARE_KPIS = ["RSRP", "UL_NPRB", "UL_SNR"]
SHIPPED_STATS = ["mean", "trend", "periodicity"]
COMPUTED_FEATURES = [
    "std",
    "min",
    "p05",
    "p50",
    "p95",
    "max",
    "range",
    "zero_share",
    "first",
    "last",
]


def protocol_shares(values) -> list[float]:
    n = len(values)
    counts = {"TCP": 0, "UDP": 0, "other": 0, "missing": 0}
    for v in values:
        if v in (None, ""):
            counts["missing"] += 1
        elif v in ("TCP", "UDP"):
            counts[v] += 1
        else:
            counts["other"] += 1
    return [counts[k] / n for k in ("TCP", "UDP", "other", "missing")]


def numeric_array(values) -> np.ndarray:
    try:
        return np.asarray(values, dtype=np.float64)
    except (TypeError, ValueError):
        return np.asarray(
            [np.nan if v is None else float(v) for v in values], dtype=np.float64
        )


def build(out_path: Path) -> pd.DataFrame:
    files = sorted(ROOT.rglob("chunked.jsonl"))
    if not files:
        raise SystemExit(f"no chunked.jsonl under {ROOT}")

    meta_rows: list[dict] = []
    feature_blocks: list[np.ndarray] = []
    protocol_blocks: list[list[float]] = []
    nan_numeric = 0
    t0 = time.time()

    for path in files:
        rel = str(path.relative_to(ROOT))
        scenario = str(path.parents[2].relative_to(ROOT))
        with path.open(encoding="utf-8") as fh:
            for idx, line in enumerate(fh):
                if not line.strip():
                    continue
                rec = json.loads(line)
                lbl = rec["labels"]
                anom = rec["anomalies"]
                dur = anom.get("anomaly_duration") or {}
                exists = bool(anom.get("exists"))
                affected = [k for k in (anom.get("affected_kpis") or ()) if k]

                meta_rows.append(
                    {
                        "fragment_id": (
                            f"{DATASET_ID}:{scenario}:{lbl.get('application')}:{idx:06d}"
                        ),
                        "file": rel,
                        "scenario": scenario,
                        "chunk": idx,
                        "start_time": rec["start_time"],
                        "end_time": rec["end_time"],
                        "application": lbl.get("application"),
                        "zone": lbl.get("zone"),
                        "mobility": lbl.get("mobility"),
                        "congestion": lbl.get("congestion"),
                        "anomaly_exists": exists,
                        "anomaly_type": (
                            (anom.get("type") or "none") if exists else "none"
                        ),
                        "duration_start": dur.get("start"),
                        "duration_end": dur.get("end"),
                        "duration_len": (
                            dur["end"] - dur["start"] + 1
                            if exists
                            and dur.get("start") is not None
                            and dur.get("end") is not None
                            else 0
                        ),
                        "n_affected_kpis": len(affected),
                        "affected_kpis": ";".join(affected),
                        **{
                            f"{kpi}__{stat}": rec["statistics"][kpi][stat]
                            for kpi in FEATURE_KPIS
                            for stat in SHIPPED_STATS
                        },
                    }
                )

                num = np.vstack(
                    [numeric_array(rec["KPIs"][kpi]) for kpi in FEATURE_KPIS]
                )
                nan_numeric += int(np.isnan(num).sum())
                with np.errstate(all="ignore"):
                    vmin = np.nanmin(num, axis=1)
                    vmax = np.nanmax(num, axis=1)
                    feat = np.concatenate(
                        [
                            np.nanstd(num, axis=1, ddof=1),
                            vmin,
                            np.nanpercentile(num, 5, axis=1),
                            np.nanpercentile(num, 50, axis=1),
                            np.nanpercentile(num, 95, axis=1),
                            vmax,
                            vmax - vmin,
                            np.nanmean(num == 0, axis=1),
                            num[:, 0],
                            num[:, -1],
                        ]
                    )
                feature_blocks.append(feat)

                proto_block: list[float] = []
                for kpi in PROTOCOL_KPIS:
                    proto_block.extend(protocol_shares(rec["KPIs"][kpi]))
                protocol_blocks.append(proto_block)

    meta_df = pd.DataFrame(meta_rows)
    feature_names = [
        f"{kpi}__{feat}" for feat in COMPUTED_FEATURES for kpi in FEATURE_KPIS
    ]
    feature_df = pd.DataFrame(
        np.vstack(feature_blocks).astype(np.float32), columns=feature_names
    )
    feature_df = feature_df.drop(
        columns=[f"{kpi}__zero_share" for kpi in CONSTANT_ZERO_SHARE_KPIS]
    )
    protocol_names = [
        f"{kpi}__share_{kind}"
        for kpi in PROTOCOL_KPIS
        for kind in ("TCP", "UDP", "other", "missing")
    ]
    protocol_df = pd.DataFrame(
        np.asarray(protocol_blocks, dtype=np.float32), columns=protocol_names
    )

    df = pd.concat([meta_df, feature_df, protocol_df], axis=1)
    if not df["fragment_id"].is_unique:
        raise SystemExit("fragment_id is not unique")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out_path, index=False)

    elapsed = time.time() - t0
    size_mb = out_path.stat().st_size / 1e6
    print(f"files:     {len(files)}")
    print(f"rows:      {len(df):,}")
    print(f"columns:   {len(df.columns)}")
    print(
        f"fragment_id unique: {df['fragment_id'].is_unique}, example: {df['fragment_id'].iloc[0]}"
    )
    print(
        f"anomalous: {int(df['anomaly_exists'].sum()):,} ({100 * df['anomaly_exists'].mean():.2f}%)"
    )
    print(f"numeric NaN cells encountered: {nan_numeric}")
    print(f"written:   {out_path} ({size_mb:.1f} MB) in {elapsed:.1f}s")
    return df


def main() -> None:
    global ROOT
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "-o", "--out", type=Path, default=DEFAULT_OUT, help="output parquet path"
    )
    parser.add_argument(
        "-r", "--root", type=Path, default=ROOT, help="TelecomTS root directory"
    )
    args = parser.parse_args()
    if args.root.resolve() != ROOT.resolve():
        ROOT = args.root
    if not ROOT.exists():
        raise SystemExit(f"TelecomTS root not found: {ROOT}")
    build(args.out)


if __name__ == "__main__":
    main()
