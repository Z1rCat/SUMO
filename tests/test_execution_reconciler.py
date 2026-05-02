from __future__ import annotations

import unittest
from pathlib import Path
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "project"))

from src.eval.execution_reconciler import reconcile_execution

TMP_ROOT = Path(__file__).resolve().parents[1] / "tmp_tests"
TMP_ROOT.mkdir(exist_ok=True)


def make_tmp_dir() -> Path:
    p = TMP_ROOT / f"case_{uuid.uuid4().hex}"
    p.mkdir(parents=True, exist_ok=False)
    return p


class ExecutionReconcilerTest(unittest.TestCase):
    def test_execution_reconciler_missing_capture(self) -> None:
        td = make_tmp_dir()
        rows = reconcile_execution(
            [["e1"]],
            {"veh_0": ["e1"]},
            [],
            edge_to_device={"e1": "D1"},
            output_dir=td,
        )
        self.assertEqual(rows[0]["edge_id"], "e1")
        self.assertTrue(rows[0]["sensor_deviation_flag"])
        self.assertIn("planned_and_executed_but_no_capture", rows[0]["abnormal_reason"])
        self.assertTrue((td / "execution_reconcile.csv").exists())
        self.assertTrue((td / "execution_reconcile.json").exists())


if __name__ == "__main__":
    unittest.main()
