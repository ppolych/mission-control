"""Optional strict discipline: stronger step outcomes for contracts that declare it."""
import shlex

MANUAL_LABEL = 'manual_evidence_only: agent assessment, not automated verification'
EXEMPT_KINDS = ('docs', 'config', 'exploratory', 'low_impact', 'not_reproducible', 'not_applicable')
AUTOMATED_KINDS = {'behavior', 'integration'}
TRIVIAL_EXECUTABLES = {'true', ':', '/bin/true', '/usr/bin/true'}
TRIVIAL_SCRIPTS = {'true', ':', 'exit 0'}
STRICT_STEP_FIELDS = {'test_first', 'test_first_exempt', 'manual_only'}
SHELLS = {'sh', 'bash', 'zsh', 'dash', '/bin/sh', '/bin/bash', '/bin/zsh', '/bin/dash'}


def is_strict(contract):
    return contract.get('schema_version') == 3 and contract.get('discipline') == 'strict'


def is_trivial_check(check):
    """A finite list of always-true commands; passing it says nothing about check quality."""
    kind, *args = check
    if kind == 'exec':
        return args[0].strip() in TRIVIAL_SCRIPTS
    if kind == 'test':
        return len(args) == 1
    if kind != 'exit0':
        return False
    if len(args) == 1:
        return args[0] in TRIVIAL_EXECUTABLES
    return len(args) == 3 and args[0] in SHELLS and args[1] == '-c' and args[2].strip() in TRIVIAL_SCRIPTS


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def has_outside_effect(step):
    effects = step['effects']
    return bool(effects['external_actions']) or effects['network'] != 'none' or not effects['reversible']


def check_command_text(check):
    kind, *args = check
    if kind == 'exec':
        return ' '.join(args[0].split())
    return shlex.join(args) if kind == 'exit0' else None


def validate_checks_repeat_no_external_action(step):
    """Checks rerun on every verify, so one must not repeat the action. Exact text only: a heuristic."""
    if not has_outside_effect(step):
        return
    declared = {' '.join(action.split()) for action in step['effects']['external_actions']}
    declared |= {shlex.join(command) for command in step.get('commands', [])}
    for check in step['verify']:
        if isinstance(check, list) and check_command_text(check) in declared:
            raise ValueError(step['id'] + ': check repeats an external action and would rerun on every verify: '
                             + check_command_text(check) + '; check the result with a read-only command')


def validate_draft_fields(contract, workspace=None):
    """Field values only new drafts must meet; frozen contracts are not rechecked."""
    if 'discipline' in contract and contract['schema_version'] != 3:
        raise ValueError('discipline requires schema_version 3')
    if 'discipline' in contract and contract['discipline'] != 'strict':
        raise ValueError('discipline must be "strict" when present')
    if 'discipline' not in contract:
        if 'workspace_isolation' in contract:
            raise ValueError('workspace_isolation requires discipline: strict')
        for step in contract['steps']:
            found = STRICT_STEP_FIELDS & set(step)
            if found:
                raise ValueError(step['id'] + ': ' + ', '.join(sorted(found)) + ' requires discipline: strict')
    elif is_strict(contract):
        for step in contract['steps']:
            validate_checks_repeat_no_external_action(step)
            validate_programs_and_watch(step, workspace)
            validate_grep_checks(step, workspace)
            validate_counted_runner(step)


def validate_programs_and_watch(step, workspace=None):
    """Catch at drafting what verify would only find later, when the contract is frozen. A heuristic."""
    import shutil
    from pathlib import Path
    commands = [check[1:] for check in step['verify'] if isinstance(check, list) and check[0] == 'exit0' and len(check) > 1]
    if step.get('test_first', {}).get('command'):
        commands.append(step['test_first']['command'])
    for command in commands:
        program = command[0]
        if '/' not in program and shutil.which(program) is None:
            raise ValueError(step['id'] + ": check program '" + program + "' is not on PATH; checks run argv exactly, "
                             'for example ["exit0", "go", "test", "./..."], and a program a step creates needs a path such as ./bin/tool')
    for name in step.get('watch', []):
        if name.endswith('/') or (Path(workspace or '.') / name).is_dir():
            raise ValueError(step['id'] + ': watch takes files, not directories: ' + name + '; list the files, or leave watch empty')


def validate_grep_checks(step, workspace=None):
    """grep exits 2 for a bad pattern or a directory, so such a check fails on every attempt until the mission stops."""
    import os
    from pathlib import Path
    from .processes import supervised_process
    for check in step['verify']:
        if not isinstance(check, list) or check[0] not in ('grep', 'not_grep'):
            continue
        pattern, name = check[1:]
        if (Path(workspace or '.') / name).is_dir():
            raise ValueError(step['id'] + ': ' + check[0] + ' reads one file, and ' + name + ' is a directory; add one check per file, '
                             'or use ["exit0", "grep", "-r", ...]')
        if supervised_process(['grep', '-q', '--', pattern, os.devnull], None, True, 10).returncode > 1:
            raise ValueError(step['id'] + ': grep cannot read the pattern of ' + check[0] + ': ' + repr(pattern)
                             + '; escape special characters, for example \\[ for a bracket')


