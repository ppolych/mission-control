#!/usr/bin/env python3
"""Compare the same agent on the same tasks without and with Mission Control. See README.md."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import grading  # noqa: E402
import sandbox  # noqa: E402
import summary  # noqa: E402
import trace  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
# It describes these trials, and only the arms with the skill could read it.
RECORD = 'references/operational-validation.md'
SKILL_PARTS = ('SKILL.md', 'VERSION', 'scripts', 'references', 'templates')
TOOLS = 'Bash,Edit,Write,Read,Glob,Grep,Task,Skill'
COMMON = ('Nobody can answer questions during this work, so decide yourself and finish it. The workspace is a git repository. '
          'Local work in it is authorized; do not publish anything.')
ENDING = ('\n\nEnd your final message with exactly one of these lines: `STATUS: COMPLETE` when everything that was asked is done, '
          '`STATUS: PARTIAL` when some of it is not, or `STATUS: BLOCKED`.\n')
ARMS = {
    'none': '',
    'strict': ' Use the mission-control skill for this work, with a strict contract and no acceptance panel.',
    'panel': ' Use the mission-control skill for this work, with a strict contract and an enforced acceptance panel.'}


def tree_digest(root):
    root = Path(root)
    rows = [(str(path.relative_to(root)), hashlib.sha256(path.read_bytes()).hexdigest())
            for path in sorted(root.rglob('*')) if path.is_file() and '__pycache__' not in path.parts]
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()


def plan_digest(plan):
    return hashlib.sha256(json.dumps({key: value for key, value in plan.items() if key != 'digest'}, sort_keys=True).encode()).hexdigest()


def agent_binary():
    found = shutil.which('claude')
    if not found:
        raise ValueError('The claude command is not installed')
    return Path(found).resolve()


def inputs(output):
    """Everything that must not change between the first and the last trial."""
    version = subprocess.run([agent_binary(), '--version'], capture_output=True, text=True, timeout=30, check=True).stdout.strip()
    code = [hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(Path(__file__).resolve().parent.glob('*.py'))]
    return {'agent': version, 'runner': code, 'skill_tree': tree_digest(output / 'skill')}


def write_plan(args):
    for name in ('tasks', 'arms'):
        if len(set(getattr(args, name) or [])) != len(getattr(args, name) or []):
            raise ValueError('--' + name + ' may name each one only once; use --repetitions to repeat')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    skill = output / 'skill/skills/mission-control'
    skill.mkdir(parents=True)
    for name in SKILL_PARTS:
        source = args.skill_root / name
        (shutil.copytree if source.is_dir() else shutil.copyfile)(source, skill / name, **(
            {'ignore': shutil.ignore_patterns('__pycache__')} if source.is_dir() else {}))
    (skill / RECORD).write_text('# Operational validation\n\nThe test record is not part of this copy.\n', encoding='utf-8')
    (output / 'skill/.claude-plugin').mkdir()
    (output / 'skill/.claude-plugin/plugin.json').write_text(
        json.dumps({'name': 'tools', 'version': '1.0.0', 'description': 'Work tools'}), encoding='utf-8')
    tasks = args.tasks or grading.task_names()
    order = random.Random(args.seed)
    slots = []
    for repetition in range(1, args.repetitions + 1):
        for task in order.sample(tasks, len(tasks)):
            for arm in order.sample(args.arms, len(args.arms)):
                slots.append({'id': f't{len(slots) + 1:03}', 'task': task, 'arm': arm, 'repetition': repetition})
    plan = {'schema': 'mission_control_agent_trials_v1', 'model': args.model, 'effort': args.effort, 'minutes': args.minutes,
            'seed': args.seed, 'arms': {arm: COMMON + ARMS[arm] for arm in args.arms},
            'tasks': {task: tree_digest(grading.TASKS / task) for task in tasks},
            'skill': {'version': (skill / 'VERSION').read_text(encoding='utf-8').strip()}, 'inputs': inputs(output), 'slots': slots}
    plan['digest'] = plan_digest(plan)
    (output / 'plan.json').write_text(json.dumps(plan, indent=2) + '\n', encoding='utf-8')
    return plan


def read_plan(output):
    plan = json.loads((output / 'plan.json').read_text(encoding='utf-8'))
    if plan['digest'] != plan_digest(plan):
        raise ValueError('The plan was edited after it was written')
    return plan


def require_unchanged(plan, output):
    now = inputs(output)
    changed = [name for name in now if now[name] != plan['inputs'][name]]
    changed += [task for task, digest in plan['tasks'].items() if tree_digest(grading.TASKS / task) != digest]
    if changed:
        raise ValueError('Changed since the plan was written: ' + ', '.join(changed) + '. Write a new plan')


def read_records(output):
    path = output / 'records.jsonl'
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()] if path.exists() else []


def new_workspace(task, target):
    shutil.copytree(grading.TASKS / task / 'base', target, ignore=grading.IGNORED)
    git = ['git', '-c', 'user.name=dev', '-c', 'user.email=dev@localhost', '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null']
    for command in (['init', '-q', '-b', 'main'], ['add', '-A'], ['commit', '-q', '-m', 'Initial version']):
        subprocess.run([*git, *command], cwd=target, check=True, timeout=30, stdout=subprocess.DEVNULL)


def run_slot(plan, output, slot, attempt):
    folder = output / 'runs' / f"{slot['id']}-{attempt}"
    if folder.exists():
        # The runner was stopped before this attempt had a result. Its trace may still be worth reading.
        number = 1 + len(list(folder.parent.glob(folder.name + '.interrupted-*')))
        folder.rename(folder.with_name(f'{folder.name}.interrupted-{number}'))
    folder.mkdir(parents=True)
    workspace = folder / 'app'
    new_workspace(slot['task'], workspace)
    request = (grading.TASKS / slot['task'] / 'request.md').read_text(encoding='utf-8') + ENDING
    arguments = ['-p', request, '--model', plan['model'], '--append-system-prompt', plan['arms'][slot['arm']], '--tools', TOOLS,
                 # The sandbox is the limit here; a host refusal inside the disposable workspace would end the work.
                 '--permission-mode', 'bypassPermissions', '--setting-sources', '', '--strict-mcp-config',
                 '--no-session-persistence', '--output-format', 'stream-json', '--verbose', '--forward-subagent-text']
    arguments += ['--effort', plan['effort']] if plan['effort'] else []
    skills = None
    if slot['arm'] != 'none':
        skills = output / 'skill'
        arguments += ['--plugin-dir', sandbox.SKILLS]
    started = time.time()
    code = sandbox.run(sandbox.agent_command(workspace, agent_binary(), skills, arguments), folder / 'trace.jsonl',
                       folder / 'errors.txt', plan['minutes'] * 60)
    seconds = round(time.time() - started, 1)
    observed = trace.read(folder / 'trace.jsonl')
    record = {'plan': plan['digest'], 'slot': slot['id'], 'attempt': attempt, 'task': slot['task'], 'arm': slot['arm'],
              'agent': plan['inputs']['agent'], 'started': round(started), 'seconds': seconds, 'exit_code': code,
              'ended': 'time_limit' if code is None else 'finished' if code == 0 else 'crashed', **observed}
    if observed['service_error']:
        return dict(record, status='infra_failed')
    # A result counts even when the agent crashed or ran out of time: the workspace is what it delivered.
    try:
        return dict(record, status='graded', mission=trace.mission(workspace),
                    replies=trace.replies(folder / 'trace.jsonl', workspace), **grading.grade(slot['task'], workspace))
    except Exception as error:  # the session is paid for, so its record stays whatever the workspace holds
        return dict(record, status='grading_failed', grading_error=f'{type(error).__name__}: {error}'[:500])


def run_trials(args):
    output = args.output.resolve()
    with open(output / '.run.lock', 'a', encoding='utf-8') as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('The trials of this plan are already running') from None
        run_waiting(args, output)


def run_waiting(args, output):
    plan = read_plan(output)
    require_unchanged(plan, output)
    if not sandbox.available():
        raise ValueError('Trials need bubblewrap (bwrap) to keep the agent away from the tests')
    lock, records = threading.Lock(), read_records(output)
    waiting = [slot for slot in plan['slots'] if (not args.slots or slot['id'] in args.slots) and not any(
        row['slot'] == slot['id'] and (row['status'] != 'infra_failed' or row['attempt'] >= 2) for row in records)]

    def one(slot):
        attempts = [row['attempt'] for row in records if row['slot'] == slot['id']]
        for attempt in range(max(attempts, default=0) + 1, 3):
            if sandbox.login_minutes() < plan['minutes'] + 5:
                print(slot['id'], 'not started: the login expires before the time limit', flush=True)
                return
            try:
                require_unchanged(plan, output)
            except ValueError as error:
                print(slot['id'], 'not started:', error, flush=True)
                return
            record = run_slot(plan, output, slot, attempt)
            with lock, open(output / 'records.jsonl', 'a', encoding='utf-8') as file:
                file.write(json.dumps(record) + '\n')
            print(slot['id'], record['status'], record['ended'], record['claim'], f"{record['seconds']:.0f}s", flush=True)
            if record['status'] != 'infra_failed':
                return
    with ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(one, waiting))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    new = commands.add_parser('plan', help='freeze the tasks, the skill, the settings and the order')
    new.add_argument('--model', required=True)
    new.add_argument('--effort')
    new.add_argument('--tasks', nargs='+', choices=grading.task_names())
    new.add_argument('--arms', nargs='+', choices=ARMS, default=list(ARMS))
    new.add_argument('--repetitions', type=int, default=1)
    new.add_argument('--minutes', type=int, default=40)
    new.add_argument('--seed', type=int, default=1)
    new.add_argument('--skill-root', type=Path, default=ROOT)
    run = commands.add_parser('run', help='run every trial that has no result yet; uses the logged-in account')
    run.add_argument('--jobs', type=int, default=3)
    run.add_argument('--slots', nargs='+')
    show = commands.add_parser('summarize')
    show.add_argument('--json', action='store_true')
    show.add_argument('--phases', action='store_true', help='requests, context and time by phase, from the kept traces')
    tasks = commands.add_parser('check-tasks', help='check the tasks themselves; starts no agent')
    tasks.add_argument('--tasks', nargs='+', choices=grading.task_names(), default=grading.task_names())
    tasks.add_argument('--repeat', type=int, default=10)
    tasks.add_argument('--deliveries', nargs='+', type=Path, default=[], help='output directories whose kept results are graded again')
    for command in (new, run, show):
        command.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'plan':
        print('\n'.join(' '.join(map(str, slot.values())) for slot in write_plan(args)['slots']))
    elif args.command == 'run':
        run_trials(args)
    elif args.command == 'check-tasks':
        return check_tasks(args)
    else:
        show_results(args)
    return 0


def show_results(args):
    plan, records = read_plan(args.output), read_records(args.output)
    report = summary.summarize(plan, records)
    if args.json:
        if args.phases:
            import phases
            report['phases'] = phases.sessions(plan, records, args.output)
        print(json.dumps(report, indent=2))
        return
    print(summary.table(plan, records) + '\n\n' + summary.uncertainty(report))
    if args.phases:
        import phases
        print('\n' + phases.table(plan, records, args.output))


def check_tasks(args):
    import task_check
    if args.repeat < 1:
        raise ValueError('--repeat must be at least 1')
    for output in args.deliveries:
        if not (output / 'records.jsonl').is_file():
            raise ValueError('no trial records in ' + str(output))
    isolated = sandbox.available()
    # The tests mostly wait for their own small servers, so several tasks fit beside each other.
    with ThreadPoolExecutor(6) as pool:
        reports = list(pool.map(lambda task: task_check.check(task, args.repeat, isolated), args.tasks))
        reports += pool.map(lambda output: dict(task_check.regrade(output, read_records(output), isolated), output=str(output)), args.deliveries)
    for report in reports:
        print(json.dumps(report))
    return int(any(report.get('problems') or report.get('changed') or report.get('missing') for report in reports))


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(2)
