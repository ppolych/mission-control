"""Opt-in schema-3 validation policy. Every check remains mandatory on a full run."""
import re

from .contract import text_list

POLICY_KEYS = {'fast', 'reuse', 'census', 'env', 'tools', 'output_digest'}
SECRET_NAME = re.compile(r'pass|secret|token|key|auth|cookie|credential|private', re.I)


def indices(step, name):
    values = step['validation'].get(name, [])
    if (not isinstance(values, list) or not all(type(i) is int and 0 <= i < len(step['verify']) for i in values)
            or len(set(values)) != len(values)):
        raise ValueError('validation.' + name + ' needs distinct zero-based check indices')
    return set(values)


def validate_policy(step):
    from .census import validate_census
    policy = step['validation']
    if not isinstance(policy, dict) or set(policy) - POLICY_KEYS:
        raise ValueError('validation accepts fast, reuse, census, env, tools and output_digest')
    fast, reuse = indices(step, 'fast'), indices(step, 'reuse')
    for index in indices(step, 'output_digest'):
        check = step['verify'][index]
        if not isinstance(check, list) or check[0] in ('file', 'not_file'):
            raise ValueError('validation.output_digest requires process checks')
    for index in fast:
        check = step['verify'][index]
        if not isinstance(check, list):
            raise ValueError('fast checks must be automated')
        if index in reuse and check[0] not in ('file', 'not_file'):
            raise ValueError('only fast file and not_file checks can be reused')
    if not reuse <= fast:
        raise ValueError('validation.reuse must be a subset of fast')
    for name in ('env', 'tools'):
        text_list(policy.get(name, []), 'validation.' + name)
    for name in policy.get('env', []):
        if not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]{0,63}', name) or SECRET_NAME.search(name):
            raise ValueError('validation.env needs non-secret environment variable names')
    for name in policy.get('tools', []):
        if not re.fullmatch(r'[a-zA-Z0-9_.+-]{1,80}', name):
            raise ValueError('validation.tools takes executable names on PATH')
    census = policy.get('census', {})
    if not isinstance(census, dict):
        raise ValueError('validation.census maps check indices to expected tests')
    for key, spec in census.items():
        if key not in {str(i) for i in range(len(step['verify']))}:
            raise ValueError('unknown census check index')
        validate_census(step['verify'][int(key)], spec)


def ordered_checks(step, fast_only):
    fast = step.get('validation', {}).get('fast', [])
    if fast_only and not fast:
        raise ValueError('verify --fast needs declared validation.fast checks')
    checks = [(index, step['verify'][index]) for index in fast]
    if not fast_only:
        remaining = [(index, check) for index, check in enumerate(step['verify']) if index not in fast]
        checks.extend(sorted(remaining, key=lambda pair: isinstance(pair[1], dict)))
    return checks


def validate_exact_inputs(contract, workspace=None):
    """Refuse in a new draft what every verify of an exact step would refuse, after the work and the attempt."""
    import shutil
    from pathlib import Path
    from .contract import relative_path
    from .workspace_identity import declared_paths
    for step in contract['steps']:
        if 'validation' not in step:
            continue
        for name in sorted(declared_paths(step)):
            try:
                relative_path(name)
            except ValueError as error:
                raise ValueError(step['id'] + ': validation reads every declared and checked path, and ' + str(error) + ': ' + name) from error
            # A declared write may be a directory now because the step replaces it with a file.
            if name not in step['effects']['writes'] and (Path(workspace or '.') / name).is_dir():
                raise ValueError(step['id'] + ': validation reads files, not directories: ' + name + '; name each file, or leave validation out')
        for name in step['validation'].get('tools', []):
            if shutil.which(name) is None:
                raise ValueError(step['id'] + ': validation tool ' + repr(name) + ' is not on PATH')
