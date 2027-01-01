"""prove after verify: a test that changed after its red can still be confirmed, and no refusal leads in a circle."""
import json
import unittest

from test_base_proof import ProveBase

STRONGER = "import app\nassert app.VALUE == 2, 'wrong value: ' + str(app.VALUE)\n"
WEAK = "import app\nassert app.VALUE in (1, 2), 'wrong value'\n"
# It fails without the work, but not with the failure that the step declares.
OTHER_FAILURE = "import app\nassert app.VALUE == 2, 'something else'\n"


class LateProof(ProveBase):
    def verified(self, text=STRONGER):
        """A passed step whose test was corrected afterwards and checked again without prove."""
        self.begin_in_repo()
        self.write_test()
        self.assertEqual(self.call('red', '--step', 'one').returncode, 0)
        self.implement()
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 0)
        self.assertEqual(self.entry()['discipline_outcome']['red_green'], 'confirmed')
        self.write_test(text)
        self.assertEqual(self.call('start', '--step', 'one', '--revalidate').returncode, 0)
        return self.call('verify', '--step', 'one')

    def label(self):
        return self.entry()['discipline_outcome']['red_green']

    def checkpoint(self):
        return (self.mission / 'state/progress.json').read_bytes()

    def refused(self, *args):
        before = self.checkpoint()
        result = self.call(*args)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(self.checkpoint(), before)
        return result.stderr

    def review_and_finish(self):
        for item in self.data['acceptance']:
            result = self.call('criterion-review', '--criterion', item['id'], '--verdict', 'supported', '--rationale', 'Seen',
                               '--evidence-ref', 'check:one:0')
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.call('finish').returncode, 0)

    def test_the_next_step_names_prove_and_it_confirms_the_step(self):
        result = self.verified()
        self.assertEqual((result.returncode, self.label()), (0, 'unconfirmed'))
        self.assertIn('next (advisory): prove --step one', result.stderr)
        self.assertEqual(self.next_action()['argv'][:3], ['prove', '--step', 'one'])
        before = self.entry()
        self.assertEqual(self.prove()['result'], 'red_against_base')
        after = self.entry()
        self.assertEqual(self.label(), 'confirmed_against_base')
        self.assertNotIn('revalidation_reason', after['discipline_outcome'])
        for name in ('status', 'evidence', 'verified_artifacts', 'attempts', 'revalidations'):
            self.assertEqual(after.get(name), before.get(name), name)
        self.assertEqual(after['discipline_outcome']['tests'], before['discipline_outcome']['tests'])
        self.assertEqual(self.next_action()['action'], 'criterion_review')

    def test_a_review_made_before_the_proof_has_to_be_repeated(self):
        self.verified()
        item = self.data['acceptance'][0]['id']
        self.assertEqual(self.call('criterion-review', '--criterion', item, '--verdict', 'supported', '--rationale', 'Seen',
                                   '--evidence-ref', 'check:one:0').returncode, 0)
        self.assertEqual(self.next_action()['action'], 'prove')
        self.assertIn('before the criterion reviews', self.next_action()['note'])
        self.prove()
        row = json.loads(self.call('coverage').stdout)['criteria'][0]
        self.assertEqual((row['status'], row['stale']), ('unverified', True))
        self.assertEqual(self.next_action()['action'], 'criterion_review')

    def test_a_test_that_passes_without_the_work_stays_unconfirmed_and_is_not_asked_for_again(self):
        self.verified(WEAK)
        self.assertEqual(self.prove(code=1)['result'], 'not_red')
        self.assertEqual((self.label(), self.entry()['discipline_outcome']['base_proof']), ('unconfirmed', 'not_red'))
        self.assertNotEqual(self.next_action()['action'], 'prove')

    def test_an_inconclusive_proof_is_not_asked_for_again(self):
        self.verified(OTHER_FAILURE)
        self.assertEqual(self.prove(code=1)['result'], 'inconclusive')
        self.assertEqual(self.label(), 'unconfirmed')
        self.assertNotEqual(self.next_action()['action'], 'prove')

    def test_work_changed_after_its_checks_is_checked_first(self):
        self.verified()
        self.write('app.py', 'VALUE = 2  # again\n')
        self.assertEqual(self.next_action()['argv'][:4], ['start', '--step', 'one', '--revalidate'])
        self.assertIn('start --step one --revalidate', self.refused('prove', '--step', 'one'))
        self.assertEqual(self.call('start', '--step', 'one', '--revalidate').returncode, 0)
        self.prove()
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 0)
        self.assertEqual(self.label(), 'confirmed_against_base')

    def test_a_confirmed_step_is_told_so_and_not_sent_in_a_circle(self):
        self.verified()
        self.prove()
        text = self.refused('prove', '--step', 'one')
        self.assertIn('confirmed_against_base', text)
        self.assertNotIn('--revalidate', text)

    def test_after_finish_the_answer_is_to_report_it(self):
        self.verified()
        self.review_and_finish()
        text = self.refused('prove', '--step', 'one')
        self.assertIn('before finish', text)
        self.assertNotIn('--revalidate', text)

    def test_a_recorded_reason_needs_no_proof_but_allows_one(self):
        self.begin_in_repo()
        self.implement()
        self.write_test()
        self.assertEqual(self.call('test-first-note', '--step', 'one', '--reason', 'Began early').returncode, 0)
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 0)
        self.assertEqual((self.label(), self.next_action()['action']), ('unconfirmed', 'criterion_review'))
        self.prove()
        self.assertEqual(self.label(), 'confirmed_against_base')

    def test_a_test_changed_after_its_checks_gets_no_late_proof(self):
        self.verified()
        self.write_test(STRONGER + '# later\n')
        self.assertEqual(self.label(), 'unconfirmed')
        self.refused('prove', '--step', 'one')
        self.assertEqual(self.label(), 'unconfirmed')


del ProveBase

if __name__ == '__main__':
    unittest.main()
