from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass
from typing import Any

from src.alns.accept_sa import accept_sa, cool_down
from src.alns.operators_destroy import random_segment, worst_gain
from src.alns.operators_repair import greedy_demand, regret2
from src.alns.param_calibration import apply_auto_calibration
from src.alns.state import ALNSState
from src.alns.weight_update import AdaptiveOperatorSelector
from src.graph.shortest_path import ShortestPathIndex


@dataclass
class SolveArtifacts:
    init_state: ALNSState
    best_state: ALNSState
    logs: list[dict[str, Any]]
    perf: dict[str, Any]
    stop_reason: str


def _coverage_rate(state: ALNSState) -> float:
    if not state.d:
        return 1.0
    hit = sum(1 for e in state.d if state.slack[e] == 0)
    return hit / len(state.d)


def _nonempty_vehicles(state: ALNSState) -> int:
    return sum(1 for r in state.routes if len(r) > 0)


def _count_route_breaks(route_edges: list[str], edge_attr: dict[str, dict[str, Any]]) -> int:
    cnt = 0
    for i in range(len(route_edges) - 1):
        e1 = route_edges[i]
        e2 = route_edges[i + 1]
        if e1 not in edge_attr or e2 not in edge_attr:
            cnt += 1
            continue
        if edge_attr[e1]["to"] != edge_attr[e2]["from"]:
            cnt += 1
    return cnt


def heal_route(
    route_edges: list[str],
    edge_attr: dict[str, dict[str, Any]],
    sp: ShortestPathIndex,
) -> tuple[list[str], int, int, int]:
    """Heal disconnected route by shortest-path bridging between broken edge pairs.

    Returns:
        healed_route, route_breaks_before, route_breaks_after, unresolved_breaks
    """
    if len(route_edges) <= 1:
        return list(route_edges), 0, 0, 0

    healed = [route_edges[0]]
    breaks_before = 0
    unresolved = 0

    for eid in route_edges[1:]:
        prev = healed[-1]
        if prev not in edge_attr or eid not in edge_attr:
            breaks_before += 1
            unresolved += 1
            healed.append(eid)
            continue

        prev_to = edge_attr[prev]["to"]
        cur_from = edge_attr[eid]["from"]
        if prev_to == cur_from:
            healed.append(eid)
            continue

        breaks_before += 1
        bridge = sp.path_edges(prev_to, cur_from)
        if bridge is None:
            unresolved += 1
        else:
            healed.extend(bridge)
        healed.append(eid)

    breaks_after = _count_route_breaks(healed, edge_attr)
    return healed, breaks_before, breaks_after, unresolved


def _heal_state_routes(state: ALNSState, sp: ShortestPathIndex) -> tuple[int, int, int]:
    before_total = 0
    after_total = 0
    unresolved_total = 0

    for k in range(len(state.routes)):
        route = state.routes[k]
        healed, b_before, b_after, unresolved = heal_route(route, state.edge_attr, sp)
        before_total += b_before
        after_total += b_after
        unresolved_total += unresolved
        if healed != route:
            state.apply_route_change(k, healed)

    return before_total, after_total, unresolved_total


def _resolve_warm_start_params(params: dict[str, Any], K: int) -> dict[str, int]:
    cfg = dict(params.get("warm_start", {}))
    return {
        "max_insertions": int(cfg.get("max_insertions", max(50, min(200, K * 12)))),
        "max_edge_candidates": int(cfg.get("max_edge_candidates", 200)),
        "max_positions": int(cfg.get("max_positions", 20)),
        "max_vehicle_trials": int(cfg.get("max_vehicle_trials", K)),
    }


