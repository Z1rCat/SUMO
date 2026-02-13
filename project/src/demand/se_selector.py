from __future__ import annotations

import math
import random
from collections import defaultdict
from typing import Any


def select_SE(
    edges: dict[str, dict[str, Any]],
    nodes: dict[str, tuple[float, float]],
    seed: int,
    se_mode: str,
    se_size: int,
) -> list[str]:
    """Select monitored edges (SE) by sampling strategy."""
    rng = random.Random(seed)
    edge_ids = list(edges.keys())
    if not edge_ids:
        return []

    n_pick = min(se_size, len(edge_ids))
    if se_mode == "random":
        return rng.sample(edge_ids, k=n_pick)

    if se_mode != "grid_stratified":
        raise ValueError(f"Unsupported se_mode: {se_mode}")

    xs = [edges[eid]["center"][0] for eid in edge_ids]
    ys = [edges[eid]["center"][1] for eid in edge_ids]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)

    grid_n = max(1, int(math.sqrt(max(1, n_pick // 2))))
    dx = (max_x - min_x) / grid_n if max_x > min_x else 1.0
    dy = (max_y - min_y) / grid_n if max_y > min_y else 1.0

    cells: dict[tuple[int, int], list[str]] = defaultdict(list)
    for eid in edge_ids:
        cx, cy = edges[eid]["center"]
        gx = int((cx - min_x) / dx) if dx > 0 else 0
        gy = int((cy - min_y) / dy) if dy > 0 else 0
        gx = min(max(gx, 0), grid_n - 1)
        gy = min(max(gy, 0), grid_n - 1)
        cells[(gx, gy)].append(eid)

    for v in cells.values():
        rng.shuffle(v)

    chosen: list[str] = []
    non_empty_cells = [c for c, v in cells.items() if v]
    rng.shuffle(non_empty_cells)

    idx = 0
    while len(chosen) < n_pick and non_empty_cells:
        cell = non_empty_cells[idx % len(non_empty_cells)]
        bucket = cells[cell]
        if bucket:
            chosen.append(bucket.pop())
        if not bucket:
            non_empty_cells = [c for c in non_empty_cells if cells[c]]
            idx = 0
        else:
            idx += 1

    if len(chosen) < n_pick:
        remain = [eid for eid in edge_ids if eid not in set(chosen)]
        rng.shuffle(remain)
        chosen.extend(remain[: n_pick - len(chosen)])

    return chosen[:n_pick]


if __name__ == "__main__":
    from src.io.sumo_net_parser import load_sumo_net

    nodes_, edges_ = load_sumo_net("data/chengdu.net.xml", speed_default=13.9, allow_internal=False)
    se = select_SE(edges_, nodes_, seed=20260207, se_mode="grid_stratified", se_size=20)
    print("SE size", len(se), "sample", se[:5])
