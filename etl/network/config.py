"""Network (TelecomTS) ETL and parquet feature contract.

The parquet file ``data/network/telecomts_chunks.parquet`` is the canonical
data plane for network features and labels. This module is the single source of
truth for its column contract; ``ml/network`` imports it instead of duplicating
column lists.
"""

from __future__ import annotations

from pathlib import Path

from etl.shared.config import PROJECT_ROOT

DEFAULT_INPUT = PROJECT_ROOT / "data" / "network" / "telecomts_chunks.parquet"
DEFAULT_SPLITS_DIR = PROJECT_ROOT / "data" / "network" / "splits"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "processed" / "network"
RAW_SOURCE_ROOT = PROJECT_ROOT / "data" / "TelecomTS"

DATASET_ID = "TELECOMTS_V1"
DATASET_NAME = "TelecomTS Network Telemetry"
DATASET_VERSION = "v1"
DATASET_SOURCE_URL = "https://huggingface.co/datasets/AliMaatouk/TelecomTS"
FEATURE_SCHEMA_VERSION = "network-v1"

SAMPLING_RATE_HZ = 10
NUM_TIMESTEPS = 128
SPLIT_SEED = 42
SPLIT_NAMES = ("train", "validation", "test")

# Expected shape of the shipped dataset. These are used for informational
# checks/warnings, not to reject a different parquet passed via --input.
EXPECTED_SOURCE_FILES = 33
EXPECTED_FRAGMENTS = 32000
EXPECTED_ANOMALIES = 1235

TARGET_COLUMN = "anomaly_exists"
WINDOW_KEY = "fragment_id"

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
PROTOCOL_SHARE_KINDS = ["TCP", "UDP", "other", "missing"]

NON_FEATURE_COLUMNS = [
    "fragment_id",
    "file",
    "scenario",
    "chunk",
    "start_time",
    "end_time",
    "application",
    "zone",
    "mobility",
    "congestion",
    "anomaly_exists",
    "anomaly_type",
    "duration_start",
    "duration_end",
    "duration_len",
    "n_affected_kpis",
    "affected_kpis",
]
# Kept as an alias because metadata and non-feature columns are the same set.
METADATA_COLUMNS = NON_FEATURE_COLUMNS

SHIPPED_FEATURE_COLUMNS = [
    f"{kpi}__{stat}" for kpi in FEATURE_KPIS for stat in SHIPPED_STATS
]
COMPUTED_FEATURE_COLUMNS = [
    f"{kpi}__{feat}"
    for feat in COMPUTED_FEATURES
    for kpi in FEATURE_KPIS
    if not (feat == "zero_share" and kpi in CONSTANT_ZERO_SHARE_KPIS)
]
PROTOCOL_FEATURE_COLUMNS = [
    f"{kpi}__share_{kind}" for kpi in PROTOCOL_KPIS for kind in PROTOCOL_SHARE_KINDS
]

# Same order as ml/network/build_dataset.py writes the parquet columns.
FEATURE_COLUMNS = (
    SHIPPED_FEATURE_COLUMNS + COMPUTED_FEATURE_COLUMNS + PROTOCOL_FEATURE_COLUMNS
)
ALL_COLUMNS = NON_FEATURE_COLUMNS + FEATURE_COLUMNS

# Feature-engineering itself is Python-side (build_dataset.py); the names are
# kept explicit so the ETL/ML contract fails if the parquet drifts.
assert len(NON_FEATURE_COLUMNS) == 17
assert len(FEATURE_COLUMNS) == 187
assert len(ALL_COLUMNS) == 204
assert len(set(ALL_COLUMNS)) == len(ALL_COLUMNS)

ANOMALY_TYPES = [
    "Antenna Failure",
    "Buffer Overflow (Gradual Buildup)",
    "Co-Channel Interference (Mild)",
    "Co-Channel Interference (Severe)",
    "Doppler Shift (Severe)",
    "Faulty Handover Algorithm (Too Frequent)",
    "Faulty RF Filters (Temporal)",
    "High Network Congestion (Gradual Buildup)",
    "High Network Congestion (Sudden Spike)",
    "Jamming",
    "Resource Allocation Bugs",
]
NORMAL_ANOMALY_TYPE = "none"
VALID_ANOMALY_TYPES = set(ANOMALY_TYPES) | {NORMAL_ANOMALY_TYPE}
ALL_KPI_NAMES = set(NUMERIC_KPIS) | set(PROTOCOL_KPIS)
