"""Reconcile named test results against a frozen expectation, separately from aggregate grading."""
import json
import re

from .validation_tier import go_count_flags, is_test_runner, program_name, python_module

MAX_TESTS = 4096
MAX_NAME = 300
MAX_REASON = 300
NAME = re.compile(r'[\w./:@+\-\[\]#=,]+')
UNSUPPORTED = 'named census needs go test -json, python -m unittest -v, pytest -v or cargo test with named output'


def output_lines(output):
    """Lines as the runner wrote them; str.splitlines also splits at characters a test may print, such as U+0085."""
    return output.replace('\r\n', '\n').removesuffix('\n').split('\n')


def runner(check):
    if not isinstance(check, list) or check[0] != 'exit0' or not is_test_runner(check[1:]):
        return None
    program, args = program_name(check[1:]), check[2:]
    if program == 'go' and go_count_flags(args[1:]).get('-json'):
        return 'go'
    if program == 'cargo' and args[0] == 'test':
        return 'cargo'
    if '-v' in args or '--verbose' in args:
        if program in ('pytest', 'py.test') or python_module(args) == 'pytest' and program in ('python', 'python3'):
            return 'pytest'
        if program in ('python', 'python3') and python_module(args) == 'unittest':
            return 'unittest'
    return None


def valid_name(value):
    return isinstance(value, str) and len(value) <= MAX_NAME and NAME.fullmatch(value)


def validate_census(check, spec):
    if not runner(check):
        raise ValueError(UNSUPPORTED + '; unsupported runners cannot satisfy named expectations')
    if not isinstance(spec, dict) or set(spec) - {'expected', 'skips'}:
        raise ValueError('census accepts expected names and optional skips with reasons')
    expected = spec.get('expected')
    if (not isinstance(expected, list) or not 1 <= len(expected) <= 256
            or not all(valid_name(name) for name in expected) or len(set(expected)) != len(expected)):
        raise ValueError('census.expected needs 1..256 distinct test names')
    skips = spec.get('skips', {})
    if (not isinstance(skips, dict) or not set(skips) <= set(expected)
            or not all(isinstance(v, str) and v.strip() and len(v) <= MAX_REASON for v in skips.values())):
        raise ValueError('census.skips needs expected names and nonblank reasons')


def go_events(output):
    """Use terminal JSON actions for individual tests, never package summaries or Output strings."""
    from .publication import unique_fields
    outcomes, running, packages, closed = [], set(), set(), set()
    for line in output_lines(output):
        try:
            event = json.loads(line, object_pairs_hook=unique_fields)
        except (ValueError, RecursionError):
            return outcomes, False
        if not isinstance(event, dict) or not isinstance(event.get('Package'), str):
            return outcomes, False
        package, action = event['Package'], event.get('Action')
        if not package or package in closed or action == 'build-fail':
            return outcomes, False
        packages.add(package)
        if 'Test' not in event:
            if action in ('pass', 'fail', 'skip'):
                closed.add(package)
                if action == 'fail' or (action == 'skip' and any(name.startswith(package + '::') for name, _ in outcomes)):
                    return outcomes, False
            continue
        test = event['Test']
        if not isinstance(test, str) or not test:
            return outcomes, False
        name = package + '::' + test
        if action == 'run':
            if name in running:
                return outcomes, False
            running.add(name)
        elif action in ('pass', 'fail', 'skip'):
            if name not in running:
                return outcomes, False
            running.remove(name)
            outcomes.append((name, action))
    return outcomes, bool(packages and packages == closed and not running)


def unittest_events(output):
    rows = re.findall(r'^\S+ \(([^()\n]+)\)(?:\n[^\n]+)? \.\.\. (ok|FAIL|ERROR|skipped\b.*)$', output, re.M)
    outcomes = [(name, 'pass' if result == 'ok' else 'skip' if result.startswith('skipped') else 'fail') for name, result in rows]
    summaries = re.findall(r'^Ran (\d+) tests? in [^\n]+\n\s*(OK|FAILED)(?: \(([^\n]*)\))? ?$', output, re.M)
    if len(summaries) != 1 or len(re.findall(r'^Ran \d+ tests? in ', output, re.M)) != 1:
        return outcomes, False
    count, status, details = summaries[0]
    pairs = re.findall(r'(\w+)=(\d+)', details)
    fields = dict(pairs)
    if len(pairs) != len(fields) or ', '.join(key + '=' + value for key, value in pairs) != details:
        return outcomes, False
    failed = sum(int(fields.get(kind, 0)) for kind in ('failures', 'errors'))
    complete = (int(count) == len(outcomes) and failed == sum(result == 'fail' for _, result in outcomes)
                and int(fields.get('skipped', 0)) == sum(result == 'skip' for _, result in outcomes)
                and not set(fields) - {'failures', 'errors', 'skipped'} and (status == 'OK') == (failed == 0))
    return outcomes, complete


