from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def safe_print(text: str) -> None:
    enc = sys.stdout.encoding or "utf-8"
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode(enc, errors="ignore").decode(enc, errors="ignore"))


def run_cmd(cmd: list[str], cwd: Path) -> tuple[int, str, str]:
    p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="ignore")
    return p.returncode, p.stdout, p.stderr


def parse_init_best_total(stdout: str) -> tuple[float | None, float | None, float | None]:
    init_obj = None
    best_obj = None
    total_cost = None

    m_init = re.search(r"\[solver\] init obj=([0-9.]+), cost=([0-9.]+)", stdout)
    if m_init:
        init_obj = float(m_init.group(1))

    m_done = re.search(r"\[solver\] done best obj=([0-9.]+), cost=([0-9.]+)", stdout)
    if m_done:
        best_obj = float(m_done.group(1))
        total_cost = float(m_done.group(2))
    return init_obj, best_obj, total_cost


def load_yaml(path: Path) -> dict[str, Any]:
    import yaml  # type: ignore

    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--configs",
        nargs="+",
        default=["configs/chengdu_se300.yaml", "configs/chengdu_se1500.yaml"],
        help="List of config files to run",
    )
    parser.add_argument(
        "--summary-csv",
        default="outputs/experiment_summary.csv",
        help="Summary csv output path",
    )
    parser.add_argument(
        "--config-glob",
        default="",
        help="Optional glob pattern under project root, e.g. 'configs/exp_grid/*.yaml'",
    )
    args = parser.parse_args()

    config_list = list(args.configs)
    if args.config_glob:
        config_list = [str(p.relative_to(ROOT)) for p in sorted(ROOT.glob(args.config_glob))]
        if not config_list:
            print(f"[warn] no config matched glob: {args.config_glob}")

    rows: list[dict[str, Any]] = []

    for cfg_rel in config_list:
        cfg_path = ROOT / cfg_rel
        if not cfg_path.exists():
            print(f"[skip] config not found: {cfg_path}")
            continue

        cfg = load_yaml(cfg_path)
        out_dir = ROOT / cfg["output"]["out_dir"]
        print(f"[run] {cfg_rel}")
        code, out, err = run_cmd([sys.executable, "main.py", "--config", cfg_rel], cwd=ROOT)
        safe_print(out)
        if err.strip():
            print("[stderr]")
            safe_print(err)
        if code != 0:
            rows.append(
                {
                    "config": cfg_rel,
                    "status": "main_failed",
                    "return_code": code,
                }
            )
            continue

        routes = out_dir / "routes.rou.xml"
        se = out_dir / "se.json"
        q = out_dir / "q_state.json"
        vcode, vout, verr = run_cmd(
            [sys.executable, "tools/verify_counts.py", "--routes", str(routes), "--se", str(se), "--q", str(q)],
            cwd=ROOT,
        )
        safe_print(vout)
        if verr.strip():
            print("[verify stderr]")
            safe_print(verr)

        metrics_p = out_dir / "metrics.json"
        perf_p = out_dir / "perf.json"
        metrics = json.loads(metrics_p.read_text(encoding="utf-8")) if metrics_p.exists() else {}
        perf = json.loads(perf_p.read_text(encoding="utf-8")) if perf_p.exists() else {}
        se_data = json.loads(se.read_text(encoding="utf-8")) if se.exists() else {"SE": []}
        se_edges = len(se_data.get("SE", []))

        init_obj, best_obj_from_log, total_cost_from_log = parse_init_best_total(out)

        row = {
            "config": cfg_rel,
            "status": "ok" if vcode == 0 else "verify_failed",
            "verify_return_code": vcode,
            "budget_B": cfg.get("budget", {}).get("B"),
            "se_size_cfg": cfg.get("demand", {}).get("se_size"),
            "se_edges": se_edges,
            "init_obj": init_obj,
            "best_obj": best_obj_from_log if best_obj_from_log is not None else metrics.get("obj"),
            "total_cost": total_cost_from_log if total_cost_from_log is not None else metrics.get("total_cost"),
            "hit_rate": metrics.get("hit_rate"),
            "weighted_hit_rate": metrics.get("weighted_hit_rate"),
            "sp_calls_dist": perf.get("sp_calls_dist"),
            "sp_calls_path": perf.get("sp_calls_path"),
            "dist_cache_hits": perf.get("dist_cache_hits"),
            "dist_cache_misses": perf.get("dist_cache_misses"),
            "path_cache_hits": perf.get("path_cache_hits"),
            "path_cache_misses": perf.get("path_cache_misses"),
            "iters_done": perf.get("iters_done"),
            "avg_sp_calls_per_iter": perf.get("avg_sp_calls_per_iter"),
            "iter_time_ms_mean": perf.get("iter_time_ms_mean"),
            "iter_time_ms_max": perf.get("iter_time_ms_max"),
            "out_dir": str(out_dir),
        }
        if row["init_obj"] not in (None, 0):
            row["improvement_pct"] = (float(row["init_obj"]) - float(row["best_obj"])) / float(row["init_obj"]) * 100.0
        else:
            row["improvement_pct"] = None
        rows.append(row)

    summary_path = ROOT / args.summary_csv
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    if rows:
        keys = list(rows[0].keys())
        with summary_path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            for r in rows:
                w.writerow(r)
    print(f"[done] summary={summary_path}")
    for r in rows:
        print(
            "[row] config={} status={} se_edges={} init_obj={} best_obj={} improve%={} total_cost={} iters_done={} dist/path={}/{}".format(
                r.get("config"),
                r.get("status"),
                r.get("se_edges"),
                r.get("init_obj"),
                r.get("best_obj"),
                r.get("improvement_pct"),
                r.get("total_cost"),
                r.get("iters_done"),
                r.get("sp_calls_dist"),
                r.get("sp_calls_path"),
            )
        )


if __name__ == "__main__":
    main()
