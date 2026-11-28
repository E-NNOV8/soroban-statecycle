# Soroban StateCycle — Verification Summary

## Reproducible Verification

Verify the retained Core/Blend archival proof and full 100-test regression suite in one command:

```bash
./scripts/verify-retained.sh
```

## Capabilities Verified on `HEAD`
- Retained Stellar Core and Blend archival evidence self-check (`verify_retained_evidence_bundle`).
- TTL monotonicity validation, contract data durability invariant checks, dry-run schema validation, multi-contract archival dependency graph cycle detection, and deterministic topological restoration ordering (`compute_restoration_order`, `export_restoration_plan`).
- CSV phase-timing exports and HTML archival campaign reports.

## Scope & Honest Limitations
- Live network eviction campaigns require a local Stellar Core backend and Stellar CLI; when absent, the campaign runner exits cleanly as `INCONCLUSIVE` rather than silently passing.
