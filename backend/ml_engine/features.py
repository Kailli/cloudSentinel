from math import isfinite

FEATURES = ("cpu_percent", "memory_percent", "disk_percent")


def feature_vector(values: dict) -> list[float]:
    try:
        row = [float(values[key]) for key in FEATURES]
    except (KeyError, ValueError, TypeError) as exc:
        raise ValueError("CPU, memory, and disk readings are required") from exc
    if any(not isfinite(value) or not 0 <= value <= 100 for value in row):
        raise ValueError("Host utilization must be finite and between 0 and 100")
    return row
