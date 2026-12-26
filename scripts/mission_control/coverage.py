

def coverage_basis(contract, state, criterion, evidence_refs, declared_steps=None):
    from .observations import artifact_observations, observations
    if declared_steps is None:
        from .contract_index import requirement_steps
        declared_steps = requirement_steps(contract).get(criterion, [])
    steps = {step['id']: state['steps'].get(step['id'], {}) for step in declared_steps}
    names = {ref[5:] for ref in evidence_refs if ref.startswith('file:')}
    watched = set()
    for step in declared_steps:
        names.update(step['effects']['writes'])
        watched.update(step.get('watch', []))
    artifacts = artifact_observations(state['workspace'], sorted(names - watched))
    artifacts.update(observations(state['workspace'], sorted(watched)))
    return {'steps': steps, 'artifacts': artifacts}


def coverage_signature(contract, state, criterion, evidence_refs, declared_steps=None):
    from .publication import digest
    return digest(coverage_basis(contract, state, criterion, evidence_refs, declared_steps))


def verification_artifacts(step, workspace):
    from .observations import artifact_observations, observations
    watched = step.get('watch', [])
    artifacts = artifact_observations(workspace, [name for name in step['effects']['writes'] if name not in watched])
    artifacts.update(observations(workspace, watched))
    return artifacts


def verification_issue(step, state):
    entry = state['steps'].get(step['id'], {})
    if entry.get('status') != 'completed':
        return {'reason': 'incomplete_step', 'fields': []}
    if 'validation' in step:
        from .validation_identity import issue
        problem = issue(step, state, entry)
        if problem:
            return problem
    current = verification_artifacts(step, state['workspace'])
    # Older schema-3 checkpoints with declared files need checks-only revalidation
    # to establish a receipt. No artifact declarations require no extra receipt.
    if any(v['status'] == 'unavailable' for v in current.values()):
        return {'reason': 'unavailable', 'fields': []}
    if current and entry.get('verified_artifacts') != current:
        return {'reason': 'stale_artifacts', 'fields': []}
    return None


def verification_is_current(step, state):
    return verification_issue(step, state) is None


def stale_steps(contract, state):
    return [step['id'] for step in contract['steps'] if state['steps'].get(step['id'], {}).get('status') == 'completed'
            and not verification_is_current(step, state)]


def revalidation_hint(contract, state):
    names = stale_steps(contract, state)
    if not names:
        return 'complete and verify the mapped steps first'
    return ('stale steps: ' + ', '.join(names) + '; for each, run start --step ' + names[0]
            + ' --revalidate, assess any manual check again, verify, then criterion-review')


def coverage_report(contract, state, index=None):
    if contract['schema_version'] != 3:raise ValueError('acceptance coverage requires schema 3')
    from .contract_index import requirement_steps
    if index is None:index = requirement_steps(contract)
    rows = []
    for criterion in contract['acceptance']:
        declared_steps = index[criterion['id']]
        refs = [step['id'] for step in declared_steps]
        review = state.get('acceptance_reviews', {}).get(criterion['id'])
        current = (review and not (set(criterion.get('evidence_kinds',[]))-set(review.get('evidence_kinds',[])))
                   and review['signature'] == coverage_signature(contract, state, criterion['id'], review['evidence_refs'], declared_steps)
                   and all(verification_is_current(step, state) for step in declared_steps))
        rows.append(dict(criterion, steps=refs, status=review['verdict'] if current else 'unverified',
                         review=review, stale=bool(review and not current)))
    report = {'criteria': rows, 'all_supported': all(row['status'] == 'supported' for row in rows)}
    # A support step can have a mandatory full validation without owning a criterion.
    exact = [step for step in contract['steps'] if 'validation' in step]
    if exact:
        problems = {}
        for step in exact:
            problem = verification_issue(step, state)
            if problem:
                problems[step['id']] = problem
        report['invalid_validation'] = list(problems)
        if problems:
            report['all_supported'] = False
            report['validation_issues'] = problems
    return report


