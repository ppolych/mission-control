"""Check the tasks themselves, without any agent: a failed trial must mean that the agent was wrong."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile

import grading


def readable(task):
    """Everything the agent can read about a task, with its line breaks evened out."""
    source = grading.TASKS / task
    files = [source / 'request.md', *sorted(path for path in (source / 'base').rglob('*') if path.is_file() and path.suffix in ('.md', '.py'))]
    return ' '.join(' '.join(path.read_text(encoding='utf-8').split()) for path in files)


def basis_problems(task):
    """Hidden tests without a sentence that demands them, and sentences that the agent cannot read."""
    path = grading.TASKS / task / 'basis.json'
    basis = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
    names, text = grading.expected(grading.TASKS / task / 'hidden'), readable(task)
    return ([f'{name}: no sentence demands it' for name in names if not basis.get(name)]
            + [f'{name}: not a hidden test' for name in sorted(set(basis) - set(names))]
            + [f'{name}: the agent cannot read "{quote}"' for name in names for quote in basis.get(name, [])
               if not quote.strip() or ' '.join(quote.split()) not in text])


def check(task, repeat, isolated=True, jobs=4):
    """The solution passes every time, the starting files and the plausible answer fail, and each test has a basis."""
    with tempfile.TemporaryDirectory() as directory:
        trees = {kind: grading.variant(task, kind, directory) for kind in ('base', 'wrong', 'solution')}
        with ThreadPoolExecutor(jobs) as pool:
            grades = {kind: list(pool.map(lambda _: grading.grade(task, trees[kind], isolated), range(repeat))) for kind in trees}
    problems = basis_problems(task)
    failed = {kind: [frozenset(one['hidden']['failed'] + one['public']['failed']) for one in found] for kind, found in grades.items()}
    for kind, found in failed.items():
        if len(set(found)) > 1:
            seen = Counter(name for one in found for name in one)
            problems.append(f'{kind}: not the same result every time: ' + ', '.join(sorted(name for name, count in seen.items() if count < repeat)))
    if any(failed['solution']):
        problems.append('the solution fails ' + ', '.join(sorted(frozenset.union(*failed['solution']))))
    problems += [f'{kind} passes, so the task asks for nothing' for kind in ('base', 'wrong') if not all(failed[kind])]
    names = grading.expected(grading.TASKS / task / 'hidden')
    caught = set().union(*failed['base'], *failed['wrong'])
    return {'task': task, 'repeat': repeat, 'hidden_tests': len(names), 'problems': problems,
            # These guard what already works; neither worked answer shows that they can fail.
            'never_seen_failing': [name for name in names if name not in caught]}


def regrade(output, records, isolated=True, jobs=4):
    """Grade the kept deliveries of an earlier run again. A changed verdict points at the grading or the task."""
    def one(row):
        workspace = Path(output) / 'runs' / f"{row['slot']}-{row['attempt']}" / 'app'
        if not workspace.is_dir():
            return row, None
        return row, grading.grade(row['task'], workspace, isolated)
    with ThreadPoolExecutor(jobs) as pool:
        found = list(pool.map(one, [row for row in records if row['status'] == 'graded']))
    changed = [{'slot': row['slot'], 'task': row['task'], 'before': sorted(row['hidden']['failed'] + row['public']['failed']),
                'now': sorted(grade['hidden']['failed'] + grade['public']['failed'])} for row, grade in found
               if grade and (grade['hidden']['failed'], grade['public']['failed']) != (row['hidden']['failed'], row['public']['failed'])]
    return {'regraded': sum(grade is not None for _, grade in found), 'missing': sum(grade is None for _, grade in found), 'changed': changed}
