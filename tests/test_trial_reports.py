"""What the trial reports claim: honest intervals, costs by phase, and tasks whose failures mean something."""
import json
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'evals/agent_trials'))
import grading  # noqa: E402
import intervals  # noqa: E402
import phases  # noqa: E402
import summary  # noqa: E402
import task_check  # noqa: E402


class Intervals(unittest.TestCase):
    def test_known_values(self):
        self.assertEqual([round(intervals.t_value(freedom), 3) for freedom in (1, 5, 11, 39)], [12.706, 2.571, 2.201, 2.023])
        self.assertEqual(intervals.rate(20, 30), [0.488, 0.808])
        self.assertEqual(intervals.rate(0, 6)[0], 0)
        self.assertIsNone(intervals.rate(0, 0))

    def test_the_task_is_the_unit(self):
        few = [[[0], [1]], [[1], [1]], [[0], [0]], [[1], [0]], [[0], [1]]]
        report = intervals.difference(few)
        self.assertEqual((report['tasks'], report['difference']), (5, 0.2))
        # Repeating every session does not add a task, so it must not make the interval narrower.
        self.assertEqual(intervals.difference([[first * 9, second * 9] for first, second in few]), report)

    def test_no_interval_is_invented_without_variation(self):
        for pairs in ([], [[[0], [1]]], [[[1], [1]]] * 6, [[[0], [1]]] * 3):
            report = intervals.difference(pairs)
            self.assertIsNone(report['interval'])
            self.assertTrue(report['reason'])

    def test_rounding_of_thirds_is_no_variation(self):
        report = intervals.difference([([1, 1, 0], [1, 1, 1]), ([0, 0, 0], [1, 0, 0])])
        self.assertEqual((report['difference'], report['interval']), (0.333, None))

    def test_equal_arms_are_rarely_called_different(self):
        source, alarms = random.Random(3), 0
        for _ in range(1000):
            pairs = []
            for _ in range(12):
                chance = source.choice((0.2, 0.5, 0.8))
                pairs.append([[int(source.random() < chance) for _ in range(3)] for _ in range(2)])
            found = intervals.difference(pairs)['interval']
            alarms += bool(found and (found[0] > 0 or found[1] < 0))
        self.assertLessEqual(alarms, 70)


class Report(unittest.TestCase):
    def report(self, right):
        """One session per task and arm; `right` holds the outcome of both arms."""
        slots = [{'id': f'{task}-{arm}', 'task': str(task), 'arm': arm, 'repetition': 1} for task in range(len(right)) for arm in ('none', 'panel')]
        records = [{'slot': slot['id'], 'attempt': 1, 'status': 'graded', 'correct': right[int(slot['task'])][slot['arm'] == 'panel'],
                    'claim': 'COMPLETE', 'ended': 'finished', 'cost_usd': 1, 'hidden': {'total': 1, 'failed': []}} for slot in slots]
        return summary.summarize({'digest': 'x', 'model': 'm', 'skill': {'version': '1'}, 'arms': ['none', 'panel'], 'slots': slots}, records)

    def test_a_small_difference_is_called_not_shown(self):
        text = summary.uncertainty(self.report([(False, True), (True, True), (True, True), (True, False), (False, True), (True, True)]))
        self.assertIn('none: 4 of 6 correct (95% interval 30 to 90%), 2 false completions', text)
        self.assertIn('panel minus none, correct: +17 points over 6 tasks', text)
        self.assertEqual(text.count('No difference is shown'), 2)

    def test_a_consistent_difference_is_not_hidden(self):
        report = self.report([(False, True)] * 11 + [(True, True)])
        self.assertGreater(report['pairs'][0]['correct']['interval'][0], 0)
        self.assertLess(report['pairs'][0]['false_completion']['interval'][1], 0)
        self.assertNotIn('No difference is shown', summary.uncertainty(report))

    def test_without_an_interval_only_an_equal_result_shows_no_difference(self):
        self.assertNotIn('No difference is shown', summary.uncertainty(self.report([(False, True)] * 6)))
        self.assertEqual(summary.uncertainty(self.report([(True, True)] * 6)).count('No difference is shown'), 2)


