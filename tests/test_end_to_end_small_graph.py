from __future__ import annotations

import csv
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
import uuid
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "project"
TMP_ROOT = ROOT / "tmp_tests"
TMP_ROOT.mkdir(exist_ok=True)


def make_tmp_dir() -> Path:
    p = TMP_ROOT / f"case_{uuid.uuid4().hex}"
    p.mkdir(parents=True, exist_ok=False)
    return p


class EndToEndSmallGraphTest(unittest.TestCase):
    def test_synthetic_pipeline_still_runs(self) -> None:
        tmp = make_tmp_dir()
        net = tmp / "small.net.xml"
        net.write_text(
            textwrap.dedent(
                """\
                <net>
                  <junction id="a" x="0" y="0"/>
                  <junction id="b" x="1" y="0"/>
                  <junction id="c" x="2" y="0"/>
                  <edge id="e1" from="a" to="b"><lane id="e1_0" speed="10" length="10"/></edge>
                  <edge id="e2" from="b" to="c"><lane id="e2_0" speed="10" length="10"/></edge>
                </net>
                """
            ),
            encoding="utf-8",
        )
        out = tmp / "out"
        cfg = tmp / "synthetic.yaml"
        cfg.write_text(
            textwrap.dedent(
                f"""\
                task_source: synthetic
                network:
                  input: sumo
                  net_xml: "{net.as_posix()}"
                  cost: time
                  speed_default: 10
                demand:
                  seed: 1
                  se_mode: grid_stratified
                  se_size: 1
                  d_mode: poisson
                  d_params: {{lambda: 1, min: 1, max: 1}}
                  w_mode: tiered
                  w_params: {{tiers: [1], probs: [1.0]}}
                vehicles:
                  K: 1
                  origins_mode: depot
                  depot_node: a
                  H: 100
                budget:
                  B: 100
                alns:
                  seed: 1
                  iters: 2
                  time_limit_sec: 5
                  verify_full_obj_every: 1
                  log_every: 1
                output:
                  out_dir: "{out.as_posix()}"
                  write_routes: true
                  write_metrics: true
                  enable_verifier: true
                """
            ),
            encoding="utf-8",
        )
        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.run([sys.executable, str(PROJECT / "main.py"), "--config", str(cfg)], cwd=str(PROJECT), env=env, text=True, capture_output=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        for name in ["routes.rou.xml", "metrics.json", "metrics.csv", "iter_log.csv", "q_state.json", "perf.json"]:
            self.assertTrue((out / name).exists(), name)

    def test_real_pipeline_sample_data_runs(self) -> None:
        tmp = make_tmp_dir()
        net = tmp / "small.net.xml"
        net.write_text(
            textwrap.dedent(
                """\
                <net>
                  <junction id="a" x="0" y="0"/>
                  <junction id="b" x="1" y="0"/>
                  <junction id="c" x="2" y="0"/>
                  <edge id="e1" from="a" to="b"><lane id="e1_0" speed="10" length="10"/></edge>
                  <edge id="e2" from="b" to="c"><lane id="e2_0" speed="10" length="10"/></edge>
                </net>
                """
            ),
            encoding="utf-8",
        )
        records = tmp / "records.csv"
        with records.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["record_id", "device_id", "plate_no", "pass_time", "direction", "confidence", "lon", "lat"])
            writer.writeheader()
            writer.writerow({"record_id": "r1", "device_id": "D1", "plate_no": "ABC123", "pass_time": "2026-04-27T08:00:00+08:00", "direction": "N", "confidence": "0.95", "lon": "0", "lat": "0"})
        meta = tmp / "meta.csv"
        with meta.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["device_id", "edge_id", "threshold", "importance_level", "alarm_level", "deadline_ts"])
            writer.writeheader()
            writer.writerow({"device_id": "D1", "edge_id": "e1", "threshold": "2", "importance_level": "1", "alarm_level": "1", "deadline_ts": "2026-04-27T10:00:00+08:00"})
        trace = tmp / "trace.csv"
        with trace.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["vehicle_id", "timestamp", "edge_id", "plate_no"])
            writer.writeheader()
            writer.writerow({"vehicle_id": "veh_0", "timestamp": "2026-04-27T09:10:00+08:00", "edge_id": "e1", "plate_no": "ABC123"})
        captures = tmp / "captures.csv"
        with captures.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["device_id", "edge_id", "timestamp", "plate_no", "confidence"])
            writer.writeheader()
            writer.writerow({"device_id": "D1", "edge_id": "e1", "timestamp": "2026-04-27T09:10:01+08:00", "plate_no": "ABC123", "confidence": "0.95"})
        out = tmp / "out"
        cfg = tmp / "case.yaml"
        cfg.write_text(
            textwrap.dedent(
                f"""\
                task_source: real
                pass_records_path: "{records.as_posix()}"
                device_meta_path: "{meta.as_posix()}"
                timezone: Asia/Shanghai
                conf_min: 0.8
                dedup_sec: 30
                planner_start_ts: "2026-04-27T09:00:00+08:00"
                period_end_ts: "2026-04-27T10:00:00+08:00"
                enable_verifier: true
                enable_plots: true
                enable_execution_reconcile: true
                vehicle_trace_edges_path: "{trace.as_posix()}"
                actual_captures_path: "{captures.as_posix()}"
                network:
                  input: sumo
                  net_xml: "{net.as_posix()}"
                  cost: time
                  speed_default: 10
                demand:
                  seed: 1
                vehicles:
                  K: 1
                  origins_mode: depot
                  depot_node: a
                  H: 100
                budget:
                  B: 100
                alns:
                  seed: 1
                  iters: 4
                  time_limit_sec: 5
                  verify_full_obj_every: 1
                  log_every: 1
                  warm_start: {{max_insertions: 4, max_edge_candidates: 4, max_positions: 4, max_vehicle_trials: 1}}
                  repair: {{max_insertions: 2, max_edge_candidates: 4, max_positions: 4, max_vehicle_trials: 1}}
                output:
                  out_dir: "{out.as_posix()}"
                  write_routes: true
                  write_metrics: true
                """
            ),
            encoding="utf-8",
        )
        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.run([sys.executable, str(PROJECT / "main.py"), "--config", str(cfg)], cwd=str(PROJECT), env=env, text=True, capture_output=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        required = [
            "cleaning_report.json",
            "cleaning_report.csv",
            "clean_pass_records.csv",
            "task_summary.json",
            "task_summary.csv",
            "pre_dispatch_metrics.json",
            "pre_dispatch_metrics.csv",
            "initial_solution_metrics.json",
            "initial_solution_metrics.csv",
            "baseline_metrics.json",
            "baseline_metrics.csv",
            "metrics.json",
            "metrics.csv",
            "before_after_metrics.csv",
            "routes.rou.xml",
            "routes.json",
            "q_state.json",
            "iter_log.csv",
            "perf.json",
            "verify_report.json",
            "verify_report.csv",
            "verify_diff_edges.csv",
            "verify_diff_vehicles.csv",
            "routes.geojson",
            "execution_reconcile.csv",
            "execution_reconcile.json",
        ]
        for name in required:
            self.assertTrue((out / name).exists(), name)
        pre = (out / "pre_dispatch_metrics.json").read_text(encoding="utf-8")
        init = (out / "initial_solution_metrics.json").read_text(encoding="utf-8")
        best = (out / "metrics.json").read_text(encoding="utf-8")
        self.assertNotEqual(pre, init)
        self.assertNotEqual(pre, best)

    def test_outputs_contract(self) -> None:
        self.test_real_pipeline_sample_data_runs()


if __name__ == "__main__":
    unittest.main()
