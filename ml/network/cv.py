"""Grouped cross-validation and leakage checks for network windows.

Windows inside one source file overlap by ~75%, so folds must be grouped by
source file. Different files are independent captures; their timestamps may
overlap and a global temporal overlap check would be a false positive.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .config import MIN_FOLD_POSITIVES, N_FOLDS, RANDOM_STATE, TARGET_COLUMN


def check_time_overlap(frame: pd.DataFrame, split_col: str) -> None:
    """Verify one source file is not split across different splits/folds.

    Also verifies that ``start_time`` and ``end_time`` parse and that each
    window ends no earlier than it starts. Overlap between different files is
    intentionally allowed: files are independent captures with synthetic dates.
    """

    required = ["file", "start_time", "end_time", split_col]
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise ValueError(f"Cannot check overlap; missing columns: {missing}")
    if frame.empty:
        return

    start = pd.to_datetime(frame["start_time"], errors="coerce")
    end = pd.to_datetime(frame["end_time"], errors="coerce")
    if start.isna().any() or end.isna().any():
        raise ValueError("start_time/end_time contain unparseable values")
    if (end < start).any():
        raise ValueError("end_time is earlier than start_time")

    split_per_file = frame.groupby("file")[split_col].nunique(dropna=False)
    leaks = split_per_file[split_per_file > 1]
    if not leaks.empty:
        examples = []
        for file_path in leaks.index[:5]:
            values = sorted(
                str(value)
                for value in frame.loc[frame["file"] == file_path, split_col].unique()
            )
            examples.append(f"{file_path!r}: {values}")
        raise ValueError(
            "Source files span several splits/folds (window leakage): "
            + "; ".join(examples)
        )

    if frame[split_col].isna().any():
        raise ValueError(f"{split_col} contains null values")


def build_grouped_folds(
    train_frame: pd.DataFrame,
    n_splits: int = N_FOLDS,
    seed: int = RANDOM_STATE,
    group_col: str = "file",
    target_col: str = TARGET_COLUMN,
) -> tuple[list[tuple[np.ndarray, np.ndarray]], dict[str, Any]]:
    """Build deterministic whole-file grouped folds.

    Source files are assigned greedily: files with anomalies are distributed
    first across folds with the fewest validation positives, then by fewest
    validation rows. No file ever appears in both train and validation parts.
    """

    if n_splits < 2:
        raise ValueError("n_splits must be at least 2")
    required = [group_col, target_col]
    missing = [column for column in required if column not in train_frame.columns]
    if missing:
        raise ValueError(f"Cannot build folds; missing columns: {missing}")
    if train_frame.empty:
        raise ValueError("Cannot build folds from an empty frame")

    target = train_frame[target_col].astype(int)
    if not target.isin([0, 1]).all():
        raise ValueError(f"{target_col} must contain binary 0/1 labels")

    stats = (
        train_frame.assign(_target=target.to_numpy())
        .groupby(group_col, sort=True)["_target"]
        .agg(["size", "sum"])
        .rename(columns={"size": "rows", "sum": "positives"})
        .reset_index()
    )
    if len(stats) < n_splits:
        raise ValueError(
            f"Need at least {n_splits} source files for grouped CV; got {len(stats)}"
        )

    total_positives = int(stats["positives"].sum())
    positive_stats = stats[stats["positives"] > 0]
    normal_stats = stats[stats["positives"] == 0]
    if total_positives < n_splits * MIN_FOLD_POSITIVES:
        raise ValueError(
            f"Not enough positive windows ({total_positives}) for {n_splits} folds"
        )
    if len(positive_stats) < n_splits:
        raise ValueError(
            f"Need at least {n_splits} files containing anomalies; "
            f"got {len(positive_stats)}"
        )
    if len(normal_stats) < n_splits:
        raise ValueError(
            f"Need at least {n_splits} normal files so every fold has negatives; "
            f"got {len(normal_stats)}"
        )

    rng = np.random.default_rng(seed)
    positive_groups = positive_stats.sort_values(
        ["positives", "rows", group_col], ascending=[False, False, True]
    ).reset_index(drop=True)
    normal_groups = normal_stats.sort_values(
        ["rows", group_col], ascending=[False, True]
    ).reset_index(drop=True)

    fold_rows = [0] * n_splits
    fold_positives = [0] * n_splits
    assignment: dict[Any, int] = {}

    # Give every fold a distinct positive file first (seeded fold order), then
    # distribute the remaining positive files to the lightest folds by positives.
    positive_fold_order = [int(value) for value in rng.permutation(n_splits)]
    for index in range(n_splits):
        row = positive_groups.iloc[index]
        fold = positive_fold_order[index]
        assignment[getattr(row, group_col)] = fold
        fold_positives[fold] += int(row.positives)
        fold_rows[fold] += int(row.rows)
    for index in range(n_splits, len(positive_groups)):
        row = positive_groups.iloc[index]
        fold = min(
            range(n_splits),
            key=lambda candidate: (
                fold_positives[candidate],
                fold_rows[candidate],
                candidate,
            ),
        )
        assignment[getattr(row, group_col)] = fold
        fold_positives[fold] += int(row.positives)
        fold_rows[fold] += int(row.rows)

    # Give every fold a distinct normal file, then balance total rows greedily.
    normal_fold_order = sorted(range(n_splits), key=lambda fold: (fold_rows[fold], fold))
    for index in range(n_splits):
        row = normal_groups.iloc[index]
        fold = normal_fold_order[index]
        assignment[getattr(row, group_col)] = fold
        fold_rows[fold] += int(row.rows)
    for index in range(n_splits, len(normal_groups)):
        row = normal_groups.iloc[index]
        fold = min(
            range(n_splits),
            key=lambda candidate: (
                fold_rows[candidate],
                candidate,
            ),
        )
        assignment[getattr(row, group_col)] = fold
        fold_rows[fold] += int(row.rows)

    fold_series = train_frame[group_col].map(assignment)
    if fold_series.isna().any():
        raise ValueError("Some groups were not assigned to a fold")

    folds: list[tuple[np.ndarray, np.ndarray]] = []
    fold_stats: list[dict[str, Any]] = []
    all_positions = np.arange(len(train_frame))
    for fold in range(n_splits):
        val_mask = (fold_series == fold).to_numpy()
        val_positions = all_positions[val_mask]
        train_positions = all_positions[~val_mask]
        val_positives = int(target.iloc[val_positions].sum())
        train_positives = int(target.iloc[train_positions].sum())
        if val_positives < MIN_FOLD_POSITIVES:
            raise ValueError(
                f"Fold {fold} has {val_positives} validation positives "
                f"(minimum {MIN_FOLD_POSITIVES})"
            )
        if len(val_positions) - val_positives <= 0:
            raise ValueError(f"Fold {fold} validation part has no negative windows")
        if train_positives < MIN_FOLD_POSITIVES:
            raise ValueError(
                f"Fold {fold} has {train_positives} training positives "
                f"(minimum {MIN_FOLD_POSITIVES})"
            )
        if len(train_positions) - train_positives <= 0:
            raise ValueError(f"Fold {fold} training part has no negative windows")
        val_files = sorted(
            train_frame.iloc[val_positions][group_col].astype(str).unique().tolist()
        )
        train_files = set(
            train_frame.iloc[train_positions][group_col].astype(str).unique()
        )
        if train_files & set(val_files):
            raise ValueError(f"Fold {fold} leaks source files between train and validation")
        folds.append((train_positions, val_positions))
        fold_stats.append(
            {
                "fold": fold,
                "train_rows": int(len(train_positions)),
                "val_rows": int(len(val_positions)),
                "train_positives": train_positives,
                "val_positives": val_positives,
                "val_files": val_files,
            }
        )

    metadata = {
        "total_windows": int(len(train_frame)),
        "total_positives": total_positives,
        "purged_windows": 0,
        "group_col": group_col,
        "n_splits": int(n_splits),
        "seed": int(seed),
        "folds": fold_stats,
    }
    return folds, metadata
