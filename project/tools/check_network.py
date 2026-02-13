from __future__ import annotations

import argparse
import random
import time
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.graph.shortest_path import ShortestPathIndex  # noqa: E402
from src.io.shp_net_parser import load_shp_net  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--shp", required=True, help="Path to chengdu_roads.shp")
    parser.add_argument("--speed-default", type=float, default=13.9)
    parser.add_argument("--samples", type=int, default=200)
    parser.add_argument("--seed", type=int, default=20260207)
    args = parser.parse_args()

    t0 = time.perf_counter()
    nodes, edges = load_shp_net(args.shp, speed_default=args.speed_default)
    node_ids = list(nodes.keys())

    if len(node_ids) < 2:
        raise RuntimeError("Need at least 2 nodes to run reachability check")

    sp_len = ShortestPathIndex(edges, weight_key="length")
    sp_time = ShortestPathIndex(edges, weight_key="travel_time")

    rng = random.Random(args.seed)
    reachable = 0
    dist_len_sum = 0.0
    dist_time_sum = 0.0
    tested = 0

    for _ in range(args.samples):
        u = rng.choice(node_ids)
        v = rng.choice(node_ids)
        if u == v:
            continue
        d_len = sp_len.dist(u, v)
        d_time = sp_time.dist(u, v)
        tested += 1
        if d_len < float("inf") and d_time < float("inf"):
            reachable += 1
            dist_len_sum += d_len
            dist_time_sum += d_time

    elapsed = time.perf_counter() - t0
    reach_rate = (reachable / tested) if tested > 0 else 0.0
    avg_dist_len = (dist_len_sum / reachable) if reachable > 0 else float("inf")
    avg_dist_time = (dist_time_sum / reachable) if reachable > 0 else float("inf")

    print(f"file={args.shp}")
    print(f"nodes={len(nodes)} edges={len(edges)}")
    print(f"sample_pairs={tested} reachable_pairs={reachable} reachable_rate={reach_rate:.4f}")
    print(f"avg_shortest_length_m={avg_dist_len:.3f}")
    print(f"avg_shortest_travel_time_sec={avg_dist_time:.3f}")
    print(f"elapsed_sec={elapsed:.3f}")


if __name__ == "__main__":
    main()
