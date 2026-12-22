from functools import lru_cache
from pathlib import Path

from ml_engine.features import FEATURES, feature_vector


@lru_cache(maxsize=2)
def load_model(path: Path):
    import joblib

    # Deserialization is limited to the operator-configured local artifact.
    artifact = joblib.load(path)
    if tuple(artifact["features"]) != FEATURES:
        raise ValueError("Artifact features do not match the current feature schema")
    return artifact


def score(
    path: Path, metrics: dict, threshold: float | None = None
) -> tuple[str, float, float]:
    row = feature_vector(metrics)
    artifact = load_model(path)
    result = -float(artifact["model"].score_samples([row])[0])
    return (
        artifact["version"],
        result,
        artifact["threshold"] if threshold is None else threshold,
    )
