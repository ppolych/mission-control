"""Joined hints stay correct in other mission roots, with odd step ids, after interruptions and for recorded unknowns."""
import json
import shlex

from test_draft_in_mission import DRAFT
from test_next_step_advice import FIXED, Fixture
from test_request_draft import Fixture as RequestFixture
from test_retry_path import BROKEN, joined


class Roots(Fixture):
    def test_the_metrics_of_another_root_are_exported_from_it(self):
        self.begin(lambda data: None, start=False)
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work), '--mission', '.mission/v2')
        for command in (['start', '--step', 'fix'], ['red', '--step', 'fix']):
            self.ok(*command, '--mission', '.mission/v2')
        (self.work / 'app.py').write_text(FIXED, encoding='utf-8')
        self.ok('verify', '--step', 'fix', '--mission', '.mission/v2')
        self.ok('criterion-review', '--criterion', 'AC-1', '--verdict', 'supported', '--rationale', 'The test passes',
                '--evidence-ref', 'check:fix:0', '--evidence-kind', 'behavior', '--mission', '.mission/v2')
        note = self.ok('finish', '--mission', '.mission/v2').stderr
        self.assertIn('metrics --mission .mission/v2 >> .mission/v2/metrics.jsonl', note)


class Interrupted(Fixture):
    def test_a_safe_step_interrupted_before_any_change_is_started_again(self):
        self.begin()
        self.ok('resume')
        advice = self.advice()
        self.assertEqual(advice['argv'], ['start', '--step', 'fix'])
        self.assertIn('--revalidate', advice['note'])
        self.ok(*advice['argv'])
        self.ok('red', '--step', 'fix')

    def test_the_hint_and_its_note_name_the_same_start(self):
        self.begin()
        self.ok('red', '--step', 'fix')
        (self.work / 'app.py').write_text(BROKEN, encoding='utf-8')
        self.ok('resume')
        self.ok('start', '--step', 'fix', '--revalidate')
        self.refused('verify', '--step', 'fix')
        advice = self.advice()
        self.assertEqual(joined(advice['note'])[-1][0], advice['argv'])

    def test_work_recorded_as_unknown_gets_no_retry(self):
        self.begin(lambda data: data['steps'][0].update(retry='inspect'))
        self.ok('red', '--step', 'fix')
        (self.work / 'app.py').write_text(BROKEN, encoding='utf-8')
        self.refused('verify', '--step', 'fix')
        digest = json.loads(self.ok('recovery', '--step', 'fix').stdout)['digest']
        self.call('recover', '--step', 'fix', '--digest', digest, '--resolution', 'unknown', '--rationale', 'Not seen')
        self.assertNotIn('&&', self.refused('start', '--step', 'fix'))


class StepNames(Fixture):
    def test_ids_are_quoted_and_joined_to_the_option(self):
        for name in ('fix app', '-fix'):
            with self.subTest(name):
                self.setUp()
                self.begin(lambda data: data['steps'][0].update(id=name), start=False)
                self.ok('start', '--step=' + name)
                self.ok('red', '--step=' + name)
                (self.work / 'app.py').write_text(BROKEN, encoding='utf-8')
                note = self.refused('verify', '--step=' + name)
                (self.work / 'app.py').write_text(FIXED, encoding='utf-8')
                for command in joined(note)[-1]:
                    self.ok(*command)

    def test_a_needless_revalidate_names_start_only_where_it_works(self):
        self.begin()
        self.assertIn('already active', self.refused('start', '--step', 'fix', '--revalidate'))


class DraftReview(RequestFixture):
    def test_the_joined_init_is_complete(self):
        self.draft['steps'][0]['id'] = '-fix'
        command = joined(self.validate().stderr)[-1]
        self.assertEqual(command[0], ['init', '--contract', DRAFT, '--contract-review', 'REPLY_FILE'])
        self.assertEqual(command[1], shlex.split('start --step=-fix'))

    def test_a_revision_draft_gets_no_init_of_the_same_directory(self):
        state = self.work / '.mission/state'
        state.mkdir(parents=True, exist_ok=True)
        (state / 'progress.json').write_text('{}', encoding='utf-8')
        self.assertEqual(joined(self.validate().stderr), [])


class Plans(Fixture):
    def test_a_first_step_for_files_that_tests_need_is_not_called_shared(self):
        from mission_control.draft_problems import shared_files_note
        steps = [{'id': 'setup', 'test_first_exempt': {'kind': 'config'}, 'effects': {'writes': ['go.mod']}},
                 {'id': 'fix', 'effects': {'writes': ['go.mod', 'app.go']}}]
        self.assertEqual(shared_files_note({'steps': steps}), '')


class Excerpts(Fixture):
    def shown(self, *lines):
        from mission_control.checks import failure_excerpt
        return failure_excerpt('\n'.join(lines))

    def test_passing_tests_named_error_do_not_hide_the_failure(self):
        passing = [line for number in range(20) for line in (f'=== RUN   TestCase{number}', f'--- PASS: TestCase{number} (0.00s)')]
        text = self.shown('=== RUN   TestTotal', '    total_test.go:5: got 3, want 2', '--- FAIL: TestTotal (0.00s)', *passing,
                          '=== RUN   TestParseError', '--- PASS: TestParseError (0.00s)', 'FAIL', 'FAIL\tshop\t0.002s', 'FAIL')
        self.assertIn('got 3, want 2', text)

    def test_lines_that_only_draw_are_left_out(self):
        self.assertEqual(self.shown('=' * 70, 'FAIL: test_a', '-' * 70, '    ^^^^', 'KeyError: 1'), '| FAIL: test_a\n| KeyError: 1')

    def test_a_text_without_spaces_keeps_its_start(self):
        from mission_control.compact_handoff import start_of
        self.assertEqual(start_of('\u65e5' * 200), '\u65e5' * 120 + ' ...')
