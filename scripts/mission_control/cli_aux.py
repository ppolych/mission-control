"""CLI commands that do not operate on an initialized mission checkpoint."""
import hashlib
import json
import os
from pathlib import Path

REPEAT_LOCK_WAIT_SECONDS = 10


def run_repeat(arguments):
    from .storage import atomic, persistent_lock
    if not arguments:
        raise ValueError('repeat requires a subcommand')
    command, *args = arguments
    path = Path(os.environ.get('NO_PROGRESS_STATE', '.mission/state/call_hashes.txt'))
    threshold = int(os.environ.get('NO_PROGRESS_THRESHOLD', '2'))
    if threshold < 1:
        raise ValueError('threshold must be positive')
    def load():
        rows = json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else []
        if not isinstance(rows, list):
            raise ValueError('invalid repeat history')
        return rows
    if command == 'history':
        print(json.dumps(load(), indent=2))
        return 0
    if command not in ('record', 'check', 'reset') or (command != 'reset' and not args):
        raise ValueError('expected record/check tool args')
    key = hashlib.sha256(json.dumps(args).encode()).hexdigest()
    if command == 'check':
        return int(load().count(key) >= threshold)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Parallel tool calls record together, so wait briefly instead of losing an entry.
    with persistent_lock(path.with_name(path.name + '.lock'), wait=REPEAT_LOCK_WAIT_SECONDS):
        if command == 'reset':
            atomic(path, [])
            return 0
        rows = load()
        rows.append(key)
        atomic(path, rows)
    return int(rows.count(key) >= threshold)


def keep_unknown_as_comments(values, known):
    """A legacy field without a meaning stays readable, under the name new contracts allow for comments."""
    for key in [key for key in values if key not in known and not key.startswith('_')]:
        values.setdefault('_' + key, values[key])
        del values[key]


def run_migrate(args, root):
    from .contract import CONTRACT_FIELDS, SCHEMA_3_FIELDS, STEP_FIELDS
    from .publication import publish_migration
    from .validation import validate
    if not args.destination:
        raise ValueError('migration requires separate --destination')
    destination = Path(args.destination)
    if os.path.lexists(destination):
        raise ValueError('destination already exists')
    contract = json.loads((root / 'contract.json').read_text(encoding='utf-8-sig'))
    if not isinstance(contract, dict):
        raise ValueError('legacy contract must be object')
    if contract.get('schema_version') is not None:
        raise ValueError('migration accepts unversioned legacy contracts only')
    if 'features' in contract and 'steps' in contract:
        raise ValueError('ambiguous legacy step collections')
    legacy_steps = contract.get('features', contract.get('steps'))
    if not isinstance(legacy_steps, list) or not all(isinstance(step, dict) for step in legacy_steps):
        raise ValueError('invalid legacy steps')
    backups = {}
    for source in (root / 'contract.json', root / 'state/progress.json'):
        if source.exists():
            backups[source.name] = json.loads(source.read_text(encoding='utf-8-sig'))
    for step in legacy_steps:
        if 'verify' in step and 'steps' in step:
            raise ValueError('ambiguous legacy criteria')
        checks = step.get('verify', step.get('steps'))
        if not isinstance(checks, list) or not checks or not all(isinstance(item, str) and item.strip() for item in checks):
            raise ValueError('legacy criteria must be a nonempty string array')
        step['verify'] = [{'manual': item} for item in checks]
        step.pop('steps', None)
        step['legacy_passes'] = step.pop('passes', False)
        keep_unknown_as_comments(step, STEP_FIELDS - SCHEMA_3_FIELDS)
    contract.pop('_usage', None)
    contract['steps'] = contract.pop('features', contract.get('steps'))
    contract['schema_version'] = 2
    keep_unknown_as_comments(contract, CONTRACT_FIELDS - SCHEMA_3_FIELDS)
    validate(contract)
    publish_migration(destination, contract, backups)
    return 0


def require_startable(contract, root, workspace):
    """init would refuse the draft after the review, and the review would be spent."""
    from .discipline import require_decided
    from .transitions import require_mission_outside_outputs
    require_decided(contract)
    require_mission_outside_outputs(contract, workspace.resolve(), root)


