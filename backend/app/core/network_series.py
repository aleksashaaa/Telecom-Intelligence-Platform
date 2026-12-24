"""Read one numeric KPI window from a catalogued TelecomTS file."""

import json
import math
import os
from datetime import timedelta
from pathlib import Path

from backend.app.api.errors import AppError

NUMERIC_KPIS = (
    "RSRP", "DL_BLER", "DL_MCS", "UL_BLER", "UL_MCS", "UL_NPRB", "UL_SNR",
    "TX_Bytes", "RX_Bytes", "Estimated_UL_Buffer", "PRBs_DL_Current",
    "PRBs_UL_Current", "PRB_Utilization_DL", "UL_NumberOfPackets", "DL_NumberOfPackets",
)


def read_fragment_series(fragment, kpi: str) -> dict:
    """Return finite values with timestamps; unavailable samples are null."""
    if kpi not in NUMERIC_KPIS:
        raise AppError("Unsupported numeric KPI", "invalid_kpi", 422)
    root = Path(os.getenv("TELECOMTS_ROOT", "data/TelecomTS")).resolve()
    path = (root / fragment.file_path.replace("\\", "/")).resolve()
    if not path.is_relative_to(root):
        raise AppError("Invalid source file path", "invalid_source", 422)
    try:
        with path.open(encoding="utf-8") as source:
            for index, line in enumerate(source):
                if index == fragment.chunk_index:
                    record = json.loads(line)
                    break
            else:
                raise AppError("Fragment missing from source file", "source_mismatch", 409)
    except FileNotFoundError as exc:
        raise AppError("Source file unavailable", "source_unavailable", 404) from exc
    except (OSError, ValueError) as exc:
        raise AppError("Could not read source file", "source_unavailable", 503) from exc
    values = record.get("KPIs", {}).get(kpi)
    if not isinstance(values, list) or len(values) != fragment.num_timesteps:
        raise AppError("KPI data does not match fragment metadata", "source_mismatch", 409)
    points = []
    for index, value in enumerate(values):
        if value is not None and (not isinstance(value, (int, float)) or isinstance(value, bool)):
            raise AppError("Invalid numeric KPI data", "source_mismatch", 409)
        points.append({
            "timestamp": fragment.start_time + timedelta(seconds=index / fragment.sampling_rate_hz),
            "value": value if value is not None and math.isfinite(value) else None,
        })
    return {"fragment_id": fragment.fragment_id, "kpi": kpi, "points": points}