class Phases(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'trace.jsonl'

    def answer(self, number, text, error=False):
        return [{'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': f'call{number}', 'content': text, 'is_error': error}]}}]

    def request(self, number, command='', parent=None, **call):
        parts = [{'type': 'tool_use', 'id': f'call{number}', 'name': 'Agent' if call else 'Bash', 'input': call or {'command': command}}]
        row = {'type': 'assistant', 'parent_tool_use_id': parent, 'timestamp': f'2027-01-01T10:{number:02}:00.000Z',
               'message': {'id': f'm{number}', 'content': parts, 'usage': {'input_tokens': 1, 'cache_read_input_tokens': 9}}}
        # One request arrives as several rows that repeat its usage.
        return [row, json.loads(json.dumps(dict(row, message=dict(row['message'], content=[]))))]

    def read(self, requests, **result):
        rows = [row for found in requests for row in found] + ([dict({'type': 'result'}, **result)] if result else [])
        self.path.write_text('\n'.join(map(json.dumps, rows)) + '\nnot json\n', encoding='utf-8')
        return phases.read(self.path)

    def test_each_request_counts_once_in_the_phase_it_was_sent_in(self):
        found = self.read([
            self.request(0, 'cat README.md'), self.request(1, 'python3 "$M" validate --contract d.json'),
            self.request(2, 'python3 $M init --contract d.json && python3 $M start --step one'), self.request(3, 'edit'),
            self.request(4, 'python3 /opt/scripts/mission.py verify --step one && python3 /opt/scripts/mission.py finish'),
            self.request(5, description='Skeptic vote 1', prompt='Read the brief'), self.request(6, 'cat x', parent='call5'),
            self.request(7, 'mc start --step one --revalidate'), self.request(8, 'mc finish'), self.request(9, 'mc goal-review --verdict pass'),
            self.request(10)], written_at='2027-01-01T10:12:00.000Z')
        self.assertEqual({name: (row['requests'], row['seconds']) for name, row in found['phases'].items()}, {
            'reading': (2, 120), 'drafting': (1, 60), 'work': (2, 120), 'review': (3, 240), 'rework': (1, 60), 'closing': (1, 120)})
        self.assertEqual({name: row['context_tokens'] for name, row in found['roles'].items()}, {'main': 100, 'skeptic': 10})

    def test_a_session_without_the_controller_is_all_work(self):
        self.assertEqual(list(self.read([self.request(0, 'ls'), self.request(1, 'python3 run.py start')])['phases']), ['work'])

    def test_the_cost_is_split_between_the_main_agent_and_its_subagents(self):
        usage = {'input_tokens': 10, 'output_tokens': 4, 'cache_read_input_tokens': 100,
                 'cache_creation': {'ephemeral_5m_input_tokens': 0, 'ephemeral_1h_input_tokens': 5}}
        model = {'inputTokens': 20, 'outputTokens': 12, 'cacheReadInputTokens': 100, 'cacheCreationInputTokens': 5,
                 'cacheCreationEphemeral5mInputTokens': 0, 'cacheCreationEphemeral1hInputTokens': 5}
        self.assertEqual(self.read([], usage=usage, modelUsage={'small': model})['main_cost_share'], 0.5)

    def test_the_share_of_a_session_with_a_long_context_stays_unknown(self):
        usage = {'input_tokens': 10, 'cache_creation': {}}
        model = {'inputTokens': 20, 'cacheCreationEphemeral1hInputTokens': 0}
        row = self.request(0, 'ls')
        self.assertEqual(self.read([row], usage=usage, modelUsage={'small': model})['main_cost_share'], 0.5)
        for part in row:
            part['message']['usage']['cache_read_input_tokens'] = phases.LONG_CONTEXT
        self.assertIsNone(self.read([row], usage=usage, modelUsage={'small': model})['main_cost_share'])

    def test_work_starts_only_after_an_init_that_was_accepted(self):
        joined = 'python3 "$M" init --contract d.json && python3 "$M" start --step one; echo "exit=$?"'
        for text, error, phase in (('unknown check\nexit=2', False, 'drafting'), ('unknown check', True, 'drafting'), ('next: red\nexit=0', False, 'work')):
            with self.subTest(text):
                found = self.read([self.request(0, joined), self.answer(0, text, error), self.request(1, 'ls')])
                self.assertEqual(list(found['phases']), ['reading', phase])

    def test_a_mission_directory_before_the_command_hides_nothing(self):
        found = self.read([self.request(0, 'python3 "$M" --mission "my mission" start --step one'), self.request(1, 'mc --mission=.m finish'), self.request(2)])
        self.assertEqual(list(found['phases']), ['reading', 'work', 'review'])

    def test_what_the_trace_does_not_say_stays_unknown(self):
        found = self.read([self.request(0, 'ls')], usage={'input_tokens': 1}, modelUsage={'small': {'inputTokens': 1}})
        self.assertIsNone(found['main_cost_share'])
        self.assertIsNone(found['phases']['work']['seconds'])
        self.assertIsNone(self.read([self.request(0, 'ls')])['context_seen'])


