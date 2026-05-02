from __future__ import annotations

import argparse
import copy
import csv
import json
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.io.shp_net_parser import load_shp_net  # noqa: E402
from src.io.sumo_net_parser import load_sumo_net  # noqa: E402

DEFAULT_STYLE_NAME = "modern_dark"
STYLE_PRESETS: dict[str, dict[str, Any]] = {
    "modern_dark": {
        "plot_bg": "#0f1720",
        "panel_bg": "#111b27",
        "network_color": "#60758b",
        "network_linewidth": 0.55,
        "network_alpha": 0.64,
        "title_color": "#f3f7fb",
        "text_color": "#d6deea",
        "route_base_color": "#f97316",
        "route_alns_color": "#38bdf8",
        "route_halo_width": 2.6,
        "route_halo_alpha": 0.22,
        "route_main_width": 1.1,
        "heatmap_cmap": "magma",
        "heatmap_edge": "#f8fafc",
        "heatmap_alpha": 0.94,
        "suptitle_y": 0.995,
        "subplot_top": 0.84,
    },
    "paper_light": {
        "plot_bg": "#f5f7fa",
        "panel_bg": "#ffffff",
        "network_color": "#5f7084",
        "network_linewidth": 0.56,
        "network_alpha": 0.58,
        "title_color": "#1a2a3a",
        "text_color": "#41566e",
        "route_base_color": "#e67e22",
        "route_alns_color": "#2474b7",
        "route_halo_width": 2.2,
        "route_halo_alpha": 0.16,
        "route_main_width": 1.0,
        "heatmap_cmap": "inferno",
        "heatmap_edge": "#f3f4f6",
        "heatmap_alpha": 0.9,
        "suptitle_y": 0.995,
        "subplot_top": 0.84,
    },
    "neon_grid": {
        "plot_bg": "#070b12",
        "panel_bg": "#0a1220",
        "network_color": "#4e5f7d",
        "network_linewidth": 0.58,
        "network_alpha": 0.67,
        "title_color": "#dff7ff",
        "text_color": "#b0e8ff",
        "route_base_color": "#ff7a1a",
        "route_alns_color": "#00e5ff",
        "route_halo_width": 3.0,
        "route_halo_alpha": 0.27,
        "route_main_width": 1.2,
        "heatmap_cmap": "turbo",
        "heatmap_edge": "#f8fafc",
        "heatmap_alpha": 0.95,
        "suptitle_y": 0.995,
        "subplot_top": 0.84,
    },
    "earth_tone": {
        "plot_bg": "#1d1914",
        "panel_bg": "#2a241d",
        "network_color": "#8b7762",
        "network_linewidth": 0.6,
        "network_alpha": 0.62,
        "title_color": "#f4ead4",
        "text_color": "#ddcfb1",
        "route_base_color": "#d99134",
        "route_alns_color": "#6db6a8",
        "route_halo_width": 2.8,
        "route_halo_alpha": 0.22,
        "route_main_width": 1.1,
        "heatmap_cmap": "cividis",
        "heatmap_edge": "#f5efe4",
        "heatmap_alpha": 0.9,
        "suptitle_y": 0.995,
        "subplot_top": 0.84,
    },
    "blueprint": {
        "plot_bg": "#0b2239",
        "panel_bg": "#0f2d49",
        "network_color": "#7f9db7",
        "network_linewidth": 0.58,
        "network_alpha": 0.66,
        "title_color": "#e3f2ff",
        "text_color": "#c4dbef",
        "route_base_color": "#f6ad55",
        "route_alns_color": "#63b3ed",
        "route_halo_width": 2.7,
        "route_halo_alpha": 0.24,
        "route_main_width": 1.08,
        "heatmap_cmap": "plasma",
        "heatmap_edge": "#edf2f7",
        "heatmap_alpha": 0.94,
        "suptitle_y": 0.995,
        "subplot_top": 0.84,
    },
    "sunset_pop": {
        "plot_bg": "#1f1223",
        "panel_bg": "#2b1631",
        "network_color": "#9d7d8a",
        "network_linewidth": 0.6,
        "network_alpha": 0.62,
        "title_color": "#ffe8db",
        "text_color": "#f5cab9",
        "route_base_color": "#ff9f1c",
        "route_alns_color": "#2ec4b6",
        "route_halo_width": 2.8,
        "route_halo_alpha": 0.24,
        "route_main_width": 1.12,
        "heatmap_cmap": "magma",
        "heatmap_edge": "#fff7f2",
        "heatmap_alpha": 0.94,
        "suptitle_y": 0.995,
        "subplot_top": 0.84,
    },
    "mint_minimal": {
        "plot_bg": "#eef7f3",
        "panel_bg": "#ffffff",
        "network_color": "#7b8f88",
        "network_linewidth": 0.54,
        "network_alpha": 0.6,
        "title_color": "#173c32",
        "text_color": "#335e52",
        "route_base_color": "#ef8354",
        "route_alns_color": "#2a9d8f",
        "route_halo_width": 2.2,
        "route_halo_alpha": 0.18,
        "route_main_width": 1.0,
        "heatmap_cmap": "viridis",
        "heatmap_edge": "#f7faf9",
        "heatmap_alpha": 0.9,
        "suptitle_y": 0.995,
        "subplot_top": 0.84,
    },
    "mono_graphite": {
        "plot_bg": "#1a1c1f",
        "panel_bg": "#24272b",
        "network_color": "#8d949d",
        "network_linewidth": 0.58,
        "network_alpha": 0.67,
        "title_color": "#f0f3f7",
        "text_color": "#d0d5dc",
        "route_base_color": "#f5a623",
        "route_alns_color": "#4ea1ff",
        "route_halo_width": 2.9,
        "route_halo_alpha": 0.25,
        "route_main_width": 1.12,
        "heatmap_cmap": "cubehelix",
        "heatmap_edge": "#f6f8fb",
        "heatmap_alpha": 0.95,
        "suptitle_y": 0.995,
        "subplot_top": 0.84,
    },
    "royal_jade": {
        "plot_bg": "#10202f",
        "panel_bg": "#13293d",
        "network_color": "#6f89a3",
        "network_linewidth": 0.58,
        "network_alpha": 0.65,
        "title_color": "#e4f2ff",
        "text_color": "#c6ddf1",
        "route_base_color": "#f4b400",
        "route_alns_color": "#00b894",
        "route_halo_width": 2.7,
        "route_halo_alpha": 0.24,
        "route_main_width": 1.1,
        "heatmap_cmap": "Spectral_r",
        "heatmap_edge": "#f5fbff",
        "heatmap_alpha": 0.93,
        "suptitle_y": 0.995,
        "subplot_top": 0.84,
    },
}


