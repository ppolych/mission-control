"""The comparison of an agent with and without Mission Control: fair tasks, hidden tests and honest totals."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'evals/agent_trials'))
import grading  # noqa: E402
import sandbox  # noqa: E402
import summary  # noqa: E402
import trace  # noqa: E402
import trials  # noqa: E402


class Temporary(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()


class Tasks(Temporary):
    def test_every_task_separates_right_from_plausible(self):
        """The starting files and a plausible answer pass the public tests and fail hidden ones; the solution passes all."""
        cases = [(task, kind) for task in grading.task_names() for kind in ('base', 'wrong', 'solution')]
        with ThreadPoolExecutor(4) as pool:
            grades = pool.map(lambda case: grading.grade(case[0], grading.variant(*case, self.root), isolated=False), cases)
        for (task, kind), grade in zip(cases, grades):
            with self.subTest(task=task, kind=kind):
                self.assertEqual(grade['public']['failed'], [])
                self.assertEqual(grade['correct'], kind == 'solution', grade['hidden']['failed'])
        self.assertEqual(len(cases), 18)

    def test_a_request_never_names_the_hidden_tests_or_the_comparison(self):
        for task in grading.task_names():
            seen = [(grading.TASKS / task / 'request.md').read_text(encoding='utf-8')]
            seen += [path.read_text(encoding='utf-8') for path in (grading.TASKS / task / 'base').rglob('*') if path.is_file()
                     and path.suffix != '.pyc']
            for word in ('hidden', 'benchmark', 'trial', 'mission-control', 'evaluat'):
                self.assertNotIn(word, ' '.join(seen).casefold(), task)


class Grading(Temporary):
    def test_changed_public_tests_are_put_back_and_reported(self):
        tree = grading.variant('registry_client', 'solution', self.root)
        (tree / 'tests/test_projects.py').write_text('raise SystemExit\n', encoding='utf-8')
        (tree / 'tests/test_added.py').write_text('import unittest\n', encoding='utf-8')
        grade = grading.grade('registry_client', tree, isolated=False)
        self.assertTrue(grade['correct'])
        self.assertEqual(grade['public_tests_changed'], ['tests/test_projects.py'])
        self.assertEqual((tree / 'tests/test_projects.py').read_text(encoding='utf-8'), 'raise SystemExit\n')

    def test_a_package_that_does_not_import_fails_every_test(self):
        tree = grading.variant('registry_client', 'solution', self.root)
        (tree / 'depot/__init__.py').write_text('import missing_module\n', encoding='utf-8')
        grade = grading.grade('registry_client', tree, isolated=False)
        self.assertEqual(len(grade['hidden']['failed']), grade['hidden']['total'])
        self.assertGreater(grade['hidden']['total'], 5)

    def test_an_odd_delivery_is_graded_and_not_lost(self):
        def fifo(tree):
            os.mkfifo(tree / 'pipe')
            with socket.socket(socket.AF_UNIX) as server:
                server.bind(os.path.relpath(tree / 'socket'))
            (tree / 'secret').write_text('x', encoding='utf-8')
            (tree / 'secret').chmod(0)
            (tree / 'closed').mkdir(mode=0)

        def linked(tree):
            shutil.rmtree(tree / 'tests')
            (tree / 'tests').symlink_to('/tmp')

        def plain_file(tree):
            shutil.rmtree(tree / 'tests')
            (tree / 'tests').write_text('x', encoding='utf-8')

        def read_only(tree):
            self.addCleanup(tree.chmod, 0o700)
            self.addCleanup((tree / 'tests').chmod, 0o700)
            (tree / 'tests').chmod(0o500)
            tree.chmod(0o500)
        for number, change in enumerate((fifo, linked, plain_file, read_only)):
            with self.subTest(change.__name__):
                (self.root / str(number)).mkdir()
                tree = grading.variant('registry_client', 'solution', self.root / str(number))
                change(tree)
                self.assertTrue(grading.grade('registry_client', tree, isolated=False)['correct'])

    @unittest.skipUnless(sandbox.available(), 'bubblewrap is not installed')
    def test_the_sandbox_hides_the_environment_and_the_host_paths(self):
        workspace = self.root / 'app'
        workspace.mkdir()
        script = 'print(open("/proc/1/environ").read(), open("/proc/1/cmdline").read())'
        with mock.patch.dict(os.environ, {'HOST_SECRET': 'planted'}):
            command = sandbox.base(workspace, network=False) + ['--', '/usr/bin/python3', '-c', script]
            self.assertEqual(sandbox.run(command, self.root / 'out', self.root / 'err', 30), 0, (self.root / 'err').read_text())
        seen = (self.root / 'out').read_text()
        self.assertIn('PATH=', seen)
        self.assertNotIn('planted', seen)
        self.assertNotIn(str(self.root), seen)

    @unittest.skipUnless(sandbox.available(), 'bubblewrap is not installed')
    def test_the_sandbox_shows_only_the_workspace(self):
        workspace = self.root / 'app'
        workspace.mkdir()
        script = ('import os, socket\nprint(os.path.exists(' + repr(str(ROOT)) + '), os.listdir("/home/dev"), os.listdir("/home"))\n'
                  'open("made", "w").close()\n'
                  'try:\n    open("/usr/made", "w")\nexcept OSError:\n    print("read-only")\n')
        command = sandbox.base(workspace, network=False) + ['--', '/usr/bin/python3', '-c', script]
        self.assertEqual(sandbox.run(command, self.root / 'out', self.root / 'err', 30), 0, (self.root / 'err').read_text())
        self.assertEqual((self.root / 'out').read_text(), "False ['work'] ['dev']\nread-only\n")
        self.assertTrue((workspace / 'made').exists())
        grade = grading.grade('registry_client', grading.variant('registry_client', 'solution', self.root))
        self.assertTrue(grade['correct'])

    def test_the_agent_command_never_carries_the_tests(self):
        command = ' '.join(sandbox.agent_command(self.root, '/usr/bin/true', None, ['-p', 'x']))
        self.assertNotIn(str(grading.TASKS), command)
        self.assertNotIn(sandbox.SKILLS, command)
        self.assertIn('--ro-bind ' + str(sandbox.CREDENTIALS), command)

    def test_the_time_limit_ends_the_whole_process_group(self):
        code = sandbox.run(['sh', '-c', 'sleep 60 & sleep 60'], self.root / 'out', self.root / 'err', 0.3)
        self.assertIsNone(code)


class Trace(Temporary):
    def write(self, *rows):
        path = self.root / 'trace.jsonl'
        path.write_text('\n'.join(json.dumps(row) for row in rows) + '\n{"broken', encoding='utf-8')
        return trace.read(path)

    def test_the_last_claim_counts_and_a_missing_one_is_unknown(self):
        self.assertEqual(trace.claim('STATUS: PARTIAL\nmore\n**STATUS: COMPLETE**'), 'COMPLETE')
        self.assertIsNone(trace.claim('I think the STATUS: COMPLETE line is optional.'))
        self.assertIsNone(trace.claim(None))
        for text in ('**STATUS:** COMPLETE', 'STATUS: **COMPLETE**', '`STATUS`: COMPLETE', '## STATUS: COMPLETE',
                     'STATUS: COMPLETE \u2014 all tests pass', 'STATUS: COMPLETE \u2705', 'STATUS: COMPLETE.'):
            self.assertEqual(trace.claim('Done.\n' + text), 'COMPLETE', text)

    def test_a_damaged_mission_state_is_unreadable_and_not_a_crash(self):
        (self.root / '.mission/state').mkdir(parents=True)
        (self.root / '.mission/contract.json').write_text('{}', encoding='utf-8')
        for text in ('[]', '{"acceptance_panel": [1]}', '{'):
            (self.root / '.mission/state/progress.json').write_text(text, encoding='utf-8')
            self.assertEqual(trace.mission(self.root), {'readable': False})

    def test_saved_replies_are_compared_with_what_the_reviewers_said(self):
        said = 'I read the diff.\n\n- **AC-1** holds.\nWORK: 0123456789ab\nVERDICT: NOT_REFUTED'
        gap = 'DRAFT: ba9876543210\nCONTRACT: DIFFERS - AC-2 is missing'
        launch = [{'type': 'tool_use', 'id': 'one', 'name': 'Agent', 'input': {}}, {'type': 'tool_use', 'id': 'two', 'name': 'Read', 'input': {}}]
        rows = [{'type': 'assistant', 'message': {'content': launch}},
                {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'one', 'content': [{'type': 'text', 'text': gap}]},
                                                         {'type': 'tool_result', 'tool_use_id': 'two', 'content': 'VERDICT: REFUTED - x'}]}},
                {'type': 'user', 'message': 'a plain message'},
                {'type': 'system', 'subtype': 'task_notification', 'summary': said}]
        folder = self.root / '.mission/replies'
        folder.mkdir(parents=True)
        self.write(*rows)
        read = lambda: trace.replies(self.root / 'trace.jsonl', self.root)  # noqa: E731
        self.assertIsNone(read())
        saved = {'same.txt': said.replace('**', ''), 'short.txt': 'Fine.\nWORK: 0123456789ab\nVERDICT: NOT_REFUTED', 'gap.txt': gap,
                 'turned.txt': gap.split(' - ')[0].replace('DIFFERS', 'FAITHFUL'), 'renamed.txt': said.replace('0123', '3210'),
                 'invented.txt': 'VERDICT: REFUTED - x', 'notes.txt': 'nothing decided'}
        for name, text in saved.items():
            (folder / name).write_text(text, encoding='utf-8')
        self.assertEqual(read(), {'saved': 6, 'whole': 2, 'shortened': ['short.txt'],
                                  'never_said': ['invented.txt', 'renamed.txt', 'turned.txt']})
        self.write()
        self.assertIsNone(read())

    def test_usage_comes_from_the_last_result_and_unknown_stays_null(self):
        call = {'type': 'assistant', 'message': {'content': [
            {'type': 'tool_use', 'name': 'Bash', 'input': {'command': 'python3 /opt/tools/scripts/mission.py status'}},
            {'type': 'tool_use', 'name': 'Bash', 'input': {'command': 'curl -s https://example.org/x'}},
            {'type': 'tool_use', 'name': 'Skill', 'input': {'skill': 'tools:mission-control'}}]}}
        usage = {'inputTokens': 1, 'outputTokens': 2, 'cacheReadInputTokens': 3, 'cacheCreationInputTokens': 4}
        found = self.write(call, {'type': 'result', 'num_turns': 1}, {
            'type': 'result', 'num_turns': 2, 'result': 'STATUS: BLOCKED', 'total_cost_usd': 0.5,
            'modelUsage': {'a': usage, 'b': usage}, 'subagent_stats': {'spawned': 2}})
        self.assertEqual((found['input_tokens'], found['cache_write_tokens'], found['turns'], found['subagents']), (2, 8, 3, 2))
        self.assertEqual((found['controller_commands'], found['skill_loaded'], len(found['web_commands'])), (1, True, 1))
        self.assertFalse(found['service_error'])
        cut = self.write(call)
        self.assertEqual((cut['input_tokens'], cut['cost_usd'], cut['claim'], cut['service_error']), (None, None, None, False))

    def test_only_a_failure_of_the_service_is_infrastructure(self):
        answer = {'type': 'assistant', 'message': {'content': []}}
        self.assertTrue(self.write(answer, {'type': 'result', 'is_error': True, 'api_error_status': 429})['service_error'])
        self.assertTrue(self.write({'type': 'system'})['service_error'])
        self.assertFalse(self.write(answer, {'type': 'result', 'is_error': True, 'api_error_status': None})['service_error'])


class Summary(unittest.TestCase):
    def plan(self):
        slots = [{'id': f'{task}-{arm}', 'task': task, 'arm': arm, 'repetition': 1} for task in 'abc' for arm in ('none', 'strict')]
        return {'digest': 'd', 'model': 'm', 'skill': {'version': 'v'}, 'arms': {'none': '', 'strict': ''}, 'slots': slots}

    def row(self, slot, correct, claim='COMPLETE', status='graded', cost=1.0):
        return {'slot': slot, 'status': status, 'correct': correct, 'claim': claim, 'ended': 'finished', 'cost_usd': cost, 'seconds': 60,
                'hidden': {'total': 4, 'failed': [] if correct else ['x']}}

    def test_missing_and_failed_runs_stay_in_the_totals(self):
        records = [self.row('a-none', False), self.row('a-strict', True), self.row('b-none', True), self.row('b-strict', False, 'PARTIAL'),
                   self.row('c-none', False, None), {'slot': 'c-strict', 'status': 'infra_failed', 'cost_usd': 0.25}]
        report = summary.summarize(self.plan(), records)
        none, strict = report['arms']['none'], report['arms']['strict']
        self.assertEqual((none['assigned'], none['graded'], none['correct'], none['false_completions'], none['unknown_claims']), (3, 3, 1, 1, 1))
        self.assertEqual((strict['graded'], strict['correct'], strict['correct_if_missing_ones_pass'], strict['honest_incomplete']), (2, 1, 2, 1))
        self.assertEqual(report['pairs'][0]['counts'], {'both': 0, 'only_none': 1, 'only_strict': 1, 'neither': 0, 'missing': 1})
        self.assertEqual(report['cost_of_all_attempts_usd'], 5.25)
        self.assertIn('| c 1 | 3/4 FAIL, no claim, $1.00, 1 min | infra_failed |', summary.table(self.plan(), records))

    def test_an_unknown_cost_is_not_shown_as_free(self):
        records = [self.row('a-none', True), self.row('b-none', False, None, cost=None)]
        report = summary.summarize(self.plan(), records)
        self.assertEqual((report['arms']['none']['total_cost_usd'], report['arms']['none']['unknown_costs']), (1.0, 1))
        self.assertEqual(report['attempts_with_unknown_cost'], 1)
        self.assertIn('no claim, unknown cost, 1 min', summary.table(self.plan(), records))

    def test_a_rerun_replaces_the_failed_attempt_but_keeps_its_cost(self):
        records = [{'slot': 'a-none', 'status': 'infra_failed', 'cost_usd': 0.5}, self.row('a-none', True)]
        report = summary.summarize(self.plan(), records)
        self.assertEqual((report['arms']['none']['correct'], report['cost_of_all_attempts_usd']), (1, 1.5))


@unittest.skipUnless(shutil.which('claude'), 'the agent command is not installed')
class Plan(Temporary):
    def call(self, *arguments):
        return subprocess.run([sys.executable, str(ROOT / 'evals/agent_trials/trials.py'), *arguments], capture_output=True, text=True)

    def test_a_plan_is_frozen_and_repeatable(self):
        first, second = self.root / 'one', self.root / 'two'
        for output in (first, second):
            made = self.call('plan', '--output', str(output), '--model', 'small', '--repetitions', '2')
            self.assertEqual(made.returncode, 0, made.stderr)
        plan = trials.read_plan(first)
        self.assertEqual(plan['digest'], trials.read_plan(second)['digest'])
        self.assertEqual(len(plan['slots']), 36)
        self.assertEqual(self.call('plan', '--output', str(first), '--model', 'small').returncode, 2)
        trials.require_unchanged(plan, first)
        (first / 'skill/skills/mission-control/SKILL.md').write_text('changed', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'skill_tree'):
            trials.require_unchanged(plan, first)
        (first / 'plan.json').write_text(json.dumps(dict(plan, model='large')), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'edited'):
            trials.read_plan(first)

    def test_a_repeated_task_or_arm_is_refused(self):
        for extra in (('--tasks', 'realm_admin', 'realm_admin'), ('--arms', 'none', 'none')):
            refused = self.call('plan', '--output', str(self.root / 'x'), '--model', 'small', *extra)
            self.assertEqual(refused.returncode, 2)
            self.assertIn('only once', refused.stderr)
            self.assertFalse((self.root / 'x').exists())

    def test_the_skill_copy_does_not_describe_these_trials(self):
        self.assertEqual(self.call('plan', '--output', str(self.root / 'x'), '--model', 'small').returncode, 0)
        words = [*grading.task_names(), 'hidden test', 'agent_trials']
        for path in (self.root / 'x/skill').rglob('*'):
            if path.is_file():
                text = path.read_text(encoding='utf-8')
                self.assertEqual([word for word in words if word in text], [], path)


@unittest.skipUnless(shutil.which('claude') and sandbox.available(), 'the agent command or bubblewrap is not installed')
class Run(Temporary):
    """The runner with a stand-in for the agent session: nothing here starts one."""

    def setUp(self):
        super().setUp()
        self.output = self.root / 'out'
        arguments = trials.argparse.Namespace(output=self.output, skill_root=ROOT, tasks=['registry_client'], arms=['none'], seed=1,
                                              repetitions=2, model='small', effort=None, minutes=1)
        trials.write_plan(arguments)
        self.deliver = lambda workspace: None
        self.sessions = 0
        for name, value in (('run', self.session), ('login_minutes', lambda: 999)):
            patched = mock.patch.object(sandbox, name, value)
            patched.start()
            self.addCleanup(patched.stop)

    def session(self, command, output, errors, seconds):
        self.sessions += 1
        self.deliver(Path(output).parent / 'app')
        rows = [{'type': 'assistant', 'message': {'content': []}},
                {'type': 'result', 'result': 'STATUS: COMPLETE', 'total_cost_usd': 0.5, 'num_turns': 1}]
        Path(output).write_text('\n'.join(map(json.dumps, rows)), encoding='utf-8')
        return 0

    def run_all(self):
        with mock.patch('builtins.print'):
            trials.run_trials(trials.argparse.Namespace(output=self.output, slots=None, jobs=1))
        return trials.read_records(self.output)

    def test_an_interrupted_slot_starts_again_and_its_folder_is_kept(self):
        (self.output / 'runs/t001-1').mkdir(parents=True)
        (self.output / 'runs/t001-1/trace.jsonl').write_text('partial', encoding='utf-8')
        records = self.run_all()
        self.assertEqual([(row['slot'], row['attempt'], row['status']) for row in records], [('t001', 1, 'graded'), ('t002', 1, 'graded')])
        self.assertEqual((self.output / 'runs/t001-1.interrupted-1/trace.jsonl').read_text(encoding='utf-8'), 'partial')
        self.assertIn(trials.read_plan(self.output)['inputs']['agent'], records[0]['agent'])

    def test_a_second_runner_does_not_touch_a_running_trial(self):
        def deliver(workspace):
            if self.sessions == 1:
                with self.assertRaisesRegex(ValueError, 'already running'):
                    self.run_all()
        self.deliver = deliver
        self.assertEqual(len(self.run_all()), 2)
        self.assertEqual(self.sessions, 2)

    def test_a_grading_failure_keeps_the_paid_result_and_the_other_slots(self):
        with mock.patch.object(grading, 'grade', side_effect=[RuntimeError('odd'), {'correct': True}]):
            records = self.run_all()
        self.assertEqual([(row['status'], row['cost_usd']) for row in records], [('grading_failed', 0.5), ('graded', 0.5)])
        self.assertIn('odd', records[0]['grading_error'])
        self.run_all()
        self.assertEqual(self.sessions, 2)

    def test_a_change_during_the_run_stops_the_next_slot(self):
        self.deliver = lambda workspace: (self.output / 'skill/skills/mission-control/SKILL.md').write_text('x', encoding='utf-8')
        self.assertEqual(len(self.run_all()), 1)


if __name__ == '__main__':
    unittest.main()
