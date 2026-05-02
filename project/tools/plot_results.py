from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", newline="", encoding="utf-8") as f:
        return [dict(r) for r in csv.DictReader(f)]


def _write_before_after(out_dir: Path) -> None:
    pre = _read_json(out_dir / "pre_dispatch_metrics.json")
    init = _read_json(out_dir / "initial_solution_metrics.json")
    if not pre:
        pre = _read_json(out_dir / "baseline_metrics.json")
    if not init:
        init = pre
    best = _read_json(out_dir / "metrics.json")
    keys = ["obj", "hit_rate", "weighted_hit_rate", "total_cost", "avg_vehicle_cost", "nonempty_vehicles"]

    def improvement(metric: str, old: Any, new: Any) -> Any:
        try:
            old_v = float(old)
            new_v = float(new)
        except Exception:
            return ""
        if metric in {"hit_rate", "weighted_hit_rate"}:
            return new_v - old_v
        return old_v - new_v

    with (out_dir / "before_after_metrics.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "metric",
                "pre_dispatch",
                "initial_solution",
                "best_solution",
                "improvement_vs_pre_dispatch",
                "improvement_vs_initial",
            ],
        )
        writer.writeheader()
        for key in keys:
            p = pre.get(key, "")
            i = init.get(key, "")
            m = best.get(key, "")
            writer.writerow(
                {
                    "metric": key,
                    "pre_dispatch": p,
                    "initial_solution": i,
                    "best_solution": m,
                    "improvement_vs_pre_dispatch": improvement(key, p, m),
                    "improvement_vs_initial": improvement(key, i, m),
                }
            )


def _plot_convergence(out_dir: Path) -> None:
    rows = _read_csv_rows(out_dir / "iter_log.csv")
    if not rows:
        return
    try:
        import matplotlib.pyplot as plt  # type: ignore
    except ImportError:
        # Keep the pipeline runnable in the base environment.
        with (out_dir / "convergence_curve.csv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["iter", "cur_obj", "best_obj"])
            writer.writeheader()
            for r in rows:
                writer.writerow({"iter": r.get("iter"), "cur_obj": r.get("cur_obj"), "best_obj": r.get("best_obj")})
        return
    xs = [int(float(r["iter"])) for r in rows]
    cur = [float(r["cur_obj"]) for r in rows]
    best = [float(r["best_obj"]) for r in rows]
    plt.figure(figsize=(8, 4.5))
    plt.plot(xs, cur, label="current")
    plt.plot(xs, best, label="best")
    plt.xlabel("Iteration")
    plt.ylabel("Objective")
    plt.legend()
    plt.tight_layout()
    plt.savefig(out_dir / "convergence_curve.png", dpi=150)
    plt.close()


def _write_routes_geojson(out_dir: Path, network_report: dict[str, Any] | None = None) -> None:
    del network_report
    routes_xml = out_dir / "routes.rou.xml"
    routes_json = out_dir / "routes.json"
    features = []
    if routes_json.exists():
        data = json.loads(routes_json.read_text(encoding="utf-8"))
        for vid, route in enumerate(data.get("routes", [])):
            for pos, eid in enumerate(route):
                features.append(
                    {
                        "type": "Feature",
                        "properties": {"vehicle": vid, "pos": pos, "edge_id": eid},
                        "geometry": None,
                    }
                )
    elif routes_xml.exists():
        import xml.etree.ElementTree as ET

        root = ET.parse(routes_xml).getroot()
        for veh in root.findall("vehicle"):
            vid = veh.attrib.get("id", "")
            route = veh.find("route")
            if route is None:
                continue
            for pos, eid in enumerate(route.attrib.get("edges", "").split()):
                features.append(
                    {
                        "type": "Feature",
                        "properties": {"vehicle": vid, "pos": pos, "edge_id": eid},
                        "geometry": None,
                    }
                )
    (out_dir / "routes.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def generate_plots(output_dir: str | Path) -> None:
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    _plot_convergence(out_dir)
    _write_before_after(out_dir)
    _write_routes_geojson(out_dir, _read_json(out_dir / "network_report.json"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    generate_plots(args.output_dir)


if __name__ == "__main__":
    main()
