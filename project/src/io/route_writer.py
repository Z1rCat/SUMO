from __future__ import annotations

from pathlib import Path
import xml.etree.ElementTree as ET


def write_routes_xml(routes: list[list[str]], out_path: str | Path) -> None:
    out_file = Path(out_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    root = ET.Element("routes")
    for i, route in enumerate(routes):
        veh = ET.SubElement(root, "vehicle", id=f"v{i}", depart=str(i))
        ET.SubElement(veh, "route", edges=" ".join(route))

    tree = ET.ElementTree(root)
    tree.write(out_file, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    sample = [["e1", "e2"], ["e3"]]
    write_routes_xml(sample, "outputs/selfcheck/routes.rou.xml")
    print("written outputs/selfcheck/routes.rou.xml")