def record_criterion_review(contract, state, args):
    from .contract import text_list
    from .observations import observe_artifact, readable_observations
    from .publication import digest, now
    from .quality import evidence_kinds
    if contract['schema_version'] != 3:raise ValueError('criterion-review requires schema 3')
    if state.get('stop_reason'):raise ValueError('resume mission before criterion review')
    if args.criterion not in {item['id'] for item in contract['acceptance']}:
        raise ValueError('unknown acceptance criterion')
    if not args.rationale or not args.rationale.strip():raise ValueError('criterion review needs a nonblank rationale')
    refs = args.evidence_ref or []
    text_list(refs, 'evidence references')
    kinds=evidence_kinds(getattr(args,'evidence_kind',None) or [])
    required=next(item for item in contract['acceptance'] if item['id']==args.criterion).get('evidence_kinds',[])
    if args.verdict=='supported' and set(required)-set(kinds):
        missing=' '.join('--evidence-kind '+kind for kind in sorted(set(required)-set(kinds)))
        raise ValueError('missing required evidence kind declarations: '+args.criterion+' requires '+missing)
    mapped = {step['id'] for step in contract['steps'] if args.criterion in step.get('acceptance_refs', [])}
    example = 'check:' + (sorted(mapped)[0] if mapped else 'STEP') + ':0'
    if args.verdict == 'supported':
        from .discipline import require_automated_evidence
        require_automated_evidence(contract, {step['id']: step for step in contract['steps'] if step['id'] in mapped}, kinds, refs)
    if args.verdict == 'supported':
        open_steps = sorted(identifier for identifier in mapped if state['steps'].get(identifier, {}).get('status') != 'completed')
        if open_steps:
            raise ValueError('supported requires completed mapped steps; mapped steps not completed: ' + ', '.join(open_steps))
        if not refs:
            raise ValueError('supported needs --evidence-ref check:STEP:INDEX or file:PATH, for example --evidence-ref '
                             + example + ' for the first check of a mapped step (references/mission-guide.md)')
        if any(not verification_is_current(step, state) for step in contract['steps'] if step['id'] in mapped):
            raise ValueError('verification artifact evidence is missing or stale; ' + revalidation_hint(contract, state))
    if 'source' in kinds and not any(ref.startswith('source:') for ref in refs):
        raise ValueError('source evidence needs --evidence-ref source:URL naming the official page, specification or '
                         'upstream file the fact comes from')
    for ref in refs:
        if ref.startswith('source:'):
            import re
            if not re.fullmatch(r'source:https?://[^\s]+', ref):
                raise ValueError('source evidence must be source:https://... naming where the fact comes from')
        elif ref.startswith('file:'):
            value = observe_artifact(state['workspace'], ref[5:])
            if value['status'] != 'present':raise ValueError('evidence file is not readable and present')
        elif ref.startswith('check:'):
            parts = ref[6:].rsplit(':', 1)
            if len(parts) != 2 or parts[0] not in mapped or not parts[1].isdigit():
                raise ValueError('invalid check evidence reference ' + ref + '; use check:STEP:INDEX with a step mapped to '
                                 + args.criterion + ' (' + ', '.join(sorted(mapped)) + ') and a zero-based check index')
            if not any(e.get('check') == int(parts[1]) and e.get('code') == 0
                       for e in state['steps'].get(parts[0], {}).get('evidence', [])):
                raise ValueError('evidence reference does not name a passed check')
        else:raise ValueError('evidence refs must be file:RELATIVE_PATH, check:STEP:INDEX or source:URL, for example file:README.md or '
                              + example)
    basis = coverage_basis(contract, state, args.criterion, refs)
    if args.verdict == 'supported':readable_observations(basis['artifacts'])
    state.setdefault('acceptance_reviews', {})[args.criterion] = {
        'verdict': args.verdict, 'rationale': args.rationale, 'evidence_refs': refs, 'evidence_kinds':kinds,
        'timestamp': now(), 'signature': digest(basis), 'artifacts': basis['artifacts']}
    if getattr(args, 'host_metadata', None):
        from .provenance import attach
        attach(state['acceptance_reviews'][args.criterion], args.host_metadata, digest(basis))

