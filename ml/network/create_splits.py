"""Create reproducible file-grouped TelecomTS train, validation and test splits."""

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/network/telecomts_chunks.parquet"
OUTPUT = ROOT / "data/network/splits"

df = pd.read_parquet(SOURCE)
files = df.groupby("file").agg(rows=("file", "size"), positives=("anomaly_exists", "sum"))
rng = np.random.default_rng(42)
assignment = {}

# Keep both classes represented in every split, without separating file windows.
for is_anomaly, group in files.groupby(files["positives"] > 0):
    names = group.index.to_numpy().copy()
    rng.shuffle(names)
    sizes = (8, 2, 2) if is_anomaly else (15, 3, 3)
    labels = ["train"] * sizes[0] + ["validation"] * sizes[1] + ["test"] * sizes[2]
    assignment.update(dict(zip(names, labels)))

df["_split"] = df["file"].map(assignment)
assert df["_split"].notna().all()
file_sets = {
    split: set(df.loc[df["_split"] == split, "file"])
    for split in ("train", "validation", "test")
}
assert not (file_sets["train"] & file_sets["validation"])
assert not (file_sets["train"] & file_sets["test"])
assert not (file_sets["validation"] & file_sets["test"])

OUTPUT.mkdir(parents=True, exist_ok=True)
for split, assigned_files in file_sets.items():
    part = df.loc[df["_split"] == split].drop(columns="_split")
    part.to_parquet(OUTPUT / f"{split}.parquet", index=False)
    print(
        f"{split}: {len(part):,} rows ({len(part) / len(df):.1%}), "
        f"{len(assigned_files)} files, {int(part['anomaly_exists'].sum()):,} anomalies "
        f"({part['anomaly_exists'].mean():.2%})"
    )
