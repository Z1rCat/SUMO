from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "project"))

from src.alns.state import ALNSState
from src.eval.route_verifier import verify_solution

TMP_ROOT = Path(__file__).resolve().parents[1] / "tmp_tests"
TMP_ROOT.mkdir(exist_ok=True)


def make_tmp_dir() -> Path:
    p = TMP_ROOT / f"case_{uuid.uuid4().hex}"
    p.mkdir(parents=True, exist_ok=False)
    return p


class RouteVerifierTest(unittest.TestCase):
    def test_detects_inconsistencies_and_budget(self) -> None:
        edges = {
            "e1": {"from": "a", "to": "b", "travel_time": 5.0},
            "e2": {"from": "x", "to": "y", "travel_time": 5.0},
        }
        st = ALNSState([["e1", "e2", "bad"]], ["a"], edges, {"e1": 2}, {"e1": 1.0}, H=6.0, B=6.0)
        st.q["e1"] = 9
        st.slack["e1"] = 0
        td = make_tmp_dir()
        report = verify_solution(st, td)
        self.assertFalse(report["consistent"])
        self.assertGreater(report["invalid_edge_count"], 0)
        self.assertGreater(report["route_break_count"], 0)
        self.assertGreater(report["diff_edge_count"], 0)
        self.assertTrue(report["budget_B_exceeded"])
        self.assertTrue((td / "verify_report.json").exists())

    def test_route_verifier_detects_q_mismatch(self) -> None:
        edges = {"e1": {"from": "a", "to": "b", "travel_time": 1.0}}
        st = ALNSState([["e1"]], ["a"], edges, {"e1": 1}, {"e1": 1.0}, H=10, B=10)
        st.q["e1"] = 0
        report = verify_solution(st, make_tmp_dir())
        self.assertGreater(report["q_mismatch_count"], 0)
        self.assertFalse(report["passed"])

    def test_route_verifier_detects_disconnected_edges(self) -> None:
        edges = {
            "e1": {"from": "a", "to": "b", "travel_time": 1.0},
            "e2": {"from": "c", "to": "d", "travel_time": 1.0},
        }
        st = ALNSState([["e1", "e2"]], ["a"], edges, {"e1": 1}, {"e1": 1.0}, H=10, B=10)
        report = verify_solution(st, make_tmp_dir())
        self.assertGreater(report["route_break_count"], 0)
        self.assertFalse(report["passed"])

    def test_route_verifier_detects_invalid_edge(self) -> None:
        edges = {"e1": {"from": "a", "to": "b", "travel_time": 1.0}}
        st = ALNSState([["missing"]], ["a"], edges, {"e1": 1}, {"e1": 1.0}, H=10, B=10)
        report = verify_solution(st, make_tmp_dir())
        self.assertGreater(report["invalid_edge_count"], 0)
        self.assertFalse(report["passed"])

    def test_route_verifier_detects_budget_violation(self) -> None:
        edges = {"e1": {"from": "a", "to": "b", "travel_time": 11.0}}
        st = ALNSState([["e1"]], ["a"], edges, {"e1": 1}, {"e1": 1.0}, H=10, B=10)
        report = verify_solution(st, make_tmp_dir())
        self.assertGreater(report["vehicle_budget_violation_count"], 0)
        self.assertTrue(report["total_budget_violation"])


if __name__ == "__main__":
    unittest.main()
