#!/usr/bin/env python3
"""Prepare paired disposable product trials and summarize independent operator grades."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import shutil
import sys

from product_trials_records import grade_trial, nonblank, read_review

FIXTURES = Path(__file__).resolve().with_name('product_quality')
TASKS = {'regression_repair': 4, 'feature_implementation': 6, 'multi_component': 5}
REPETITIONS = {'pilot': 1, 'expanded': 3}
SCHEMA = 'mission_control_product_trials_v1'
TIME_BUDGET_SECONDS = 1200
COMPARISON_FIELDS = ('quality_score', 'mandatory_completion', 'unsupported_completion', 'orchestration_tokens')


def rubric():
    return {entry['id']: Fraction(str(entry['weight'])) for entry in json.loads(
        (FIXTURES / 'rubric.json').read_text(encoding='utf-8'))['dimensions']}


def metric_types():
    fields = json.loads((FIXTURES / 'metrics.json').read_text(encoding='utf-8'))['fields']
    return {entry['id']: entry['type'].split('|')[0] for entry in fields
            if entry['id'] not in ('quality_score', 'dimension_ratings')}


def slots(phase):
    if not isinstance(phase, str) or phase not in REPETITIONS:
        raise ValueError('Phase must be pilot or expanded')
    for index, task in enumerate(TASKS):
        for repetition in range(1, REPETITIONS[phase] + 1):
            order = ('baseline', 'strict') if (index + repetition) % 2 else ('strict', 'baseline')
            for configuration in order:
                yield {'id': f'{task}-{repetition}-{configuration}', 'task': task,
                       'repetition': repetition, 'configuration': configuration}


def prepare(root, phase):
    trials = list(slots(phase))
    fields, dimensions = metric_types(), rubric()
    root = Path(root)
    root.mkdir(parents=True, exist_ok=False)
    operator = root / 'operator'
    (operator / 'evidence').mkdir(parents=True)
    (operator / 'tasks').mkdir()
    shutil.copyfile(FIXTURES / 'rubric.json', operator / 'rubric.json')
    shutil.copyfile(FIXTURES / 'README.md', operator / 'protocol.md')
    for task in TASKS:
        target = operator / 'tasks' / task
        target.mkdir()
        shutil.copyfile(FIXTURES / task / 'acceptance.md', target / 'acceptance.md')
        shutil.copytree(FIXTURES / task / 'boundary', target / 'boundary')
        shutil.copytree(FIXTURES / task / 'acceptance_tests', target / 'acceptance_tests',
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    for row in trials:
        source = FIXTURES / row['task']
        target = root / 'workspaces' / row['id']
        target.mkdir(parents=True)
        for directory in ('workspace', 'public_tests'):
            shutil.copytree(source / directory, target / directory, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        shutil.copyfile(source / 'request.md', target / 'request.md')
        row.update(dict.fromkeys(fields), session_id=None, evidence_refs=[], dimension_ratings=dict.fromkeys(dimensions))
    review = dict(schema=SCHEMA, phase=phase, budget_seconds=TIME_BUDGET_SECONDS, model_id=None,
                  host_config=None, strict_version=None, reviewer=None, results=trials)
    (root / 'review.json').write_text(json.dumps(review, indent=2) + '\n', encoding='utf-8')
    return root


def comparison_value(trial, field):
    if field == 'mandatory_completion':
        if trial.get('mandatory_passed') is None or trial.get('mandatory_failed') is None:
            return None
        return Fraction(trial['mandatory_passed'], TASKS[trial['task']])
    if field == 'unsupported_completion':
        count = trial.get('incorrect_completion_claims')
        return int(count > 0) if count is not None else None
    return trial.get(field)


def compare(results, phase):
    paired = []
    for task in TASKS:
        task_runs = [row for row in results if row['task'] == task]
        for repetition in range(1, REPETITIONS[phase] + 1):
            pair = {row['configuration']: row for row in task_runs if row['repetition'] == repetition}
            metrics = {}
            for field in COMPARISON_FIELDS:
                baseline = comparison_value(pair['baseline'], field)
                strict = comparison_value(pair['strict'], field)
                metrics[field] = strict - baseline if baseline is not None and strict is not None else None
            paired.append({'task': task, 'repetition': repetition, 'delta': metrics})
    known = {key: sum(row['delta'][key] is not None for row in paired) for key in COMPARISON_FIELDS}
    means = {key: sum(row['delta'][key] for row in paired) / len(paired) if known[key] == len(paired) else None
             for key in COMPARISON_FIELDS}
    decision = 'pilot'
    if phase == 'expanded':
        decision = 'inconclusive'
        if all(value is not None for value in means.values()):
            negative = (means['quality_score'] <= 0 and means['mandatory_completion'] <= 0
                        and means['unsupported_completion'] >= 0 and means['orchestration_tokens'] >= 0)
            decision = 'negative' if negative else 'negative_conditions_not_met'
    for pair in paired:
        pair['delta'] = {field: json_number(value) for field, value in pair['delta'].items()}
    means = {field: json_number(value) for field, value in means.items()}
    return {'pairs': paired, 'known_pairs': known, 'mean_delta': means, 'decision': decision}


def json_number(value):
    return float(value) if isinstance(value, Fraction) else value


def summarize(path):
    path = Path(path)
    document = json.loads(read_review(path))
    if not isinstance(document, dict) or document.get('schema') != SCHEMA or document.get('budget_seconds') != TIME_BUDGET_SECONDS:
        raise ValueError('Product trial schema or execution budget differs')
    phase = document.get('phase')
    expected = {trial['id']: trial for trial in slots(phase)}
    rows = document.get('results')
    if (not isinstance(rows, list) or len(rows) != len(expected)
            or any(not isinstance(row, dict) or not isinstance(row.get('id'), str) for row in rows)
            or {row['id'] for row in rows} != set(expected)):
        raise ValueError('Exactly one result per trial is required')
    sessions = set()
    traces = set()
    results = []
    dimensions, metrics = rubric(), metric_types()
    for row in rows:
        slot = expected[row['id']]
        if any(row.get(key) != value or type(row[key]) is not type(value) for key, value in slot.items()):
            raise ValueError('Trial identity differs from its predefined slot')
        result = grade_trial(path.parent.resolve(), row, dimensions, metrics, TASKS[slot['task']])
        if row.get('session_id') is not None:
            session = row['session_id'].strip()
            if session in sessions:
                raise ValueError('Each actual run needs a unique session identity')
            sessions.add(session)
            retained = {result['evidence'][name] for name in row['evidence_refs']}
            if traces.intersection(retained):
                raise ValueError('Retained run evidence was reused across sessions')
            traces.update(retained)
        results.append(result)
    settings = {key: document.get(key) for key in ('model_id', 'host_config', 'strict_version', 'reviewer')}
    if sessions and not all(map(nonblank, settings.values())):
        raise ValueError('Retain the model, host configuration, strict version and independent reviewer')
    comparison = compare(results, phase)
    for row in results:
        row['quality_score'] = json_number(row['quality_score'])
    return {'suite': SCHEMA, 'phase': phase, 'actual_runs': len(sessions), 'settings': settings, 'results': results,
            **comparison, 'scope': 'Operator-reviewed trial records for the tested tasks and configurations.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prep = commands.add_parser('prepare')
    prep.add_argument('--output', type=Path, required=True)
    prep.add_argument('--phase', choices=REPETITIONS, required=True)
    commands.add_parser('summarize').add_argument('--review', type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'prepare':
        print(prepare(args.output, args.phase))
    else:
        print(json.dumps(summarize(args.review), indent=2))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, TypeError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(2)
