from __future__ import annotations

import csv
import json
import statistics
from pathlib import Path

from src.alns.state import ALNSState


def _quantiles(vals: list[float]) -> dict[str, float]:
    if not vals:
        return {"p25": 0.0, "p50": 0.0, "p75": 0.0}
    sv = sorted(vals)

    def pick(q: float) -> float:
        idx = min(len(sv) - 1, max(0, int(q * (len(sv) - 1))))
        return float(sv[idx])

    return {"p25": pick(0.25), "p50": pick(0.50), "p75": pick(0.75)}


def compute_metrics(state: ALNSState) -> dict:
    se = list(state.d.keys())
    n = len(se)
    se_set = set(se)
    q_hits_per_vehicle = [sum(1 for eid in r if eid in se_set) for r in state.routes]
    nonempty_vehicles = sum(1 for r in state.routes if len(r) > 0)

    met = {
        "obj": float(state.obj),
        "total_cost": float(state.total_cost),
        "avg_vehicle_cost": float(statistics.mean(state.cost_k) if state.cost_k else 0.0),
        "vehicles": len(state.routes),
        "nonempty_vehicles": nonempty_vehicles,
        "cost_k_list": list(map(float, state.cost_k or [])),
        "q_hits_per_vehicle": q_hits_per_vehicle,
        "se_size": n,
        "invalid_eid_count": int(state.invalid_eid_count),
        "invalid_eid_samples": list(state.invalid_eid_samples or []),
    }

    if n == 0:
        met["hit_rate"] = 1.0
        met["weighted_hit_rate"] = 1.0
        return met

    zero_slack = sum(1 for e in se if state.slack[e] == 0)
    weighted_total = sum(state.w[e] * state.d[e] for e in se)
    weighted_unmet = sum(state.w[e] * state.slack[e] for e in se)

    q_vals = [float(state.q[e]) for e in se]
    s_vals = [float(state.slack[e]) for e in se]

    met.update(
        {
            "hit_rate": float(zero_slack / n),
            "weighted_hit_rate": float(1.0 - (weighted_unmet / weighted_total if weighted_total > 0 else 0.0)),
            "q_stats": {
                "min": min(q_vals),
                "max": max(q_vals),
                "mean": statistics.mean(q_vals),
                "quantiles": _quantiles(q_vals),
            },
            "slack_stats": {
                "min": min(s_vals),
                "max": max(s_vals),
                "mean": statistics.mean(s_vals),
                "quantiles": _quantiles(s_vals),
            },
        }
    )
    return met


def build_pre_dispatch_state(state: ALNSState) -> ALNSState:
    """Build the no-dispatch reference state with q=0 and empty routes."""
    return ALNSState(
        routes=[[] for _ in state.routes],
        origins=list(state.origins),
        edge_attr=state.edge_attr,
        d=dict(state.d),
        w=dict(state.w),
        H=state.H,
        B=state.B,
        cost_key=state.cost_key,
        task_meta={k: dict(v) for k, v in (state.task_meta or {}).items()},
    )


def write_metrics(metrics: dict, out_json: str | Path, out_csv: str | Path | None = None) -> None:
    out_json = Path(out_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    if out_csv is None:
        return
    out_csv = Path(out_csv)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    flat = {
        "obj": metrics.get("obj", 0.0),
        "hit_rate": metrics.get("hit_rate", 0.0),
        "weighted_hit_rate": metrics.get("weighted_hit_rate", 0.0),
        "total_cost": metrics.get("total_cost", 0.0),
        "avg_vehicle_cost": metrics.get("avg_vehicle_cost", 0.0),
        "nonempty_vehicles": metrics.get("nonempty_vehicles", 0),
        "invalid_eid_count": metrics.get("invalid_eid_count", 0),
    }
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(flat.keys()))
        w.writeheader()
        w.writerow(flat)


def write_before_after_metrics(
    pre_dispatch: dict,
    initial_solution: dict,
    best_solution: dict,
    out_csv: str | Path,
) -> None:
    """Write a three-stage metric comparison table."""
    keys = ["obj", "hit_rate", "weighted_hit_rate", "total_cost", "avg_vehicle_cost", "nonempty_vehicles"]

    def improvement(metric: str, old: object, new: object) -> object:
        try:
            old_v = float(old)
            new_v = float(new)
        except Exception:
            return ""
        if metric in {"hit_rate", "weighted_hit_rate"}:
            return new_v - old_v
        return old_v - new_v

    path = Path(out_csv)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        fields = [
            "metric",
            "pre_dispatch",
            "initial_solution",
            "best_solution",
            "improvement_vs_pre_dispatch",
            "improvement_vs_initial",
        ]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for key in keys:
            pre = pre_dispatch.get(key, "")
            init = initial_solution.get(key, "")
            best = best_solution.get(key, "")
            writer.writerow(
                {
                    "metric": key,
                    "pre_dispatch": pre,
                    "initial_solution": init,
                    "best_solution": best,
                    "improvement_vs_pre_dispatch": improvement(key, pre, best),
                    "improvement_vs_initial": improvement(key, init, best),
                }
            )


if __name__ == "__main__":
    print("metrics module self-check")
