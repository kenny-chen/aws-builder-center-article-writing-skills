"""Production reader for one delivered book.

The strategy keeps a tick only when that tick arrived.
Missing seq values get no decision. The alarm watches that gap.
Flush is the rollback. This module does not call AWS.
"""

from __future__ import annotations

from wide_fanout.protocol import alarm_for_missing, record


def decide(seq: int) -> str:
    """Keep one arrived tick. The book price must equal the seq."""

    row = record(seq)
    if row["px"] != seq or row["qty"] != 1:
        raise RuntimeError(f"strategy rejected a broken book row at seq {seq}")
    return "keep"


def skipped_seqs(ticks: int, last_seq: int | None, missing: int) -> list[int]:
    """Seq values with no delivery. They must be a suffix of the book."""

    if missing < 0 or ticks < 0:
        raise ValueError("ticks and missing must be valid")
    if missing == 0:
        if last_seq != ticks - 1:
            raise RuntimeError("complete book did not end on the last seq")
        return []
    if last_seq is None:
        gap = list(range(ticks))
    else:
        gap = list(range(last_seq + 1, ticks))
    if len(gap) != missing:
        raise RuntimeError(f"gap {len(gap)} != missing {missing}")
    return gap


def read_path(name: str, ticks: int, last_seq: int | None, missing: int, delivered: int) -> dict:
    """Run the strategy on one measured path and set the alarm."""

    gap = skipped_seqs(ticks, last_seq, missing)
    if delivered + missing != ticks:
        raise RuntimeError("delivered plus missing must equal the book")
    keeps = [decide(seq) for seq in range(delivered)]
    if any(item != "keep" for item in keeps):
        raise RuntimeError("strategy produced a non-keep decision")
    alarm = alarm_for_missing(missing)
    return {
        "name": name,
        "decisions": len(keeps),
        "skipped": len(gap),
        "first_skipped": gap[0] if gap else None,
        "alarm": alarm,
        "rollback": "flush" if alarm == "ALARM" else "none",
    }
