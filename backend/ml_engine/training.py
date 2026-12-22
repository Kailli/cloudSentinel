"""Train and compare models on reproducible, labeled synthetic timestamps."""

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

from ml_engine.features import FEATURES, feature_vector

VERSION = "synthetic-host-v1"


def synthetic() -> pd.DataFrame:
    rng = np.random.default_rng(83)
    count = 720
    time = np.arange(count)
    matrix = np.column_stack(
        (
            37 + 7 * np.sin(time / 14) + rng.normal(0, 3, count),
            48 + 3 * np.sin(time / 44) + rng.normal(0, 2, count),
            54 + 2 * np.sin(time / 65) + rng.normal(0, 2, count),
        )
    )
    labels = np.zeros(count, dtype=int)
    for i, (start, width) in enumerate(
        [(190, 9), (460, 5), (515, 8), (554, 5), (622, 12), (685, 8)]
    ):
        matrix[start : start + width, i % 3] += 22 + i * 2
        labels[start : start + width] = 1
    frame = pd.DataFrame(matrix.clip(0, 100), columns=list(FEATURES))
    frame["label"] = labels
    return frame


def score_metrics(labels: np.ndarray, predictions: np.ndarray) -> dict:
    precision, recall, f1, _ = precision_recall_fscore_support(
        labels,
        predictions,
        average="binary",
        zero_division=0,
    )
    tn, fp, _, _ = confusion_matrix(labels, predictions, labels=[0, 1]).ravel()
    starts = np.flatnonzero(np.diff(np.r_[0, labels]) == 1)
    delays = []
    for start in starts:
        end = start
        while end < len(labels) and labels[end]:
            end += 1
        hits = np.flatnonzero(predictions[start:end])
        if len(hits):
            delays.append(int(hits[0]))
    return {
        "precision": round(float(precision), 4),
        "recall": round(float(recall), 4),
        "f1": round(float(f1), 4),
        "false_positive_rate": round(float(fp / max(1, fp + tn)), 4),
        "segments_detected": len(delays),
        "total_segments": len(starts),
        "median_detection_delay_samples": float(np.median(delays)) if delays else None,
    }


def train(output: Path) -> dict:
    frame = synthetic()
    values = np.asarray(
        [feature_vector(row) for row in frame.to_dict(orient="records")]
    )
    train_end, test_start = 420, 540
    train_rows = values[:train_end][frame["label"].iloc[:train_end].to_numpy() == 0]
    model = IsolationForest(n_estimators=150, random_state=83, n_jobs=1).fit(train_rows)
    validation = values[train_end:test_start][
        frame["label"].iloc[train_end:test_start].to_numpy() == 0
    ]
    threshold = float(np.quantile(-model.score_samples(validation), 0.98))

    # Shift keeps the current and future observations out of the baseline window.
    features = frame[list(FEATURES)]
    past = features.shift(1).rolling(24)
    z_scores = ((features - past.mean()).abs() / past.std().clip(lower=1)).max(axis=1)
    baseline_cutoff = float(
        z_scores.iloc[train_end:test_start][
            frame["label"].iloc[train_end:test_start] == 0
        ].quantile(0.98)
    )
    labels = frame["label"].iloc[test_start:].to_numpy()
    baseline_prediction = (
        z_scores.iloc[test_start:].to_numpy() >= baseline_cutoff
    ).astype(int)
    forest_prediction = (-model.score_samples(values[test_start:]) >= threshold).astype(
        int
    )

    result = {
        "version": VERSION,
        "source": "synthetic",
        "rows": len(frame),
        "split": [train_end, test_start],
        "features": list(FEATURES),
        "isolation_forest_threshold": threshold,
        "baseline_threshold": baseline_cutoff,
        "rolling_baseline": score_metrics(labels, baseline_prediction),
        "isolation_forest": score_metrics(labels, forest_prediction),
    }
    output.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "model": model,
            "version": VERSION,
            "threshold": threshold,
            "features": FEATURES,
        },
        output / f"{VERSION}.joblib",
    )
    (output / "evaluation.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    print(json.dumps(train(args.output), indent=2))


if __name__ == "__main__":
    main()
