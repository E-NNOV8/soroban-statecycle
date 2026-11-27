# Retained Core & Blend Archival Proof Verification

Run the single-command self-check against retained Stellar Core observations:

```bash
./scripts/verify-retained.sh
```

## What This Verifies
- Confirms all three retained evidence artifacts (`pilot-live-decoded.json`, `pilot-checkpoint.json`, `pilot-archived.json`) exist and contain a valid `archive_witness`.
- Verifies decoded raw contract instance storage matches public contract call observations (`get_config`, `get_admin`).
- Executes the full 100+ test regression suite covering TTL monotonicity, contract durability invariants, dry-run validation, multi-contract dependency graph cycle detection, topological restoration ordering, and CSV/HTML reporting.
