"""The advice and the refusals name a next command that works, and the controller's own files are never work."""
import json

from decided_template import without_request
from test_acceptance_panel import BLOCKING, PanelFixture
from test_draft_in_mission import DRAFT, DraftFixture

FINDING = json.dumps(dict(json.loads(BLOCKING), overall_correctness='patch is correct'))
FIXED = 'def value():\n    return 2\n'


class Fixture(DraftFixture):
    ignored = None

    def repository(self):
        super().repository()
        if self.ignored:
            (self.work / '.gitignore').write_text(self.ignored, encoding='utf-8')
            self.git('commit', '-q', '-a', '-m', 'ignore less')

    def begin(self, change=lambda data: None, start=True):
        self.repository()
        data = without_request(json.loads((self.work / DRAFT).read_text(encoding='utf-8')))
        change(data)
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        if start:
            self.ok('start', '--step', 'fix')

    def refused(self, *args):
        result = self.call(*args)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        return result.stdout + result.stderr

    def advice(self, *args):
        return json.loads(self.ok('status', *args).stdout)['next_action']

    def second(self, data, **fields):
        step = json.loads(json.dumps(data['steps'][0]))
        step.update({'id': 'second', 'depends_on': ['fix']}, **fields)
        data['steps'].append(step)


class TestFirst(Fixture):
    def test_work_done_before_start_is_led_to_a_command_that_completes_it(self):
        self.repository()
        (self.work / 'app.py').write_text(FIXED, encoding='utf-8')
        self.ok('init', '--contract', self.plain(), '--workspace', str(self.work))
        self.ok('start', '--step', 'fix')
        self.assertIn('--already-satisfied', self.refused('red', '--step', 'fix'))
        self.ok('prove', '--step', 'fix')
        advice = self.advice()
        self.assertEqual(advice['argv'], ['verify', '--step', 'fix', '--already-satisfied', '--rationale', 'TEXT'])
        self.ok(*advice['argv'])

    def plain(self):
        data = without_request(json.loads((self.work / DRAFT).read_text(encoding='utf-8')))
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        return DRAFT

    def test_a_regression_test_added_for_a_refutation_can_be_confirmed(self):
        self.begin()
        self.ok('red', '--step', 'fix')
        (self.work / 'app.py').write_text(FIXED, encoding='utf-8')
        self.finish()
        test = self.work / 'test_app.py'
        test.write_text(test.read_text(encoding='utf-8') + '\n    def test_again(self):\n        self.assertEqual(value() + 1, 3)\n', encoding='utf-8')
        self.ok('start', '--step', 'fix', '--revalidate')
        self.assertIn('prove', self.refused('red', '--step', 'fix'))
        self.assertEqual(self.advice()['argv'], ['prove', '--step', 'fix'])
        self.ok('prove', '--step', 'fix')
        self.assertEqual(self.advice()['argv'], ['verify', '--step', 'fix'])
        self.ok('verify', '--step', 'fix')
        state = json.loads(self.ok('status').stdout)
        self.assertEqual(state['steps']['fix']['discipline_outcome']['red_green'], 'confirmed_against_base')

    def test_unchanged_tests_are_not_proved_again(self):
        self.begin()
        self.ok('red', '--step', 'fix')
        (self.work / 'app.py').write_text(FIXED, encoding='utf-8')
        self.finish()
        (self.work / 'app.py').write_text(FIXED + '\n', encoding='utf-8')
        self.ok('start', '--step', 'fix', '--revalidate')
        self.assertEqual(self.advice()['argv'], ['verify', '--step', 'fix'])

    def test_finish_prints_why_a_step_is_unconfirmed(self):
        self.begin()
        (self.work / 'app.py').write_text(FIXED, encoding='utf-8')
        self.ok('test-first-note', '--step', 'fix', '--reason', 'The change came first')
        self.ok('verify', '--step', 'fix')
        self.ok('criterion-review', '--criterion', 'AC-1', '--verdict', 'supported', '--rationale', 'The test passes',
                '--evidence-ref', 'check:fix:0', '--evidence-kind', 'behavior')
        self.assertIn('fix (The change came first)', self.ok('finish').stdout)

    def test_the_step_row_agrees_with_the_advice(self):
        self.begin()
        for command in (['handoff'], ['handoff', '--compact'], ['diagnose']):
            report = json.loads(self.ok(*command).stdout)
            rows = report['steps'] if isinstance(report['steps'], dict) else {row['step']: row for row in report['steps']}
            self.assertEqual((report['next_action']['action'], rows['fix']['suggested_action']), ('red', 'red'))


