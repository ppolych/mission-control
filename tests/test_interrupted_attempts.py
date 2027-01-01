"""An interrupted attempt keeps its strict obligations, and a safe one can be started again."""
import json
import unittest

from test_draft_in_mission import DRAFT, DraftFixture
from v3_fixture import V3Fixture


class InterruptedStrict(DraftFixture):
    def begin(self, **changes):
        self.repository()
        data = json.loads((self.work / DRAFT).read_text(encoding='utf-8'))
        data.update(changes.pop('contract', {}))
        if 'test_first_exempt' in changes:
            data['steps'][0].pop('test_first')
        data['steps'][0].update({'retry': 'inspect', **changes})
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        self.ok('init', '--contract', DRAFT)
        self.ok('start', '--step', 'fix')

    def implement(self, value=2):
        (self.work / 'app.py').write_text(f'def value():\n    return {value}\n', encoding='utf-8')

    def recover(self, resolution):
        digest = json.loads(self.ok('recovery', '--step', 'fix').stdout)['digest']
        self.ok('recover', '--step', 'fix', '--digest', digest, '--resolution', resolution, '--rationale', 'inspected')

    def entry(self):
        return json.loads(self.ok('status').stdout)['steps']['fix']

    def certify(self, *paths):
        self.ok('criterion-review', '--criterion', 'AC-1', '--verdict', 'supported', '--rationale', 'The test passes',
                '--evidence-ref', 'check:fix:0', '--evidence-kind', 'behavior')
        self.ok('finish')
        self.ok('goal-review', '--verdict', 'pass', '--rationale', 'Requested behavior holds')
        self.git('add', *paths)
        self.git('commit', '-q', '-m', 'fix')
        return json.loads(self.call('gate', '--commit', 'HEAD').stdout)

    def test_checks_only_completion_of_unverified_work_is_labelled_unconfirmed(self):
        self.begin()
        self.implement()
        self.assertEqual(self.call('verify', '--step', 'fix').returncode, 2)
        (self.work / 'other.txt').write_text('undeclared')
        self.ok('resume')
        self.recover('completed')
        self.ok('start', '--step', 'fix', '--revalidate')
        self.ok('verify', '--step', 'fix')
        entry = self.entry()
        self.assertEqual(entry['discipline_outcome']['red_green'], 'unconfirmed')
        self.assertEqual(entry['discipline_outcome']['revalidation_reason'], 'no red was recorded')
        self.assertEqual([item['path'] for item in entry['scope_check']['observed']], ['other.txt'])
        self.assertFalse(self.certify('app.py')['certified'])

    def test_a_note_survives_a_failed_verify_and_checks_only_completion(self):
        self.begin()
        self.implement(3)
        self.ok('test-first-note', '--step', 'fix', '--reason', 'late test')
        self.assertEqual(self.call('verify', '--step', 'fix').returncode, 1)
        self.implement()
        self.recover('completed')
        self.ok('start', '--step', 'fix', '--revalidate')
        self.ok('verify', '--step', 'fix')
        report = self.certify('app.py')
        self.assertTrue(report['certified'], report)
        self.assertIn('unconfirmed', json.dumps(report['step_labels']))

    def test_a_recorded_red_still_confirms_after_an_interruption(self):
        self.begin()
        self.ok('red', '--step', 'fix')
        self.implement()
        self.ok('resume')
        self.recover('completed')
        self.ok('start', '--step', 'fix', '--revalidate')
        self.ok('verify', '--step', 'fix')
        self.assertEqual(self.entry()['discipline_outcome']['red_green'], 'confirmed')
        self.assertTrue(self.certify('app.py')['certified'])

    def test_completed_without_a_change_needs_the_explicit_claim(self):
        self.begin(verify=[['file', 'app.py']], test_first_exempt={'kind': 'docs', 'reason': 'x'})
        self.ok('resume')
        self.recover('completed')
        self.ok('start', '--step', 'fix', '--revalidate')
        self.assertIn('no declared write changed', self.call('verify', '--step', 'fix').stderr)
        self.ok('verify', '--step', 'fix', '--already-satisfied', '--rationale', 'already there')
        self.assertEqual(self.entry()['discipline_outcome']['outcome'], 'no_change')

    def test_a_second_revalidation_only_refreshes(self):
        self.begin()
        self.ok('red', '--step', 'fix')
        self.implement()
        self.ok('verify', '--step', 'fix')
        (self.work / 'later.txt').write_text('from other work')
        self.ok('resume')
        self.ok('start', '--step', 'fix', '--revalidate')
        self.ok('verify', '--step', 'fix')
        self.assertEqual(self.entry()['scope_check']['observed'], [])

    def test_undeclared_changes_of_an_interrupted_attempt_stay_visible(self):
        for stop in (('resume',), ('block', '--step', 'fix', '--reason', 'stuck')):
            with self.subTest(stop=stop[0]):
                self.setUp()
                self.begin()
                self.ok('red', '--step', 'fix')
                (self.work / 'undeclared.txt').write_text('x')
                self.ok(*stop)
                (self.work / 'between.txt').write_text('not part of any attempt')
                self.recover('not_applied')
                self.ok('start', '--step', 'fix')
                self.implement()
                self.ok('verify', '--step', 'fix')
                self.assertEqual([item['path'] for item in self.entry()['scope_check']['observed']], ['undeclared.txt'])
                self.assertFalse(self.certify('app.py')['certified'])

    def test_a_dedicated_workspace_still_refuses_until_the_change_is_gone(self):
        self.begin(contract={'workspace_isolation': 'dedicated', 'budget': {'max_iterations': 9, 'max_attempts_per_step': 5}})
        self.ok('red', '--step', 'fix')
        (self.work / 'undeclared.txt').write_text('x')
        self.git('add', 'undeclared.txt')
        self.git('commit', '-q', '-m', 'committed during the attempt')
        for _ in range(2):
            self.ok('resume')
            self.recover('not_applied')
            self.assertEqual(self.call('start', '--step', 'fix').returncode, 0)
            self.implement()
            refused = self.call('verify', '--step', 'fix')
            self.assertEqual(refused.returncode, 2)
            self.assertIn('dedicated: undeclared.txt', refused.stderr)
        self.git('rm', '-q', 'undeclared.txt')
        self.git('commit', '-q', '-m', 'corrected')
        self.ok('verify', '--step', 'fix')

    def test_a_revision_keeps_what_an_open_or_interrupted_attempt_changed(self):
        for stop in ((), ('block', '--step', 'fix', '--reason', 'stuck')):
            with self.subTest(stop=stop):
                self.setUp()
                self.begin()
                (self.work / 'undeclared.txt').write_text('x')
                (self.work / 'new.txt').write_text('declared by the revision')
                if stop:
                    self.ok(*stop)
                data = json.loads((self.work / DRAFT).read_text(encoding='utf-8'))
                data['steps'][0]['effects']['writes'].append('new.txt')
                (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
                self.ok('revise', '--contract', DRAFT, '--destination', 'second', '--reason', 'scope')
                self.ok('init', '--mission', 'second', '--workspace', str(self.work))
                state = json.loads((self.work / 'second/state/progress.json').read_text())
                self.assertEqual(list(state['scope_observations']), ['undeclared.txt'])

    def test_prove_confirms_a_checks_only_completion(self):
        self.begin()
        self.implement()
        self.ok('resume')
        self.recover('completed')
        self.ok('start', '--step', 'fix', '--revalidate')
        self.assertEqual(json.loads(self.ok('status').stdout)['next_action']['action'], 'prove')
        self.ok('prove', '--step', 'fix')
        self.ok('verify', '--step', 'fix')
        self.assertEqual(self.entry()['discipline_outcome']['red_green'], 'confirmed_against_base')
        self.ok('resume')
        self.ok('start', '--step', 'fix', '--revalidate')
        self.ok('prove', '--step', 'fix')
        self.ok('verify', '--step', 'fix')
        self.assertEqual(self.entry()['discipline_outcome']['red_green'], 'confirmed_against_base')

    def test_a_wrong_completed_decision_can_be_reconciled_again(self):
        self.begin()
        self.ok('resume')
        self.recover('completed')
        self.ok('start', '--step', 'fix', '--revalidate')
        self.assertIn('block this step', self.call('verify', '--step', 'fix').stderr)
        self.ok('block', '--step', 'fix', '--reason', 'nothing was applied')
        self.recover('not_applied')
        self.ok('start', '--step', 'fix')

    def test_a_new_attempt_does_not_inherit_the_outcome_of_an_earlier_one(self):
        self.begin()
        self.ok('red', '--step', 'fix')
        self.implement()
        self.ok('verify', '--step', 'fix')
        self.implement(3)
        self.ok('start', '--step', 'fix', '--revalidate')
        self.assertEqual(self.call('verify', '--step', 'fix').returncode, 1)
        self.recover('applied_incorrect')
        self.ok('start', '--step', 'fix')
        (self.work / 'undeclared.txt').write_text('x')
        self.implement()
        self.ok('resume')
        self.recover('completed')
        self.ok('start', '--step', 'fix', '--revalidate')
        self.ok('verify', '--step', 'fix')
        self.assertEqual([item['path'] for item in self.entry()['scope_check']['observed']], ['undeclared.txt'])


class InterruptedSafe(V3Fixture):
    def setUp(self):
        super().setUp()
        step = self.data['steps'][0]
        step.update(retry='safe', verify=[['file', 'out.txt']], effects=dict(step['effects'], writes=['out.txt']))
        self.init()

    def test_work_that_never_happened_gets_a_budgeted_attempt(self):
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        self.assertEqual(self.call('resume').returncode, 0)
        self.assertEqual(self.call('start', '--step', 'one', '--revalidate').returncode, 0)
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 1)
        self.assertEqual(json.loads(self.call('status').stdout)['next_action']['action'], 'start')
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        self.assertEqual(self.state()['attempts'], 2)
        (self.root / 'out.txt').write_text('x')
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 0)
        self.assertNotIn('attempt_interrupted', self.state()['steps']['one'])
        self.assertEqual(self.call('resume').returncode, 0)
        self.assertEqual(self.call('start', '--step', 'one').returncode, 2)

    def test_work_that_checks_completed_is_not_attempted_again(self):
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        (self.root / 'out.txt').write_text('x')
        self.assertEqual(self.call('resume').returncode, 0)
        self.assertEqual(self.call('start', '--step', 'one', '--revalidate').returncode, 0)
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 0)
        self.assertEqual(self.call('resume').returncode, 0)
        self.assertEqual(self.call('start', '--step', 'one').returncode, 2)
        self.assertEqual(self.state()['attempts'], 1)


class SchemaTwoAdvice(V3Fixture):
    def setUp(self):
        super().setUp()
        self.data.update(schema_version=2)
        self.data.pop('acceptance')
        for key in ('acceptance_refs', 'watch', 'retry'):
            self.data['steps'][0].pop(key)
        self.data['steps'][0].update(verify=[['file', 'a.txt']], effects='writes a.txt')

    def test_a_failed_check_is_recorded_whatever_effects_holds(self):
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 1)
        self.assertTrue(self.state()['steps']['one']['failures'])

    def test_a_failed_revalidation_is_not_sent_to_a_schema_three_command(self):
        self.init()
        (self.root / 'a.txt').write_text('x')
        self.complete()
        self.assertEqual(self.call('resume').returncode, 0)
        (self.root / 'a.txt').unlink()
        self.assertEqual(self.call('start', '--step', 'one', '--revalidate').returncode, 0)
        result = self.call('verify', '--step', 'one')
        self.assertEqual(result.returncode, 1)
        self.assertIn('start --step one', result.stderr)
        self.assertIsNone(json.loads(self.call('handoff').stdout)['steps']['one']['recovery_required'])
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)


if __name__ == '__main__':
    unittest.main()
