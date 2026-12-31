"""The original review remains in history until explicit, evidence-backed disposition."""
import json

from decided_template import without_request
from test_acceptance_panel import CLEAN, DRAFT, PanelFixture


class FindingFixture(PanelFixture):
    def finished(self, mode='enforce'):
        self.repository()
        draft = self.work / DRAFT
        data = json.loads(draft.read_text())
        without_request(data)
        data['acceptance_panel'] = {'mode': mode, 'skeptics': 1, 'lifecycle': True}
        draft.write_text(json.dumps(data))
        self.ok('init', '--contract', DRAFT)
        self.ok('start', '--step', 'fix')
        self.ok('red', '--step', 'fix')
        (self.work / 'app.py').write_text('def value():\n    return 2\n')
        self.finish_step()
        self.votes(1)

    def finish_step(self):
        self.ok('verify', '--step', 'fix')
        self.ok('criterion-review', '--criterion', 'AC-1', '--verdict', 'supported', '--rationale', 'Test passed',
                '--evidence-ref', 'check:fix:0', '--evidence-kind', 'behavior')
        self.ok('finish')

    def finding(self, line=2):
        return json.dumps({'findings': [{'title': 'Incorrect value', 'location': 'app.py:' + str(line),
                            'priority': 1, 'confidence_score': 0.9, 'evidence_refs': ['check:fix:0']}],
                           'overall_correctness': 'patch is incorrect'})

    def panel(self):
        return json.loads(self.ok('status').stdout)['panel']

    def disposition(self, resolution, digest=None, ref='check:fix:0'):
        return self.call('finding-record', '--finding', self.panel()['findings'][0]['id'],
                         '--disposition', resolution, '--digest', digest or self.panel()['evidence_digest'],
                         '--evidence-ref', ref, '--rationale', 'Checked the cited behavior')


