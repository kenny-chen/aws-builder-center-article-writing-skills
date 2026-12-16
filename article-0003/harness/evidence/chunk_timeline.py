"""Reconstruct cumulative chunk completion vs wall-clock from per-chunk harness timings.

Batch / Map / Fargate fan-out runs chunks in parallel waves. Each wave finishes when
the slowest chunk in that wave completes (max wall_s), plus optional job startup overhead.
"""

from __future__ import annotations

# Matches article-0003 lab orchestration (Batch array width, Map max concurrency).
STACK_PARALLEL = {"B": 128, "M": 96, "F": 40}
# Job/array startup before first chunk wall time (aligned with harness/sim_lab_results.py).
STACK_OVERHEAD_S = {"B": 38.0, "M": 68.0, "F": 112.0}


def chunk_completion_points(
    chunk_wall_seconds: list[float],
    *,
    stack: str,
    parallelism: int | None = None,
    overhead_s: float | None = None,
) -> list[tuple[float, int]]:
    """Return (elapsed_seconds, chunks_completed) at each chunk finish (one step per child job).

    Each array wave starts together; a chunk completes at wave_start + its wall_s. Points are
    sorted by elapsed time so the chart shows concave ramps within a wave and pauses between waves.
    """
    if not chunk_wall_seconds:
        return [(0.0, 0)]
    p = parallelism if parallelism is not None else STACK_PARALLEL[stack]
    if p <= 0:
        raise ValueError("parallelism must be positive")
    overhead = overhead_s if overhead_s is not None else STACK_OVERHEAD_S[stack]

    finish_times: list[float] = []
    wave_start = overhead
    n = len(chunk_wall_seconds)
    for start in range(0, n, p):
        wave = chunk_wall_seconds[start : start + p]
        for wall_s in wave:
            finish_times.append(wave_start + wall_s)
        if wave:
            wave_start += max(wave)

    finish_times.sort()
    points: list[tuple[float, int]] = [(0.0, 0)]
    for i, elapsed in enumerate(finish_times, start=1):
        points.append((elapsed, i))
    return points


def wave_completion_points(
    chunk_wall_seconds: list[float],
    *,
    stack: str,
    parallelism: int | None = None,
    overhead_s: float | None = None,
) -> list[tuple[float, int]]:
    """Return (elapsed_seconds, chunks_completed) at each array wave boundary."""
    if not chunk_wall_seconds:
        return [(0.0, 0)]
    p = parallelism if parallelism is not None else STACK_PARALLEL[stack]
    if p <= 0:
        raise ValueError("parallelism must be positive")
    overhead = overhead_s if overhead_s is not None else STACK_OVERHEAD_S[stack]

    n = len(chunk_wall_seconds)
    points: list[tuple[float, int]] = [(0.0, 0)]
    elapsed = overhead
    for start in range(0, n, p):
        wave = chunk_wall_seconds[start : start + p]
        elapsed += max(wave)
        completed = min(start + len(wave), n)
        points.append((elapsed, completed))
    return points