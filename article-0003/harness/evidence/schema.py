from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1

REQUIRED_AWS_KEYS = (
    "service",  # batch | stepfunctions | ecs
    "resource_id",
    "status",
    "started_at_ms",
    "stopped_at_ms",
)


@dataclass
class RunEvidence:
    """One end-to-end lab run. Written only from AWS API fields + harness chunk logs."""

    schema_version: int
    stack: str  # B | M | F
    path_count: int
    run_index: int
    run_id: str
    region: str
    end_to_end_s: float
    chunk_wall_seconds: list[float]
    chunk_errors: int
    usd_run: float | None
    aws_evidence: dict[str, Any]
    harness_log_path: str | None = None
    cost_evidence: dict[str, Any] | None = None
    notes: str | None = None

    def validate(self) -> None:
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError(f"unsupported schema_version {self.schema_version}")
        if self.stack not in {"B", "M", "F"}:
            raise ValueError("stack must be B, M, or F")
        if self.path_count not in {1_000_000, 10_000_000}:
            raise ValueError("path_count must be 1_000_000 or 10_000_000")
        if self.run_index not in {1, 2, 3}:
            raise ValueError("run_index must be 1, 2, or 3")
        if self.end_to_end_s <= 0:
            raise ValueError("end_to_end_s must be positive")
        if not self.chunk_wall_seconds:
            raise ValueError("chunk_wall_seconds must be non-empty (from harness export)")
        missing = [k for k in REQUIRED_AWS_KEYS if k not in self.aws_evidence]
        if missing:
            raise ValueError(f"aws_evidence missing keys: {missing}")
        if self.aws_evidence["stopped_at_ms"] < self.aws_evidence["started_at_ms"]:
            raise ValueError("aws_evidence timestamps inconsistent")

    def to_json(self) -> str:
        self.validate()
        return json.dumps(asdict(self), indent=2)

    @classmethod
    def from_path(cls, path: Path) -> RunEvidence:
        data = json.loads(path.read_text(encoding="utf-8"))
        ev = cls(**data)
        ev.validate()
        return ev


def evidence_filename(stack: str, path_count: int, run_index: int) -> str:
    return f"{stack}_{path_count}_{run_index}.json"