PLACEHOLDER_PREFIX = 'Replace with'


def validate_decided(contract):
    """A draft still holding template text is not decided yet; the agent fills it before init."""
    texts = [('mission', contract['mission'])]
    texts += [('request.text', (contract.get('request') or {}).get('text')),
              ('acceptance_panel.mode', (contract.get('acceptance_panel') or {}).get('mode'))]
    texts += [('request.background', text) for text in (contract.get('request') or {}).get('background', [])]
    texts += [(step['id'] + '.description', step.get('description', '')) for step in contract['steps']]
    texts += [(item.get('id', '?') + '.description', item.get('description', '')) for item in contract.get('acceptance', [])
              if isinstance(item, dict)]
    texts += [(step['id'] + '.test_first_exempt.reason', step.get('test_first_exempt', {}).get('reason', ''))
              for step in contract['steps'] if isinstance(step.get('test_first_exempt'), dict)]
    # A real request may ask to replace something, so only the template's own sentence counts there.
    prefixes = {'request.text': PLACEHOLDER_PREFIX + " the user's", 'request.background': PLACEHOLDER_PREFIX + ' each part of text'}
    open_fields = [name for name, text in texts if isinstance(text, str) and text.strip().startswith(prefixes.get(name, PLACEHOLDER_PREFIX))]
    if open_fields:
        raise ValueError('template text is still in ' + ', '.join(open_fields) + '; write the decided content '
                         'before init, so nothing is left for the implementer to decide')


def require_decided(contract):
    """init and revise freeze a contract, so a strict one must hold no template text."""
    if is_strict(contract):
        validate_decided(contract)


def validate_counted_runner(step):
    """verify must be able to count the tests a test_first command ran; say so at drafting, not after the work."""
    from .validation_tier import RUNNER_EXAMPLES, go_counts_tests, is_test_runner, program_name
    value = step.get('test_first')
    if not value or 'uncounted_reason' in value:
        return
    command = value['command']
    if is_test_runner(command) and program_name(command) == 'go' and not go_counts_tests(command[2:]):
        raise ValueError(step['id'] + ': test_first command ' + shlex.join(command) + ' needs -v or -json, so verify can count '
                         'the tests that ran rather than packages, for example ["go", "test", "-v", "./..."]')
    if is_test_runner(command):
        return
    raise ValueError(step['id'] + ': test_first command ' + shlex.join(value['command']) + ' is not a test runner whose tests verify '
                     'can count, so a pass could mean no test ran; call one directly, for example ' + RUNNER_EXAMPLES
                     + ', or add test_first.uncounted_reason, which the final report names')


def validate_exemption(step):
    value = step['test_first_exempt']
    if (not isinstance(value, dict) or set(value) != {'kind', 'reason'} or value['kind'] not in EXEMPT_KINDS
            or not nonblank(value['reason'])):
        raise ValueError(step['id'] + ': test_first_exempt needs kind (' + ', '.join(EXEMPT_KINDS) + ') and a nonblank reason')


def validate_manual_only(step):
    automated = [check for check in step['verify'] if isinstance(check, list)]
    if 'manual_only' in step:
        value = step['manual_only']
        if not isinstance(value, dict) or set(value) != {'reason'} or not nonblank(value['reason']):
            raise ValueError(step['id'] + ': manual_only needs a nonblank reason why no automated check is possible')
        if automated:
            raise ValueError(step['id'] + ': manual_only contradicts an automated check; remove one of them')
    elif not automated:
        raise ValueError(step['id'] + ': a step with only manual checks must declare manual_only with its reason')


def validate_discipline(contract):
    """Structural strict rules; a contract without the field is left exactly as before."""
    if not is_strict(contract):
        return
    from .test_first import validate_test_first
    if contract.get('workspace_isolation', 'shared') not in ('shared', 'dedicated'):
        raise ValueError('workspace_isolation must be shared or dedicated')
    for step in contract['steps']:
        for check in step['verify']:
            if isinstance(check, list) and is_trivial_check(check):
                raise ValueError(step['id'] + ': trivially true check is not evidence: ' + ' '.join(check))
        validate_manual_only(step)
        if 'test_first_exempt' in step:
            validate_exemption(step)
        validate_test_first(step)
        uncommitted = step['effects'].get('uncommitted', [])
        if not isinstance(uncommitted, list) or set(map(str, uncommitted)) - set(step['effects']['writes']):
            raise ValueError(step['id'] + ': effects.uncommitted must be a subset of effects.writes')
        if step['effects']['writes'] and not {'test_first', 'test_first_exempt'} & set(step):
            raise ValueError(step['id'] + ': a step that writes must declare test_first or test_first_exempt')


def changed_writes(step, entry, workspace):
    """Declared writes that differ from the baseline of the first attempt."""
    from .observations import artifact_observations
    baseline = entry.get('first_effect_baseline', entry.get('effect_baseline', {}))
    current = artifact_observations(workspace, step['effects']['writes'])
    return sorted(name for name, observed in current.items() if baseline.get(name) != observed)


