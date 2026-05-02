from __future__ import annotations

import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "project"))

from src.alns.state import ALNSState


class StateConsistencyTest(unittest.TestCase):
    def test_incremental_matches_full_recompute(self) -> None:
        edges = {
            "e1": {"from": "a", "to": "b", "travel_time": 1.0},
            "e2": {"from": "b", "to": "c", "travel_time": 2.0},
            "e3": {"from": "c", "to": "d", "travel_time": 3.0},
        }
        st = ALNSState([["e1", "e2"], []], ["a", "a"], edges, {"e1": 1, "e2": 2}, {"e1": 1.0, "e2": 2.0}, 99, 99)
        st.apply_route_change(1, ["e2", "e3"])
        self.assertAlmostEqual(st.obj, st.compute_obj_full())
        payload = st.q_state_payload()
        self.assertIn("planned_total", payload)

    def test_planned_total_and_predicted_total_are_distinguished(self) -> None:
        edges = {"e1": {"from": "a", "to": "b", "travel_time": 1.0}}
        st = ALNSState(
            [["e1", "e1"]],
            ["a"],
            edges,
            {"e1": 3},
            {"e1": 1.0},
            99,
            99,
            task_meta={"e1": {"threshold": 10, "a0": 3, "social_forecast": 4, "device_id": "D1"}},
        )
        payload = st.q_state_payload()
        self.assertEqual(payload["route_added_q"]["e1"], 2)
        self.assertEqual(payload["route_total"]["e1"], 5)
        self.assertEqual(payload["planned_total"]["e1"], 5)
        self.assertEqual(payload["predicted_total_at_deadline"]["e1"], 9)
        self.assertEqual(payload["gap_before_opt"]["e1"], 3)
        self.assertEqual(payload["gap_after_opt"]["e1"], 1)


if __name__ == "__main__":
    unittest.main()
