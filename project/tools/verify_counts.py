from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _load_se(se_json: Path) -> set[str]:
    data = json.loads(se_json.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return set(map(str, data))
    if isinstance(data, dict):
        if "SE" in data and isinstance(data["SE"], list):
            return set(map(str, data["SE"]))
        if "se" in data and isinstance(data["se"], list):
            return set(map(str, data["se"]))
    raise ValueError("se.json format unsupported. Expected list or {'SE': [...]}.")


def _load_q(q_json: Path) -> dict[str, int]:
    data = json.loads(q_json.read_text(encoding="utf-8"))
    if isinstance(data, dict) and "q" in data and isinstance(data["q"], dict):
        return {str(k): int(v) for k, v in data["q"].items()}
    if isinstance(data, dict):
        return {str(k): int(v) for k, v in data.items()}
    raise ValueError("q_state.json format unsupported. Expected dict or {'q': {...}}.")


def _count_from_routes(routes_xml: Path, se: set[str]) -> dict[str, int]:
    tree = ET.parse(routes_xml)
    root = tree.getroot()

    q = Counter({e: 0 for e in se})
    for veh in root.findall("vehicle"):
        route_elem = veh.find("route")
        if route_elem is None:
            continue
        edges_txt = route_elem.attrib.get("edges", "").strip()
        if not edges_txt:
            continue
        for eid in edges_txt.split():
            if eid in se:
                q[eid] += 1
    return dict(q)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--routes", required=True, help="routes.rou.xml")
    parser.add_argument("--se", required=True, help="se.json")
    parser.add_argument("--q", required=True, help="q_state.json")
    args = parser.parse_args()

    routes_path = Path(args.routes)
    se_path = Path(args.se)
    q_path = Path(args.q)

    se = _load_se(se_path)
    q_state = _load_q(q_path)
    q_route = _count_from_routes(routes_path, se)

    diffs: list[tuple[str, int, int]] = []
    for e in sorted(se):
        a = int(q_route.get(e, 0))
        b = int(q_state.get(e, 0))
        if a != b:
            diffs.append((e, a, b))

    if diffs:
        print(f"Mismatch found on {len(diffs)} edges (show up to 100):")
        for e, a, b in diffs[:100]:
            print(f"  edge={e} route_q={a} state_q={b}")
        sys.exit(1)

    print(f"OK: SE edges={len(se)} all counts match between routes and q_state.")


if __name__ == "__main__":
    main()