def print_undecided(contract, root):
    """The templates themselves are valid, so this is a note; init refuses."""
    import sys
    try:
        require_startable(contract, root, Path.cwd())
    except ValueError as error:
        print('init will refuse this draft: ' + str(error), file=sys.stderr)


def run_contract_brief(args, root):
    """The draft is reviewed before init, so this brief needs no checkpoint."""
    from .contract import read_draft
    from .draft_problems import require_valid
    from .request_text import refuse_second_review, review_brief
    contract = read_draft(args.contract or root / 'contract.json')
    require_valid(contract, Path(args.workspace or Path.cwd()))
    require_startable(contract, root, Path(args.workspace or Path.cwd()))
    text = review_brief(contract, Path(args.workspace or Path.cwd()).resolve())
    refuse_second_review(root, contract, args.contract or root / 'contract.json', args.workspace)
    if args.save:
        import sys
        from .brief_file import save
        from .request_text import asked_before
        print(asked_before(root, contract, args.contract or root / 'contract.json', args.workspace), end='', file=sys.stderr)
        text = save(root, args.role, text)
    print(text)
    return 0


def run_helper(args, root):
    """Run a command needing no mission checkpoint; None means not a helper."""
    command = args.command
    if command == 'lesson-audit':
        from .quality import lesson_audit
        from .settings import MAX_SMALL_FILE_BYTES
        from .store import read_bounded
        if not args.record:
            raise ValueError('--record required')
        record = json.loads(read_bounded(Path(args.record), MAX_SMALL_FILE_BYTES)[0].decode('utf-8-sig'))
        print(json.dumps(lesson_audit(record, args.as_of), indent=2))
        return 0
    if command in ('analysis-key', 'cache-save', 'cache-check'):
        from .cache import analysis_cache
        report, code = analysis_cache(args)
        print(json.dumps(report, indent=2))
        return code
    if command == 'lessons-search':
        from .lessons import lessons_search
        lessons_root = Path(args.lessons_root) if args.lessons_root else root
        print(json.dumps(lessons_search(lessons_root, args.query, args.limit, args.offset, args.diverse)))
        return 0
    if command in ('store-read', 'store-publish'):
        from .store import publish_store, store_snapshot
        if not args.store:
            raise ValueError('--store required')
        if command == 'store-read':
            report = store_snapshot(Path(args.store))[0]
        else:
            if not args.content or not args.base_hash:
                raise ValueError('--content and --base-hash required')
            report = publish_store(Path(args.store), Path(args.content), args.base_hash)
        print(json.dumps(report))
        return 0
    if command.startswith('service-'):
        from .services import service_operation
        if not args.health_file or not args.service:
            raise ValueError('--health-file and --service required')
        if args.http_status is not None:
            if args.outcome or not 100 <= args.http_status <= 599:
                raise ValueError('use a valid HTTP status or outcome, not both')
            status = args.http_status
            args.outcome = ('success' if 200 <= status < 300
                            else 'transient' if status == 429 or status >= 500 else 'terminal')
        report = service_operation(Path(args.health_file), args.service, command[8:], args.outcome, args.retry_after)
        print(json.dumps(report))
        return int(command == 'service-probe' and not report['allowed'])
    if command == 'impact':
        from .impact import impact_report
        if not args.source_root:
            raise ValueError('--source-root required')
        print(json.dumps(impact_report(Path(args.source_root), args.symbol), indent=2))
        return 0
    if command == 'migrate':
        return run_migrate(args, root)
    if command == 'brief' and args.role == 'contract':
        return run_contract_brief(args, root)
    if command == 'validate':
        from .contract import read_draft
        import sys
        from .draft_problems import draft_notes, require_valid
        from .validation import advisory_diagnostics
        contract = read_draft(args.contract or root / 'contract.json')
        require_valid(contract, Path.cwd())
        print_undecided(contract, root)
        print(draft_notes(contract), end='', file=sys.stderr)
        from .request_text import print_draft_notes
        print_draft_notes(contract, args.contract or root / 'contract.json', root)
        if getattr(args, 'advisory', False):
            warnings = advisory_diagnostics(contract)
            print(json.dumps({'advisory_warnings': warnings}, indent=2))
        return 0
    return None
