from __future__ import annotations

import argparse
import csv
import json
import random
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from src.alns.solver import solve_alns
from src.baseline.random_solver import solve_baseline_random
from src.data.pass_record_cleaner import clean_pass_records
from src.demand.demand_generator import generate_d_w
from src.demand.se_selector import select_SE
from src.eval.execution_reconciler import reconcile_execution
from src.eval.metrics import build_pre_dispatch_state, compute_metrics, write_before_after_metrics, write_metrics
from src.eval.route_verifier import verify_solution
from src.io.route_writer import write_routes_xml
from src.io.shp_net_parser import LAST_SHP_LOAD_REPORT, load_shp_net
from src.io.sumo_net_parser import load_sumo_net
from src.task.task_builder import build_tasks


def load_config(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    try:
        import yaml  # type: ignore

        with p.open("r", encoding="utf-8") as f:
            return yaml.safe_load(f)
    except ImportError:
        raise RuntimeError("PyYAML is required. Please run: pip install pyyaml")


def resolve_path(path: str | Path, config_path: str | Path | None = None) -> Path:
    p = Path(path)
    if p.is_absolute():
        return p
    if config_path is not None:
        cfg_dir = Path(config_path).resolve().parent
        for base in (cfg_dir, cfg_dir.parent):
            cand = base / p
            if cand.exists():
                return cand
    return Path.cwd() / p


def resolve_output_path(path: str | Path, config_path: str | Path | None = None) -> Path:
    p = Path(path)
    if p.is_absolute():
        return p
    if config_path is not None:
        return Path(config_path).resolve().parent.parent / p
    return Path.cwd() / p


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
    path = Path(out_csv)
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = list(logs[0].keys()) if logs else [
        "iter",
        "cur_obj",
        "best_obj",
        "delta",
        "accepted",
        "destroy_op",
        "repair_op",
        "total_cost",
        "nonempty_vehicles",
        "route_breaks_before",
        "route_breaks_after",
        "reject_reason",
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for row in logs:
            w.writerow(row)


def write_routes_json(routes: list[list[str]], out_path: str | Path) -> None:
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"routes": routes}, ensure_ascii=False, indent=2), encoding="utf-8")


def _read_csv_dicts(path: str | Path) -> list[dict[str, Any]]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"CSV file not found: {p}")
    with p.open("r", newline="", encoding="utf-8-sig") as f:
        return [dict(r) for r in csv.DictReader(f)]


