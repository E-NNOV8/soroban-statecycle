"""Soroban StateCycle CLI: run archival campaigns, verify retained proofs, audit TTL deltas, plan multi-contract restoration, and export reports."""
import argparse
import json
from pathlib import Path
import secrets
import subprocess
import sys

from .campaign import (
    Inconclusive,
    compute_ttl_delta_summary,
    export_html_report,
    export_phase_timings_csv,
    verify_retained_evidence_bundle,
)
from .scenario import (
    export_restoration_plan,
    fresh,
    load_scenario,
    validate_ttl_monotonicity,
    verify_archival_dependency_graph,
)
from .xdr_ttl import decode_ttl_entry_xdr, diff_checkpoints


def _cmd_run(args):
    config = load_scenario(args.scenario)
    if args.validate_only:
        payload = {
            'result': 'VALID',
            'scenario': str(args.scenario),
            'protocol': config['protocol'],
            'entries': list(config['entries']),
        }
        if getattr(args, 'summary', False):
            payload['phases'] = ['archive', 'negative', 'restore-checkpoint', 'resume-retry', 'verify']
            payload['bindings_count'] = len(config.get('bindings', {}))
        print(json.dumps(payload))
        return 0
    if not args.output:
        raise Inconclusive('campaign execution requires --output directory')
    config = fresh(config, secrets.token_hex(32))
    if args.output.exists():
        raise Inconclusive('refusing existing campaign output')
    resolved = args.output.with_name(args.output.name + '.scenario.json')
    resolved.parent.mkdir(parents=True, exist_ok=True)
    with resolved.open('x') as f:
        json.dump(config, f, indent=2)
    records = []
    for label, phase, expected in [
        ('archive', 'archive', 2),
        ('negative', 'verify', 1),
        ('restore-checkpoint', 'restore', 2),
        ('resume-retry', 'recover', 0),
        ('verify', 'verify', 0),
    ]:
        argv = ['python3', '-m', 'archival_regression.campaign', '--config', str(resolved), '--output', str(args.output), '--phase', phase]
        process = subprocess.run(argv, capture_output=True, text=True)
        records.append({
            'phase': label,
            'argv': argv,
            'exit_code': process.returncode,
            'stdout': process.stdout,
            'stderr': process.stderr,
        })
        (args.output / 'runner.json').write_text(json.dumps(records, indent=2) + '\n')
        print(label, process.stdout.strip(), flush=True)
        if process.returncode != expected:
            return process.returncode or 2
        state = json.loads((args.output / 'checkpoint.json').read_text())
        if phase == 'archive' and state.get('phase') != 'archived':
            return 2
        if label == 'negative' and json.loads(process.stdout)['reason'] != 'required explicit restoration omitted':
            return 2
        if label == 'restore-checkpoint' and state.get('phase') != 'restored-checkpoint':
            return 2
    result_doc = {
        'result': 'PASS',
        'control': 'PASS',
        'positive': 'PASS',
        'negative': 'PASS (required explicit restore omitted; exit 1)',
        'retry': 'PASS (separate process after committed restore)',
        'raw_verification': 'PASS',
    }
    (args.output / 'campaign-result.json').write_text(json.dumps(result_doc, indent=2) + '\n')
    return 0


def _cmd_verify_retained(args):
    summary = verify_retained_evidence_bundle(args.evidence_dir)
    print(json.dumps(summary, indent=2))
    return 0


def _cmd_ttl_audit(args):
    raw = json.loads(args.checkpoints.read_text())
    checkpoints = raw.get('checkpoints', []) if isinstance(raw, dict) else raw
    if not isinstance(checkpoints, list):
        raise Inconclusive('checkpoints input must be a JSON array or an object containing a "checkpoints" list')
    monotonic_ok, monotonic_error = validate_ttl_monotonicity(checkpoints)
    deltas = compute_ttl_delta_summary(checkpoints)
    report = {
        'status': 'PASS' if monotonic_ok else 'FAIL',
        'monotonic_ttl': monotonic_ok,
        'error': monotonic_error,
        'checkpoint_count': len(checkpoints),
        'deltas': deltas,
    }
    print(json.dumps(report, indent=2))
    return 0 if monotonic_ok else 1


def _cmd_plan_restore(args):
    raw = json.loads(args.graph.read_text())
    graph = raw.get('dependencies', raw) if isinstance(raw, dict) else raw
    ok, err = verify_archival_dependency_graph(graph)
    if not ok:
        raise Inconclusive(err)
    plan = export_restoration_plan(graph)
    if args.format == 'markdown':
        lines = ['# Multi-Contract Archival Restoration Plan', '', f'- **Total Contracts**: {plan["total_contracts"]}', '']
        for idx, contract in enumerate(plan['restoration_order'], start=1):
            deps = plan['dependencies'].get(contract, [])
            dep_str = ', '.join(deps) if deps else 'none'
            lines.append(f'{idx}. `{contract}` (depends on: {dep_str})')
        print('\n'.join(lines))
    else:
        print(json.dumps(plan, indent=2))
    return 0


def _cmd_report(args):
    data = json.loads(args.input.read_text())
    if args.format == 'html':
        output = export_html_report(data)
    elif args.format == 'csv':
        timings = data.get('timings', data) if isinstance(data, dict) else {}
        output = export_phase_timings_csv(timings)
    else:
        output = json.dumps(data, indent=2) + '\n'
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(output)
    else:
        sys.stdout.write(output)
    return 0


