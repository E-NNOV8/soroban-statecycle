# Soroban StateCycle — Verification Summary

## Reproducible Verification

Verify the retained Core/Blend archival proof, offline XDR/TTL tools, batch scenario validation, and full 108-test regression suite in one command:

```bash
./scripts/verify-all.sh
```

*(Or `./scripts/verify-retained.sh` for the standalone retained Core proof check.)*

## Capabilities Verified on `HEAD`
- Retained Stellar Core and Blend archival evidence self-check (`python3 -m archival_regression verify-retained`).
- Pure-Python Stellar XDR `TTLEntry` / `LedgerEntryData::TTL` base64 decoder (`inspect-ttl`), pre-archival vs. post-restore checkpoint durability diffing (`diff-checkpoints`), and batch scenario validation (`validate-batch`).
- TTL monotonicity auditing (`ttl-audit`), multi-contract archival dependency DAG cycle detection and topological restoration planning (`plan-restore`), and HTML/CSV/JSON reporting (`report`).

## Scope & Honest Limitations
- Live network eviction campaigns require a local Stellar Core backend and Stellar CLI; when absent, the campaign runner exits cleanly as `INCONCLUSIVE` rather than silently passing.
