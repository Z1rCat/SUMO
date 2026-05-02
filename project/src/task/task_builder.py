from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from src.data.simple_frame import rows_from_table
from src.task.priority_score import compute_priority_score
from src.task.task_schema import TaskEdge


REQUIRED_DEVICE_FIELDS = {"device_id", "edge_id", "threshold"}


def _read_device_meta(path: str | Path) -> list[dict[str, Any]]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Device metadata file not found: {p}")
    if p.suffix.lower() == ".json":
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data.get("devices", [])
        if not isinstance(data, list):
            raise ValueError(f"Device metadata JSON must be a list or contain devices list: {p}")
        return [dict(r) for r in data]
    with p.open("r", newline="", encoding="utf-8-sig") as f:
        return [dict(r) for r in csv.DictReader(f)]


def _to_int(value: Any, default: int = 0) -> int:
    if value in (None, ""):
        return default
    return int(float(value))


def _forecast_social_count(
    rows: list[dict[str, Any]],
    device_id: str,
    planner_start_ts: str,
    period_end_ts: str,
    lookback_hours: float,
) -> int:
    start = datetime.fromisoformat(planner_start_ts)
    end = datetime.fromisoformat(period_end_ts)
    horizon_hours = max((end - start).total_seconds() / 3600.0, 0.0)
    if horizon_hours <= 0:
        return 0
    lookback_sec = max(lookback_hours * 3600.0, 1.0)
    recent = 0
    for row in rows:
        if str(row.get("device_id")) != device_id:
            continue
        try:
            ts = datetime.fromisoformat(str(row.get("pass_time")))
        except Exception:
            continue
        delta = (start - ts).total_seconds()
        if 0 <= delta <= lookback_sec:
            recent += 1
    rate_per_hour = recent / max(lookback_hours, 1e-9)
    return int(round(rate_per_hour * horizon_hours))


def build_tasks(
    clean_records: Any,
    device_meta_path: str | Path,
    *,
    planner_start_ts: str,
    period_end_ts: str,
    output_dir: str | Path | None = None,
    forecast_lookback_hours: float = 24.0,
) -> list[TaskEdge]:
    rows = rows_from_table(clean_records)
    meta_rows = _read_device_meta(device_meta_path)
    if meta_rows:
        missing = sorted(REQUIRED_DEVICE_FIELDS - set(meta_rows[0].keys()))
        if missing:
            raise ValueError(f"Device metadata missing required fields: {missing}")

    start = datetime.fromisoformat(planner_start_ts)
    counts = Counter()
    for row in rows:
        try:
            ts = datetime.fromisoformat(str(row.get("pass_time")))
        except Exception:
            continue
        if ts <= start:
            counts[str(row.get("device_id"))] += 1

    tasks: list[TaskEdge] = []
    seen_edges: defaultdict[str, int] = defaultdict(int)
    for meta in meta_rows:
        missing = REQUIRED_DEVICE_FIELDS - set(meta.keys())
        if missing:
            raise ValueError(f"Device metadata row missing required fields: {sorted(missing)}")
        device_id = str(meta["device_id"])
        edge_id = str(meta["edge_id"])
        if edge_id in seen_edges:
            seen_edges[edge_id] += 1
        else:
            seen_edges[edge_id] = 1
        threshold = _to_int(meta.get("threshold"), 0)
        a0 = int(counts.get(device_id, 0))
        forecast = _forecast_social_count(
            rows,
            device_id,
            planner_start_ts,
            period_end_ts,
            forecast_lookback_hours,
        )
        gap = max(0, threshold - a0 - forecast)
        importance = _to_int(meta.get("importance_level"), 1)
        alarm = _to_int(meta.get("alarm_level"), 0)
        deadline_ts = str(meta.get("deadline_ts") or period_end_ts)
        weight = compute_priority_score(
            gap=gap,
            threshold=threshold,
            alarm_level=alarm,
            importance_level=importance,
            deadline_ts=deadline_ts,
            planner_start_ts=planner_start_ts,
        )
        tasks.append(
            TaskEdge(
                edge_id=edge_id,
                device_id=device_id,
                threshold=threshold,
                a0=a0,
                social_forecast=forecast,
                gap_before_opt=gap,
                weight=weight,
                deadline_ts=deadline_ts,
                importance_level=importance,
                alarm_level=alarm,
            )
        )

    if output_dir is not None:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        rows_out = [
            {
                "edge_id": t.edge_id,
                "device_id": t.device_id,
                "threshold": t.threshold,
                "a0": t.a0,
                "social_forecast": t.social_forecast,
                "gap_before_opt": t.gap_before_opt,
                "route_added_q": 0,
                "route_total": t.a0,
                "planned_total": t.a0,
                "predicted_total_at_deadline": t.a0 + t.social_forecast,
                "gap_after_opt": t.gap_before_opt,
                "weight": t.weight,
                "deadline_ts": t.deadline_ts,
                "importance_level": t.importance_level,
                "alarm_level": t.alarm_level,
            }
            for t in tasks
        ]
        (out / "task_summary.json").write_text(json.dumps(rows_out, ensure_ascii=False, indent=2), encoding="utf-8")
        with (out / "task_summary.csv").open("w", newline="", encoding="utf-8") as f:
            fieldnames = list(rows_out[0].keys()) if rows_out else [
                "edge_id",
                "device_id",
                "threshold",
                "a0",
                "social_forecast",
                "gap_before_opt",
                "route_added_q",
                "route_total",
                "planned_total",
                "predicted_total_at_deadline",
                "gap_after_opt",
                "weight",
                "deadline_ts",
                "importance_level",
                "alarm_level",
            ]
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows_out)
    return tasks
