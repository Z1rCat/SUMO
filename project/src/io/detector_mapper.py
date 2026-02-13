from __future__ import annotations

from typing import Any


def map_detectors_to_edges(detector_xml: str, edges: dict[str, dict[str, Any]]) -> list[str]:
    """Placeholder for future detector -> edge mapping.

    Current implementation returns empty list so pipeline can run without detectors.
    """
    _ = detector_xml
    _ = edges
    return []


if __name__ == "__main__":
    print("detector mapper placeholder")
