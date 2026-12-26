"""Run declared checks in tier order, rechecking exact bindings at each boundary."""


def run_validation(step, state, entry, workspace, counted, schema3, fast_only, provenance):
    from .checks import run_check
    from .publication import digest, now
    from .validation_policy import ordered_checks
    policy = step.get('validation')
    checks = ordered_checks(step, fast_only)
    if policy is not None:
        from .validation_identity import snapshot, reusable
        binding = snapshot(step, state)
        if not fast_only:
            for index, assessment in entry.get('manual', {}).items():
                if assessment.get('validation_digest') != digest(binding):
                    raise ValueError('manual assessment ' + index + ' is stale; assess again before verification')
    else:
        binding = None
    results = []
    for index, check in checks:
        previous = reusable(step, entry, binding, index) if binding else None
        if previous:
            result = dict(previous, reused_at=now())
            result.pop('provenance', None)
            print('PASS: ' + check[0] + ' (check ' + str(index) + ', reused current fast evidence)')
        elif isinstance(check, list):
            spec = (policy or {}).get('census', {}).get(str(index))
            result = run_check(check, quiet=True, cwd=workspace, timeout=step.get('verify_timeout'), index=index,
                               grade=schema3, require_tests=check == counted, census=spec,
                               output_digest=index in (policy or {}).get('output_digest', []))
        else:
            result = {'code': int(entry['manual'][str(index)]['verdict'] != 'pass'),
                      'command_exit_status': None, 'signal': None, 'error_type': None}
        if not previous:
            result = dict(result, check=index, identity=check, timestamp=now(), cwd=str(workspace), output_policy='discarded')
        if binding:
            result['tier'] = 'fast' if index in policy.get('fast', []) else 'full'
            problem = changed(binding, step, state)
            if problem:
                reason = problem['reason']
                result['validation_issue'] = problem
                if not result['code']:
                    result.update(code=1, error_type='validation_identity_' + reason)
                detail = ' (' + ', '.join(problem['fields']) + ')' if problem['fields'] else ''
                print('FAIL: validation identity ' + reason + ' during check ' + str(index) + detail)
        results.append(result)
        if result['code']:
            break
    if provenance is not None:
        from .provenance import attach_verification
        attach_verification(results, provenance, binding, state)
    return results, binding


def changed(binding, step, state):
    from .validation_identity import ControllerChanged, difference, snapshot
    try:
        return difference(binding, snapshot(step, state))
    except ControllerChanged:
        return {'reason': 'changed', 'fields': ['controller']}
    except (OSError, ValueError, RuntimeError):
        return {'reason': 'unavailable', 'fields': []}
