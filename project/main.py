from __future__ import annotations

import argparse
import csv
import json
import random
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from src.alns.solver import solve_alns
from src.demand.demand_generator import generate_d_w
from src.demand.se_selector import select_SE
from src.eval.metrics import compute_metrics, write_metrics
from src.io.route_writer import write_routes_xml
from src.io.shp_net_parser import LAST_SHP_LOAD_REPORT, load_shp_net
from src.io.sumo_net_parser import load_sumo_net


def load_config(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    try:
        import yaml  # type: ignore

        with p.open("r", encoding="utf-8") as f:
            return yaml.safe_load(f)
    except ImportError:
        raise RuntimeError("PyYAML is required. Please run: pip install pyyaml")


def generate_origins(nodes: dict[str, tuple[float, float]], cfg: dict[str, Any], seed: int) -> list[str]:
    rng = random.Random(seed)
    K = int(cfg["K"])
    mode = cfg.get("origins_mode", "random_nodes")
    node_ids = list(nodes.keys())
    if not node_ids:
        raise ValueError("No nodes available for origin generation")

    if mode == "random_nodes":
        return [rng.choice(node_ids) for _ in range(K)]

    if mode == "depot":
        depot = cfg.get("depot_node")
        if depot is None or depot not in nodes:
            depot = rng.choice(node_ids)
        return [depot for _ in range(K)]

    if mode == "multi_depot":
        depots = cfg.get("depot_nodes")
        if not depots:
            depots = rng.sample(node_ids, k=min(3, len(node_ids)))
        depots = [d for d in depots if d in nodes]
        if not depots:
            depots = [rng.choice(node_ids)]
        return [depots[i % len(depots)] for i in range(K)]

    raise ValueError(f"Unsupported origins_mode: {mode}")


def write_logs(logs: list[dict[str, Any]], out_csv: str | Path) -> None:
    if not logs:
        return
    path = Path(out_csv)
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = list(logs[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for row in logs:
            w.writerow(row)


def _largest_component_ratio(
    nodes: dict[str, tuple[float, float]],
    out_adj: dict[str, list[str]],
    in_adj: dict[str, list[str]],
    directed: bool,
) -> float:
    if not nodes:
        return 0.0

    if not directed:
        seen: set[str] = set()
        best = 0
        for n in nodes:
            if n in seen:
                continue
            q = deque([n])
            seen.add(n)
            cnt = 0
            while q:
                u = q.popleft()
                cnt += 1
                for v in out_adj.get(u, []):
                    if v not in seen:
                        seen.add(v)
                        q.append(v)
                for v in in_adj.get(u, []):
                    if v not in seen:
                        seen.add(v)
                        q.append(v)
            if cnt > best:
                best = cnt
        return best / len(nodes)

    # Kosaraju for largest strongly connected component ratio
    visited: set[str] = set()
    order: list[str] = []

    def dfs1(start: str) -> None:
        stack: list[tuple[str, int]] = [(start, 0)]
        while stack:
            u, idx = stack[-1]
            if u not in visited:
                visited.add(u)
            nbrs = out_adj.get(u, [])
            if idx < len(nbrs):
                v = nbrs[idx]
                stack[-1] = (u, idx + 1)
                if v not in visited:
                    stack.append((v, 0))
            else:
                order.append(u)
                stack.pop()

    for n in nodes:
        if n not in visited:
            dfs1(n)

    visited.clear()
    best = 0

    for n in reversed(order):
        if n in visited:
            continue
        q = deque([n])
        visited.add(n)
        cnt = 0
        while q:
            u = q.popleft()
            cnt += 1
            for v in in_adj.get(u, []):
                if v not in visited:
                    visited.add(v)
                    q.append(v)
        if cnt > best:
            best = cnt
    return best / len(nodes)


def build_network_report(
    net_path: str,
    nodes: dict[str, tuple[float, float]],
    edges: dict[str, dict[str, Any]],
    shp_report: dict[str, Any] | None,
) -> dict[str, Any]:
    out_adj: dict[str, list[str]] = defaultdict(list)
    in_adj: dict[str, list[str]] = defaultdict(list)
    deg: dict[str, int] = defaultdict(int)
    for e in edges.values():
        u = e["from"]
        v = e["to"]
        out_adj[u].append(v)
        in_adj[v].append(u)
        deg[u] += 1
        deg[v] += 1

    deg_1 = sum(1 for n in nodes if deg.get(n, 0) == 1)
    deg_2 = sum(1 for n in nodes if deg.get(n, 0) == 2)
    deg_3p = sum(1 for n in nodes if deg.get(n, 0) >= 3)

    report = {
        "source_path": str(Path(net_path).resolve()),
        "nodes": len(nodes),
        "edges": len(edges),
        "rev_edges": sum(1 for eid in edges if eid.endswith("_rev")),
        "two_way_ratio": None,
        "edge_id_conflicts": 0,
        "edge_id_conflict_samples": [],
        "largest_weak_component_ratio": _largest_component_ratio(nodes, out_adj, in_adj, directed=False),
        "largest_strong_component_ratio": _largest_component_ratio(nodes, out_adj, in_adj, directed=True),
        "degree_summary": {
            "deg_eq_1": deg_1,
            "deg_eq_2": deg_2,
            "deg_ge_3": deg_3p,
        },
    }
    if shp_report:
        report["two_way_ratio"] = shp_report.get("two_way_ratio")
        report["edge_id_conflicts"] = shp_report.get("edge_id_conflicts", 0)
        report["edge_id_conflict_samples"] = shp_report.get("edge_id_conflict_samples", [])
    else:
        base_edges = max(1, len(edges) - report["rev_edges"])
        report["two_way_ratio"] = report["rev_edges"] / base_edges
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, help="Path to yaml config, e.g. configs/demo.yaml")
    args = parser.parse_args()

    cfg = load_config(args.config)

    net_cfg = cfg["network"]
    demand_cfg = cfg["demand"]
    veh_cfg = cfg["vehicles"]
    budget_cfg = cfg["budget"]
    alns_cfg = cfg["alns"]
    out_cfg = cfg["output"]

    net_input = str(net_cfg.get("input", "")).strip().lower()
    net_path = str(net_cfg.get("net_xml") or net_cfg.get("net_path") or "")
    if not net_path:
        raise ValueError("network.net_xml or network.net_path must be provided")
    if not net_input:
        net_input = "shp" if net_path.lower().endswith(".shp") else "sumo"
    cost = net_cfg.get("cost", "time")
    cost_key = "travel_time" if cost == "time" else "length"
    speed_default = float(net_cfg.get("speed_default", 13.9))

    if net_input == "sumo":
        nodes, edges = load_sumo_net(
            net_xml=net_path,
            speed_default=speed_default,
            allow_internal=bool(net_cfg.get("allow_internal", False)),
        )
        print(f"[main] input=sumo file={net_path} nodes={len(nodes)} edges={len(edges)}")
    elif net_input == "shp":
        nodes, edges = load_shp_net(
            shp_path=net_path,
            speed_default=speed_default,
            id_field=str(net_cfg.get("id_field", "id")),
            two_way_field=str(net_cfg.get("two_way_field", "is_two_way")),
        )
        rev_edges = sum(1 for eid in edges if eid.endswith("_rev"))
        base_edges = len(edges) - rev_edges
        two_way_ratio = (rev_edges / base_edges) if base_edges > 0 else 0.0
        print(
            f"[main] input=shp file={net_path} nodes={len(nodes)} edges={len(edges)} "
            f"base_edges={base_edges} rev_edges={rev_edges} two_way_ratio={two_way_ratio:.3f}"
        )
    else:
        raise ValueError(f"Unsupported network.input: {net_input}, expected 'sumo' or 'shp'")

    se = select_SE(
        edges=edges,
        nodes=nodes,
        seed=int(demand_cfg.get("seed", 1)),
        se_mode=str(demand_cfg.get("se_mode", "grid_stratified")),
        se_size=int(demand_cfg.get("se_size", 300)),
    )

    d, w = generate_d_w(
        SE=se,
        seed=int(demand_cfg.get("seed", 1)),
        d_mode=str(demand_cfg.get("d_mode", "poisson")),
        d_params=dict(demand_cfg.get("d_params", {})),
        w_mode=str(demand_cfg.get("w_mode", "tiered")),
        w_params=dict(demand_cfg.get("w_params", {})),
    )

    origins = generate_origins(nodes, veh_cfg, seed=int(alns_cfg.get("seed", 1)))
    K = int(veh_cfg["K"])
    H = float(veh_cfg["H"])
    B = float(budget_cfg["B"])

    net = {"nodes": nodes, "edges": edges}
    best_state, logs, perf = solve_alns(
        net=net,
        SE=se,
        d=d,
        w=w,
        K=K,
        origins=origins,
        H=H,
        B=B,
        params=alns_cfg,
        cost_key=cost_key,
    )

    out_dir = Path(out_cfg.get("out_dir", "outputs/run_demo"))
    out_dir.mkdir(parents=True, exist_ok=True)
    network_report = build_network_report(net_path, nodes, edges, LAST_SHP_LOAD_REPORT if net_input == "shp" else None)
    (out_dir / "network_report.json").write_text(
        json.dumps(network_report, ensure_ascii=True, indent=2),
        encoding="utf-8",
    )
    print(f"[main] network_report={out_dir / 'network_report.json'}")

    if bool(out_cfg.get("write_routes", True)):
        write_routes_xml(best_state.routes, out_dir / "routes.rou.xml")

    if bool(out_cfg.get("write_metrics", True)):
        metrics = compute_metrics(best_state)
        metrics["config"] = cfg
        metrics["logs_count"] = len(logs)
        write_metrics(metrics, out_dir / "metrics.json", out_dir / "metrics.csv")
        (out_dir / "logs.json").write_text(json.dumps(logs, ensure_ascii=False, indent=2), encoding="utf-8")
        write_logs(logs, out_dir / "iter_log.csv")
        (out_dir / "se.json").write_text(json.dumps({"SE": se}, ensure_ascii=False, indent=2), encoding="utf-8")
        (out_dir / "q_state.json").write_text(
            json.dumps({"q": best_state.q, "slack": best_state.slack}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    (out_dir / "perf.json").write_text(json.dumps(perf, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[main] perf_report={out_dir / 'perf.json'}")

    print(f"Done. Outputs in: {out_dir}")


if __name__ == "__main__":
    main()
