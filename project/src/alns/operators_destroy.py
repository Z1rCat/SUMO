from __future__ import annotations

import math
import random
from collections import Counter

from src.alns.state import ALNSState


Proposal = tuple[int, list[str]] | None


def _segment_delta_obj_remove(state: ALNSState, seg_count: Counter) -> float:
    delta = 0.0
    for e, c in seg_count.items():
        if c <= 0:
            continue
        old_q = state.q[e]
        old_slack = state.slack[e]
        new_slack = max(0, state.d[e] - (old_q - c))
        delta += state.w[e] * (new_slack - old_slack)
    return delta


def random_segment(state: ALNSState, rng: random.Random, destroy_frac: tuple[float, float]) -> Proposal:
    candidates = [i for i, r in enumerate(state.routes) if len(r) > 0]
    if not candidates:
        return None
    k = rng.choice(candidates)
    route = state.routes[k]
    n = len(route)

    frac = rng.uniform(destroy_frac[0], destroy_frac[1])
    seg_len = max(1, int(math.ceil(frac * n)))
    seg_len = min(seg_len, n)
    start = rng.randint(0, n - seg_len)

    new_route = route[:start] + route[start + seg_len :]
    return k, new_route


def worst_gain(state: ALNSState, rng: random.Random, destroy_frac: tuple[float, float]) -> Proposal:
    del rng
    best: tuple[float, int, int, int] | None = None

    for k, route in enumerate(state.routes):
        n = len(route)
        if n <= 0:
            continue

        frac_mid = 0.5 * (destroy_frac[0] + destroy_frac[1])
        seg_len = max(1, int(math.ceil(frac_mid * n)))
        seg_len = min(seg_len, n)

        # Sample candidate starts to limit cost on large routes
        if n - seg_len + 1 <= 24:
            starts = range(0, n - seg_len + 1)
        else:
            step = max(1, (n - seg_len) // 24)
            starts = range(0, n - seg_len + 1, step)

        for s in starts:
            seg = route[s : s + seg_len]
            seg_cost = state.route_cost(seg)
            seg_count = Counter(e for e in seg if e in state.d)
            delta_obj = _segment_delta_obj_remove(state, seg_count)
            ratio = delta_obj / max(seg_cost, 1e-6)
            cand = (ratio, k, s, seg_len)
            if best is None or cand < best:
                best = cand

    if best is None:
        return None

    _, k, s, seg_len = best
    route = state.routes[k]
    new_route = route[:s] + route[s + seg_len :]
    return k, new_route


if __name__ == "__main__":
    print("destroy operators self-check")
