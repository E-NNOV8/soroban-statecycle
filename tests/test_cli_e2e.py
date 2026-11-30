"""End-to-end subprocess CLI tests for python3 -m archival_regression subcommands."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]


def run_cli(*args):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    return subprocess.run(
        [sys.executable, "-m", "archival_regression", *args],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
    )


class TestCLISubcommandsE2E(unittest.TestCase):
    def test_verify_retained_on_real_stage1_evidence(self):
        evidence_dir = REPO_ROOT / "docs" / "experiments" / "stage1" / "blend-pilot"
        if not evidence_dir.exists():
            # Fallback to any stage1 dir with pilot-live-decoded.json
            candidates = list((REPO_ROOT / "docs").rglob("pilot-live-decoded.json"))
            self.assertTrue(candidates, "expected retained pilot-live-decoded.json in docs/")
            evidence_dir = candidates[0].parent

        proc = run_cli("verify-retained", str(evidence_dir))
        self.assertEqual(proc.returncode, 0, f"stderr={proc.stderr}\nstdout={proc.stdout}")
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["status"], "PASS")
        self.assertEqual(payload["artifacts_verified"], 3)
        self.assertTrue(payload["has_witness"])

    def test_verify_retained_fails_on_empty_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = run_cli("verify-retained", tmp)
            self.assertEqual(proc.returncode, 2)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["result"], "INCONCLUSIVE")

    def test_ttl_audit_pass_and_regression_detection(self):
        fixture = REPO_ROOT / "examples" / "fixtures" / "archival_checkpoint_fixture.json"
        if fixture.exists():
            proc = run_cli("ttl-audit", str(fixture))
            self.assertIn(proc.returncode, (0, 1))
            parsed = json.loads(proc.stdout)
            self.assertIn("deltas", parsed)

        with tempfile.TemporaryDirectory() as tmp:
            ok_path = Path(tmp) / "ok.json"
            ok_path.write_text(json.dumps({
                "checkpoints": [
                    {"ledger": 100, "live_until_ledger": 150, "archived": False},
                    {"ledger": 160, "live_until_ledger": 150, "archived": True},
                    {"ledger": 165, "live_until_ledger": 265, "archived": False},
                ]
            }))
            ok_proc = run_cli("ttl-audit", str(ok_path))
            self.assertEqual(ok_proc.returncode, 0, ok_proc.stdout)
            ok_data = json.loads(ok_proc.stdout)
            self.assertEqual(ok_data["status"], "PASS")
            self.assertEqual(ok_data["deltas"][2]["ttl_delta"], 115)

            bad_path = Path(tmp) / "bad.json"
            bad_path.write_text(json.dumps([
                {"ledger": 100, "live_until_ledger": 250, "archived": False},
                {"ledger": 110, "live_until_ledger": 200, "archived": False},
            ]))
            bad_proc = run_cli("ttl-audit", str(bad_path))
            self.assertEqual(bad_proc.returncode, 1, bad_proc.stdout)
            bad_data = json.loads(bad_proc.stdout)
            self.assertEqual(bad_data["status"], "FAIL")
            self.assertFalse(bad_data["monotonic_ttl"])

    def test_plan_restore_json_markdown_and_cycle_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            dag_path = Path(tmp) / "dag.json"
            dag_path.write_text(json.dumps({
                "pool": ["oracle", "token"],
                "oracle": [],
                "token": [],
                "router": ["pool", "token"],
            }))
            proc = run_cli("plan-restore", str(dag_path))
            self.assertEqual(proc.returncode, 0, proc.stdout)
            plan = json.loads(proc.stdout)
            order = plan["restoration_order"]
            self.assertLess(order.index("oracle"), order.index("pool"))
            self.assertLess(order.index("token"), order.index("pool"))
            self.assertLess(order.index("pool"), order.index("router"))

            md_proc = run_cli("plan-restore", str(dag_path), "--format", "markdown")
            self.assertEqual(md_proc.returncode, 0)
            self.assertIn("# Multi-Contract Archival Restoration Plan", md_proc.stdout)
            self.assertIn("`router`", md_proc.stdout)

            cyc_path = Path(tmp) / "cycle.json"
            cyc_path.write_text(json.dumps({"a": ["b"], "b": ["a"]}))
            cyc_proc = run_cli("plan-restore", str(cyc_path))
            self.assertEqual(cyc_proc.returncode, 2)
            self.assertIn("circular archival dependency", cyc_proc.stdout)

    def test_report_html_and_csv_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            res_path = Path(tmp) / "result.json"
            res_path.write_text(json.dumps({
                "result": "PASS",
                "phase": "verify",
                "reason": "all invariants matched",
                "checkpoints": [
                    {"ledger": 100, "live_until_ledger": 150, "archived": False},
                    {"ledger": 170, "live_until_ledger": 300, "archived": False},
                ],
                "timings": {
                    "archive": {"duration": 12.5, "status": "COMPLETED"},
                    "restore": {"duration": 3.25, "status": "COMPLETED"},
                },
            }))
            html_out = Path(tmp) / "report.html"
            html_proc = run_cli("report", str(res_path), "--format", "html", "--out", str(html_out))
            self.assertEqual(html_proc.returncode, 0)
            html_text = html_out.read_text()
            self.assertIn("<!DOCTYPE html>", html_text)
            self.assertIn("badge-PASS", html_text)

            csv_proc = run_cli("report", str(res_path), "--format", "csv")
            self.assertEqual(csv_proc.returncode, 0)
            self.assertIn("phase,duration_seconds,status", csv_proc.stdout)
            self.assertIn("archive,12.50,COMPLETED", csv_proc.stdout)


if __name__ == "__main__":
    unittest.main()
