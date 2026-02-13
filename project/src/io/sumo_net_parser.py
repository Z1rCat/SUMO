from __future__ import annotations

import random
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


def _strip_ns(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def load_sumo_net(net_xml: str | Path, speed_default: float, allow_internal: bool = False) -> tuple[dict[str, tuple[float, float]], dict[str, dict[str, Any]]]:
    """Load SUMO net.xml into node and edge maps.

    Returns:
        nodes: node_id -> (x, y)
        edges: edge_id -> {
            from, to, length, speed, travel_time, from_xy, to_xy, center
        }
    """
    path = Path(net_xml)
    tree = ET.parse(path)
    root = tree.getroot()

    nodes: dict[str, tuple[float, float]] = {}
    for elem in root.iter():
        if _strip_ns(elem.tag) != "junction":
            continue
        jid = elem.attrib.get("id")
        if not jid:
            continue
        x = float(elem.attrib.get("x", 0.0))
        y = float(elem.attrib.get("y", 0.0))
        nodes[jid] = (x, y)

    edges: dict[str, dict[str, Any]] = {}
    for elem in root.iter():
        if _strip_ns(elem.tag) != "edge":
            continue
        eid = elem.attrib.get("id")
        frm = elem.attrib.get("from")
        to = elem.attrib.get("to")
        if not eid or not frm or not to:
            continue
        if not allow_internal and (eid.startswith(":") or elem.attrib.get("function") == "internal"):
            continue

        lane = None
        for child in elem:
            if _strip_ns(child.tag) == "lane":
                lane = child
                break

        length = float(elem.attrib.get("length", 0.0))
        speed = float(elem.attrib.get("speed", 0.0))
        if lane is not None:
            if length <= 0.0:
                length = float(lane.attrib.get("length", 0.0))
            if speed <= 0.0:
                speed = float(lane.attrib.get("speed", 0.0))
        if speed <= 0.0:
            speed = float(speed_default)
        if length <= 0.0:
            fxy = nodes.get(frm, (0.0, 0.0))
            txy = nodes.get(to, (0.0, 0.0))
            dx = txy[0] - fxy[0]
            dy = txy[1] - fxy[1]
            length = (dx * dx + dy * dy) ** 0.5

        travel_time = length / speed if speed > 0 else float("inf")
        from_xy = nodes.get(frm, (0.0, 0.0))
        to_xy = nodes.get(to, (0.0, 0.0))
        center = ((from_xy[0] + to_xy[0]) * 0.5, (from_xy[1] + to_xy[1]) * 0.5)

        edges[eid] = {
            "from": frm,
            "to": to,
            "length": length,
            "speed": speed,
            "travel_time": travel_time,
            "from_xy": from_xy,
            "to_xy": to_xy,
            "center": center,
        }

    if not nodes:
        raise ValueError(f"No nodes parsed from net xml: {path}")
    if not edges:
        raise ValueError(f"No usable edges parsed from net xml: {path}")

    sample_rng = random.Random(7)
    sample_keys = list(edges.keys())
    sample = sample_rng.sample(sample_keys, k=min(3, len(sample_keys)))
    print(f"[net] nodes={len(nodes)}, edges={len(edges)}, samples={sample}")
    for sid in sample:
        ed = edges[sid]
        needed = ["from", "to", "length", "speed", "travel_time"]
        missing = [k for k in needed if k not in ed]
        if missing:
            raise ValueError(f"Edge {sid} missing fields: {missing}")

    return nodes, edges


if __name__ == "__main__":
    nodes_, edges_ = load_sumo_net("data/chengdu.net.xml", speed_default=13.9, allow_internal=False)
    print(f"Self-check loaded: {len(nodes_)} nodes, {len(edges_)} edges")
