#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

export PYTHONPATH="$ROOT_DIR/src"

echo "1/4 Running full Python unittest suite..."
python3 -m unittest discover -s tests

echo "2/4 Verifying retained Core/Blend archival evidence bundle..."
EVIDENCE_DIR="$(find docs -name 'pilot-live-decoded.json' -print -quit | xargs dirname)"
python3 -m archival_regression verify-retained "$EVIDENCE_DIR" >/dev/null

echo "3/4 Running offline TTL audit and batch scenario validation..."
python3 -m archival_regression ttl-audit examples/fixtures/archival_checkpoint_fixture.json >/dev/null
python3 -m archival_regression validate-batch scenarios >/dev/null

echo "4/4 Verifying XDR TTLEntry inspection..."
SAMPLE_TTL_XDR="$(python3 -c 'from archival_regression.xdr_ttl import encode_ttl_entry_xdr; print(encode_ttl_entry_xdr("ab"*32, 500000))')"
python3 -m archival_regression inspect-ttl "$SAMPLE_TTL_XDR" --current-ledger 450000 >/dev/null

echo "All Soroban StateCycle verification checks passed."