def cargo_events(output):
    """Only libtest rows inside a run count. Ignore captured stdout and require matching totals."""
    outcomes, group, complete, captured = [], None, True, False
    for line in output_lines(output):
        start = re.fullmatch(r'running (\d+) tests?', line)
        row = re.fullmatch(r'test (.+?)(?: - should panic)? \.\.\. (ok|FAILED|ignored)(?:, .*)?', line)
        summary = re.fullmatch(r'test result: (ok|FAILED)\. (\d+) passed; (\d+) failed; (\d+) ignored'
                               r'(?:; \d+ measured)?(?:; \d+ filtered out)?(?:; finished in [\d.]+s)?', line)
        if captured and not summary:
            continue
        if start:
            if group is not None:
                return outcomes, False
            group = []
            count = int(start[1])
        elif row and group is not None:
            result = {'ok': 'pass', 'FAILED': 'fail', 'ignored': 'skip'}[row[2]]
            group.append(result)
            outcomes.append((row[1], result))
        elif summary:
            if group is None:
                return outcomes, False
            complete &= (count == len(group) and (summary[1] == 'ok') == ('fail' not in group)
                         and [group.count(k) for k in ('pass', 'fail', 'skip')] == list(map(int, summary.groups()[1:])))
            group = None
            captured = False
        elif line in ('successes:', 'failures:') and group is not None:
            # Captured stdout can contain test-shaped lines, so stop counting until the summary.
            if len(group) != count:
                return outcomes, False
            captured = True
    return outcomes, complete and group is None and bool(outcomes)


def pytest_events(output):
    from .validation_tier import summary_line_counts
    rows = re.findall(r'^(\S+::[^\s\[]+(?:\[[^\n]*?\])?) (PASSED|FAILED|ERROR|SKIPPED)\b', output, re.M)
    outcomes = [(name, {'PASSED': 'pass', 'FAILED': 'fail', 'ERROR': 'fail', 'SKIPPED': 'skip'}[result])
                for name, result in rows]
    summaries = [summary for line in output_lines(output) if (summary := summary_line_counts(line)) is not None]
    counts = tuple(sum(result == k for _, result in outcomes) for k in ('pass', 'fail', 'skip'))
    return outcomes, bool(len(summaries) == 1 and summaries[0][:3] == counts and 'xfailed' not in output and 'xpassed' not in output)


def reconcile(check, output, spec, truncated=False):
    parse = {'go': go_events, 'unittest': unittest_events, 'cargo': cargo_events, 'pytest': pytest_events}.get(runner(check))
    if parse is None:
        raise ValueError(UNSUPPORTED)
    from .validation_tier import plain
    try:
        outcomes, complete = parse(plain(output))
    except (ValueError, OverflowError):
        # A malformed or unrepresentable count is a failed observation, never a lost attempt.
        outcomes, complete = [], False
    expected, skips = set(spec['expected']), spec.get('skips', {})
    results = dict(outcomes)
    complete = bool(complete and not truncated and len(results) == len(outcomes) <= MAX_TESTS
                    and all(len(name) <= MAX_NAME for name in results))
    passed, failed, skipped = (sum(result == status for _, result in outcomes) for status in ('pass', 'fail', 'skip'))
    missing = sorted(expected - results.keys())
    allowed = {name: skips[name] for name in skips if results.get(name) == 'skip'}
    unmet = sorted(name for name in expected if results.get(name) != 'pass' and name not in allowed)
    return {'expected': len(expected), 'outcomes': {name: results.get(name, 'missing') for name in sorted(expected)},
            'executed': passed + failed, 'passed': passed, 'failed': failed,
            'skipped': skipped, 'missing': missing, 'unmet': unmet, 'skip_reasons': allowed,
            'complete': complete, 'satisfied': complete and passed > 0 and not failed and not unmet and skipped == len(allowed)}
