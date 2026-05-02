from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "project"))

from src.task.priority_score import compute_priority_score
from src.task.task_builder import build_tasks

TMP_ROOT = Path(__file__).resolve().parents[1] / "tmp_tests"
TMP_ROOT.mkdir(exist_ok=True)


def make_tmp_dir() -> Path:
    p = TMP_ROOT / f"case_{uuid.uuid4().hex}"
    p.mkdir(parents=True, exist_ok=False)
    return p


class TaskBuilderTest(unittest.TestCase):
    def test_gap_formula_and_priority_deadline(self) -> None:
        records = [
            {"device_id": "D1", "pass_time": "2026-04-27T08:00:00+08:00"},
            {"device_id": "D1", "pass_time": "2026-04-27T08:30:00+08:00"},
            {"device_id": "D2", "pass_time": "2026-04-27T08:15:00+08:00"},
        ]
        td = make_tmp_dir()
        meta_path = td / "meta.csv"
        with meta_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["device_id", "edge_id", "threshold", "importance_level", "alarm_level", "deadline_ts"])
            writer.writeheader()
            writer.writerow({"device_id": "D1", "edge_id": "e1", "threshold": 5, "importance_level": 1, "alarm_level": 0, "deadline_ts": "2026-04-27T12:00:00+08:00"})
        tasks = build_tasks(
            records,
            meta_path,
            planner_start_ts="2026-04-27T09:00:00+08:00",
            period_end_ts="2026-04-27T10:00:00+08:00",
            forecast_lookback_hours=1.0,
            output_dir=td,
        )
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0].a0, 2)
        self.assertEqual(tasks[0].social_forecast, 2)
        self.assertEqual(tasks[0].gap, 1)
        self.assertTrue((td / "task_summary.csv").exists())

        later = compute_priority_score(gap=3, threshold=5, alarm_level=1, importance_level=1, deadline_ts="2026-04-27T12:00:00+08:00", planner_start_ts="2026-04-27T09:00:00+08:00")
        sooner = compute_priority_score(gap=3, threshold=5, alarm_level=1, importance_level=1, deadline_ts="2026-04-27T10:00:00+08:00", planner_start_ts="2026-04-27T09:00:00+08:00")
        self.assertGreaterEqual(sooner, later)

    def test_gap_uses_social_forecast_correctly(self) -> None:
        records = [
            {"device_id": "D1", "pass_time": "2026-04-27T08:20:00+08:00"},
            {"device_id": "D1", "pass_time": "2026-04-27T08:30:00+08:00"},
            {"device_id": "D1", "pass_time": "2026-04-27T08:40:00+08:00"},
        ]
        td = make_tmp_dir()
        meta_path = td / "meta.csv"
        with meta_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["device_id", "edge_id", "threshold", "importance_level", "alarm_level"])
            writer.writeheader()
            writer.writerow({"device_id": "D1", "edge_id": "e1", "threshold": 10, "importance_level": 1, "alarm_level": 0})
        tasks = build_tasks(
            records,
            meta_path,
            planner_start_ts="2026-04-27T09:00:00+08:00",
            period_end_ts="2026-04-27T10:00:00+08:00",
            forecast_lookback_hours=0.75,
            output_dir=td,
        )
        self.assertEqual(tasks[0].a0, 3)
        self.assertEqual(tasks[0].social_forecast, 4)
        self.assertEqual(tasks[0].gap_before_opt, 3)


if __name__ == "__main__":
    unittest.main()
