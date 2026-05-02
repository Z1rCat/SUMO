from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from src.data.simple_frame import rows_from_table


def reconcile_execution(
    planned_routes: list[list[str]],
    executed_edge_sequences: dict[str, list[str]],
    actual_pass_records: Any,
    *,
    edge_to_device: dict[str, str] | None = None,
    output_dir: str | Path | None = None,
    capture_rate_threshold: float = 0.8,
) -> list[dict[str, Any]]:
    """Compare planned visits, executed edge traces and device captures."""
    edge_to_device = edge_to_device or {}
    planned = Counter(eid for route in planned_routes for eid in route)
    executed = Counter(eid for route in executed_edge_sequences.values() for eid in route)
    actual_rows = rows_from_table(actual_pass_records)
    actual_by_device = Counter(str(r.get("device_id")) for r in actual_rows)
    actual_by_edge = Counter(str(r.get("edge_id")) for r in actual_rows if r.get("edge_id") not in (None, ""))

    edges = sorted(set(planned) | set(executed) | set(edge_to_device) | set(actual_by_edge))
    rows: list[dict[str, Any]] = []
    for eid in edges:
        device_id = edge_to_device.get(eid, eid)
        expected = int(planned.get(eid, 0))
        executed_count = int(executed.get(eid, 0))
        actual = int(actual_by_edge.get(eid, actual_by_device.get(device_id, 0)))
        capture_rate = actual / expected if expected > 0 else 1.0
        execution_flag = expected > 0 and executed_count < expected
        sensor_flag = (expected > 0 and executed_count >= expected and actual == 0) or (
            expected > 0 and capture_rate < capture_rate_threshold
        )
        reasons = []
        if expected > 0 and executed_count >= expected and actual == 0:
            reasons.append("planned_and_executed_but_no_capture")
        if execution_flag:
            reasons.append("planned_but_trace_missing")
        if expected == 0 and actual > 0 and executed_count == 0:
            reasons.append("capture_without_trace")
            sensor_flag = True
        if expected > 0 and actual > 0 and capture_rate < capture_rate_threshold:
            reasons.append("capture_rate_below_threshold")
        rows.append(
            {
                "edge_id": eid,
                "device_id": device_id,
                "expected_pass_count": expected,
                "executed_pass_count": executed_count,
                "actual_capture_count": actual,
                "capture_rate": capture_rate,
                "execution_deviation_flag": execution_flag,
                "sensor_deviation_flag": sensor_flag,
                "abnormal_reason": ";".join(reasons),
            }
        )

    if output_dir is not None:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "execution_reconcile.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        with (out / "execution_reconcile.csv").open("w", newline="", encoding="utf-8") as f:
            fieldnames = list(rows[0].keys()) if rows else [
                "edge_id",
                "device_id",
                "expected_pass_count",
                "executed_pass_count",
                "actual_capture_count",
                "capture_rate",
                "execution_deviation_flag",
                "sensor_deviation_flag",
                "abnormal_reason",
            ]
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
    return rows