def _cmd_inspect_ttl(args):
    decoded = decode_ttl_entry_xdr(args.xdr_base64, current_ledger=args.current_ledger)
    print(json.dumps(decoded, indent=2))
    return 1 if decoded.get('expired') else 0


def _cmd_diff_checkpoints(args):
    before = json.loads(args.before.read_text())
    after = json.loads(args.after.read_text())
    result = diff_checkpoints(before, after)
    print(json.dumps(result, indent=2))
    return 0 if result['status'] == 'PASS' else 1


def _cmd_validate_batch(args):
    root = args.scenarios_dir
    if not root.is_dir():
        raise Inconclusive(f'scenarios directory does not exist: {root}')
    files = sorted(root.glob('*.json'))
    if not files:
        raise Inconclusive(f'no scenario JSON files found in {root}')
    results = []
    passed = 0
    for f in files:
        try:
            cfg = load_scenario(f)
            results.append({
                'file': f.name,
                'status': 'VALID',
                'protocol': cfg['protocol'],
                'entries': len(cfg['entries']),
            })
            passed += 1
        except (Inconclusive, OSError, ValueError, KeyError, TypeError) as exc:
            results.append({'file': f.name, 'status': 'INVALID', 'error': str(exc)})
    summary = {
        'status': 'PASS' if passed == len(files) else 'FAIL',
        'total': len(files),
        'valid': passed,
        'invalid': len(files) - passed,
        'scenarios': results,
    }
    print(json.dumps(summary, indent=2))
    return 0 if passed == len(files) else 1


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python3 -m archival_regression', description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)

    run_p = sub.add_parser('run', help='Execute or validate an archival lifecycle campaign')
    run_p.add_argument('scenario', type=Path)
    run_p.add_argument('--output', type=Path, required=False)
    run_p.add_argument('--validate-only', action='store_true', help='Validate scenario syntax and schema without executing lifecycle')
    run_p.add_argument('--summary', action='store_true', help='Emit formatted JSON summary report of campaign configuration and execution phases')

    vr_p = sub.add_parser('verify-retained', help='Self-check retained Core/Blend archival proof artifacts on disk')
    vr_p.add_argument('evidence_dir', type=Path, help='Directory containing pilot-live-decoded.json, pilot-checkpoint.json, and pilot-archived.json')

    ttl_p = sub.add_parser('ttl-audit', help='Audit TTL monotonicity and ledger-to-ledger TTL deltas across checkpoints')
    ttl_p.add_argument('checkpoints', type=Path, help='Path to checkpoint fixture JSON')

    plan_p = sub.add_parser('plan-restore', help='Validate multi-contract archival dependency DAG and compute restoration order')
    plan_p.add_argument('graph', type=Path, help='Path to dependency graph JSON')
    plan_p.add_argument('--format', choices=['json', 'markdown'], default='json', help='Output format')

    rep_p = sub.add_parser('report', help='Export campaign results or phase timings as HTML, CSV, or JSON')
    rep_p.add_argument('input', type=Path, help='Path to campaign result or timings JSON')
    rep_p.add_argument('--format', choices=['html', 'csv', 'json'], default='html', help='Report format')
    rep_p.add_argument('--out', type=Path, required=False, help='Optional output file path')

    ttl_xdr_p = sub.add_parser('inspect-ttl', help='Decode base64 Stellar XDR TTLEntry and check expiration against current ledger')
    ttl_xdr_p.add_argument('xdr_base64', type=str, help='Base64-encoded XDR TTLEntry or LedgerEntryData::TTL')
    ttl_xdr_p.add_argument('--current-ledger', type=int, required=False, help='Current ledger sequence to compute remaining TTL')

    diff_p = sub.add_parser('diff-checkpoints', help='Compare pre-archival and post-restore checkpoint JSONs for state durability and TTL extension')
    diff_p.add_argument('before', type=Path, help='Pre-archival checkpoint JSON')
    diff_p.add_argument('after', type=Path, help='Post-restore checkpoint JSON')

    batch_p = sub.add_parser('validate-batch', help='Validate all scenario JSON files in a directory')
    batch_p.add_argument('scenarios_dir', type=Path, help='Directory containing scenario *.json files')

    args = parser.parse_args(argv)
    try:
        if args.action == 'run':
            return _cmd_run(args)
        if args.action == 'verify-retained':
            return _cmd_verify_retained(args)
        if args.action == 'ttl-audit':
            return _cmd_ttl_audit(args)
        if args.action == 'plan-restore':
            return _cmd_plan_restore(args)
        if args.action == 'report':
            return _cmd_report(args)
        if args.action == 'inspect-ttl':
            return _cmd_inspect_ttl(args)
        if args.action == 'diff-checkpoints':
            return _cmd_diff_checkpoints(args)
        if args.action == 'validate-batch':
            return _cmd_validate_batch(args)
        raise Inconclusive(f'unsupported action: {args.action}')
    except (Inconclusive, OSError, ValueError, KeyError, TypeError) as e:
        print(json.dumps({'result': 'INCONCLUSIVE', 'reason': str(e)}))
        return 2


if __name__ == '__main__':
    sys.exit(main())
