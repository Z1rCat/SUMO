from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from src.alns.state import ALNSState


def _write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def verify_solution(state: ALNSState, output_dir: str | Path | None = None) -> dict[str, Any]:
    """Full recomputation check for final routes and incremental ALNS state."""
    edge_attr = state.edge_attr
    q_full = {e: 0 for e in state.d}
    cost_k_full: list[float] = []
    invalid_edges: list[dict[str, Any]] = []
    broken_links: list[dict[str, Any]] = []

    vehicle_invalid_counts: Counter[int] = Counter()
    vehicle_break_counts: Counter[int] = Counter()

    for k, route in enumerate(state.routes):
        cost = 0.0
        for pos, eid in enumerate(route):
            if eid not in edge_attr:
                invalid_edges.append({"vehicle": k, "pos": pos, "edge_id": eid, "reason": "invalid_edge"})
                vehicle_invalid_counts[k] += 1
                cost = float("inf")
                continue
            if eid in q_full:
                q_full[eid] += 1
            if cost != float("inf"):
                cost += float(edge_attr[eid][state.cost_key])
            if pos > 0:
                prev = route[pos - 1]
                if prev not in edge_attr or edge_attr[prev]["to"] != edge_attr[eid]["from"]:
                    vehicle_break_counts[k] += 1
                    broken_links.append(
                        {
                            "vehicle": k,
                            "pos": pos,
                            "prev_edge": prev,
                            "edge_id": eid,
                            "reason": "route_disconnected",
                        }
                    )
        cost_k_full.append(float(cost))

    total_cost_full = float(sum(cost_k_full))
    slack_full = {e: max(0, int(state.d[e]) - q_full[e]) for e in state.d}
    obj_full = float(sum(float(state.w[e]) * slack_full[e] for e in state.d))

    diff_edges: list[dict[str, Any]] = []
    q_mismatch_count = 0
    gap_mismatch_count = 0
    task_meta = state.task_meta or {}
    for eid in state.d:
        q_inc = int(state.q[eid])
        gap_inc = int(state.slack[eid])
        gap_full = int(slack_full[eid])
        q_mismatch = q_full[eid] != q_inc
        gap_mismatch = gap_full != gap_inc
        if q_mismatch:
            q_mismatch_count += 1
        if gap_mismatch:
            gap_mismatch_count += 1
        meta = dict(task_meta.get(eid, {}))
        a0 = int(float(meta.get("a0", 0)))
        social_forecast = int(float(meta.get("social_forecast", 0)))
        route_total = a0 + q_full[eid]
        predicted_total = a0 + social_forecast + q_full[eid]
        reasons = []
        if q_mismatch:
            reasons.append("q_mismatch")
        if gap_mismatch:
            reasons.append("gap_mismatch")
        if reasons:
            diff_edges.append(
                {
                    "edge_id": eid,
                    "device_id": meta.get("device_id", ""),
                    "q_incremental": q_inc,
                    "q_full": q_full[eid],
                    "gap_incremental": gap_inc,
                    "gap_full": gap_full,
                    "route_total": route_total,
                    "predicted_total_at_deadline": predicted_total,
                    "diff_reason": ";".join(reasons),
                }
            )

    diff_vehicles: list[dict[str, Any]] = []
    vehicle_budget_violation_count = 0
    for k, full_cost in enumerate(cost_k_full):
        inc_cost = float(state.cost_k[k]) if state.cost_k and k < len(state.cost_k) else 0.0
        budget_violation = bool(full_cost > state.H + 1e-9)
        if budget_violation:
            vehicle_budget_violation_count += 1
        if (
            abs(full_cost - inc_cost) > 1e-6
            or budget_violation
            or vehicle_break_counts.get(k, 0) > 0
            or vehicle_invalid_counts.get(k, 0) > 0
        ):
            diff_vehicles.append(
                {
                    "vehicle_id": k,
                    "cost_incremental": inc_cost,
                    "cost_full": full_cost,
                    "budget": state.H,
                    "budget_violation": budget_violation,
                    "route_break_count": int(vehicle_break_counts.get(k, 0)),
                    "invalid_edge_count": int(vehicle_invalid_counts.get(k, 0)),
                }
            )

    total_cost_mismatch = abs(total_cost_full - float(state.total_cost)) > 1e-6
    obj_mismatch = abs(obj_full - float(state.obj)) > 1e-6
    total_budget_violation = bool(total_cost_full > state.B + 1e-9)
    passed = not (
        invalid_edges
        or broken_links
        or diff_edges
        or diff_vehicles
        or total_cost_mismatch
        or obj_mismatch
        or total_budget_violation
    )
    report = {
        "vehicle_count": len(state.routes),
        "edge_task_count": len(state.d),
        "passed": passed,
        "invalid_edge_count": len(invalid_edges),
        "route_break_count": len(broken_links),
        "vehicle_budget_violation_count": vehicle_budget_violation_count,
        "total_budget_violation": total_budget_violation,
        "q_mismatch_count": q_mismatch_count,
        "gap_mismatch_count": gap_mismatch_count,
        "obj_incremental": float(state.obj),
        "obj_full": obj_full,
        "obj_abs_diff": abs(obj_full - float(state.obj)),
        "total_cost_incremental": float(state.total_cost),
        "total_cost_full": total_cost_full,
        "total_cost_abs_diff": abs(total_cost_full - float(state.total_cost)),
        "diff_edge_count": len(diff_edges),
        "diff_vehicle_count": len(diff_vehicles),
        "total_cost_inc": float(state.total_cost),
        "total_cost_full": total_cost_full,
        "total_cost_mismatch": bool(total_cost_mismatch),
        "obj_inc": float(state.obj),
        "obj_full": obj_full,
        "obj_mismatch": bool(obj_mismatch),
        "budget_B": float(state.B),
        "budget_B_exceeded": bool(total_cost_full > state.B + 1e-9),
        "consistent": passed,
    }

    if output_dir is not None:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "verify_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        _write_csv(out / "verify_report.csv", [report], list(report.keys()))
        _write_csv(
            out / "verify_diff_edges.csv",
            diff_edges,
            [
                "edge_id",
                "device_id",
                "q_incremental",
                "q_full",
                "gap_incremental",
                "gap_full",
                "route_total",
                "predicted_total_at_deadline",
                "diff_reason",
            ],
        )
        _write_csv(
            out / "verify_diff_vehicles.csv",
            diff_vehicles,
            [
                "vehicle_id",
                "cost_incremental",
                "cost_full",
                "budget",
                "budget_violation",
                "route_break_count",
                "invalid_edge_count",
            ],
        )
        (out / "verify_full_state.json").write_text(
            json.dumps(
                {
                    "q_full": q_full,
                    "slack_full": slack_full,
                    "obj_full": obj_full,
                    "cost_k_full": cost_k_full,
                    "total_cost_full": total_cost_full,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    return report
