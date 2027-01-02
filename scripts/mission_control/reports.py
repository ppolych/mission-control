import datetime


def goal_review_status(state):
    """Report whether the required combined-outcome review exists."""
    review = state.get('goal_review')
    if review:return review.get('verdict')
    return 'missing' if state.get('stop_reason') == 'done_verified' else 'not_applicable'


def metrics_report(contract, state, root):
    """Deterministic projection; never invent host usage or human interventions."""
    from .publication import digest
    events=state.get('journal') if contract['schema_version']==3 else None
    counts=None
    transitions=[]
    if events is not None:
        counts={}
        previous=None
        for event in events:
            action=event['action'];counts[action]=counts.get(action,0)+1
            reason=event.get('stop_reason')
            if reason and reason!=previous:
                transitions.append({'sequence':event['sequence'],'exit_label':reason})
            previous=reason
    duration=None
    if events:
        try:duration=max(0,(datetime.datetime.fromisoformat(state['last_update'])-datetime.datetime.fromisoformat(events[0]['timestamp'])).total_seconds())
        except (ValueError,KeyError,TypeError):pass
    identity=events[-1]['hash'] if events else digest(state)
    report = {'mission_id':str(root.resolve()),'exit_id':identity,
            'ended_at':state.get('last_update'),'exit_label':state.get('stop_reason'),
            'attempts_used':state['attempts'],
            'revalidations':sum(e.get('revalidations',0) for e in state['steps'].values()),
            'event_counts':counts,'terminal_transitions':transitions,
            'goal_review_passed':state.get('goal_review',{}).get('verdict')=='pass',
            'duration_seconds':duration,'tokens_used':None,'interventions':None,'source':'checkpoint_and_journal'}
    if events is not None:
        from .provenance import observations
        records = observations(state)
        if records:
            report['provenance'] = records
    return report


def completion_summary(contract, state, coverage=None, scope=None):
    """Project current acceptance and recorded verification outcomes."""
    from collections import Counter

    steps = state.get('steps', {})
    declared = contract['steps']
    completed = sum(steps.get(step['id'], {}).get('status') == 'completed' for step in declared)
    acceptance = {'supported': 0, 'unmet': 0, 'unverified': 0, 'stale': 0}
    if contract.get('schema_version') == 3:
        from .coverage import coverage_report
        if coverage is None:
            coverage = coverage_report(contract, state)
        for criterion in coverage['criteria']:
            acceptance['stale' if criterion['stale'] else criterion['status']] += 1

    regression_evidence, base_proof, test_checks = Counter(), Counter(), Counter()
    limitations = []
    if coverage:
        limitations.extend({'step': identifier, 'reason': 'invalid_validation'} for identifier in coverage.get('invalid_validation', []))
    for step in declared:
        identifier = step['id']
        entry = steps.get(identifier, {})
        outcome = entry.get('discipline_outcome', {})
        regression = outcome.get('red_green')
        proof = outcome.get('base_proof')
        tier = outcome.get('tests', {}).get('tier')
        if regression:
            regression_evidence[regression] += 1
        if proof:
            base_proof[proof] += 1
        if tier:
            test_checks[tier] += 1
        test_first = ['exit0', *step['test_first']['command']] if tier and 'test_first' in step else None
        test_checks.update(
            grade['tier'] for check in entry.get('evidence', [])
            if (grade := check.get('grade')) and 'runner' in grade and 'tier' in grade
            and (test_first is None or check.get('identity') != test_first)
        )
        if regression == 'unconfirmed':
            limitations.append({'step': identifier, 'reason': 'unconfirmed_red_green'})
        if proof in ('not_red', 'inconclusive'):
            limitations.append({'step': identifier, 'reason': 'base_proof_' + proof})
        if tier in ('uncounted', 'unknown'):
            limitations.append({'step': identifier, 'reason': tier + '_tests'})

    panel = None
    if (contract.get('acceptance_panel') or {}).get('mode', 'none') != 'none':
        from .panel import evaluate
        result = evaluate(contract, state)
        panel = {key: result[key] for key in ('mode', 'satisfied', 'current_votes', 'required_votes')}
        panel['blocking_findings'] = len(result['open_findings'])
        if 'evidence_digest' in result:
            # What finding-record needs, so an agent need not read the whole checkpoint through status.
            panel['evidence_digest'] = result['evidence_digest']
            panel['open_findings'] = [{key: item[key] for key in ('id', 'title', 'severity', 'disposition')}
                                      for item in result['open_findings']]
    return {
        'exit_label': state.get('stop_reason'),
        'goal_review': goal_review_status(state),
        'completed_steps': completed,
        'total_steps': len(declared),
        'acceptance': acceptance,
        'acceptance_applicable': contract.get('schema_version') == 3,
        'regression_evidence': dict(regression_evidence),
        'base_proof': dict(base_proof),
        'test_checks': dict(test_checks),
        'verification_outcomes': 'recorded',
        'open_scope_count': len(scope['open']) if scope is not None else None,
        'acceptance_panel': panel,
        'limitations': limitations,
        'limitation_counts': dict(Counter(item['reason'] for item in limitations)),
    }


