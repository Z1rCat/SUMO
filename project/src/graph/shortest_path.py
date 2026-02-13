from __future__ import annotations

import heapq
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ShortestPathIndex:
    edges: dict[str, dict[str, Any]]
    weight_key: str = "travel_time"
    adjacency: dict[str, list[tuple[str, float, str]]] = field(default_factory=dict)

    dist_cache: dict[tuple[str, str], float] = field(default_factory=dict)
    path_cache: dict[tuple[str, str], tuple[float, list[str] | None]] = field(default_factory=dict)

    sp_calls_dist: int = 0
    sp_calls_path: int = 0
    dist_cache_hits: int = 0
    dist_cache_misses: int = 0
    path_cache_hits: int = 0
    path_cache_misses: int = 0

    def __post_init__(self) -> None:
        adj: dict[str, list[tuple[str, float, str]]] = {}
        for eid, e in self.edges.items():
            u = e["from"]
            v = e["to"]
            w = float(e[self.weight_key])
            adj.setdefault(u, []).append((v, w, eid))
        self.adjacency = adj

    def dist(self, u: str, v: str) -> float:
        self.sp_calls_dist += 1
        key = (u, v)
        if key in self.dist_cache:
            self.dist_cache_hits += 1
            return self.dist_cache[key]
        if key in self.path_cache:
            self.dist_cache_hits += 1
            d = self.path_cache[key][0]
            self.dist_cache[key] = d
            return d
        self.dist_cache_misses += 1
        d = self._dijkstra_dist(u, v)
        self.dist_cache[key] = d
        return d

    def path_edges(self, u: str, v: str) -> list[str] | None:
        self.sp_calls_path += 1
        key = (u, v)
        if key in self.path_cache:
            self.path_cache_hits += 1
            return self.path_cache[key][1]
        if key in self.dist_cache and self.dist_cache[key] == float("inf"):
            self.path_cache_hits += 1
            self.path_cache[key] = (float("inf"), None)
            return None
        self.path_cache_misses += 1
        d, p = self._dijkstra_path(u, v)
        self.path_cache[key] = (d, p)
        self.dist_cache[key] = d
        return p

    def _dijkstra_dist(self, u: str, v: str) -> float:
        if u == v:
            return 0.0

        pq: list[tuple[float, str]] = [(0.0, u)]
        dist_map: dict[str, float] = {u: 0.0}

        while pq:
            d_cur, n_cur = heapq.heappop(pq)
            if d_cur > dist_map.get(n_cur, float("inf")):
                continue
            if n_cur == v:
                break
            for n_nxt, w, _eid in self.adjacency.get(n_cur, []):
                nd = d_cur + w
                if nd < dist_map.get(n_nxt, float("inf")):
                    dist_map[n_nxt] = nd
                    heapq.heappush(pq, (nd, n_nxt))

        if v not in dist_map:
            return float("inf")
        return dist_map[v]

    def _dijkstra_path(self, u: str, v: str) -> tuple[float, list[str] | None]:
        if u == v:
            return 0.0, []

        pq: list[tuple[float, str]] = [(0.0, u)]
        dist_map: dict[str, float] = {u: 0.0}
        prev: dict[str, tuple[str, str]] = {}

        while pq:
            d_cur, n_cur = heapq.heappop(pq)
            if d_cur > dist_map.get(n_cur, float("inf")):
                continue
            if n_cur == v:
                break
            for n_nxt, w, eid in self.adjacency.get(n_cur, []):
                nd = d_cur + w
                if nd < dist_map.get(n_nxt, float("inf")):
                    dist_map[n_nxt] = nd
                    prev[n_nxt] = (n_cur, eid)
                    heapq.heappush(pq, (nd, n_nxt))

        if v not in dist_map:
            return float("inf"), None

        path_rev: list[str] = []
        cur = v
        while cur != u:
            pr = prev.get(cur)
            if pr is None:
                return float("inf"), None
            cur, eid = pr
            path_rev.append(eid)
        path = list(reversed(path_rev))
        return dist_map[v], path

    def perf_stats(self) -> dict[str, int]:
        return {
            "sp_calls_dist": self.sp_calls_dist,
            "sp_calls_path": self.sp_calls_path,
            "dist_cache_hits": self.dist_cache_hits,
            "dist_cache_misses": self.dist_cache_misses,
            "path_cache_hits": self.path_cache_hits,
            "path_cache_misses": self.path_cache_misses,
        }


if __name__ == "__main__":
    from src.io.sumo_net_parser import load_sumo_net

    nodes_, edges_ = load_sumo_net("data/chengdu.net.xml", speed_default=13.9, allow_internal=False)
    sp = ShortestPathIndex(edges_)
    nds = list(nodes_.keys())
    if len(nds) >= 2:
        d = sp.dist(nds[0], nds[-1])
        p = sp.path_edges(nds[0], nds[-1])
        print("dist", d, "path_len", None if p is None else len(p), "stats", sp.perf_stats())
