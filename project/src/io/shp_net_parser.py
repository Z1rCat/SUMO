from __future__ import annotations

import ast
import math
from pathlib import Path
from typing import Any


LAST_SHP_LOAD_REPORT: dict[str, Any] = {}


def _haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6371000.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp * 0.5) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl * 0.5) ** 2
    return 2.0 * r * math.asin(math.sqrt(max(0.0, min(1.0, a))))


def _normalize_xy(lon: float, lat: float) -> tuple[float, float]:
    return round(float(lon), 6), round(float(lat), 6)


def _node_id(lon: float, lat: float) -> str:
    x, y = _normalize_xy(lon, lat)
    return f"{x:.6f},{y:.6f}"


def _parse_xy_text(raw: Any, field_name: str) -> tuple[float, float]:
    if raw is None:
        raise ValueError(f"Missing required field '{field_name}' value")
    if isinstance(raw, (tuple, list)) and len(raw) >= 2:
        return float(raw[0]), float(raw[1])
    if not isinstance(raw, str):
        raise ValueError(f"Invalid coordinate format in '{field_name}': {raw!r}")
    txt = raw.strip()
    try:
        val = ast.literal_eval(txt)
    except Exception as e:
        raise ValueError(f"Cannot parse coordinate field '{field_name}'={txt!r}: {e}") from e
    if not isinstance(val, (tuple, list)) or len(val) < 2:
        raise ValueError(f"Invalid coordinate tuple in '{field_name}': {txt!r}")
    return float(val[0]), float(val[1])


def _as_bool_two_way(v: Any) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return int(v) == 1
    if isinstance(v, str):
        return v.strip().lower() in {"1", "true", "t", "yes", "y"}
    return False