def agree_with_advice(advice, rows):
    """The row of the active step names the test-first command that must come before verify."""
    if advice['action'] in ('red', 'prove', 'test_first_note', 'already_satisfied'):
        rows[advice['step']]['suggested_action'] = advice['action']


def handoff_report(contract, state, root):
    from .guidance import installation_identity, step_guidance, with_controller
    from .next_action import next_action
    from .recovery import requires_recovery
    active_step_present=any(entry.get('status')=='in_progress' for entry in state['steps'].values())
    steps={}
    for step in contract['steps']:
        entry=state['steps'].get(step['id'],{})
        steps[step['id']]={key:entry.get(key) for key in
            ('status','attempts','needs_revalidation','recovery_required','approval_denied')}
        steps[step['id']]['status']=entry.get('status','pending')
        if requires_recovery(contract, step, entry):
            steps[step['id']]['recovery_required'] = True
        steps[step['id']]['depends_on']=step.get('depends_on',[])
        steps[step['id']].update(step_guidance(contract, state, step, active_step_present))
        if 'discipline_outcome' in entry:
            steps[step['id']]['discipline_outcome']=entry['discipline_outcome']
        if 'scope_check' in entry:
            steps[step['id']]['scope_check']=entry['scope_check']
    coverage = None
    if contract.get('schema_version') == 3:
        from .coverage import coverage_report
        complete = all(row['status'] == 'completed' for row in steps.values())
        coverage = coverage_report(contract, state, include_stale=complete or state.get('stop_reason') == 'done_verified')
    installation=installation_identity()
    report={'installation': installation, 'mission_directory': str(root.resolve()),
            'goal':contract['mission'],'constraints':contract.get('constraints',[]),
            'workspace':state.get('workspace'),'contract_hash':state['contract_hash'],
            'checkpoint':str((root/'state/progress.json').resolve()),
            'decision_log':str((root/'decision-log.md').resolve()),
            'lessons':str((root/'lessons.md').resolve()),
            'journal_head':(state.get('journal') or [{}])[-1].get('hash'),
            'active_steps':[key for key,value in steps.items() if value['status']=='in_progress'],
            'steps':steps,'stop_reason':state.get('stop_reason'),'goal_review_status':goal_review_status(state),
            'next_action':with_controller(next_action(contract, state, root, guidance_rows=steps, coverage=coverage), state, installation, root),
            'pending_approvals':{key:entry['approval_request'] for key,entry in state['steps'].items() if entry.get('status')=='awaiting_approval'},
            'approved_digests':{key:record['digest'] for key,record in state.get('approved_steps',{}).items()},
            'evidence_refs':{key:[{'check':e.get('check'),'code':e.get('code')} for e in entry.get('evidence',[])] for key,entry in state['steps'].items()},
            'reminder':'Reinspect current workspace and evidence; use recovery for uncertain work. This summary grants no approval and starts no work.'}
    from .discipline import is_strict
    if is_strict(contract):
        from .scope_check import scope_report
        report['scope']=scope_report(contract, state)
    agree_with_advice(report['next_action'], steps)
    if report['next_action']['action'] == 'report_outcome' and report['goal_review_status'] == 'pass':
        from .guidance import new_work
        report['next_action']['note'] += ' ' + new_work(root)
    report['completion_summary'] = completion_summary(contract, state, coverage=coverage, scope=report.get('scope'))
    return report

