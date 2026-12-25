"""Read numeric KPI windows from catalogued TelecomTS files."""

import json
import math
import os
from datetime import timedelta
from pathlib import Path

from backend.app.api.errors import AppError

NUMERIC_KPIS = (
    "RSRP", "DL_BLER", "DL_MCS", "UL_BLER", "UL_MCS", "UL_NPRB", "UL_SNR",
    "TX_Bytes", "RX_Bytes", "Estimated_UL_Buffer", "PRBs_DL_Current",
    "PRBs_UL_Current", "PRB_Utilization_DL", "PRB_Utilization_UL",
    "UL_NumberOfPackets", "DL_NumberOfPackets",
)


def _read_fragment_record(fragment) -> dict:
    root = Path(os.getenv("TELECOMTS_ROOT", "data/TelecomTS")).resolve()
    path = (root / fragment.file_path.replace("\\", "/")).resolve()
    if not path.is_relative_to(root):
        raise AppError("Invalid source file path", "invalid_source", 422)
    record = None
    try:
        with path.open(encoding="utf-8") as source:
            for index, line in enumerate(source):
                if index == fragment.chunk_index:
                    record = json.loads(line)
                    break
    except FileNotFoundError as exc:
        raise AppError("Source file unavailable", "source_unavailable", 404) from exc
    except (OSError, ValueError) as exc:
        raise AppError("Could not read source file", "source_unavailable", 503) from exc

    if record is None:
        raise AppError("Fragment missing from source file", "source_mismatch", 409)
    if not isinstance(record, dict) or not isinstance(record.get("KPIs"), dict):
        raise AppError("KPI data does not match fragment metadata", "source_mismatch", 409)
    return record


def _read_kpi_values(fragment, record: dict, kpi: str) -> list[float | None]:
    values = record["KPIs"].get(kpi)
    if not isinstance(values, list) or len(values) != fragment.num_timesteps:
        raise AppError("KPI data does not match fragment metadata", "source_mismatch", 409)
    normalized = []
    for value in values:
        if value is not None and (not isinstance(value, (int, float)) or isinstance(value, bool)):
            raise AppError("Invalid numeric KPI data", "source_mismatch", 409)
        normalized.append(
            value if value is not None and math.isfinite(value) else None
        )
    return normalized


def _timestamps(fragment) -> list:
    return [
        fragment.start_time + timedelta(seconds=index / fragment.sampling_rate_hz)
        for index in range(fragment.num_timesteps)
    ]


def _read_ground_truth(record: dict, num_timesteps: int) -> dict:
    anomalies = record.get("anomalies")
    if not isinstance(anomalies, dict) or not isinstance(anomalies.get("exists"), bool):
        raise AppError("Anomaly labels do not match fragment metadata", "source_mismatch", 409)

    if not anomalies["exists"]:
        return {
            "anomaly_exists": False,
            "anomaly_type": "none",
            "duration_start": None,
            "duration_end": None,
        }

    duration = anomalies.get("anomaly_duration")
    start = duration.get("start") if isinstance(duration, dict) else None
    end = duration.get("end") if isinstance(duration, dict) else None
    anomaly_type = anomalies.get("type")
    if (
        isinstance(start, bool)
        or not isinstance(start, int)
        or isinstance(end, bool)
        or not isinstance(end, int)
        or start < 0
        or end < start
        or end >= num_timesteps
        or not isinstance(anomaly_type, str)
        or not anomaly_type
    ):
        raise AppError("Anomaly duration does not match fragment metadata", "source_mismatch", 409)

    return {
        "anomaly_exists": True,
        "anomaly_type": anomaly_type,
        "duration_start": start,
        "duration_end": end,
    }


def read_fragment_series(fragment, kpi: str) -> dict:
    """Return finite values with timestamps; unavailable samples are null."""
    if kpi not in NUMERIC_KPIS:
        raise AppError("Unsupported numeric KPI", "invalid_kpi", 422)
    record = _read_fragment_record(fragment)
    points = [
        {"timestamp": timestamp, "value": value}
        for timestamp, value in zip(
            _timestamps(fragment), _read_kpi_values(fragment, record, kpi)
        )
    ]
    return {"fragment_id": fragment.fragment_id, "kpi": kpi, "points": points}


def read_fragment_series_collection(fragment) -> dict:
    """Return all numeric KPI values and shared timestamps for one fragment."""
    record = _read_fragment_record(fragment)
    return {
        "fragment_id": fragment.fragment_id,
        "timestamps": _timestamps(fragment),
        "ground_truth": _read_ground_truth(record, fragment.num_timesteps),
        "series": {
            kpi: _read_kpi_values(fragment, record, kpi) for kpi in NUMERIC_KPIS
        },
    }