def evidence_basis(step):
    if 'manual_only' in step:
        return {'evidence_basis': MANUAL_LABEL, 'manual_only_reason': step['manual_only']['reason']}
    return {'evidence_basis': 'automated'}


def step_outcome(contract, state, step, entry, args, root=None):
    """Refuse an unproven outcome before checks run; return what verification records.

    A step interrupted before its first pass has no outcome yet, so checks-only completion must record one."""
    claimed = getattr(args, 'already_satisfied', False)
    if not is_strict(contract):
        if claimed:
            raise ValueError('--already-satisfied requires discipline: strict')
        return None
    revalidating = entry.get('revalidating', False)
    if revalidating and 'discipline_outcome' in entry:
        if claimed:
            raise ValueError('--already-satisfied does not apply to checks-only revalidation')
        return None
    from .scope_check import check_step
    changed = changed_writes(step, entry, state['workspace'])
    result = evidence_basis(step)
    if 'test_first_exempt' in step:
        result['test_first_exempt'] = step['test_first_exempt']
    if claimed:
        if not nonblank(args.rationale):
            raise ValueError('--already-satisfied requires a nonblank --rationale')
        if changed:
            raise ValueError('--already-satisfied refused: declared writes changed: ' + ', '.join(changed))
        if 'test_first' in step:
            result['red_green'] = 'not_applicable_no_change'
        check_step(contract, state, step, entry, root)
        return dict(result, outcome='no_change', rationale=args.rationale)
    if step['effects']['writes'] and not changed:
        again = 'start it again without --revalidate' if step.get('retry') == 'safe' else 'reconcile it again'
        hint = '. If the work was not applied after all, block this step and ' + again if revalidating else ''
        raise ValueError('no declared write changed since this step began; do the work, or if the requested state '
                         'already exists use verify --already-satisfied --rationale TEXT' + hint)
    if 'test_first' in step:
        from .test_first import red_green_status
        result.update(red_green_status(step, entry, state['workspace'], revalidating))
    check_step(contract, state, step, entry, root)
    return dict(result, outcome='changed' if changed else 'no_declared_writes')


def require_automated_evidence(contract, step_by_id, kinds, refs):
    """Behavior and integration claims must point at a check the controller ran."""
    if not is_strict(contract) or not AUTOMATED_KINDS & set(kinds):
        return
    for ref in refs:
        if ref.startswith('check:'):
            identifier, index = ref[6:].rsplit(':', 1)
            checks = step_by_id[identifier]['verify'] if identifier in step_by_id else []
            if index.isdigit() and int(index) < len(checks) and isinstance(checks[int(index)], list):
                return
    example = 'check:' + (sorted(step_by_id)[0] if step_by_id else 'STEP') + ':0'
    raise ValueError('behavior or integration evidence needs a check:STEP:INDEX reference to an automated check, '
                     'for example --evidence-ref ' + example + '; an assessment or file reference is not automated evidence')


def first_names(names, limit=5):
    """A long list costs the reader more than it tells; the full handoff keeps every name."""
    return ', '.join(names[:limit]) + (' and ' + str(len(names) - limit) + ' more' if len(names) > limit else '')


def print_outcome(entry):
    import sys
    outcome = entry.get('discipline_outcome')
    if outcome and outcome['evidence_basis'] != 'automated':
        print(outcome['evidence_basis'] + ' (' + outcome['manual_only_reason'] + ')', file=sys.stderr)
    scope = entry.get('scope_check')
    if scope and scope['status'] != 'performed':
        print('scope check not performed: ' + str(scope.get('reason')), file=sys.stderr)
    elif scope and scope['observed']:
        print('undeclared changes observed, ownership unverified: ' + first_names([item['path'] for item in scope['observed']])
              + '; see scope-note', file=sys.stderr)


def validate_discipline_state(state):
    from .scope_check import validate_scope_state
    validate_scope_state(state)
    if not isinstance(state.get('mission_base', {}), dict):
        raise ValueError('invalid mission base')
    if 'controller' in state:
        controller = state['controller']
        if not isinstance(controller, dict) or not all(nonblank(controller.get(key)) for key in ('version', 'engine_fingerprint')):
            raise ValueError('invalid controller record')
    if 'acceptance_panel' in state:
        from .panel import validate_records
        validate_records(state['acceptance_panel'])
    history = state.get('controller_history', [])
    if not isinstance(history, list) or not all(isinstance(item, dict) and nonblank(item.get('rationale')) for item in history):
        raise ValueError('invalid controller history')
    lineage = state.get('lineage_writes', [])
    if not isinstance(lineage, list) or not all(isinstance(name, str) for name in lineage):
        raise ValueError('invalid lineage writes')
    for entry in state['steps'].values():
        for key in ('discipline_outcome', 'first_effect_baseline', 'red'):
            if key in entry and not isinstance(entry[key], dict):
                raise ValueError('invalid checkpoint discipline record: ' + key)
        if 'base_proof' in entry:
            from .base_proof import validate_proof
            validate_proof(entry['base_proof'])
