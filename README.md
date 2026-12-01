# Soroban StateCycle

Archival and restoration regression testing for Soroban applications.

Soroban persistent state can leave the live ledger and require restoration. A
successful restore transaction alone does not establish that an application's
state and public behavior survived. StateCycle runs declared invariants against
both contract calls and independent raw ledger evidence, and refuses PASS when
required evidence is missing.

```text
live state → real Core archival → restoration → invariant verification
           → negative / retry verification → retained RPC, XDR and receipts
```

### Real Core archival vs. SDK unit-test mocks

StateCycle exists because unit-level SDK test environments (such as `env.ledger().set()`) manipulate synthetic TTL counters in memory. Such tests cannot validate:
1. **Consensus Archival Boundaries**: In-memory mocks do not execute Stellar Core's real eviction scanner or hot-archive bucket transitions.
2. **RPC Eviction Detection**: SDK mocks bypass `getLedgers` ledger-close metadata (`LedgerCloseMeta` v2) where actual `evicted_keys` are witnessed.
3. **Transaction-level Restore Receipts**: Mocks cannot assert real `RestoreFootprintOp` transaction envelope validation, footprint fee calculation, or transaction metadata receipts.

Testing exclusively against SDK mocks risks silent contract bricking on Mainnet if state transitions or restoration dependencies fail. StateCycle bridges this critical gap by executing the real node lifecycle against a genuine Stellar Core instance.

For Soroban contract developers and reviewers who need a repeatable test of
persistent-state continuity, the scenario supplies application calls, explicit
ledger keys and assertions; the engine handles the lifecycle and raw proof.

This is a **0.1.0-alpha local developer tool**, with a deliberately narrow profile.
[Stage 1](docs/stage1-flagship.md) passed on Blend V2, including five fresh-state
repetitions. [Stage 2](docs/stage2-reusability.md) passed on Blend and independent
Tansu using the same engine. Tansu's authenticated commit mutation X → Y survived
real archival/restoration, corroborated by raw state. These are bounded regression
proofs, not audits or complete coverage of either application.

## Run locally

Prerequisites: Python 3.12 or later, Stellar CLI **28.1.0**, Docker Engine with a
working daemon, and `curl`/`tar` for the optional CLI installer. Docker is a **mandatory
operational prerequisite** because StateCycle executes a genuine local Stellar Core
instance running protocol 28 with an accelerated archival test profile, rather than
mocking network behavior. The pinned Linux Quickstart image runs Core 29.0.0 with active
**protocol 28**. Allow several minutes and sufficient Docker memory/disk. See [versions
and setup](docs/reproducibility.md). No Python package dependencies are required.

From the checkout root, install the pinned Linux x86_64 CLI if needed:

```sh
bash scripts/install_stellar.sh .local/bin
export PATH="$PWD/.local/bin:$PATH"
```

Provision a new local network and both fixture dependencies, then run a campaign:

```sh
python3 scripts/setup_local.py
PYTHONPATH=src python3 -m archival_regression run \
  .local/statecycle/scenarios/tansu-project-commit.json \
  --output outputs/tansu-1
```

Use `.local/statecycle/scenarios/blend-config-admin.json` for Blend. Use a fresh
output directory for each run. Setup refuses existing containers/output directories;
use `--port`, `--container` and `--output` to coexist with another local network.
It changes only its new development network's archival settings through a real
consensus upgrade. Signing identities remain in ignored local files. Root
`scenarios/` files are the original fixture templates; setup supplies fresh addresses.

### Offline analysis & retained-proof CLI subcommands

Without Docker, you can run the offline verification, TTL auditing, dependency planning, and report export subcommands directly:

```sh
# Self-check retained Core/Blend archival proof artifacts
PYTHONPATH=src python3 -m archival_regression verify-retained docs/experiments/stage1/blend-pilot

# Audit TTL monotonicity and ledger-to-ledger deltas from a checkpoint file
PYTHONPATH=src python3 -m archival_regression ttl-audit examples/fixtures/archival_checkpoint_fixture.json

# Validate multi-contract archival dependency DAG and compute restoration order
PYTHONPATH=src python3 -m archival_regression plan-restore deps.json --format markdown

# Export campaign results or phase timings to HTML or CSV
PYTHONPATH=src python3 -m archival_regression report result.json --format html --out report.html

# Decode a base64 Stellar XDR TTLEntry and check remaining ledgers
PYTHONPATH=src python3 -m archival_regression inspect-ttl <base64-xdr> --current-ledger 450000

# Compare pre-archival vs post-restore checkpoint snapshots for state durability & TTL extension
PYTHONPATH=src python3 -m archival_regression diff-checkpoints before.json after.json

# Validate all scenario JSON files in a directory
PYTHONPATH=src python3 -m archival_regression validate-batch scenarios

# Run the complete single-command reviewer verification suite
./scripts/verify-all.sh
```