def _resolve_style(style_name: str) -> tuple[str, dict[str, Any]]:
    if style_name in STYLE_PRESETS:
        return style_name, dict(STYLE_PRESETS[style_name])
    return DEFAULT_STYLE_NAME, dict(STYLE_PRESETS[DEFAULT_STYLE_NAME])


def load_yaml(path: Path) -> dict[str, Any]:
    try:
        import yaml  # type: ignore
    except ImportError as e:
        raise RuntimeError("PyYAML is required. Please run: pip install pyyaml") from e

    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def dump_yaml(path: Path, data: dict[str, Any]) -> None:
    try:
        import yaml  # type: ignore
    except ImportError as e:
        raise RuntimeError("PyYAML is required. Please run: pip install pyyaml") from e

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True)


def load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def run_cmd(cmd: list[str], cwd: Path) -> tuple[int, str, str]:
    p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="ignore")
    return p.returncode, p.stdout, p.stderr


def resolve_path(base: Path, val: str) -> Path:
    p = Path(val)
    if p.is_absolute():
        return p
    return (base / p).resolve()


def ensure_solver_config(
    base_cfg: dict[str, Any],
    solver_name: str,
    out_dir: Path,
    config_path: Path,
) -> Path:
    cfg = copy.deepcopy(base_cfg)
    cfg.setdefault("solver", {})
    cfg["solver"]["name"] = solver_name

    cfg.setdefault("output", {})
    cfg["output"]["out_dir"] = str(out_dir)
    cfg["output"]["write_routes"] = True
    cfg["output"]["write_metrics"] = True

    if solver_name != "alns":
        cfg.setdefault("baseline", {})
        if "seed" not in cfg["baseline"]:
            cfg["baseline"]["seed"] = cfg.get("alns", {}).get("seed", 1)

    dump_yaml(config_path, cfg)
    return config_path


def run_one(config_path: Path) -> None:
    code, out, err = run_cmd([sys.executable, "main.py", "--config", str(config_path)], cwd=ROOT)
    print(out)
    if err.strip():
        print("[stderr]")
        print(err)
    if code != 0:
        raise RuntimeError(f"main.py failed with code={code}, config={config_path}")