def _load_with_pyshp(
    shp_path: Path,
    speed_default: float,
    id_field: str,
    two_way_field: str,
) -> tuple[dict[str, tuple[float, float]], dict[str, dict[str, Any]]]:
    try:
        import shapefile  # type: ignore
    except ImportError as e:
        raise RuntimeError("pyshp is not installed. Please run: pip install pyshp") from e

    sf = shapefile.Reader(str(shp_path), encoding="utf-8")
    field_names = [f[0] for f in sf.fields[1:]]
    required_fields = {id_field, "START_POIN", "END_POINT", two_way_field}
    missing = [f for f in required_fields if f not in field_names]
    if missing:
        raise ValueError(f"Shapefile missing required fields: {missing}. Found fields: {field_names}")

    nodes: dict[str, tuple[float, float]] = {}
    edges: dict[str, dict[str, Any]] = {}
    one_way_cnt = 0
    two_way_cnt = 0
    edge_id_conflicts = 0
    edge_id_conflict_samples: list[dict[str, str]] = []

    def unique_edge_id(base_id: str) -> str:
        nonlocal edge_id_conflicts
        if base_id not in edges:
            return base_id
        edge_id_conflicts += 1
        if len(edge_id_conflict_samples) < 20:
            edge_id_conflict_samples.append({"requested": base_id, "resolved": ""})
        idx = 1
        while True:
            cand = f"{base_id}__dup{idx}"
            if cand not in edges:
                if edge_id_conflict_samples and edge_id_conflict_samples[-1]["resolved"] == "":
                    edge_id_conflict_samples[-1]["resolved"] = cand
                return cand
            idx += 1

    for sr in sf.iterShapeRecords():
        rec = sr.record.as_dict()
        rid = rec.get(id_field)
        if rid in (None, ""):
            raise ValueError(f"Missing '{id_field}' in record: {rec}")
        base_eid = str(rid)

        # Prefer explicit START/END fields; fallback to geometry endpoints.
        try:
            s_lon, s_lat = _parse_xy_text(rec.get("START_POIN"), "START_POIN")
            e_lon, e_lat = _parse_xy_text(rec.get("END_POINT"), "END_POINT")
        except Exception:
            pts = sr.shape.points
            if not pts or len(pts) < 2:
                raise ValueError(f"Record id={base_eid} has invalid geometry: fewer than 2 points")
            s_lon, s_lat = float(pts[0][0]), float(pts[0][1])
            e_lon, e_lat = float(pts[-1][0]), float(pts[-1][1])

        s_lon, s_lat = _normalize_xy(s_lon, s_lat)
        e_lon, e_lat = _normalize_xy(e_lon, e_lat)

        u = _node_id(s_lon, s_lat)
        v = _node_id(e_lon, e_lat)
        nodes[u] = (s_lon, s_lat)
        nodes[v] = (e_lon, e_lat)

        length = _haversine_m(s_lon, s_lat, e_lon, e_lat)
        if length <= 0.0:
            continue
        tt = length / speed_default

        eid = unique_edge_id(base_eid)
        edges[eid] = {
            "from": u,
            "to": v,
            "length": length,
            "speed": speed_default,
            "travel_time": tt,
            "from_xy": nodes[u],
            "to_xy": nodes[v],
            "center": ((s_lon + e_lon) * 0.5, (s_lat + e_lat) * 0.5),
        }

        two_way = _as_bool_two_way(rec.get(two_way_field))
        if two_way:
            rev_id = unique_edge_id(f"{base_eid}_rev")
            edges[rev_id] = {
                "from": v,
                "to": u,
                "length": length,
                "speed": speed_default,
                "travel_time": tt,
                "from_xy": nodes[v],
                "to_xy": nodes[u],
                "center": ((s_lon + e_lon) * 0.5, (s_lat + e_lat) * 0.5),
            }
            two_way_cnt += 1
        else:
            one_way_cnt += 1

    rec_total = one_way_cnt + two_way_cnt
    two_ratio = (two_way_cnt / rec_total) if rec_total > 0 else 0.0
    global LAST_SHP_LOAD_REPORT
    LAST_SHP_LOAD_REPORT = {
        "shp_path": str(shp_path.resolve()),
        "nodes": len(nodes),
        "edges": len(edges),
        "records": rec_total,
        "two_way_records": two_way_cnt,
        "one_way_records": one_way_cnt,
        "rev_edges": sum(1 for eid in edges if eid.endswith("_rev")),
        "two_way_ratio": two_ratio,
        "edge_id_conflicts": edge_id_conflicts,
        "edge_id_conflict_samples": edge_id_conflict_samples,
    }
    print(
        f"[shp] file={shp_path} nodes={len(nodes)} edges={len(edges)} "
        f"records={rec_total} two_way={two_way_cnt} one_way={one_way_cnt} "
        f"two_way_ratio={two_ratio:.3f} edge_id_conflicts={edge_id_conflicts}"
    )
    return nodes, edges


