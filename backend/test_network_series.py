import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from backend.app.core.network_series import (
    NUMERIC_KPIS,
    read_fragment_series,
    read_fragment_series_collection,
)
from backend.app.schemas.network import FragmentSeriesCollection


def test_read_fragment_series_collection_uses_one_timestamp_axis(tmp_path, monkeypatch):
    values_by_kpi = {
        kpi: [index + 0.5, None, float("nan")]
        for index, kpi in enumerate(NUMERIC_KPIS)
    }
    source = tmp_path / "scenario" / "processed" / "chunked.jsonl"
    source.parent.mkdir(parents=True)
    source.write_text(
        json.dumps(
            {
                "KPIs": values_by_kpi,
                "anomalies": {
                    "exists": True,
                    "type": "Antenna Failure",
                    "anomaly_duration": {"start": 1, "end": 2},
                },
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("TELECOMTS_ROOT", str(tmp_path))

    fragment = SimpleNamespace(
        fragment_id="scenario/window-0",
        file_path="scenario/processed/chunked.jsonl",
        chunk_index=0,
        start_time=datetime(2025, 1, 1, tzinfo=timezone.utc),
        sampling_rate_hz=10,
        num_timesteps=3,
    )

    result = FragmentSeriesCollection.model_validate(
        read_fragment_series_collection(fragment)
    )
    assert len(result.series) == 16
    assert result.series["PRB_Utilization_UL"] == [13.5, None, None]
    assert result.ground_truth.anomaly_exists
    assert result.ground_truth.anomaly_type == "Antenna Failure"
    assert (result.ground_truth.duration_start, result.ground_truth.duration_end) == (1, 2)
    assert result.timestamps == [
        fragment.start_time,
        fragment.start_time + timedelta(seconds=0.1),
        fragment.start_time + timedelta(seconds=0.2),
    ]

    single = read_fragment_series(fragment, "RSRP")
    assert [point["value"] for point in single["points"]] == [0.5, None, None]