def verify_counts(out_dir: Path) -> None:
    routes = out_dir / "routes.rou.xml"
    se = out_dir / "se.json"
    q = out_dir / "q_state.json"
    if not (routes.exists() and se.exists() and q.exists()):
        return
    code, out, err = run_cmd(
        [sys.executable, "tools/verify_counts.py", "--routes", str(routes), "--se", str(se), "--q", str(q)],
        cwd=ROOT,
    )
    print(out)
    if err.strip():
        print("[verify stderr]")
        print(err)
    if code != 0:
        raise RuntimeError(f"verify_counts failed with code={code}, out_dir={out_dir}")


def load_routes(path: Path) -> list[list[str]]:
    tree = ET.parse(path)
    root = tree.getroot()
    out: list[list[str]] = []
    for veh in root.findall("vehicle"):
        route = veh.find("route")
        txt = route.attrib.get("edges", "").strip() if route is not None else ""
        out.append(txt.split() if txt else [])
    return out


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            w.writerow(row)


def _fmt(v: Any) -> str:
    if isinstance(v, float):
        return f"{v:.6f}"
    return str(v)


def write_markdown_table(path: Path, rows: list[dict[str, Any]], cols: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join(["---"] * len(cols)) + " |"]
    for r in rows:
        lines.append("| " + " | ".join(_fmt(r.get(c, "")) for c in cols) + " |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _to_num(v: Any) -> float | None:
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(v)
    except Exception:
        return None


def build_metrics_compare(
    baseline_metrics: dict[str, Any],
    alns_metrics: dict[str, Any],
    out_dir: Path,
) -> tuple[Path, Path]:
    keys = [
        "obj",
        "hit_rate",
        "weighted_hit_rate",
        "total_cost",
        "avg_vehicle_cost",
        "vehicles",
        "nonempty_vehicles",
        "se_size",
        "invalid_eid_count",
        "logs_count",
    ]
    rows: list[dict[str, Any]] = []
    for k in keys:
        b = baseline_metrics.get(k)
        a = alns_metrics.get(k)
        b_num = _to_num(b)
        a_num = _to_num(a)
        delta = (a_num - b_num) if (a_num is not None and b_num is not None) else ""
        delta_pct = ""
        if delta != "" and b_num not in (None, 0.0):
            delta_pct = delta / b_num * 100.0
        rows.append(
            {
                "metric": k,
                "baseline_random": b,
                "alns": a,
                "delta_alns_minus_baseline": delta,
                "delta_pct": delta_pct,
            }
        )

    csv_path = out_dir / "metrics_compare.csv"
    md_path = out_dir / "metrics_compare.md"
    cols = ["metric", "baseline_random", "alns", "delta_alns_minus_baseline", "delta_pct"]
    write_csv(csv_path, rows, cols)
    write_markdown_table(md_path, rows, cols)
    return csv_path, md_path


def build_perf_compare(
    baseline_perf: dict[str, Any],
    alns_perf: dict[str, Any],
    out_dir: Path,
) -> tuple[Path, Path]:
    keys = [
        "iters_done",
        "sp_calls_dist",
        "sp_calls_path",
        "dist_cache_hits",
        "dist_cache_misses",
        "path_cache_hits",
        "path_cache_misses",
        "avg_sp_calls_per_iter",
        "iter_time_ms_mean",
        "iter_time_ms_p50",
        "iter_time_ms_max",
    ]
    rows: list[dict[str, Any]] = []
    for k in keys:
        b = baseline_perf.get(k)
        a = alns_perf.get(k)
        b_num = _to_num(b)
        a_num = _to_num(a)
        delta = (a_num - b_num) if (a_num is not None and b_num is not None) else ""
        rows.append({"metric": k, "baseline_random": b, "alns": a, "delta_alns_minus_baseline": delta})

    csv_path = out_dir / "perf_compare.csv"
    md_path = out_dir / "perf_compare.md"
    cols = ["metric", "baseline_random", "alns", "delta_alns_minus_baseline"]
    write_csv(csv_path, rows, cols)
    write_markdown_table(md_path, rows, cols)
    return csv_path, md_path


def build_coverage_compare(
    se_edges: list[str],
    q_base: dict[str, Any],
    q_alns: dict[str, Any],
    out_dir: Path,
) -> tuple[Path, Path]:
    qb = q_base.get("q", {})
    qa = q_alns.get("q", {})
    sb = q_base.get("slack", {})
    sa = q_alns.get("slack", {})

    rows: list[dict[str, Any]] = []
    for eid in sorted(se_edges):
        bq = int(qb.get(eid, 0))
        aq = int(qa.get(eid, 0))
        bs = int(sb.get(eid, 0))
        as_ = int(sa.get(eid, 0))
        demand = max(bq + bs, aq + as_)
        rows.append(
            {
                "edge_id": eid,
                "demand": demand,
                "baseline_q": bq,
                "alns_q": aq,
                "baseline_slack": bs,
                "alns_slack": as_,
                "baseline_covered": int(bs == 0),
                "alns_covered": int(as_ == 0),
                "delta_q": aq - bq,
                "delta_slack": as_ - bs,
            }
        )

    csv_path = out_dir / "coverage_compare.csv"
    md_path = out_dir / "coverage_compare.md"
    cols = [
        "edge_id",
        "demand",
        "baseline_q",
        "alns_q",
        "baseline_slack",
        "alns_slack",
        "baseline_covered",
        "alns_covered",
        "delta_q",
        "delta_slack",
    ]
    write_csv(csv_path, rows, cols)
    write_markdown_table(md_path, rows[:200], cols)
    return csv_path, md_path


def load_network(cfg: dict[str, Any]) -> tuple[dict[str, tuple[float, float]], dict[str, dict[str, Any]]]:
    net_cfg = cfg.get("network", {})
    net_path_raw = str(net_cfg.get("net_xml") or net_cfg.get("net_path") or "")
    if not net_path_raw:
        raise ValueError("network.net_xml or network.net_path is required")
    net_path = resolve_path(ROOT, net_path_raw)
    net_input = str(net_cfg.get("input", "")).strip().lower()
    if not net_input:
        net_input = "shp" if net_path.suffix.lower() == ".shp" else "sumo"
    speed_default = float(net_cfg.get("speed_default", 13.9))

    if net_input == "shp":
        return load_shp_net(
            net_path,
            speed_default=speed_default,
            id_field=str(net_cfg.get("id_field", "id")),
            two_way_field=str(net_cfg.get("two_way_field", "is_two_way")),
        )
    if net_input == "sumo":
        return load_sumo_net(net_path, speed_default=speed_default, allow_internal=bool(net_cfg.get("allow_internal", False)))
    raise ValueError(f"Unsupported network.input={net_input}")


def _collect_segments(
    edges: dict[str, dict[str, Any]],
    edge_ids: list[str] | None = None,
) -> list[list[tuple[float, float]]]:
    segments: list[list[tuple[float, float]]] = []
    values = edge_ids if edge_ids is not None else list(edges.keys())
    for eid in values:
        e = edges.get(eid)
        if e is None:
            continue
        p1 = e.get("from_xy")
        p2 = e.get("to_xy")
        if p1 is None or p2 is None:
            continue
        segments.append([(float(p1[0]), float(p1[1])), (float(p2[0]), float(p2[1]))])
    return segments


def _draw_network(ax: Any, edges: dict[str, dict[str, Any]], style: dict[str, Any]) -> None:
    from matplotlib.collections import LineCollection  # type: ignore

    keys = list(edges.keys())
    max_bg_edges = 80000
    if len(keys) > max_bg_edges:
        step = max(1, len(keys) // max_bg_edges)
        keys = keys[::step]
    segments = _collect_segments(edges, edge_ids=keys)
    if not segments:
        return
    lc = LineCollection(
        segments,
        colors=style["network_color"],
        linewidths=float(style.get("network_linewidth", 0.55)),
        alpha=float(style.get("network_alpha", 0.64)),
        zorder=1,
    )
    ax.add_collection(lc)
    ax.autoscale()
    ax.margins(0.02)


def _draw_routes(
    ax: Any,
    routes: list[list[str]],
    edges: dict[str, dict[str, Any]],
    color: str,
    style: dict[str, Any],
) -> None:
    from matplotlib.collections import LineCollection  # type: ignore

    edge_ids: list[str] = []
    for route in routes:
        edge_ids.extend(route)
    segments = _collect_segments(edges, edge_ids=edge_ids)
    if not segments:
        return
    halo = LineCollection(
        segments,
        colors=color,
        linewidths=float(style.get("route_halo_width", 2.6)),
        alpha=float(style.get("route_halo_alpha", 0.22)),
        zorder=2,
    )
    main = LineCollection(
        segments,
        colors=color,
        linewidths=float(style.get("route_main_width", 1.1)),
        alpha=0.98,
        zorder=3,
    )
    ax.add_collection(halo)
    ax.add_collection(main)
    ax.autoscale()
    ax.margins(0.02)


def _style_axis(ax: Any, title: str, style: dict[str, Any]) -> None:
    ax.set_facecolor(style["panel_bg"])
    ax.set_title(title, fontsize=14, fontweight="bold", color=style["title_color"], pad=10)
    ax.set_aspect("equal", adjustable="box")
    ax.axis("off")


def render_plots(
    edges: dict[str, dict[str, Any]],
    se_edges: list[str],
    routes_base: list[list[str]],
    routes_alns: list[list[str]],
    q_base: dict[str, Any],
    q_alns: dict[str, Any],
    out_dir: Path,
    style_name: str = DEFAULT_STYLE_NAME,
) -> list[Path]:
    try:
        import matplotlib.pyplot as plt  # type: ignore
    except ImportError:
        note = out_dir / "visualization_note.txt"
        note.write_text("matplotlib is not installed; skip route/heatmap plots.\n", encoding="utf-8")
        return [note]

    style_key, style = _resolve_style(style_name)
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs: list[Path] = []

    fig1, axes1 = plt.subplots(1, 2, figsize=(18, 8), facecolor=style["plot_bg"])
    fig1.suptitle(
        f"Route Comparison: Baseline Random vs ALNS ({style_key})",
        fontsize=16,
        fontweight="bold",
        color=style["title_color"],
        y=float(style.get("suptitle_y", 0.995)),
    )

    _draw_network(axes1[0], edges, style=style)
    _draw_routes(axes1[0], routes_base, edges, color=style["route_base_color"], style=style)
    _style_axis(axes1[0], "Baseline Random Routes", style=style)

    _draw_network(axes1[1], edges, style=style)
    _draw_routes(axes1[1], routes_alns, edges, color=style["route_alns_color"], style=style)
    _style_axis(axes1[1], "ALNS Routes", style=style)

    fig1.text(
        0.5,
        0.015,
        "Road network is darkened and thickened for readability; routes use glow layers.",
        ha="center",
        va="center",
        color=style["text_color"],
        fontsize=10,
    )

    route_plot = out_dir / "routes_before_after.png"
    fig1.subplots_adjust(
        left=0.02,
        right=0.98,
        top=float(style.get("subplot_top", 0.84)),
        bottom=0.05,
        wspace=0.03,
    )
    fig1.savefig(route_plot, dpi=240, facecolor=fig1.get_facecolor())
    plt.close(fig1)
    outputs.append(route_plot)

    qb = q_base.get("q", {})
    qa = q_alns.get("q", {})
    sb = q_base.get("slack", {})
    sa = q_alns.get("slack", {})

    xs: list[float] = []
    ys: list[float] = []
    val_b: list[float] = []
    val_a: list[float] = []
    sizes: list[float] = []
    for eid in se_edges:
        e = edges.get(eid)
        if e is None:
            continue
        c = e.get("center")
        if c is None:
            continue
        bq = float(qb.get(eid, 0))
        aq = float(qa.get(eid, 0))
        bs = float(sb.get(eid, 0))
        as_ = float(sa.get(eid, 0))
        d = max(1.0, max(bq + bs, aq + as_))
        xs.append(float(c[0]))
        ys.append(float(c[1]))
        val_b.append(min(1.0, bq / d))
        val_a.append(min(1.0, aq / d))
        sizes.append(10.0 + min(30.0, d * 1.2))

    fig2 = plt.figure(figsize=(18, 8), facecolor=style["plot_bg"])
    gs = fig2.add_gridspec(1, 3, width_ratios=[1.0, 1.0, 0.045], wspace=0.05)
    ax0 = fig2.add_subplot(gs[0, 0])
    ax1 = fig2.add_subplot(gs[0, 1])
    cax = fig2.add_subplot(gs[0, 2])
    fig2.suptitle(
        f"Coverage Heatmap (q / demand) ({style_key})",
        fontsize=16,
        fontweight="bold",
        color=style["title_color"],
        y=float(style.get("suptitle_y", 0.995)),
    )

    _draw_network(ax0, edges, style=style)
    sc0 = ax0.scatter(
        xs,
        ys,
        c=val_b,
        s=[s * 1.2 for s in sizes],
        cmap=style["heatmap_cmap"],
        vmin=0.0,
        vmax=1.0,
        alpha=float(style.get("heatmap_alpha", 0.94)),
        edgecolors=style["heatmap_edge"],
        linewidths=0.28,
        zorder=3,
    )
    _style_axis(ax0, "Baseline Coverage Heatmap", style=style)

    _draw_network(ax1, edges, style=style)
    sc1 = ax1.scatter(
        xs,
        ys,
        c=val_a,
        s=[s * 1.2 for s in sizes],
        cmap=style["heatmap_cmap"],
        vmin=0.0,
        vmax=1.0,
        alpha=float(style.get("heatmap_alpha", 0.94)),
        edgecolors=style["heatmap_edge"],
        linewidths=0.28,
        zorder=3,
    )
    _style_axis(ax1, "ALNS Coverage Heatmap", style=style)

    cbar = fig2.colorbar(sc1, cax=cax)
    cbar.set_label("Coverage Ratio q/d", color=style["text_color"], fontsize=11)
    cbar.ax.yaxis.set_tick_params(color=style["text_color"], labelsize=10)
    for spine in cbar.ax.spines.values():
        spine.set_edgecolor(style["text_color"])
    for tick in cbar.ax.get_yticklabels():
        tick.set_color(style["text_color"])
    cax.set_facecolor(style["panel_bg"])
    _ = sc0

    heatmap_plot = out_dir / "coverage_heatmap_before_after.png"
    fig2.subplots_adjust(left=0.02, right=0.96, top=float(style.get("subplot_top", 0.84)), bottom=0.04)
    fig2.savefig(heatmap_plot, dpi=250, facecolor=fig2.get_facecolor())
    plt.close(fig2)
    outputs.append(heatmap_plot)

    return outputs


def render_plots_multi_styles(
    edges: dict[str, dict[str, Any]],
    se_edges: list[str],
    routes_base: list[list[str]],
    routes_alns: list[list[str]],
    q_base: dict[str, Any],
    q_alns: dict[str, Any],
    out_dir: Path,
    style_names: list[str],
) -> dict[str, list[Path]]:
    style_names = [s.strip() for s in style_names if s and s.strip()]
    if not style_names:
        style_names = [DEFAULT_STYLE_NAME]

    rendered: dict[str, list[Path]] = {}
    for style_name in style_names:
        style_key, _ = _resolve_style(style_name)
        style_dir = out_dir / f"style_{style_key}"
        rendered[style_key] = render_plots(
            edges=edges,
            se_edges=se_edges,
            routes_base=routes_base,
            routes_alns=routes_alns,
            q_base=q_base,
            q_alns=q_alns,
            out_dir=style_dir,
            style_name=style_key,
        )
    return rendered


def detect_quality_fields(cfg: dict[str, Any]) -> dict[str, Any]:
    net_cfg = cfg.get("network", {})
    net_path_raw = str(net_cfg.get("net_xml") or net_cfg.get("net_path") or "")
    if not net_path_raw:
        return {"contains_quality_fields": False, "reason": "network path missing"}
    net_path = resolve_path(ROOT, net_path_raw)
    net_input = str(net_cfg.get("input", "")).strip().lower()
    if not net_input:
        net_input = "shp" if net_path.suffix.lower() == ".shp" else "sumo"

    fields: list[str] = []
    if net_input == "shp":
        try:
            import shapefile  # type: ignore
        except ImportError:
            return {
                "contains_quality_fields": False,
                "reason": "pyshp not installed",
                "network_path": str(net_path),
                "network_input": net_input,
            }
        sf = shapefile.Reader(str(net_path), encoding="utf-8")
        fields = [f[0] for f in sf.fields[1:]]
    elif net_input == "sumo":
        tree = ET.parse(net_path)
        root = tree.getroot()
        edge_attrs: set[str] = set()
        for elem in root.iter():
            tag = elem.tag.split("}", 1)[-1] if "}" in elem.tag else elem.tag
            if tag != "edge":
                continue
            edge_attrs.update(elem.attrib.keys())
            if len(edge_attrs) > 50:
                break
        fields = sorted(edge_attrs)

    keys = [
        "acc",
        "accuracy",
        "conf",
        "confidence",
        "precision",
        "recall",
        "f1",
        "quality",
        "prob",
        "score",
        "correct",
    ]
    lower = [f.lower() for f in fields]
    hit = [fields[i] for i, lf in enumerate(lower) if any(k in lf for k in keys)]
    return {
        "network_path": str(net_path),
        "network_input": net_input,
        "all_fields": fields,
        "quality_field_candidates": hit,
        "contains_quality_fields": len(hit) > 0,
    }


def build_output_inventory(out_dirs: list[Path], compare_dir: Path) -> tuple[Path, Path]:
    rows: list[dict[str, Any]] = []

    for d in out_dirs + [compare_dir]:
        if not d.exists():
            continue
        for p in sorted(d.rglob("*")):
            if p.is_dir():
                continue
            key_fields = ""
            if p.suffix.lower() == ".json":
                data = load_json(p)
                if isinstance(data, dict):
                    key_fields = ",".join(list(data.keys())[:20])
                else:
                    key_fields = "list"
            elif p.name.endswith(".rou.xml"):
                key_fields = "vehicle.id,vehicle.depart,route.edges"
            elif p.suffix.lower() == ".csv":
                with p.open("r", encoding="utf-8") as f:
                    first = f.readline().strip()
                    key_fields = first
            elif p.suffix.lower() == ".md":
                key_fields = "markdown_table"
            elif p.suffix.lower() in {".png", ".jpg", ".jpeg"}:
                key_fields = "image"

            rows.append(
                {
                    "file": str(p),
                    "size_bytes": p.stat().st_size,
                    "key_fields": key_fields,
                }
            )

    csv_path = compare_dir / "output_inventory.csv"
    md_path = compare_dir / "output_inventory.md"
    cols = ["file", "size_bytes", "key_fields"]
    write_csv(csv_path, rows, cols)
    write_markdown_table(md_path, rows, cols)
    return csv_path, md_path


def write_run_report(
    out_path: Path,
    base_config_path: Path,
    cfg: dict[str, Any],
    alns_dir: Path,
    baseline_dir: Path,
    compare_dir: Path,
    quality_check: dict[str, Any],
    plot_paths: list[Path],
) -> None:
    net_cfg = cfg.get("network", {})
    demand_cfg = cfg.get("demand", {})
    vehicle_cfg = cfg.get("vehicles", {})
    budget_cfg = cfg.get("budget", {})
    lines = [
        "# Reproducible Run Report",
        "",
        "## Inputs And Config",
        f"- base_config: `{base_config_path}`",
        f"- network.input: `{net_cfg.get('input')}`",
        f"- network.path: `{net_cfg.get('net_path') or net_cfg.get('net_xml')}`",
        f"- demand.seed: `{demand_cfg.get('seed')}`",
        f"- demand.se_mode / se_size: `{demand_cfg.get('se_mode')}` / `{demand_cfg.get('se_size')}`",
        f"- vehicles.K / H: `{vehicle_cfg.get('K')}` / `{vehicle_cfg.get('H')}`",
        f"- budget.B: `{budget_cfg.get('B')}`",
        f"- alns.seed / iters: `{cfg.get('alns', {}).get('seed')}` / `{cfg.get('alns', {}).get('iters')}`",
        "",
        "## Output Directories",
        f"- baseline_random: `{baseline_dir}`",
        f"- alns: `{alns_dir}`",
        f"- compare: `{compare_dir}`",
        "",
        "## Geometry And Visualization",
        f"- plot_count: `{len(plot_paths)}`",
    ]
    for p in plot_paths:
        lines.append(f"- plot: `{p}`")

    lines.extend(
        [
            "",
            "## Data Quality Fields Check",
            f"- contains_quality_fields: `{quality_check.get('contains_quality_fields')}`",
            f"- quality_field_candidates: `{quality_check.get('quality_field_candidates', [])}`",
            f"- all_fields_count: `{len(quality_check.get('all_fields', []))}`",
        ]
    )
    if not bool(quality_check.get("contains_quality_fields", False)):
        lines.append("- conclusion: No accuracy/confidence fields were found; only coverage metrics can be compared.")

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/repro_compare.yaml", help="Base config relative to project/")
    parser.add_argument("--out-root", default="outputs/repro_compare", help="Output root directory")
    parser.add_argument(
        "--styles",
        default="",
        help="Comma-separated style names. Default uses visualization.style_sets in config or all presets.",
    )
    parser.add_argument(
        "--render-only",
        action="store_true",
        help="Skip solver runs and render tables/plots from existing baseline/alns outputs.",
    )
    args = parser.parse_args()

    base_config_path = resolve_path(ROOT, args.config)
    out_root = resolve_path(ROOT, args.out_root)
    run_dir = out_root / base_config_path.stem
    alns_dir = run_dir / "alns"
    baseline_dir = run_dir / "baseline_random"
    compare_dir = run_dir / "compare"
    tmp_dir = run_dir / "_tmp_configs"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    cfg = load_yaml(base_config_path)
    vis_cfg = dict(cfg.get("visualization", {}))
    if args.styles.strip():
        style_names = [x.strip() for x in args.styles.split(",") if x.strip()]
    else:
        style_names = list(vis_cfg.get("style_sets", list(STYLE_PRESETS.keys())))
    style_names = list(dict.fromkeys(style_names)) or [DEFAULT_STYLE_NAME]

    t0 = time.time()
    if not args.render_only:
        cfg_alns = ensure_solver_config(cfg, solver_name="alns", out_dir=alns_dir, config_path=tmp_dir / "alns.yaml")
        cfg_baseline = ensure_solver_config(
            cfg, solver_name="baseline_random", out_dir=baseline_dir, config_path=tmp_dir / "baseline_random.yaml"
        )

        print(f"[run] baseline_random config={cfg_baseline}")
        run_one(cfg_baseline)
        verify_counts(baseline_dir)

        print(f"[run] alns config={cfg_alns}")
        run_one(cfg_alns)
        verify_counts(alns_dir)
    else:
        print("[run] render-only mode, skip baseline/alns solving")

    se_data = load_json(alns_dir / "se.json")
    se_edges = list(se_data.get("SE", []))
    required_files = [
        alns_dir / "se.json",
        alns_dir / "q_state.json",
        alns_dir / "routes.rou.xml",
        alns_dir / "metrics.json",
        alns_dir / "perf.json",
        baseline_dir / "q_state.json",
        baseline_dir / "routes.rou.xml",
        baseline_dir / "metrics.json",
        baseline_dir / "perf.json",
    ]
    missing = [p for p in required_files if not p.exists()]
    if missing:
        miss_txt = "\n".join(str(p) for p in missing)
        raise FileNotFoundError(f"Missing required outputs for comparison:\n{miss_txt}")

    metrics_base = load_json(baseline_dir / "metrics.json")
    metrics_alns = load_json(alns_dir / "metrics.json")
    perf_base = load_json(baseline_dir / "perf.json")
    perf_alns = load_json(alns_dir / "perf.json")
    q_base = load_json(baseline_dir / "q_state.json")
    q_alns = load_json(alns_dir / "q_state.json")

    compare_dir.mkdir(parents=True, exist_ok=True)
    metrics_csv, metrics_md = build_metrics_compare(metrics_base, metrics_alns, compare_dir)
    perf_csv, perf_md = build_perf_compare(perf_base, perf_alns, compare_dir)
    coverage_csv, coverage_md = build_coverage_compare(se_edges, q_base, q_alns, compare_dir)

    _, edges = load_network(cfg)
    has_geometry = all(("from_xy" in e and "to_xy" in e and "center" in e) for e in edges.values())
    plot_paths: list[Path] = []
    style_outputs: dict[str, list[Path]] = {}
    if has_geometry:
        style_outputs = render_plots_multi_styles(
            edges=edges,
            se_edges=se_edges,
            routes_base=load_routes(baseline_dir / "routes.rou.xml"),
            routes_alns=load_routes(alns_dir / "routes.rou.xml"),
            q_base=q_base,
            q_alns=q_alns,
            out_dir=compare_dir,
            style_names=style_names,
        )
        for style_key in style_outputs:
            plot_paths.extend(style_outputs[style_key])
        style_json = compare_dir / "style_sets.json"
        style_json.write_text(
            json.dumps(
                {k: [str(p) for p in v] for k, v in style_outputs.items()},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    else:
        note = compare_dir / "visualization_note.txt"
        note.write_text("Network lacks geometry info; generated table outputs only.\n", encoding="utf-8")
        plot_paths.append(note)

    quality_check = detect_quality_fields(cfg)
    quality_path = compare_dir / "data_quality_check.json"
    quality_path.write_text(json.dumps(quality_check, ensure_ascii=False, indent=2), encoding="utf-8")

    report_path = compare_dir / "run_report.md"
    write_run_report(
        out_path=report_path,
        base_config_path=base_config_path,
        cfg=cfg,
        alns_dir=alns_dir,
        baseline_dir=baseline_dir,
        compare_dir=compare_dir,
        quality_check=quality_check,
        plot_paths=plot_paths,
    )

    elapsed = time.time() - t0
    summary = {
        "base_config": str(base_config_path),
        "baseline_dir": str(baseline_dir),
        "alns_dir": str(alns_dir),
        "compare_dir": str(compare_dir),
        "metrics_compare_csv": str(metrics_csv),
        "metrics_compare_md": str(metrics_md),
        "perf_compare_csv": str(perf_csv),
        "perf_compare_md": str(perf_md),
        "coverage_compare_csv": str(coverage_csv),
        "coverage_compare_md": str(coverage_md),
        "output_inventory_csv": "",
        "output_inventory_md": "",
        "quality_check_json": str(quality_path),
        "report_md": str(report_path),
        "plots": [str(p) for p in plot_paths],
        "styles": style_names,
        "style_outputs": {k: [str(p) for p in v] for k, v in style_outputs.items()},
        "elapsed_sec": elapsed,
    }
    summary_path = compare_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    inventory_csv, inventory_md = build_output_inventory([baseline_dir, alns_dir], compare_dir)
    summary["output_inventory_csv"] = str(inventory_csv)
    summary["output_inventory_md"] = str(inventory_md)
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[done] summary={summary_path}")


if __name__ == "__main__":
    main()
