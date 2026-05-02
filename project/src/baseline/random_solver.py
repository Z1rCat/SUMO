from __future__ import annotations

import random
import time
from typing import Any

from src.alns.state import ALNSState
from src.graph.shortest_path import ShortestPathIndex


def _coverage_rate(state: ALNSState) -> float:
    if not state.d:
        return 1.0
    hit = sum(1 for e in state.d if state.slack[e] == 0)
    return hit / len(state.d)


def _nonempty_vehicles(state: ALNSState) -> int:
    return sum(1 for r in state.routes if len(r) > 0)


def _sample_positions(route_len: int, rng: random.Random, max_positions: int) -> list[int]:
    if max_positions <= 0 or route_len + 1 <= max_positions:
        vals = list(range(route_len + 1))
        rng.shuffle(vals)
        return vals
    vals = rng.sample(range(route_len + 1), k=max_positions)
    return list(vals)


def _materialize_insertion_route(
    state: ALNSState,
    sp: ShortestPathIndex,
    k: int,
    pos: int,
    demand_edge: str,
) -> list[str] | None:
    route = state.routes[k]
    e = state.edge_attr[demand_edge]
    u = e["from"]
    v = e["to"]

    left_node = state.origins[k] if pos == 0 else state.edge_attr[route[pos - 1]]["to"]
    right_node = None if pos == len(route) else state.edge_attr[route[pos]]["from"]

    pre = sp.path_edges(left_node, u)
    if pre is None:
        return None

    post: list[str] = []
    if right_node is not None:
        post_path = sp.path_edges(v, right_node)
        if post_path is None:
            return None
        post = post_path

    return route[:pos] + pre + [demand_edge] + post + route[pos:]


def _try_insert_edge(
    state: ALNSState,
    sp: ShortestPathIndex,
    demand_edge: str,
    rng: random.Random,
    max_vehicle_trials: int,
    max_positions: int,
) -> tuple[bool, int, int]:
    vehicle_ids = list(range(len(state.routes)))
    rng.shuffle(vehicle_ids)
    vehicle_ids = vehicle_ids[: min(len(vehicle_ids), max_vehicle_trials)]

    for k in vehicle_ids:
        route = state.routes[k]
        positions = _sample_positions(len(route), rng, max_positions=max_positions)
        for pos in positions:
            new_route = _materialize_insertion_route(state, sp, k, pos, demand_edge)
            if new_route is None:
                continue
            new_cost = state.route_cost(new_route)
            if new_cost == float("inf"):
                continue
            add_cost = new_cost - state.cost_k[k]
            if new_cost > state.H + 1e-9:
                continue
            if state.total_cost + add_cost > state.B + 1e-9:
                continue
            state.apply_route_change(k, new_route)
            return True, k, pos
    return False, -1, -1