class TaskCheck(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        tasks = mock.patch.object(grading, 'TASKS', self.root)
        tasks.start()
        self.addCleanup(tasks.stop)
        for name, text in {'request.md': 'The value\nis two.\n', 'base/app.py': 'VALUE = 1\n', 'wrong/app.py': 'VALUE = 3\n', 'solution/app.py': 'VALUE = 2\n',
                           'base/tests/__init__.py': '', 'base/tests/test_app.py': 'import unittest\nimport app\nclass Public(unittest.TestCase):\n    def test_is_a_number(self):\n'
                                                     '        self.assertIsInstance(app.VALUE, int)\n',
                           'hidden/test_hidden.py': 'import unittest\nimport app\nclass Hidden(unittest.TestCase):\n    def test_is_two(self):\n'
                                                    '        self.assertEqual(app.VALUE, 2)\n',
                           'basis.json': '{"test_is_two": ["The value is two."]}'}.items():
            path = self.root / 'small' / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding='utf-8')

    def write(self, name, text):
        (self.root / 'small' / name).write_text(text, encoding='utf-8')

    def problems(self, repeat=1):
        return task_check.check('small', repeat, isolated=False)['problems']

    def test_a_sound_task_has_no_problems(self):
        self.assertEqual(self.problems(), [])

    def test_a_test_needs_a_sentence_that_the_agent_can_read(self):
        self.write('basis.json', '{"test_is_two": ["The value is three."], "test_gone": ["The value is two."]}')
        self.assertEqual(self.problems(), ['test_gone: not a hidden test', 'test_is_two: the agent cannot read "The value is three."'])
        for text in ('{}', '{"test_is_two": []}'):
            self.write('basis.json', text)
            self.assertEqual(self.problems(), ['test_is_two: no sentence demands it'])

    def test_worked_answers_must_fail_and_pass_as_they_should(self):
        self.write('solution/app.py', 'VALUE = 4\n')
        self.write('wrong/app.py', 'VALUE = 2\n')
        self.assertEqual(self.problems(), ['the solution fails test_is_two', 'wrong passes, so the task asks for nothing'])

    def test_a_result_that_changes_between_runs_is_named(self):
        counter = self.root / 'count'
        counter.write_text('', encoding='utf-8')
        self.write('solution/app.py', f'from pathlib import Path\np = Path({str(counter)!r})\nVALUE = 2 if p.read_text() else 5\np.write_text("x")\n')
        found = task_check.check('small', 4, isolated=False, jobs=1)['problems']
        self.assertEqual(found, ['solution: not the same result every time: test_is_two', 'the solution fails test_is_two'])

    def test_a_kept_delivery_with_another_verdict_is_reported(self):
        output = self.root / 'out'
        grading.variant('small', 'solution', self.root)
        (output / 'runs').mkdir(parents=True)
        (self.root / 'small-solution').rename(output / 'runs/a-1')
        (output / 'runs/app').mkdir()
        (output / 'runs/a-1').rename(output / 'runs/app/app')
        (output / 'runs/app').rename(output / 'runs/a-1')
        row = {'slot': 'a', 'attempt': 1, 'task': 'small', 'status': 'graded', 'hidden': {'failed': []}, 'public': {'failed': []}}
        self.assertEqual(task_check.regrade(output, [row, dict(row, slot='gone')], isolated=False), {'regraded': 1, 'missing': 1, 'changed': []})
        old = dict(row, hidden={'failed': ['test_is_two']})
        self.assertEqual(task_check.regrade(output, [old], isolated=False)['changed'],
                         [{'slot': 'a', 'task': 'small', 'before': ['test_is_two'], 'now': []}])

    def test_every_real_hidden_test_follows_from_something_the_agent_can_read(self):
        with mock.patch.object(grading, 'TASKS', ROOT / 'evals/agent_trials/tasks'):
            self.assertEqual({task: task_check.basis_problems(task) for task in grading.task_names()}, dict.fromkeys(grading.task_names(), []))
            self.assertEqual(len(grading.task_names()), 6)


if __name__ == '__main__':
    unittest.main()
