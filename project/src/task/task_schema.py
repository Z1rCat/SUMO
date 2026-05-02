from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass
class TaskEdge:
    edge_id: str
    device_id: str
    threshold: int
    a0: int
    social_forecast: int
    gap_before_opt: int
    weight: float
    deadline_ts: str
    importance_level: int
    alarm_level: int

    @property
    def gap(self) -> int:
        """Backward-compatible alias for the pre-dispatch task shortage."""
        return self.gap_before_opt

    def to_dict(self) -> dict[str, object]:
        return asdict(self)
