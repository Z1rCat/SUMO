from __future__ import annotations

import random
from dataclasses import dataclass

from src.alns.state import ALNSState
from src.graph.shortest_path import ShortestPathIndex


@dataclass
class InsertionCandidate:
    k: int
    pos: int
    demand_edge: str
    added_cost: float


def _positions_to_try(route_len: int, max_positions: int = 14) -> list[int]:
    if route_len + 1 <= max_positions:
        return list(range(route_len + 1))
    step = max(1, route_len // max_positions)
    vals = list(range(0, route_len + 1, step))
    if vals[-1] != route_len:
        vals.append(route_len)
    return vals


def _sample_vehicle_ids(K: int, max_vehicle_trials: int, rng: random.Random) -> list[int]:
    ids = list(range(K))
    rng.shuffle(ids)
    return ids[: min(K, max_vehicle_trials)]


def _evaluate_insertion_cost(
    state: ALNSState,
    sp: ShortestPathIndex,
    k: int,
    route: list[str],
    pos: int,
    demand_edge: str,
) -> float:
    e = state.edge_attr[demand_edge]
    u = e["from"]
    v = e["to"]

    left_node = state.origins[k] if pos == 0 else state.edge_attr[route[pos - 1]]["to"]
    right_node = None if pos == len(route) else state.edge_attr[route[pos]]["from"]

    pre_cost = sp.dist(left_node, u)
    if pre_cost == float("inf"):
        return float("inf")

    post_cost = 0.0
    if right_node is not None:
        post_cost = sp.dist(v, right_node)
        if post_cost == float("inf"):
            return float("inf")

    return pre_cost + float(e[state.cost_key]) + post_cost


def _materialize_insertion_route(
    state: ALNSState,
    sp: ShortestPathIndex,
    cand: InsertionCandidate,
) -> list[str] | None:
    route = state.routes[cand.k]
    pos = cand.pos
    demand_edge = cand.demand_edge
    e = state.edge_attr[demand_edge]
    u = e["from"]
    v = e["to"]

    left_node = state.origins[cand.k] if pos == 0 else state.edge_attr[route[pos - 1]]["to"]
    right_node = None if pos == len(route) else state.edge_attr[route[pos]]["from"]

    pre = sp.path_edges(left_node, u)
    if pre is None:
        return None
    post: list[str] = []
    if right_node is not None:
        post_p = sp.path_edges(v, right_node)
        if post_p is None:
            return None
        post = post_p
    return route[:pos] + pre + [demand_edge] + post + route[pos:]


def _best_insertion_for_edge(
    state: ALNSState,
    sp: ShortestPathIndex,
    demand_edge: str,
    rng: random.Random,
    max_positions: int = 6,
    max_vehicle_trials: int = 8,
) -> InsertionCandidate | None:
    best: InsertionCandidate | None = None

    for k in _sample_vehicle_ids(len(state.routes), max_vehicle_trials, rng):
        route = state.routes[k]
        for pos in _positions_to_try(len(route), max_positions=max_positions):
            added_cost = _evaluate_insertion_cost(state, sp, k, route, pos, demand_edge)
            if added_cost == float("inf"):
                continue

            new_cost_k = state.cost_k[k] + added_cost
            new_total = state.total_cost + added_cost
            if new_cost_k > state.H + 1e-9:
                continue
            if new_total > state.B + 1e-9:
                continue

            if best is None or added_cost < best.added_cost:
                best = InsertionCandidate(k=k, pos=pos, demand_edge=demand_edge, added_cost=added_cost)

    return best


def greedy_demand(
    state: ALNSState,
    sp: ShortestPathIndex,
    rng: random.Random,
    max_insertions: int = 4,
    max_edge_candidates: int = 12,
    max_positions: int = 6,
    max_vehicle_trials: int = 8,
) -> bool:
    changed = False
    for _ in range(max_insertions):
        candidates = [e for e in state.d if state.slack[e] > 0]
        if not candidates:
            break
        candidates.sort(key=lambda e: state.w[e] * state.slack[e], reverse=True)
        candidates = candidates[:max_edge_candidates]

        best_move: tuple[float, InsertionCandidate] | None = None
        for e in candidates:
            ins = _best_insertion_for_edge(
                state,
                sp,
                e,
                rng=rng,
                max_positions=max_positions,
                max_vehicle_trials=max_vehicle_trials,
            )
            if ins is None:
                continue
            gain = state.w[e]  # one additional pass can reduce at most one unit slack
            score = gain / max(ins.added_cost, 1e-6)
            if best_move is None or score > best_move[0]:
                best_move = (score, ins)

        if best_move is None:
            break

        move = best_move[1]
        new_route = _materialize_insertion_route(state, sp, move)
        if new_route is None:
            continue
        state.apply_route_change(move.k, new_route)
        changed = True

    return changed


def regret2(
    state: ALNSState,
    sp: ShortestPathIndex,
    rng: random.Random,
    max_insertions: int = 4,
    max_edge_candidates: int = 8,
    max_positions: int = 5,
    max_vehicle_trials: int = 8,
) -> bool:
    changed = False

    for _ in range(max_insertions):
        demand_candidates = [e for e in state.d if state.slack[e] > 0]
        if not demand_candidates:
            break
        demand_candidates.sort(key=lambda e: state.w[e] * state.slack[e], reverse=True)
        demand_candidates = demand_candidates[:max_edge_candidates]

        best_edge = None
        best_regret = -1.0
        best_move: InsertionCandidate | None = None

        for e in demand_candidates:
            feasible: list[InsertionCandidate] = []
            for k in _sample_vehicle_ids(len(state.routes), max_vehicle_trials, rng):
                route = state.routes[k]
                for pos in _positions_to_try(len(route), max_positions=max_positions):
                    added_cost = _evaluate_insertion_cost(state, sp, k, route, pos, e)
                    if added_cost == float("inf"):
                        continue
                    if state.cost_k[k] + added_cost > state.H + 1e-9:
                        continue
                    if state.total_cost + added_cost > state.B + 1e-9:
                        continue
                    feasible.append(InsertionCandidate(k, pos, e, added_cost))

            if not feasible:
                continue
            feasible.sort(key=lambda x: x.added_cost)
            best1 = feasible[0]
            best2_cost = feasible[1].added_cost if len(feasible) >= 2 else best1.added_cost + 1.0
            regret = best2_cost - best1.added_cost

            if regret > best_regret:
                best_regret = regret
                best_edge = e
                best_move = best1

        if best_move is None or best_edge is None:
            break

        new_route = _materialize_insertion_route(state, sp, best_move)
        if new_route is None:
            continue
        state.apply_route_change(best_move.k, new_route)
        changed = True

    return changed


if __name__ == "__main__":
    print("repair operators self-check")
