from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from typing import Any


@dataclass
class ALNSState:
    routes: list[list[str]]
    origins: list[str]
    edge_attr: dict[str, dict[str, Any]]
    d: dict[str, int]
    w: dict[str, float]
    H: float
    B: float
    cost_key: str = "travel_time"
    task_meta: dict[str, dict[str, Any]] | None = None

    cost_k: list[float] | None = None
    total_cost: float = 0.0
    q: dict[str, int] | None = None
    slack: dict[str, int] | None = None
    obj: float = 0.0
    invalid_eid_count: int = 0
    invalid_eid_samples: list[str] | None = None

    def __post_init__(self) -> None:
        if self.invalid_eid_samples is None:
            self.invalid_eid_samples = []

        self.cost_k = [self.route_cost(r) for r in self.routes]
        self.total_cost = float(sum(self.cost_k))

        q = {e: 0 for e in self.d}
        for r in self.routes:
            for eid in r:
                if eid in q:
                    q[eid] += 1
        self.q = q
        self.slack = {e: max(0, self.d[e] - self.q[e]) for e in self.d}
        self.obj = float(sum(self.w[e] * self.slack[e] for e in self.d))

    def clone(self) -> "ALNSState":
        st = ALNSState(
            routes=[list(r) for r in self.routes],
            origins=list(self.origins),
            edge_attr=self.edge_attr,
            d=dict(self.d),
            w=dict(self.w),
            H=self.H,
            B=self.B,
            cost_key=self.cost_key,
            task_meta={k: dict(v) for k, v in (self.task_meta or {}).items()},
        )
        st.cost_k = list(self.cost_k)
        st.total_cost = float(self.total_cost)
        st.q = dict(self.q)
        st.slack = dict(self.slack)
        st.obj = float(self.obj)
        st.invalid_eid_count = int(self.invalid_eid_count)
        st.invalid_eid_samples = list(self.invalid_eid_samples or [])
        return st

    def route_cost(self, route: list[str]) -> float:
        total = 0.0
        for eid in route:
            if eid not in self.edge_attr:
                self.invalid_eid_count += 1
                if self.invalid_eid_samples is not None and len(self.invalid_eid_samples) < 20:
                    self.invalid_eid_samples.append(str(eid))
                return float("inf")
            total += float(self.edge_attr[eid][self.cost_key])
        return float(total)

    def feasible_budget(self) -> bool:
        return all((c <= self.H + 1e-9) and (not math.isinf(c)) for c in self.cost_k) and self.total_cost <= self.B + 1e-9

    def compute_obj_full(self) -> float:
        q = {e: 0 for e in self.d}
        for r in self.routes:
            for eid in r:
                if eid in q:
                    q[eid] += 1
        slack = {e: max(0, self.d[e] - q[e]) for e in self.d}
        return float(sum(self.w[e] * slack[e] for e in self.d))

    def q_state_payload(self) -> dict[str, Any]:
        task_meta = {k: dict(v) for k, v in (self.task_meta or {}).items()}
        route_added_q: dict[str, int] = {}
        route_total: dict[str, int] = {}
        planned_total: dict[str, int] = {}
        predicted_total_at_deadline: dict[str, int] = {}
        gap_before_opt: dict[str, int] = {}
        gap_after_opt: dict[str, int] = {}
        for eid in self.d:
            a0 = int(float(task_meta.get(eid, {}).get("a0", 0)))
            social_forecast = int(float(task_meta.get(eid, {}).get("social_forecast", 0)))
            q = int(self.q[eid])
            threshold = int(float(task_meta.get(eid, {}).get("threshold", self.d[eid])))
            route_added_q[eid] = q
            route_total[eid] = a0 + q
            planned_total[eid] = route_total[eid]
            predicted_total_at_deadline[eid] = a0 + social_forecast + q
            gap_before_opt[eid] = max(0, threshold - a0 - social_forecast)
            gap_after_opt[eid] = max(0, threshold - a0 - social_forecast - q)
            task_meta.setdefault(eid, {})
            task_meta[eid].update(
                {
                    "threshold": threshold,
                    "a0": a0,
                    "social_forecast": social_forecast,
                    "gap_before_opt": gap_before_opt[eid],
                    "route_added_q": q,
                    "route_total": route_total[eid],
                    "planned_total": route_total[eid],
                    "predicted_total_at_deadline": predicted_total_at_deadline[eid],
                    "gap_after_opt": gap_after_opt[eid],
                }
            )
        return {
            "q": dict(self.q),
            "slack": dict(self.slack),
            "task_meta": task_meta,
            "route_added_q": route_added_q,
            "route_total": route_total,
            "planned_total": planned_total,
            "predicted_total_at_deadline": predicted_total_at_deadline,
            "gap_before_opt": gap_before_opt,
            "gap_after_opt": gap_after_opt,
        }

    def apply_route_change(self, k: int, new_route: list[str]) -> None:
        old_route = self.routes[k]
        old_counts = Counter(eid for eid in old_route if eid in self.d)
        new_counts = Counter(eid for eid in new_route if eid in self.d)

        old_cost = self.cost_k[k]
        new_cost = self.route_cost(new_route)
        self.cost_k[k] = new_cost
        self.total_cost += new_cost - old_cost

        affected = set(old_counts.keys()) | set(new_counts.keys())
        for e in affected:
            old_q = self.q[e]
            delta = new_counts.get(e, 0) - old_counts.get(e, 0)
            if delta == 0:
                continue
            new_q = old_q + delta
            old_slack = self.slack[e]
            new_slack = max(0, self.d[e] - new_q)
            self.q[e] = new_q
            self.slack[e] = new_slack
            self.obj += self.w[e] * (new_slack - old_slack)

        self.routes[k] = list(new_route)


if __name__ == "__main__":
    edge_attr = {
        "e1": {"travel_time": 10},
        "e2": {"travel_time": 20},
        "e3": {"travel_time": 30},
    }
    d = {"e1": 1, "e2": 2}
    w = {"e1": 1.0, "e2": 2.0}
    st = ALNSState(routes=[["e1", "e2"], ["e2"]], origins=["n0", "n1"], edge_attr=edge_attr, d=d, w=w, H=999, B=999)
    print("obj", st.obj)
    st.apply_route_change(0, ["e1"])
    print("obj2", st.obj, "full", st.compute_obj_full())