def solve_baseline_random(
    net: dict[str, Any],
    SE: list[str],
    d: dict[str, int],
    w: dict[str, float],
    K: int,
    origins: list[str],
    H: float,
    B: float,
    params: dict[str, Any],
    cost_key: str = "travel_time",
) -> tuple[ALNSState, list[dict[str, Any]], dict[str, Any]]:
    edge_attr = net["edges"]
    seed = int(params.get("seed", 1))
    rng = random.Random(seed)
    sp = ShortestPathIndex(edge_attr, weight_key=cost_key)

    state = ALNSState(
        routes=[[] for _ in range(K)],
        origins=origins,
        edge_attr=edge_attr,
        d=d,
        w=w,
        H=H,
        B=B,
        cost_key=cost_key,
    )

    max_steps = int(params.get("max_steps", max(100, 2 * max(1, sum(d.values())))))
    max_stall = int(params.get("max_stall", max(50, len(SE))))
    log_every = max(1, int(params.get("log_every", 10)))
    time_limit_s = float(params.get("time_limit_s", params.get("time_limit_sec", 30)))
    max_vehicle_trials = int(params.get("max_vehicle_trials", K))
    max_positions = int(params.get("max_positions", 8))
    candidate_pool = int(params.get("candidate_pool", max(1, min(200, len(SE)))))

    logs: list[dict[str, Any]] = []
    stall_count = 0
    accepted_moves = 0
    iter_time_ms: list[float] = []
    iter_sp_calls: list[int] = []
    steps_done = 0
    last_log_row: dict[str, Any] | None = None
    t0 = time.time()

    print(f"[baseline_random] init obj={state.obj:.3f}, cost={state.total_cost:.1f}, coverage={_coverage_rate(state):.3f}")

    for step in range(1, max_steps + 1):
        if time.time() - t0 > time_limit_s:
            print(f"[baseline_random] stop by time limit at step={step}")
            break
        candidates = [e for e in d if state.slack[e] > 0]
        if not candidates:
            print(f"[baseline_random] stop by full coverage at step={step}")
            break

        candidates.sort(key=lambda e: (state.w[e] * state.slack[e], state.slack[e]), reverse=True)
        candidates = candidates[:candidate_pool]
        picked = rng.choice(candidates)

        it_t0 = time.perf_counter()
        sp_before = sp.perf_stats()
        obj_before = state.obj

        accepted, veh_k, pos = _try_insert_edge(
            state,
            sp,
            demand_edge=picked,
            rng=rng,
            max_vehicle_trials=max_vehicle_trials,
            max_positions=max_positions,
        )

        delta = state.obj - obj_before
        if accepted:
            accepted_moves += 1
            stall_count = 0
        else:
            stall_count += 1

        row = {
            "iter": step,
            "cur_obj": float(state.obj),
            "best_obj": float(state.obj),
            "delta": float(delta),
            "accepted": bool(accepted),
            "destroy_op": "na",
            "repair_op": "random_insert",
            "total_cost": float(state.total_cost),
            "nonempty_vehicles": int(_nonempty_vehicles(state)),
            "route_breaks_before": 0,
            "route_breaks_after": 0,
            "reject_reason": "" if accepted else "no_feasible_insertion",
            "picked_edge": picked,
            "vehicle_k": veh_k,
            "insert_pos": pos,
        }
        last_log_row = row

        if step % log_every == 0:
            logs.append(row)
            print(
                "[baseline step {:4d}] obj={:.3f} delta={:.3f} acc={} cost={:.1f} nonempty={}".format(
                    step,
                    state.obj,
                    delta,
                    int(accepted),
                    state.total_cost,
                    row["nonempty_vehicles"],
                )
            )

        it_t1 = time.perf_counter()
        sp_after = sp.perf_stats()
        iter_time_ms.append((it_t1 - it_t0) * 1000.0)
        iter_sp_calls.append(
            (sp_after["sp_calls_dist"] - sp_before["sp_calls_dist"])
            + (sp_after["sp_calls_path"] - sp_before["sp_calls_path"])
        )
        steps_done = step

        if stall_count >= max_stall:
            print(f"[baseline_random] stop by stall limit at step={step}")
            break

    if not logs and last_log_row is not None:
        logs.append(last_log_row)

    sp_stats = sp.perf_stats()
    if iter_time_ms:
        iter_time_mean = sum(iter_time_ms) / len(iter_time_ms)
        iter_time_max = max(iter_time_ms)
        sorted_time = sorted(iter_time_ms)
        iter_time_p50 = sorted_time[len(sorted_time) // 2]
    else:
        iter_time_mean = 0.0
        iter_time_max = 0.0
        iter_time_p50 = 0.0

    perf = {
        **sp_stats,
        "iters_done": steps_done,
        "avg_sp_calls_per_iter": (sum(iter_sp_calls) / len(iter_sp_calls)) if iter_sp_calls else 0.0,
        "iter_time_ms_mean": iter_time_mean,
        "iter_time_ms_p50": iter_time_p50,
        "iter_time_ms_max": iter_time_max,
        "log_every": log_every,
        "accepted_moves": accepted_moves,
        "solver": "baseline_random",
    }

    print(f"[baseline_random] done obj={state.obj:.3f}, cost={state.total_cost:.1f}, coverage={_coverage_rate(state):.3f}")
    return state, logs, perf


if __name__ == "__main__":
    print("baseline random solver self-check")
