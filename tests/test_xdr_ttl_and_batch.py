"""Unit and E2E CLI tests for XDR TTLEntry inspection, checkpoint diffing, and batch scenario validation."""
import base64
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from archival_regression.xdr_ttl import decode_ttl_entry_xdr, diff_checkpoints, encode_ttl_entry_xdr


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


class TestXdrTtlAndBatchCLI(unittest.TestCase):
    def test_inspect_ttl_cli_live_and_expired_xdr(self):
        key_hex = "ab" * 32
        b64 = encode_ttl_entry_xdr(key_hex, 500_000)

        live = run_cli("inspect-ttl", b64, "--current-ledger", "450000")
        self.assertEqual(live.returncode, 0, live.stdout)
        data = json.loads(live.stdout)
        self.assertEqual(data["encoding"], "TTLEntry")
        self.assertEqual(data["key_hash"], key_hex)
        self.assertEqual(data["remaining_ledgers"], 50_000)
        self.assertFalse(data["expired"])

        expired = run_cli("inspect-ttl", b64, "--current-ledger", "500005")
        self.assertEqual(expired.returncode, 1, expired.stdout)
        exp_data = json.loads(expired.stdout)
        self.assertTrue(exp_data["expired"])
        self.assertEqual(exp_data["remaining_ledgers"], -5)

        # LedgerEntryData::TTL (discriminant 8 + 32-byte key + uint32 live_until)
        led_raw = struct.pack(">I", 8) + bytes.fromhex(key_hex) + struct.pack(">I", 600_000)
        led_b64 = base64.b64encode(led_raw).decode("ascii")
        decoded = decode_ttl_entry_xdr(led_b64, current_ledger=550_000)
        self.assertEqual(decoded["encoding"], "LedgerEntryData::TTL")
        self.assertEqual(decoded["remaining_ledgers"], 50_000)

    def test_diff_checkpoints_cli_pass_and_state_corruption_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            before_p = Path(tmp) / "before.json"
            after_ok = Path(tmp) / "after_ok.json"
            after_bad = Path(tmp) / "after_bad.json"

            before_p.write_text(json.dumps({
                "live_until_ledger": 105000,
                "state": {"Admin": "GADMIN1", "Config": {"fee_bps": 100}},
            }))
            after_ok.write_text(json.dumps({
                "live_until_ledger": 205000,
                "state": {"Admin": "GADMIN1", "Config": {"fee_bps": 100}},
            }))
            after_bad.write_text(json.dumps({
                "live_until_ledger": 205000,
                "state": {"Admin": "GATTACKER", "Config": {"fee_bps": 100}},
            }))

            ok_proc = run_cli("diff-checkpoints", str(before_p), str(after_ok))
            self.assertEqual(ok_proc.returncode, 0, ok_proc.stdout)
            ok_data = json.loads(ok_proc.stdout)
            self.assertEqual(ok_data["status"], "PASS")
            self.assertEqual(ok_data["ttl_delta"], 100000)

            bad_proc = run_cli("diff-checkpoints", str(before_p), str(after_bad))
            self.assertEqual(bad_proc.returncode, 1, bad_proc.stdout)
            bad_data = json.loads(bad_proc.stdout)
            self.assertEqual(bad_data["status"], "FAIL")
            self.assertFalse(bad_data["state_durable"])

    def test_validate_batch_cli_on_repo_scenarios_and_invalid_dir(self):
        proc = run_cli("validate-batch", str(REPO_ROOT / "scenarios"))
        self.assertEqual(proc.returncode, 0, proc.stdout)
        summary = json.loads(proc.stdout)
        self.assertEqual(summary["status"], "PASS")
        self.assertGreaterEqual(summary["valid"], 2)

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "broken.json").write_text(json.dumps({"protocol": 0}))
            bad = run_cli("validate-batch", tmp)
            self.assertEqual(bad.returncode, 1, bad.stdout)
            bad_sum = json.loads(bad.stdout)
            self.assertEqual(bad_sum["invalid"], 1)


if __name__ == "__main__":
    unittest.main()
