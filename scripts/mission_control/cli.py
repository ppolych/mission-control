import contextlib
import json
import os
from pathlib import Path
from .settings import VERSION, MAX_STATE_BYTES

READ_ONLY_COMMANDS = ('status', 'history', 'metrics', 'handoff', 'coverage', 'recovery',
                      'diagnose', 'evidence-audit', 'revision-diff', 'gate', 'brief')
STEP_COMMANDS = ('start', 'verify', 'block', 'assess', 'approve', 'deny', 'recovery', 'recover', 'red', 'test-first-note', 'prove')


def run_report(contract, state, args, root):
    """Print one report that never mutates mission state."""
    from .approvals import validate_approval_workspace
    from .next_action import next_action
    from .publication import report_text
    from .reports import goal_review_status
    command = args.command
    if command == 'gate':
        from .gate import gate_report
        code, report = gate_report(contract, state, args.commit, root, args.remote_sha)
        print(report_text(report))
        return code
    if command == 'brief':
        from .brief import brief
        text = brief(contract, state, args)
        if args.save:
            from .brief_file import print_unrecorded, save
            if args.role in ('skeptic', 'reviewer'):
                print_unrecorded(root, args.role, text, state)
            text = save(root, args.role, text)
        print(text)
        return 0
    if command == 'evidence-audit':
        from .quality import evidence_audit
        validate_approval_workspace(state)
        report = evidence_audit(contract, state)
    elif command == 'diagnose':
        from .quality import diagnose_report
        report = diagnose_report(contract, state)
        report['mission_directory'] = str(root.resolve())
        report['goal_review_status'] = goal_review_status(state)
        from .next_action import with_controller
        rows = {row['step']: row for row in report['steps']}
        found = next_action(contract, state, root, guidance_rows=rows)
        from .reports import agree_with_advice
        agree_with_advice(found, rows)
        report['next_action'] = with_controller(found, state, report['installation'], root)
    elif command == 'metrics':
        from .reports import metrics_report
        print(json.dumps(metrics_report(contract, state, root)))
        return 0
    elif command == 'handoff' or command == 'status' and args.compact:
        from .reports import handoff_report
        report = handoff_report(contract, state, root)
        if args.compact:
            from .compact_handoff import compact_handoff
            report = compact_handoff(report)
    elif command == 'status':
        found = next_action(contract, state, root)
        if state.get('controller', {}).get('version', VERSION) != VERSION:
            from .guidance import installation_identity
            from .next_action import with_controller
            found = with_controller(found, state, installation_identity(), root)
        # What an agent needs first comes first; the evidence and the journal can be long.
        report = dict({'next_action': found, 'goal_review_status': goal_review_status(state)}, **state)
        if contract.get('acceptance_panel', {}).get('lifecycle'):
            from .panel import evaluate
            report['panel'] = evaluate(contract, state)
    elif command == 'history':
        report = {'events': state.get('journal', [])}
    elif command == 'coverage':
        from .coverage import coverage_report
        validate_approval_workspace(state)
        report = coverage_report(contract, state, include_stale=args.compact)
        if args.compact:
            from .compact_handoff import compact_coverage
            report = compact_coverage(report)
    elif command == 'recovery':
        from .recovery import recovery_report
        from .transitions import find_step
        report = recovery_report(contract, state, find_step(contract, args.step))
    else:
        if not args.contract:
            raise ValueError('revision-diff requires proposed --contract')
        from .contract import read_draft, validate_known_fields
        from .revisions import printable_diff, revision_diff
        from .validation import validate
        proposed = read_draft(args.contract)
        validate(proposed)
        validate_known_fields(proposed, state.get('workspace'))
        report = printable_diff(revision_diff(contract, proposed))
    print(report_text(report))
    return 0


def run_transition(contract, state, args, root, path):
    """Apply one mutating command and return its exit code once committed."""
    from .approvals import exhaustion_reason, validate_approval_workspace
    from .budgets import step_budget_exhausted
    from .journal import commit_state
    from .next_action import print_hint
    from .publication import now
    from . import lifecycle_stop, transitions
    command = args.command
    if command == 'revise':
        from .revisions import publish_revision
        publish_revision(root, contract, state, args)
        return 0
    code = None
    if command == 'init':
        transitions.init_mission(contract, state, args, root)
    elif command == 'criterion-review':
        from .coverage import record_criterion_review
        validate_approval_workspace(state)
        record_criterion_review(contract, state, args)
    elif command == 'recover':
        from .recovery import reconcile_recovery
        reconcile_recovery(contract, state, transitions.find_step(contract, args.step), args)
    elif command in ('skeptic-record', 'review-record'):
        from .panel import receipt, record
        validate_approval_workspace(state)
        print(json.dumps(receipt(record(contract, state, args))))
    elif command == 'finding-record':
        from .findings import record_decision
        validate_approval_workspace(state)
        record_decision(contract, state, args)
    elif command == 'controller-adopt':
        from .controller_identity import adopt
        adopt(state, args)
    elif command == 'scope-note':
        from .scope_check import record_note
        record_note(contract, state, args)
    elif command == 'finish':
        code = lifecycle_stop.finish_mission(contract, state)
    elif command == 'goal-review':
        lifecycle_stop.record_goal_review(contract, state, args)
    elif command == 'stop':
        lifecycle_stop.stop_mission(state, args)
    elif command == 'resume':
        lifecycle_stop.resume_mission(contract, state, args, root)
    else:
        code = transitions.step_transition(contract, state, args, path)
    if code is not None:
        if command == 'start':
            print_hint(contract, state, root)
        return code
    if (command == 'verify' and not state.get('stop_reason')
            and any(entry.get('budget_exhausted') or entry.get('approval_denied') for entry in state['steps'].values())
            and step_budget_exhausted(contract, state)):
        state['stop_reason'] = exhaustion_reason(state)
    state['last_update'] = now()
    commit_state(path, state, contract, args)
    print_hint(contract, state, root, command)
    if command == 'finish':
        lifecycle_stop.print_goal_review_notice(state)
    if command == 'verify':
        if args.fast and state['steps'][args.step]['status'] == 'in_progress':
            print('Fast prerequisites passed. Run verify without --fast for full validation.')
            return 0
        from .discipline import print_outcome
        print_outcome(state['steps'][args.step])
        return int(state['steps'][args.step]['status'] != 'completed')
    if command == 'goal-review':
        lifecycle_stop.print_unconfirmed(state)
        return int(args.verdict == 'fail')
    if command == 'deny':
        return 1
    if command == 'prove':
        proof = state['steps'][args.step]['base_proof']
        print(json.dumps({'step': args.step, 'result': proof['result'], 'reason': proof['reason']}))
        return int(proof['result'] != 'red_against_base')
    if command == 'criterion-review':
        return int(args.verdict == 'unmet')
    if command == 'recover':
        return int(args.resolution in ('partial', 'unknown'))
    return 0