## Results and evidence

| Result | Meaning |
| --- | --- |
| PASS (exit 0) | All required observations and assertions passed for this campaign/profile. |
| FAIL (exit 1) | A tested assertion or required explicit-restoration policy was violated. |
| INCONCLUSIVE (exit 2) | Infrastructure, evidence or a completed lifecycle boundary is missing. |
| NOT TESTED | A behavior outside the executed scenario; no success or failure claim. |

The runner deliberately expects the missing-restore negative to exit 1 and requires
its exact reason. It then commits restoration, starts a separate recovery process,
retries restoration and verifies public/raw equality. A final
`campaign-result.json` reports the enclosing result; `checkpoint.json`,
`runner.json` and numbered evidence files preserve commands, RPC responses, ledger
numbers and transaction metadata. INCONCLUSIVE must never be treated as product FAIL.

[Scenario reference](docs/scenarios.md) documents hooks, keys, bindings and outputs.
Hooks execute trusted local commands: review a scenario before running it.

## Authoring scenarios for custom contracts

Third-party contracts can be onboarded into StateCycle without modifying engine code.
See the step-by-step [Scenario Authoring Guide](docs/SCENARIO_AUTHORING_GUIDE.md) and
use the fail-closed scaffolding utility to bootstrap a validated template:

```sh
python3 scripts/scaffold_scenario.py \
  --name my-token-contract \
  --bindings get_balance,get_admin \
  --has-mutation \
  --output scenarios/my-token-contract.json
```

## Verify the checkout

```sh
bash scripts/check.sh
python3 scripts/verify_evidence.py
python3 scripts/check_reproducibility.py
```

Evidence verification hashes the retained corpus and replays both Stage 2 campaigns
and all five Stage 1 records offline in disposable copies. It needs the pinned CLI
for XDR decoding, but no running node. [Evidence integrity](docs/evidence.md) explains
historical paths and manifests.

Hosted proof **passed on producer
`c19751db48702fe075b24da749a65a611ba3d1b6`**:
[fast checks](https://github.com/mxrtins04/soroban-statecycle/actions/runs/38807089360)
(57 tests, compilation, retained replay) and
[real Core integration](https://github.com/mxrtins04/soroban-statecycle/actions/runs/38807146800)
(actual Blend and mutable Tansu campaigns). [Durable hosted evidence](docs/hosted-proof.md)
retains application proof bytes, logs, provenance and an explicit diagnostic redaction in this repository.
The hardened producer
`615522022c7a8fdcc957b111fb13073cba47094d` also passed [68-test fast CI](https://github.com/mxrtins04/soroban-statecycle/actions/runs/38813239421)
and [both real Core campaigns](https://github.com/mxrtins04/soroban-statecycle/actions/runs/38813244977); its separate
[durable bundle and replay command](docs/hosted-proof.md#hardened-producer-validation)
are retained. Documentation-only commits do not change either producer attribution.

Fast CI runs on pushes and pull requests. Expensive Core integration runs **only
when manually dispatched**; a green fast check alone is not new live archival proof.
The hosted retention verifier is also runnable offline:

```sh
python3 scripts/verify_hosted_evidence.py
```

[Architecture](docs/architecture.md) explains the actual Core/RPC boundary and
checkpoint model. [Limitations and trust boundaries](docs/limitations.md) and
[contributing](CONTRIBUTING.md) describe supported use and substantive future work.

## Limits

Only the pinned local protocol-28 profile and declared persistent ContractData
keys/projection-equality assertions are supported. The accelerated development TTL
profile is not a production-network configuration. No target discovery, arbitrary
invariant inference, production deployment or universal restoration guarantee is
provided. Retry covers a committed restoration checkpoint across processes, not
an interrupted atomic transaction. The negative detects unavailable live state and
enforces explicit restoration; it does not claim Stellar automatic restore fails.

First-party code is [MIT licensed](LICENSE). Retained target artifacts and source
have their own licenses; see [third-party notices](THIRD_PARTY_NOTICES.md).