def _resolve_repair_params(params: dict[str, Any], K: int) -> tuple[dict[str, int], dict[str, int]]:
    cfg = dict(params.get("repair", {}))
    defaults = {
        "max_insertions": int(cfg.get("max_insertions", 5)),
        "max_edge_candidates": int(cfg.get("max_edge_candidates", 120)),
        "max_positions": int(cfg.get("max_positions", 12)),
        "max_vehicle_trials": int(cfg.get("max_vehicle_trials", K)),
    }

    greedy_cfg = dict(cfg.get("greedy_demand", {}))
    regret_cfg = dict(cfg.get("regret2", {}))

    greedy_params = {
        "max_insertions": int(greedy_cfg.get("max_insertions", defaults["max_insertions"])),
        "max_edge_candidates": int(greedy_cfg.get("max_edge_candidates", defaults["max_edge_candidates"])),
        "max_positions": int(greedy_cfg.get("max_positions", defaults["max_positions"])),
        "max_vehicle_trials": int(greedy_cfg.get("max_vehicle_trials", defaults["max_vehicle_trials"])),
    }
    regret_params = {
        "max_insertions": int(regret_cfg.get("max_insertions", defaults["max_insertions"])),
        "max_edge_candidates": int(regret_cfg.get("max_edge_candidates", defaults["max_edge_candidates"])),
        "max_positions": int(regret_cfg.get("max_positions", defaults["max_positions"])),
        "max_vehicle_trials": int(regret_cfg.get("max_vehicle_trials", defaults["max_vehicle_trials"])),
    }
    return greedy_params, regret_params


def _build_initial_state(
    edge_attr: dict[str, dict[str, Any]],
    d: dict[str, int],
    w: dict[str, float],
    K: int,
    origins: list[str],
    H: float,
    B: float,
    cost_key: str,
    sp: ShortestPathIndex,
    rng: random.Random,
    warm_start_params: dict[str, int],
    task_meta: dict[str, dict[str, Any]] | None = None,
) -> ALNSState:
    state = ALNSState(
        routes=[[] for _ in range(K)],
        origins=origins,
        edge_attr=edge_attr,
        d=d,
        w=w,
        H=H,
        B=B,
        cost_key=cost_key,
        task_meta=task_meta,
    )

    greedy_demand(
        state,
        sp,
        rng,
        max_insertions=warm_start_params["max_insertions"],
        max_edge_candidates=warm_start_params["max_edge_candidates"],
        max_positions=warm_start_params["max_positions"],
        max_vehicle_trials=warm_start_params["max_vehicle_trials"],
    )
    _heal_state_routes(state, sp)
    return state


