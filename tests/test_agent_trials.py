"""The comparison of an agent with and without Mission Control: fair tasks, hidden tests and honest totals."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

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

    @unittest.skipUnless(sandbox.available(), 'bubblewrap is not installed')
    def test_the_sandbox_shows_only_the_workspace(self):
        workspace = self.root / 'app'
        workspace.mkdir()
        script = ('import os, socket\nprint(os.path.exists(' + repr(str(ROOT)) + '), os.listdir("/home/dev"), os.listdir("/home"))\n'
                  'open("made", "w").close()\n'
                  'try:\n    open("/usr/made", "w")\nexcept OSError:\n    print("read-only")\n')
        command = sandbox.base(workspace, network=False) + ['/usr/bin/python3', '-c', script]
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


if __name__ == '__main__':
    unittest.main()
