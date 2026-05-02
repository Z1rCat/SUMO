from __future__ import annotations

from datetime import datetime


def compute_priority_score(
    *,
    gap: int,
    threshold: int,
    alarm_level: int,
    importance_level: int,
    deadline_ts: str,
    planner_start_ts: str,
) -> float:
    """Compute route-task weight from shortage, alarm, importance and urgency."""
    shortage_ratio = gap / max(float(threshold), 1.0)
    alarm_factor = 1.0 + 0.35 * max(0, int(alarm_level))
    importance_factor = 1.0 + 0.25 * max(0, int(importance_level))
    try:
        start = datetime.fromisoformat(planner_start_ts)
        deadline = datetime.fromisoformat(deadline_ts)
        hours_left = max((deadline - start).total_seconds() / 3600.0, 0.0)
    except Exception:
        hours_left = 24.0
    urgency = 1.0 + 1.0 / max(hours_left, 1.0)
    return float(max(0.0, shortage_ratio) * alarm_factor * importance_factor * urgency)