def run_mission_command(args, root):
    from .contract import read_draft, validate_known_fields
    from .publication import digest
    from .storage import persistent_lock, require_regular_lock_entry
    from .store import read_bounded
    from .validation import validate, validate_state
    command = args.command
    if command == 'init':
        if args.contract and not os.path.lexists(root):
            from .transitions import preflight_init
            proposed = read_draft(args.contract)
            validate(proposed)
            validate_known_fields(proposed, args.workspace)
            from .discipline import require_decided
            require_decided(proposed)
            preflight_init(proposed, args, root)
        root.mkdir(parents=True, exist_ok=True)
    elif not root.is_dir():
        raise ValueError('mission directory does not exist: ' + str(root) + '; to start a mission, read the skill\'s '
                         'templates/contract.json and references/mission-guide.md, write ' + str(root / 'draft-contract.json')
                         + ', then validate and init')
    # Checkpoints are replaced atomically, so reports need no lock and stay usable during verify.
    if command in READ_ONLY_COMMANDS:
        require_regular_lock_entry(root / '.lock')
    guard = contextlib.nullcontext() if command in READ_ONLY_COMMANDS else persistent_lock(root / '.lock')
    with guard:
        if command == 'init' and args.contract:
            contract = read_draft(args.contract)
        else:
            contract = json.loads(read_bounded(root / 'contract.json', MAX_STATE_BYTES)[0].decode('utf-8-sig'))
        validate(contract)
        if command == 'init':
            from .discipline import require_decided
            require_decided(contract)
            if args.contract:
                validate_known_fields(contract, args.workspace)
            elif 'request' in contract:
                from .request_text import validate_draft
                validate_draft(contract, Path(args.workspace or Path.cwd()).resolve())
        path = root / 'state/progress.json'
        if command == 'init' and os.path.lexists(path):
            raise ValueError('already initialized or checkpoint entry requires recovery')
        if command != 'init' and not path.exists():
            raise ValueError('initialize mission first: init --mission ' + str(root) + ' --workspace PATH')
        if path.exists():
            state = json.loads(read_bounded(path, MAX_STATE_BYTES)[0].decode('utf-8-sig'))
        else:
            state = {'steps': {}, 'attempts': 0, 'stop_reason': None}
        validate_state(state, contract)
        if command != 'init' and state.get('contract_hash') != digest(contract):
            raise ValueError('contract changed; create a new mission revision')
        if command in STEP_COMMANDS and not args.step:
            raise ValueError('--step required')
        if command in READ_ONLY_COMMANDS:
            return run_report(contract, state, args, root)
        if command not in ('init', 'controller-adopt'):
            from .controller_identity import require_unchanged
            require_unchanged(state)
        args.host_metadata = None
        if args.provenance:
            from .provenance import read_metadata
            if contract['schema_version'] != 3:
                raise ValueError('--provenance requires schema 3')
            args.host_metadata = read_metadata(args.provenance, command)
        return run_transition(contract, state, args, root, path)


def main(argv):
    if argv == ['--version'] or (len(argv) == 2 and argv[0] in ('checks', 'repeat') and argv[1] == '--version'):
        print('Mission Control ' + VERSION)
        return 0
    from .cli_parser import build_parser, reject_misplaced_flags
    try:
        timeout = float(os.environ.get('VERIFY_TIMEOUT', '60'))
    except ValueError:
        timeout = 0
    if not 0 < timeout < float('inf'):
        raise ValueError('VERIFY_TIMEOUT must be finite and positive')
    if argv and argv[0] == 'checks':
        from .checks import verify
        if len(argv) > 1 and argv[1] == '--single':
            return verify(argv[2:])
        return verify(argv[1:], split=True)
    from .cli_aux import run_helper, run_repeat
    if argv and argv[0] == 'repeat':
        return run_repeat(argv[1:])
    if '-h' in argv or '--help' in argv:
        from .cli_help import requested
        print(requested(argv))
        return 0
    args = build_parser().parse_args(argv)
    reject_misplaced_flags(args)
    root = Path(args.mission)
    code = run_helper(args, root)
    if code is not None:
        return code
    if args.command == 'gate' and not (root / 'state/progress.json').exists():
        from .gate import no_mission_report
        from .publication import report_text
        print(report_text(no_mission_report()))
        return 1
    return run_mission_command(args, root)
