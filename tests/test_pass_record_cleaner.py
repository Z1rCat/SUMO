from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "project"))

from src.data.pass_record_cleaner import clean_pass_records
from src.data.simple_frame import rows_from_table

TMP_ROOT = Path(__file__).resolve().parents[1] / "tmp_tests"
TMP_ROOT.mkdir(exist_ok=True)


def make_tmp_dir() -> Path:
    p = TMP_ROOT / f"case_{uuid.uuid4().hex}"
    p.mkdir(parents=True, exist_ok=False)
    return p


class PassRecordCleanerTest(unittest.TestCase):
    def test_cleaning_filters_normalizes_and_deduplicates(self) -> None:
        records = [
            {"record_id": "1", "device_id": "D1", "plate_no": " abc123 ", "pass_time": "2026-04-27T08:00:01+08:00", "direction": "n", "confidence": 0.9, "lon": 1, "lat": 2},
            {"record_id": "2", "device_id": "D1", "plate_no": "ABC123", "pass_time": "2026-04-27T08:00:10+08:00", "direction": "N", "confidence": 0.9, "lon": 1, "lat": 2},
            {"record_id": "3", "device_id": "D1", "plate_no": "BAD", "pass_time": "2026-04-27T08:01:00+08:00", "direction": "N", "confidence": 0.9, "lon": 1, "lat": 2},
            {"record_id": "4", "device_id": "D2", "plate_no": "ABC999", "pass_time": "bad-time", "direction": "E", "confidence": 0.9, "lon": 1, "lat": 2},
            {"record_id": "5", "device_id": "D2", "plate_no": "ABC998", "pass_time": "2026-04-27T08:02:00+08:00", "direction": "E", "confidence": 0.2, "lon": 1, "lat": 2},
        ]
        td = make_tmp_dir()
        result = clean_pass_records(records=records, dedup_sec=30, output_dir=td)
        rows = rows_from_table(result.data)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["plate_no"], "ABC123")
        self.assertEqual(rows[0]["direction"], "N")
        self.assertEqual(result.report["bad_plate_count"], 1)
        self.assertEqual(result.report["low_confidence_count"], 1)
        self.assertEqual(result.report["time_parse_fail_count"], 1)
        self.assertEqual(result.report["dedup_drop_count"], 1)
        self.assertTrue((td / "cleaning_report.json").exists())

    def test_missing_required_fields_raises(self) -> None:
        with self.assertRaises(ValueError):
            clean_pass_records(records=[{"record_id": "x"}])


if __name__ == "__main__":
    unittest.main()