class FindingLifecycle(FindingFixture):
    def test_clean_review_cannot_erase_a_blocker_and_line_shift_keeps_identity(self):
        self.finished()
        self.assertEqual(self.reply('review-record', self.finding()).returncode, 0)
        first = self.panel()['findings'][0]
        self.assertEqual(first['disposition'], 'confirmed')
        self.assertEqual(first['severity'], 'P1')
        self.assertEqual(first['evidence_refs'], ['check:fix:0'])
        self.reply('review-record', self.finding(17))
        self.reply('review-record', CLEAN)
        self.assertEqual(json.loads(self.ok('status').stdout)['next_action']['argv'][0], 'finding-record')
        self.assertEqual(len(self.panel()['findings']), 1)
        self.assertEqual(self.panel()['findings'][0]['id'], first['id'])
        self.assertEqual(self.pass_review().returncode, 2)
        before = self.checkpoint()
        self.assertEqual(self.disposition('false', digest='0' * 64).returncode, 2)
        self.assertEqual(self.disposition('false', ref='check:fix:99').returncode, 2)
        self.assertEqual(self.disposition('resolved').returncode, 2)
        self.assertEqual(self.checkpoint(), before)
        self.assertEqual(self.disposition('false').returncode, 0)
        self.assertEqual(self.panel()['findings'][0]['disposition'], 'false')
        self.assertEqual(self.pass_review().returncode, 0)
        self.assertEqual(len(self.panel()['findings'][0]['history']), 3)
        self.reply('review-record', self.finding())
        self.assertEqual(self.pass_review().returncode, 2)

    def test_changed_work_needs_current_verification_and_explicit_resolution(self):
        self.finished()
        self.reply('review-record', self.finding())
        original = self.panel()['evidence_digest']
        (self.work / 'app.py').write_text('def value():\n    return 1 + 1\n')
        self.assertEqual(self.panel()['findings'][0]['disposition'], 'stale')
        self.assertEqual(self.disposition('resolved').returncode, 2)
        self.ok('start', '--step', 'fix', '--revalidate')
        self.finish_step()
        self.votes(1)
        self.reply('review-record', CLEAN)
        self.assertEqual(self.pass_review().returncode, 2)
        self.assertEqual(self.disposition('resolved', digest=original).returncode, 2)
        self.assertEqual(self.disposition('resolved').returncode, 0)
        self.assertEqual(self.panel()['findings'][0]['disposition'], 'resolved')
        self.assertEqual(self.pass_review().returncode, 0)

    def test_reverification_without_a_change_cannot_resolve_a_finding(self):
        self.finished()
        self.reply('review-record', self.finding())
        self.ok('resume')
        self.ok('start', '--step', 'fix', '--revalidate')
        self.finish_step()
        self.votes(1)
        self.reply('review-record', CLEAN)
        self.assertEqual(self.disposition('resolved').returncode, 2)

    def test_a_reconfirmed_finding_needs_a_change_since_the_latest_confirmation(self):
        self.finished()
        self.reply('review-record', self.finding())
        (self.work / 'app.py').write_text('def value():\n    return 1 + 1\n')
        self.ok('start', '--step', 'fix', '--revalidate')
        self.finish_step()
        self.votes(1)
        self.reply('review-record', self.finding())
        self.reply('review-record', CLEAN)
        self.assertEqual(self.disposition('resolved').returncode, 2)

    def test_observe_keeps_findings_without_refusing_pass(self):
        self.finished('observe')
        self.reply('review-record', self.finding())
        self.assertFalse(self.panel()['satisfied'])
        self.assertEqual(self.pass_review().returncode, 0)

    def test_disposition_digest_expires_on_a_new_review(self):
        self.finished()
        self.reply('review-record', self.finding())
        old = self.panel()['evidence_digest']
        self.reply('review-record', CLEAN)
        self.assertEqual(self.disposition('false', digest=old).returncode, 2)
        current = self.panel()['evidence_digest']
        self.reply('skeptic-record', 'VERDICT: REFUTED - new issue')
        self.assertEqual(self.disposition('false', digest=current).returncode, 2)

    def test_a_finding_listed_twice_keeps_its_blocker(self):
        self.finished()
        self.reply('review-record', self.finding())
        review = json.loads(self.finding())
        review['findings'].append(review['findings'][0])
        self.assertEqual(self.reply('review-record', json.dumps(review)).returncode, 0)
        self.assertEqual(len(self.panel()['findings']), 1)
        self.reply('review-record', CLEAN)
        self.assertEqual(self.pass_review().returncode, 2)

    def test_a_blocker_with_sensitive_words_or_a_bad_field_is_kept(self):
        self.finished()
        base = json.loads(self.finding())['findings'][0]
        rows = [dict(base, title='Password is compared in plain text'), dict(base, finding_id='plaintext-password'),
                dict(base, title='Same', location='src/token.py:3'), dict(base, title='Same', location='src/secret.py:3'),
                dict(base, finding_id='two words'), dict(base, title='', finding_id=7), dict(base, title='No refs', evidence_refs=None),
                dict(base, title='Bad refs', evidence_refs=[3])]
        for size, row in enumerate(rows, 1):
            reply = self.reply('review-record', json.dumps({'findings': [row], 'overall_correctness': 'patch is incorrect'}))
            self.assertEqual(reply.returncode, 0, reply.stderr)
            self.assertEqual(len(self.panel()['findings']), size, row)
        self.assertEqual(json.loads(reply.stdout)['status'], 'inconclusive')
        for word in ('plain text', 'plaintext-password', 'token.py', 'secret.py'):
            self.assertNotIn(word, self.checkpoint().decode())
        self.reply('review-record', CLEAN)
        self.assertEqual(self.pass_review().returncode, 2)

    def test_the_same_title_at_two_lines_is_two_findings(self):
        self.finished()
        row = json.loads(self.finding())['findings'][0]
        both = json.dumps({'findings': [row, dict(row, location='app.py:9')], 'overall_correctness': 'patch is incorrect'})
        self.assertEqual(self.reply('review-record', both).returncode, 0)
        self.assertEqual(len(self.panel()['findings']), 2)
        self.reply('review-record', both.replace(':9', ':12'))
        self.assertEqual(len(self.panel()['findings']), 2)

    def test_bad_review_citation_does_not_leave_a_passing_gate(self):
        self.finished()
        self.reply('review-record', CLEAN)
        self.assertEqual(self.pass_review().returncode, 0)
        reply = self.reply('review-record', self.finding().replace('fix:0', 'fix:99'))
        self.assertEqual(reply.returncode, 0, reply.stderr)
        self.assertEqual(json.loads(reply.stdout)['status'], 'inconclusive')
        self.assertNotIn('fix:99', self.checkpoint().decode())
        self.assertFalse(self.panel()['satisfied'])
        self.assertEqual(self.pass_review().returncode, 2)
        self.reply('review-record', CLEAN)
        self.assertEqual(self.pass_review().returncode, 2)
