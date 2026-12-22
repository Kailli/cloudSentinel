import pytest

from ml_engine.features import feature_vector


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1, 101])
def test_anomaly_rejects_invalid_features(value):
    with pytest.raises(ValueError):
        feature_vector({"cpu_percent": value, "memory_percent": 50, "disk_percent": 40})