def _load_with_geopandas(
    shp_path: Path,
    speed_default: float,
    id_field: str,
    two_way_field: str,
) -> tuple[dict[str, tuple[float, float]], dict[str, dict[str, Any]]]:
    try:
        import geopandas as gpd  # type: ignore
    except ImportError as e:
        raise RuntimeError(
            "Neither pyshp nor geopandas is available. Please run: pip install pyshp"
        ) from e

    gdf = gpd.read_file(shp_path)
    for f in [id_field, "START_POIN", "END_POINT", two_way_field]:
        if f not in gdf.columns:
            raise ValueError(f"Shapefile missing required field '{f}'. Found columns: {list(gdf.columns)}")

    nodes: dict[str, tuple[float, float]] = {}
    edges: dict[str, dict[str, Any]] = {}
    one_way_cnt = 0
    two_way_cnt = 0
    edge_id_conflicts = 0
    edge_id_conflict_samples: list[dict[str, str]] = []

    def unique_edge_id(base_id: str) -> str:
        nonlocal edge_id_conflicts
        if base_id not in edges:
            return base_id
        edge_id_conflicts += 1
        if len(edge_id_conflict_samples) < 20:
            edge_id_conflict_samples.append({"requested": base_id, "resolved": ""})
        idx = 1
        while True:
            cand = f"{base_id}__dup{idx}"
            if cand not in edges:
                if edge_id_conflict_samples and edge_id_conflict_samples[-1]["resolved"] == "":
                    edge_id_conflict_samples[-1]["resolved"] = cand
                return cand
            idx += 1

    for _, row in gdf.iterrows():
        base_eid = str(row[id_field])
        try:
            s_lon, s_lat = _parse_xy_text(row["START_POIN"], "START_POIN")
            e_lon, e_lat = _parse_xy_text(row["END_POINT"], "END_POINT")
        except Exception:
            geom = row.geometry
            if geom is None or geom.is_empty:
                raise ValueError(f"Record id={base_eid} has empty geometry")
            coords = list(geom.coords)
            s_lon, s_lat = float(coords[0][0]), float(coords[0][1])
            e_lon, e_lat = float(coords[-1][0]), float(coords[-1][1])

        s_lon, s_lat = _normalize_xy(s_lon, s_lat)
        e_lon, e_lat = _normalize_xy(e_lon, e_lat)
        u = _node_id(s_lon, s_lat)
        v = _node_id(e_lon, e_lat)
        nodes[u] = (s_lon, s_lat)
        nodes[v] = (e_lon, e_lat)

        length = _haversine_m(s_lon, s_lat, e_lon, e_lat)
        if length <= 0.0:
            continue
        tt = length / speed_default

        eid = unique_edge_id(base_eid)
        edges[eid] = {
            "from": u,
            "to": v,
            "length": length,
            "speed": speed_default,
            "travel_time": tt,
            "from_xy": nodes[u],
            "to_xy": nodes[v],
            "center": ((s_lon + e_lon) * 0.5, (s_lat + e_lat) * 0.5),
        }

        if _as_bool_two_way(row[two_way_field]):
            rev_id = unique_edge_id(f"{base_eid}_rev")
            edges[rev_id] = {
                "from": v,
                "to": u,
                "length": length,
                "speed": speed_default,
                "travel_time": tt,
                "from_xy": nodes[v],
                "to_xy": nodes[u],
                "center": ((s_lon + e_lon) * 0.5, (s_lat + e_lat) * 0.5),
            }
            two_way_cnt += 1
        else:
            one_way_cnt += 1

    rec_total = one_way_cnt + two_way_cnt
    two_ratio = (two_way_cnt / rec_total) if rec_total > 0 else 0.0
    global LAST_SHP_LOAD_REPORT
    LAST_SHP_LOAD_REPORT = {
        "shp_path": str(shp_path.resolve()),
        "nodes": len(nodes),
        "edges": len(edges),
        "records": rec_total,
        "two_way_records": two_way_cnt,
        "one_way_records": one_way_cnt,
        "rev_edges": sum(1 for eid in edges if eid.endswith("_rev")),
        "two_way_ratio": two_ratio,
        "edge_id_conflicts": edge_id_conflicts,
        "edge_id_conflict_samples": edge_id_conflict_samples,
    }
    print(
        f"[shp] file={shp_path} nodes={len(nodes)} edges={len(edges)} "
        f"records={rec_total} two_way={two_way_cnt} one_way={one_way_cnt} "
        f"two_way_ratio={two_ratio:.3f} edge_id_conflicts={edge_id_conflicts}"
    )
    return nodes, edges


def load_shp_net(
    shp_path: str | Path,
    speed_default: float,
    id_field: str = "id",
    two_way_field: str = "is_two_way",
) -> tuple[dict[str, tuple[float, float]], dict[str, dict[str, Any]]]:
    path = Path(shp_path)
    if not path.exists():
        raise FileNotFoundError(f"Shapefile not found: {path}")
    if path.suffix.lower() != ".shp":
        raise ValueError(f"Expected .shp file, got: {path}")
    if speed_default <= 0:
        raise ValueError("speed_default must be > 0")

    try:
        return _load_with_pyshp(path, speed_default, id_field, two_way_field)
    except RuntimeError:
        return _load_with_geopandas(path, speed_default, id_field, two_way_field)


if __name__ == "__main__":
    nodes_, edges_ = load_shp_net("data/chengdu_roads.shp", speed_default=13.9)
    print(f"Self-check loaded: {len(nodes_)} nodes, {len(edges_)} edges")