def solve_alns(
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
    task_meta: dict[str, dict[str, Any]] | None = None,
) -> SolveArtifacts:
    params = apply_auto_calibration(params)
    edge_attr = net["edges"]
    seed = int(params.get("seed", 1))
    rng = random.Random(seed)

    sp = ShortestPathIndex(edge_attr, weight_key=cost_key)

    warm_start_params = _resolve_warm_start_params(params, K)
    repair_greedy_params, repair_regret_params = _resolve_repair_params(params, K)

    current = _build_initial_state(
        edge_attr,
        d,
        w,
        K,
        origins,
        H,
        B,
        cost_key,
        sp,
        rng,
        warm_start_params,
        task_meta=task_meta,
    )
    current.task_meta = {e: dict((task_meta or {}).get(e, {})) for e in current.d}
    best = current.clone()
    init_state = current.clone()

    destroy_ops = {
        "random_segment": lambda st: random_segment(st, rng, tuple(params.get("destroy_frac", [0.1, 0.3]))),
        "worst_gain": lambda st: worst_gain(st, rng, tuple(params.get("destroy_frac", [0.1, 0.3]))),
    }
    repair_ops = {
        "greedy_demand": lambda st: greedy_demand(
            st,
            sp,
            rng,
            max_insertions=repair_greedy_params["max_insertions"],
            max_edge_candidates=repair_greedy_params["max_edge_candidates"],
            max_positions=repair_greedy_params["max_positions"],
            max_vehicle_trials=repair_greedy_params["max_vehicle_trials"],
        ),
        "regret2": lambda st: regret2(
            st,
            sp,
            rng,
            max_insertions=repair_regret_params["max_insertions"],
            max_edge_candidates=repair_regret_params["max_edge_candidates"],
            max_positions=repair_regret_params["max_positions"],
            max_vehicle_trials=repair_regret_params["max_vehicle_trials"],
        ),
    }

    destroy_names = [n for n in params.get("operators", {}).get("destroy", ["random_segment", "worst_gain"]) if n in destroy_ops]
    repair_names = [n for n in params.get("operators", {}).get("repair", ["greedy_demand", "regret2"]) if n in repair_ops]
    if not destroy_names:
        destroy_names = ["random_segment"]
    if not repair_names:
        repair_names = ["greedy_demand"]

    sel_destroy = AdaptiveOperatorSelector(destroy_names)
    sel_repair = AdaptiveOperatorSelector(repair_names)

    T = float(params.get("sa", {}).get("T0", 1000.0))
    alpha = float(params.get("sa", {}).get("alpha", 0.995))
    iters = int(params.get("iters", 2000))
    time_limit_sec = float(params.get("time_limit_s", params.get("time_limit_sec", 120)))
    no_improve_limit = int(params.get("no_improve_limit", 600))
    verify_every = int(params.get("verify_full_obj_every", 0))
    log_every = max(1, int(params.get("log_every", 10)))

    logs: list[dict[str, Any]] = []
    no_improve = 0
    t0 = time.time()
    iter_time_ms: list[float] = []
    iter_sp_calls: list[int] = []
    it_done = 0
    last_log_row: dict[str, Any] | None = None
    stop_reason = "iters_exhausted"

    print(f"[solver] init obj={current.obj:.3f}, cost={current.total_cost:.1f}, coverage={_coverage_rate(current):.3f}")

    for it in range(1, iters + 1):
        if time.time() - t0 > time_limit_sec:
            print(f"[solver] stop by time limit at iter={it}")
            stop_reason = "time_limit"
            break
        if no_improve >= no_improve_limit:
            print(f"[solver] stop by no-improve limit at iter={it}")
            stop_reason = "no_improve_limit"
            break

        it_t0 = time.perf_counter()
        sp_before = sp.perf_stats()

        cand = current.clone()
        d_name = sel_destroy.sample(rng)
        r_name = sel_repair.sample(rng)

        destroy_breaks_before = 0
        destroy_breaks_after = 0
        destroy_unresolved = 0

        proposal = destroy_ops[d_name](cand)
        if proposal is not None:
            k, new_route = proposal
            healed_route, b_before, b_after, unresolved = heal_route(new_route, edge_attr, sp)
            destroy_breaks_before += b_before
            destroy_breaks_after += b_after
            destroy_unresolved += unresolved
            cand.apply_route_change(k, healed_route)

        repair_ops[r_name](cand)

        heal_before_all, heal_after_all, heal_unresolved_all = _heal_state_routes(cand, sp)
        route_breaks_after = int(heal_after_all)
        route_breaks_before = int(destroy_breaks_before + heal_before_all)
        unresolved_breaks = int(destroy_unresolved + heal_unresolved_all)

        delta = cand.obj - current.obj
        accepted = False
        improved = False
        global_best = False
        reject_reason = ""

        max_route_cost = max(cand.cost_k) if cand.cost_k else 0.0
        budget_ok = (max_route_cost <= H + 1e-9) and (cand.total_cost <= B + 1e-9)
        has_invalid_eid = cand.invalid_eid_count > current.invalid_eid_count

        if has_invalid_eid:
            reject_reason = "invalid_eid"
            no_improve += 1
        elif unresolved_breaks > 0 or route_breaks_after > 0:
            reject_reason = "route_disconnected"
            no_improve += 1
        elif not budget_ok:
            reject_reason = "budget_violation"
            no_improve += 1
        else:
            # Strict budget assertion before any acceptance
            if not ((max_route_cost <= H + 1e-9) and (cand.total_cost <= B + 1e-9)):
                reject_reason = "budget_violation"
                no_improve += 1
            else:
                accepted = accept_sa(delta, T, rng)
                if accepted:
                    current = cand
                    improved = delta < 0
                    if current.obj < best.obj - 1e-9:
                        best = current.clone()
                        global_best = True
                        no_improve = 0
                    else:
                        no_improve += 1
                else:
                    reject_reason = "sa_reject"
                    no_improve += 1

        sel_destroy.add_result(d_name, is_global_best=global_best, is_improve=improved, is_accepted=accepted)
        sel_repair.add_result(r_name, is_global_best=global_best, is_improve=improved, is_accepted=accepted)

        if it % 50 == 0:
            sel_destroy.update_weights()
            sel_repair.update_weights()

        T = cool_down(T, alpha)

        if verify_every > 0 and it % verify_every == 0:
            full_obj = current.compute_obj_full()
            if abs(full_obj - current.obj) > 1e-6:
                raise AssertionError(f"Incremental obj mismatch at iter={it}: inc={current.obj}, full={full_obj}")

        row = {
            "iter": it,
            "cur_obj": float(current.obj),
            "best_obj": float(best.obj),
            "delta": float(delta),
            "accepted": bool(accepted),
            "destroy_op": d_name,
            "repair_op": r_name,
            "total_cost": float(current.total_cost),
            "nonempty_vehicles": int(_nonempty_vehicles(current)),
            "route_breaks_before": int(route_breaks_before),
            "route_breaks_after": int(route_breaks_after),
            "reject_reason": reject_reason,
        }
        last_log_row = row

        if it % log_every == 0:
            logs.append(row)
            print(
                "[iter {:4d}] cur={:.3f} best={:.3f} delta={:.3f} acc={} cost={:.1f} nonempty={} breaks_after={}".format(
                    it,
                    current.obj,
                    best.obj,
                    delta,
                    int(accepted),
                    current.total_cost,
                    row["nonempty_vehicles"],
                    row["route_breaks_after"],
                )
            )

        it_t1 = time.perf_counter()
        sp_after = sp.perf_stats()
        iter_time_ms.append((it_t1 - it_t0) * 1000.0)
        iter_sp_calls.append(
            (sp_after["sp_calls_dist"] - sp_before["sp_calls_dist"])
            + (sp_after["sp_calls_path"] - sp_before["sp_calls_path"])
        )
        it_done = it

    # Ensure final best routes are continuous
    _heal_state_routes(best, sp)

    if not logs and last_log_row is not None:
        logs.append(last_log_row)

    print(f"[solver] done best obj={best.obj:.3f}, cost={best.total_cost:.1f}, coverage={_coverage_rate(best):.3f}")
    sp_stats = sp.perf_stats()
    if iter_time_ms:
        iter_time_mean = sum(iter_time_ms) / len(iter_time_ms)
        iter_time_max = max(iter_time_ms)
        srt = sorted(iter_time_ms)
        iter_time_p50 = srt[len(srt) // 2]
    else:
        iter_time_mean = 0.0
        iter_time_max = 0.0
        iter_time_p50 = 0.0
    avg_sp_calls_per_iter = (sum(iter_sp_calls) / len(iter_sp_calls)) if iter_sp_calls else 0.0

    perf = {
        **sp_stats,
        "iters_done": it_done,
        "avg_sp_calls_per_iter": avg_sp_calls_per_iter,
        "iter_time_ms_mean": iter_time_mean,
        "iter_time_ms_p50": iter_time_p50,
        "iter_time_ms_max": iter_time_max,
        "log_every": log_every,
        "derived_stop_params": params.get("derived_stop_params"),
    }
    print(
        "[perf] dist_calls={} path_calls={} dist_hit/miss={}/{} path_hit/miss={}/{} avg_sp_calls_per_iter={:.1f} iter_ms(mean/p50/max)={:.1f}/{:.1f}/{:.1f}".format(
            perf["sp_calls_dist"],
            perf["sp_calls_path"],
            perf["dist_cache_hits"],
            perf["dist_cache_misses"],
            perf["path_cache_hits"],
            perf["path_cache_misses"],
            perf["avg_sp_calls_per_iter"],
            perf["iter_time_ms_mean"],
            perf["iter_time_ms_p50"],
            perf["iter_time_ms_max"],
        )
    )
    return SolveArtifacts(
        init_state=init_state,
        best_state=best,
        logs=logs,
        perf=perf,
        stop_reason=stop_reason,
    )


if __name__ == "__main__":
    print("solver module self-check")