class Refusals(Fixture):
    def test_a_refusal_names_the_step_in_the_way(self):
        self.begin(self.second, start=False)
        self.assertIn('start --step fix', self.refused('red', '--step', 'fix'))
        self.assertIn('dependency incomplete: fix', self.refused('start', '--step', 'second'))
        self.ok('start', '--step', 'fix')
        self.assertIn('fix is already active', self.refused('start', '--step', 'fix'))
        self.assertIn('another step active: fix', self.refused('start', '--step', 'second'))

    def test_a_denied_step_says_that_it_needs_a_revision(self):
        def change(data):
            data['mode'] = 'controlled'
            data['steps'][0]['needs_approval'] = True
        self.begin(change, start=False)
        request = json.loads(self.call('start', '--step', 'fix').stdout)
        self.call('deny', '--step', 'fix', '--digest', request['digest'], '--rationale', 'The user said no')
        for text in (self.refused('start', '--step', 'fix'), self.advice()['note']):
            self.assertIn('denied fix', text)
            self.assertIn('revise', text)

    def test_a_stale_approval_names_the_way_that_keeps_other_steps(self):
        def change(data):
            data['mode'] = 'controlled'
            data['steps'][0].update(needs_approval=True, watch=['rules.md'])
        self.repository()
        (self.work / 'rules.md').write_text('one\n', encoding='utf-8')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'rules')
        data = json.loads((self.work / self.plain_draft(change)).read_text(encoding='utf-8'))
        self.assertTrue(data['steps'][0]['needs_approval'])
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        request = json.loads(self.call('start', '--step', 'fix').stdout)
        self.ok('approve', '--step', 'fix', '--digest', request['digest'], '--rationale', 'yes')
        self.ok('start', '--step', 'fix')
        (self.work / 'rules.md').write_text('two\n', encoding='utf-8')
        self.assertIn('block --step fix', self.refused('verify', '--step', 'fix'))
        self.assertEqual(self.advice()['argv'][:3], ['block', '--step', 'fix'])

    def plain_draft(self, change):
        data = without_request(json.loads((self.work / DRAFT).read_text(encoding='utf-8')))
        change(data)
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        return DRAFT


class OtherRoot(Fixture):
    def revised(self, exact=False):
        self.begin(lambda data: data['steps'][0].update(validation={'tools': ['python3']}) if exact else None)
        self.ok('red', '--step', 'fix')
        (self.work / 'app.py').write_text(FIXED, encoding='utf-8')
        data = json.loads((self.work / '.mission/contract.json').read_text(encoding='utf-8'))
        data['steps'][0]['description'] = 'Return 2, as the test expects'
        (self.work / '.mission/revised.json').write_text(json.dumps(data), encoding='utf-8')
        return data

    def certify(self, target):
        published = self.ok('revise', '--contract', '.mission/revised.json', '--destination', target, '--reason', 'Clarify')
        self.assertLess(len(published.stdout), 800)
        self.assertIn('init --mission ' + target, published.stderr)
        root = ['--mission', target]
        self.ok('init', *root, '--workspace', str(self.work))
        self.ok('start', *root, '--step', 'fix')
        self.assertIn('--mission ' + target, self.ok('prove', *root, '--step', 'fix').stderr)
        self.ok('verify', *root, '--step', 'fix', '--already-satisfied', '--rationale', 'Done in the parent')
        self.ok('criterion-review', *root, '--criterion', 'AC-1', '--verdict', 'supported', '--rationale', 'Passes',
                '--evidence-ref', 'check:fix:0', '--evidence-kind', 'behavior')
        self.ok('finish', *root)
        self.assertIn('--mission ' + target, self.ok('goal-review', *root, '--verdict', 'pass', '--rationale', 'Holds').stderr)
        self.assertIn('--mission ' + target, self.advice(*root)['note'])
        self.git('add', 'app.py')
        self.git('commit', '-q', '-m', 'fix')
        return json.loads(self.call('gate', *root, '--commit', self.git('rev-parse', 'HEAD')).stdout)

    def test_the_controllers_own_files_do_not_block_a_revision(self):
        for exact in (False, True):
            for target in ('.mission/r2', 'mission-r2'):
                with self.subTest(exact=exact, target=target):
                    self.setUp()
                    self.revised(exact)
                    report = self.certify(target)
                    self.assertTrue(report['certified'], report['not_certified'])

    def test_a_revision_inside_an_unignored_mission_directory_is_certified(self):
        self.ignored = '__pycache__/\n'
        self.revised(exact=True)
        report = self.certify('.mission/r2')
        self.assertTrue(report['certified'], report['not_certified'])

    def test_the_diff_shows_only_criteria_that_changed(self):
        data = self.revised()
        data['acceptance'].append(dict(data['acceptance'][0], id='AC-2', description='A new demand'))
        data['steps'][0]['acceptance_refs'].append('AC-2')
        (self.work / '.mission/revised.json').write_text(json.dumps(data), encoding='utf-8')
        report = json.loads(self.ok('revision-diff', '--contract', '.mission/revised.json').stdout)
        change = next(row for row in report['changes'] if row.get('field') == 'acceptance')
        self.assertEqual(([row['id'] for row in change['before']], [row['id'] for row in change['after']]), ([], ['AC-2']))


class Findings(PanelFixture):
    def test_a_confirmed_finding_is_fixed_and_not_recorded_again(self):
        self.repository()
        data = without_request(json.loads((self.work / DRAFT).read_text(encoding='utf-8')))
        data['acceptance_panel'] = {'mode': 'enforce', 'lifecycle': True, 'skeptics': 1}
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        self.ok('start', '--step', 'fix')
        self.ok('red', '--step', 'fix')
        (self.work / 'app.py').write_text(FIXED, encoding='utf-8')
        self.ok('verify', '--step', 'fix')
        self.ok('criterion-review', '--criterion', 'AC-1', '--verdict', 'supported', '--rationale', 'The test passes',
                '--evidence-ref', 'check:fix:0', '--evidence-kind', 'behavior')
        self.ok('finish')
        self.reply('skeptic-record', 'VERDICT: NOT_REFUTED')
        self.reply('review-record', FINDING)
        advice = json.loads(self.ok('status').stdout)['next_action']
        self.assertIn('finding-record', advice['argv'])
        argv = [{'DISPOSITION': 'confirmed', 'check:STEP:INDEX': 'check:fix:0'}.get(word, word) for word in advice['argv']]
        self.ok(*argv)
        advice = json.loads(self.ok('status').stdout)['next_action']
        self.assertNotIn('finding-record', advice['argv'])
        self.assertIn('Fix', advice['note'])


if __name__ == '__main__':
    import unittest
    unittest.main()
