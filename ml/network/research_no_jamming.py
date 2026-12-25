#!/usr/bin/env python3
"""Research-only model experiment with Jamming rows removed.

This experiment deliberately does not modify production artifacts, registry
aliases or the champion model. Jamming is removed from train, validation and
test only after the original file-grouped splits are loaded.
"""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    precision_recall_curve,
    roc_auc_score,
)

from ml.network.config import FEATURE_COLUMNS, SPLITS_DIR, TARGET_COLUMN
from ml.network.cv import build_grouped_folds
from ml.network.train import (
    evaluate_model,
    threshold_metrics,
    tune_candidates,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = PROJECT_ROOT / "ml" / "artifacts" / "network" / "research_no_jamming"
FIGURE_DIR = PROJECT_ROOT / "documentation" / "figures"


def remove_jamming(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.loc[
        frame["anomaly_type"].fillna("none").astype(str) != "Jamming"
    ].copy()


def univariate_auc(frame: pd.DataFrame) -> pd.DataFrame:
    """Compare Jamming against normal and against other anomaly types."""
    jamming = frame["anomaly_type"].eq("Jamming")
    normal = frame["anomaly_type"].eq("none")
    other = frame[TARGET_COLUMN].eq(1) & ~jamming

    rows = []
    for feature in FEATURE_COLUMNS:
        values = frame[feature].to_numpy(dtype=np.float64)
        feature_rows = {"feature": feature}
        for label, positive_mask, negative_mask in (
            ("jamming_vs_normal", jamming, normal),
            ("jamming_vs_other", jamming, other),
        ):
            mask = positive_mask | negative_mask
            y = positive_mask[mask].astype(int).to_numpy()
            x = values[mask]
            if len(np.unique(y)) < 2 or len(np.unique(x)) < 2:
                auc = float("nan")
            else:
                auc = float(roc_auc_score(y, x))
            feature_rows[label] = auc
        rows.append(feature_rows)

    report = pd.DataFrame(rows)
    return report


def save_comparison_figure(
    validation_metrics: dict[str, dict[str, float]],
    test_metrics: dict[str, dict[str, float]],
) -> None:
    names = list(validation_metrics)
    x = np.arange(len(names))
    width = 0.35

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.bar(
        x - width / 2,
        [validation_metrics[name]["average_precision"] for name in names],
        width,
        label="Validation AP",
        color="#4C78A8",
    )
    ax.bar(
        x + width / 2,
        [test_metrics[name]["average_precision"] for name in names],
        width,
        label="Test AP",
        color="#F58518",
    )
    ax.set_xticks(x, names, rotation=20, ha="right")
    ax.set_ylim(0, 1.02)
    ax.set_ylabel("Average Precision")
    ax.set_title("No-Jamming research model: validation vs test")
    ax.grid(axis="y", alpha=0.2)
    ax.legend()
    fig.tight_layout()
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(
        FIGURE_DIR / "fig_network_no_jamming_model_comparison.png",
        dpi=180,
        bbox_inches="tight",
    )
    plt.close(fig)


def main() -> dict:
    train = pd.read_parquet(SPLITS_DIR / "train.parquet")
    validation = pd.read_parquet(SPLITS_DIR / "validation.parquet")
    test = pd.read_parquet(SPLITS_DIR / "test.parquet")

    original_counts = {
        split: int((frame["anomaly_type"] == "Jamming").sum())
        for split, frame in (
            ("train", train),
            ("validation", validation),
            ("test", test),
        )
    }

    train = remove_jamming(train)
    validation = remove_jamming(validation)
    test = remove_jamming(test)

    X_train = train[FEATURE_COLUMNS]
    y_train = train[TARGET_COLUMN].astype(int)
    X_validation = validation[FEATURE_COLUMNS]
    y_validation = validation[TARGET_COLUMN].astype(int)
    X_test = test[FEATURE_COLUMNS]
    y_test = test[TARGET_COLUMN].astype(int)

    folds, fold_metadata = build_grouped_folds(
        train,
        n_splits=5,
        seed=42,
    )
    tuned, cv_metrics, best_params = tune_candidates(
        X_train,
        y_train,
        folds,
        search_iterations=3,
        candidate_names=("logistic_regression", "random_forest", "hist_gradient_boosting"),
    )

    validation_metrics = {}
    for name, model in tuned.items():
        validation_metrics[name] = evaluate_model(
            model,
            X_validation,
            y_validation,
            target_fpr=0.01,
        )

    selected_name = max(
        tuned,
        key=lambda name: (
            validation_metrics[name]["average_precision"],
            validation_metrics[name]["roc_auc"],
        ),
    )
    threshold = float(validation_metrics[selected_name]["threshold"])
    final_model = tuned[selected_name]

    X_fit = pd.concat([X_train, X_validation], ignore_index=True)
    y_fit = pd.concat([y_train, y_validation], ignore_index=True)
    final_model.fit(X_fit, y_fit)

    test_metrics = {}
    for name, model in tuned.items():
        model.fit(X_fit, y_fit)
        probabilities = model.predict_proba(X_test)[:, 1]
        candidate_threshold = float(validation_metrics[name]["threshold"])
        test_metrics[name] = threshold_metrics(y_test, probabilities, candidate_threshold)
        test_metrics[name]["average_precision"] = float(
            average_precision_score(y_test, probabilities)
        )
        test_metrics[name]["roc_auc"] = float(roc_auc_score(y_test, probabilities))
        test_metrics[name]["recall_at_target_fpr"] = test_metrics[name]["recall"]
        test_metrics[name]["frozen_validation_threshold"] = candidate_threshold

    test_probabilities = final_model.predict_proba(X_test)[:, 1]
    test_prediction = test_probabilities >= threshold
    cm = confusion_matrix(y_test, test_prediction)
    test_ap = float(average_precision_score(y_test, test_probabilities))
    test_roc = float(roc_auc_score(y_test, test_probabilities))

    auc_frame = univariate_auc(pd.read_parquet(SPLITS_DIR / "test.parquet"))
    auc_frame["jamming_vs_normal_absolute"] = (
        auc_frame["jamming_vs_normal"] - 0.5
    ).abs()
    auc_frame["jamming_vs_other_absolute"] = (
        auc_frame["jamming_vs_other"] - 0.5
    ).abs()

    jamming_vs_normal_top = auc_frame.nlargest(
        15,
        "jamming_vs_normal_absolute",
    ).to_dict(orient="records")
    jamming_vs_other_top = auc_frame.nlargest(
        15,
        "jamming_vs_other_absolute",
    ).to_dict(orient="records")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    model_path = OUTPUT_DIR / "no_jamming_model.pkl"
    joblib.dump(final_model, model_path)

    report = {
        "experiment": "research_no_jamming",
        "excluded_anomaly_type": "Jamming",
        "production_model_unchanged": True,
        "original_jamming_counts": original_counts,
        "rows_after_exclusion": {
            "train": int(len(train)),
            "validation": int(len(validation)),
            "test": int(len(test)),
        },
        "source_files_after_exclusion": {
            "train": int(train["file"].nunique()),
            "validation": int(validation["file"].nunique()),
            "test": int(test["file"].nunique()),
        },
        "positives_after_exclusion": {
            "train": int(y_train.sum()),
            "validation": int(y_validation.sum()),
            "test": int(y_test.sum()),
        },
        "folds": fold_metadata,
        "selected_model": selected_name,
        "selected_parameters": best_params[selected_name],
        "threshold": threshold,
        "cv_metrics": cv_metrics,
        "validation_metrics": validation_metrics,
        "test_metrics": test_metrics,
        "test_summary": {
            "average_precision": test_ap,
            "roc_auc": test_roc,
            "confusion_matrix": cm.tolist(),
        },
        "jamming_univariate_auc_top_vs_normal": jamming_vs_normal_top,
        "jamming_univariate_auc_top_vs_other": jamming_vs_other_top,
        "model_path": str(model_path),
    }
    report_path = OUTPUT_DIR / "report.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    save_comparison_figure(validation_metrics, test_metrics)

    print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    return report


if __name__ == "__main__":
    main()