def _write_task_summary_with_solution(task_meta: dict[str, dict[str, Any]], state: Any, out_dir: Path) -> None:
    """Rewrite real task summary with solved q and deadline totals."""
    if not task_meta:
        return
    payload = state.q_state_payload()
    rows: list[dict[str, Any]] = []
    for eid in sorted(task_meta):
        meta = dict(task_meta[eid])
        rows.append(
            {
                "edge_id": eid,
                "device_id": meta.get("device_id", ""),
                "threshold": meta.get("threshold", 0),
                "a0": meta.get("a0", 0),
                "social_forecast": meta.get("social_forecast", 0),
                "gap_before_opt": payload.get("gap_before_opt", {}).get(eid, meta.get("gap_before_opt", 0)),
                "route_added_q": payload.get("route_added_q", {}).get(eid, 0),
                "route_total": payload.get("route_total", {}).get(eid, 0),
                "planned_total": payload.get("planned_total", {}).get(eid, 0),
                "predicted_total_at_deadline": payload.get("predicted_total_at_deadline", {}).get(eid, 0),
                "gap_after_opt": payload.get("gap_after_opt", {}).get(eid, 0),
                "weight": state.w.get(eid, 0.0),
                "deadline_ts": meta.get("deadline_ts", ""),
                "importance_level": meta.get("importance_level", ""),
                "alarm_level": meta.get("alarm_level", ""),
            }
        )
    (out_dir / "task_summary.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    with (out_dir / "task_summary.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def _write_real_task_inputs(
    cfg: dict[str, Any],
    config_path: str | Path,
    edges: dict[str, dict[str, Any]],
    out_dir: Path,
) -> tuple[list[str], dict[str, int], dict[str, float], dict[str, dict[str, Any]]]:
    real_cfg = dict(cfg.get("real_data", {}))
    pass_records_path = real_cfg.get("pass_records_path", cfg.get("pass_records_path"))
    device_meta_path = real_cfg.get("device_meta_path", cfg.get("device_meta_path"))
    if not pass_records_path:
        raise ValueError("real mode requires pass_records_path")
    if not device_meta_path:
        raise ValueError("real mode requires device_meta_path")

    cleaned = clean_pass_records(
        resolve_path(pass_records_path, config_path),
        timezone=str(real_cfg.get("timezone", cfg.get("timezone", "Asia/Shanghai"))),
        conf_min=float(real_cfg.get("conf_min", cfg.get("conf_min", 0.8))),
        dedup_sec=int(real_cfg.get("dedup_sec", cfg.get("dedup_sec", 30))),
        output_dir=out_dir,
    )
    planner_start_ts = str(real_cfg.get("planner_start_ts", cfg.get("planner_start_ts")))
    period_end_ts = str(real_cfg.get("period_end_ts", cfg.get("period_end_ts")))
    if not planner_start_ts or planner_start_ts == "None":
        raise ValueError("real mode requires planner_start_ts")
    if not period_end_ts or period_end_ts == "None":
        raise ValueError("real mode requires period_end_ts")

    tasks = build_tasks(
        cleaned.data,
        resolve_path(device_meta_path, config_path),
        planner_start_ts=planner_start_ts,
        period_end_ts=period_end_ts,
        output_dir=out_dir,
        forecast_lookback_hours=float(real_cfg.get("forecast_lookback_hours", cfg.get("forecast_lookback_hours", 24.0))),
    )
    missing_edges = [t.edge_id for t in tasks if t.edge_id not in edges]
    if missing_edges:
        sample = missing_edges[:10]
        raise ValueError(f"Device metadata references edges not in network: {sample}")

    se = [t.edge_id for t in tasks if t.gap > 0]
    d = {t.edge_id: int(t.gap) for t in tasks if t.gap > 0}
    w = {t.edge_id: float(t.weight) for t in tasks if t.gap > 0}
    task_meta = {
        t.edge_id: {
            "threshold": t.threshold,
            "a0": t.a0,
            "social_forecast": t.social_forecast,
            "gap_before_opt": t.gap_before_opt,
            "deadline_ts": t.deadline_ts,
            "device_id": t.device_id,
            "alarm_level": t.alarm_level,
            "importance_level": t.importance_level,
        }
        for t in tasks
    }
    if not se:
        print("[main] real mode produced no positive-gap tasks; ALNS will run with empty task set")
    return se, d, w, task_meta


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
    alns_cfg = dict(cfg.get("alns", {}))
    if "auto_calibrate" in cfg and "auto_calibrate" not in alns_cfg:
        alns_cfg["auto_calibrate"] = cfg["auto_calibrate"]
    baseline_cfg = dict(cfg.get("baseline", {}))
    solver_cfg = dict(cfg.get("solver", {}))
    out_cfg = dict(cfg["output"])
    if "output_dir" in cfg and "out_dir" not in out_cfg:
        out_cfg["out_dir"] = cfg["output_dir"]
    solver_name = str(solver_cfg.get("name", "alns")).strip().lower()
    out_dir = resolve_output_path(out_cfg.get("out_dir", "outputs/run_demo"), args.config)
    out_dir.mkdir(parents=True, exist_ok=True)

    net_input = str(net_cfg.get("input", "")).strip().lower()
    net_path = str(net_cfg.get("net_xml") or net_cfg.get("net_path") or "")
    if not net_path:
        raise ValueError("network.net_xml or network.net_path must be provided")
    net_path = str(resolve_path(net_path, args.config))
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

    task_source = str(cfg.get("task_source", demand_cfg.get("task_source", "synthetic"))).strip().lower()
    task_meta: dict[str, dict[str, Any]] = {}
    if task_source == "synthetic":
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
    elif task_source == "real":
        se, d, w, task_meta = _write_real_task_inputs(cfg, args.config, edges, out_dir)
    else:
        raise ValueError(f"Unsupported task_source: {task_source}, expected synthetic or real")

    origin_seed = int(solver_cfg.get("seed", alns_cfg.get("seed", baseline_cfg.get("seed", 1))))
    origins = generate_origins(nodes, veh_cfg, seed=origin_seed)
    K = int(veh_cfg["K"])
    H = float(veh_cfg["H"])
    B = float(budget_cfg["B"])

    net = {"nodes": nodes, "edges": edges}
    if solver_name == "alns":
        artifacts = solve_alns(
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
            task_meta=task_meta,
        )
        init_state = artifacts.init_state
        best_state = artifacts.best_state
        logs = artifacts.logs
        perf = artifacts.perf
        stop_reason = artifacts.stop_reason
    elif solver_name in {"baseline_random", "random", "baseline"}:
        if "seed" not in baseline_cfg:
            baseline_cfg["seed"] = alns_cfg.get("seed", 1)
        best_state, logs, perf = solve_baseline_random(
            net=net,
            SE=se,
            d=d,
            w=w,
            K=K,
            origins=origins,
            H=H,
            B=B,
            params=baseline_cfg,
            cost_key=cost_key,
        )
        init_state = best_state.clone()
        stop_reason = "baseline_random_done"
    else:
        raise ValueError(
            f"Unsupported solver.name: {solver_name}, expected one of ['alns', 'baseline_random']"
        )

    network_report = build_network_report(net_path, nodes, edges, LAST_SHP_LOAD_REPORT if net_input == "shp" else None)
    (out_dir / "network_report.json").write_text(
        json.dumps(network_report, ensure_ascii=True, indent=2),
        encoding="utf-8",
    )
    print(f"[main] network_report={out_dir / 'network_report.json'}")

    if bool(out_cfg.get("write_routes", True)):
        write_routes_xml(best_state.routes, out_dir / "routes.rou.xml")
        write_routes_json(best_state.routes, out_dir / "routes.json")

    if bool(out_cfg.get("write_metrics", True)):
        pre_dispatch_state = build_pre_dispatch_state(best_state)
        pre_dispatch_metrics = compute_metrics(pre_dispatch_state)
        pre_dispatch_metrics["config"] = cfg
        pre_dispatch_metrics["solver"] = solver_name
        pre_dispatch_metrics["task_source"] = task_source
        write_metrics(pre_dispatch_metrics, out_dir / "pre_dispatch_metrics.json", out_dir / "pre_dispatch_metrics.csv")

        initial_solution_metrics = compute_metrics(init_state)
        initial_solution_metrics["config"] = cfg
        initial_solution_metrics["solver"] = solver_name
        initial_solution_metrics["task_source"] = task_source
        write_metrics(
            initial_solution_metrics,
            out_dir / "initial_solution_metrics.json",
            out_dir / "initial_solution_metrics.csv",
        )

        baseline_metrics = dict(pre_dispatch_metrics)
        baseline_metrics["deprecated_alias_for"] = "pre_dispatch_metrics"
        baseline_metrics["config"] = cfg
        baseline_metrics["solver"] = solver_name
        baseline_metrics["task_source"] = task_source
        write_metrics(baseline_metrics, out_dir / "baseline_metrics.json", out_dir / "baseline_metrics.csv")

        metrics = compute_metrics(best_state)
        metrics["config"] = cfg
        metrics["solver"] = solver_name
        metrics["task_source"] = task_source
        metrics["logs_count"] = len(logs)
        metrics["stop_reason"] = stop_reason
        write_metrics(metrics, out_dir / "metrics.json", out_dir / "metrics.csv")
        (out_dir / "logs.json").write_text(json.dumps(logs, ensure_ascii=False, indent=2), encoding="utf-8")
        write_logs(logs, out_dir / "iter_log.csv")
        (out_dir / "se.json").write_text(json.dumps({"SE": se}, ensure_ascii=False, indent=2), encoding="utf-8")
        (out_dir / "q_state.json").write_text(
            json.dumps(best_state.q_state_payload(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        write_before_after_metrics(
            pre_dispatch_metrics,
            initial_solution_metrics,
            metrics,
            out_dir / "before_after_metrics.csv",
        )
        _write_task_summary_with_solution(task_meta, best_state, out_dir)
    if bool(cfg.get("enable_verifier", out_cfg.get("enable_verifier", True))):
        verify_solution(best_state, out_dir)
    reconcile_enabled = bool(cfg.get("enable_execution_reconcile", out_cfg.get("enable_execution_reconcile", False)))
    if reconcile_enabled:
        recon_cfg = dict(cfg.get("execution_reconcile", {}))
        trace_path = recon_cfg.get("vehicle_trace_edges_path", cfg.get("vehicle_trace_edges_path"))
        captures_path = recon_cfg.get("actual_captures_path", cfg.get("actual_captures_path"))
        if not trace_path or not captures_path:
            raise ValueError("enable_execution_reconcile requires vehicle_trace_edges_path and actual_captures_path")
        trace_rows = _read_csv_dicts(resolve_path(trace_path, args.config))
        executed: dict[str, list[str]] = defaultdict(list)
        for row in sorted(trace_rows, key=lambda r: (str(r.get("vehicle_id", "")), str(r.get("timestamp", "")))):
            eid = str(row.get("edge_id", "")).strip()
            if eid:
                executed[str(row.get("vehicle_id", ""))].append(eid)
        edge_to_device = {eid: str(meta.get("device_id", eid)) for eid, meta in task_meta.items()}
        reconcile_execution(
            best_state.routes,
            executed,
            _read_csv_dicts(resolve_path(captures_path, args.config)),
            edge_to_device=edge_to_device,
            output_dir=out_dir,
            capture_rate_threshold=float(recon_cfg.get("capture_rate_threshold", cfg.get("capture_rate_threshold", 0.8))),
        )
    perf["solver"] = solver_name
    perf["stop_reason"] = stop_reason
    (out_dir / "perf.json").write_text(json.dumps(perf, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[main] perf_report={out_dir / 'perf.json'}")

    if bool(cfg.get("enable_plots", out_cfg.get("enable_plots", False))):
        from tools.plot_results import generate_plots

        generate_plots(out_dir)

    print(f"Done. Outputs in: {out_dir}")


if __name__ == "__main__":
    main()
