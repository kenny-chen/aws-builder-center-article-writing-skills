from __future__ import annotations

import numpy as np


def percentile_seconds(values: list[float], q: float) -> float:
    if not values:
        raise ValueError("empty values")
    return float(np.percentile(np.asarray(values, dtype=np.float64), q))


def summarize_chunks(chunk_wall_seconds: list[float]) -> tuple[float, float, float]:
    return (
        percentile_seconds(chunk_wall_seconds, 50),
        percentile_seconds(chunk_wall_seconds, 90),
        percentile_seconds(chunk_wall_seconds, 99),
    )


def summarize_runs(end_to_end_seconds: list[float]) -> tuple[float, float, float]:
    """Across repeated runs (e.g. three run_index rows) for chart aggregates."""
    return summarize_chunks(end_to_end_seconds)