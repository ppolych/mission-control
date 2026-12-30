"""Bounded host claims are linked to an evidence record and carry no authority."""
import json

from test_acceptance_panel import CLEAN, PanelFixture
from v3_fixture import V3Fixture


class HostProvenance(V3Fixture):
    def setUp(self):
        super().setUp()
        self.metadata = self.root / 'host.json'
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)

    def verify_with(self, data):
        self.metadata.write_text(json.dumps(data))
        return self.call('verify', '--step', 'one', '--provenance', str(self.metadata))

    def test_reported_and_unknown_usage_do_not_become_mission_totals(self):
        result = self.verify_with({'model': 'example-v2', 'provider': 'local', 'session_id': 'run-42',
                                   'usage': {'source': 'reported', 'input_tokens': 0}})
        self.assertEqual(result.returncode, 0, result.stderr)
        meta = self.state()['steps']['one']['evidence'][0]['provenance']
        self.assertEqual(meta['role'], 'verifier')
        self.assertEqual(meta['session_id'], 'run-42')
        self.assertEqual(meta['usage']['input_tokens'], 0)
        self.assertIsNone(meta['usage']['output_tokens'])
        self.assertIsNone(meta['usage']['total_tokens'])
        self.assertIsNone(meta['independent'])
        self.assertEqual(len(meta['evidence_digest']), 64)
        metrics = json.loads(self.call('metrics').stdout)
        self.assertIsNone(metrics['tokens_used'])
        self.assertEqual(metrics['provenance'], [meta])

    def test_unknown_stays_null(self):
        self.assertEqual(self.verify_with({}).returncode, 0)
        meta = self.state()['steps']['one']['evidence'][0]['provenance']
        self.assertIsNone(meta['model'])
        self.assertIsNone(meta['provider'])
        self.assertIsNone(meta['session_id'])
        self.assertEqual(meta['usage']['source'], 'unknown')
        self.assertIsNone(meta['usage']['input_tokens'])

    def test_repeated_criterion_reviews_preserve_host_observations(self):
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 0)
        for session in ('first', 'second'):
            self.metadata.write_text(json.dumps({'session_id': session}))
            self.assertEqual(self.call('criterion-review', '--criterion', 'AC-1', '--verdict', 'supported',
                                       '--rationale', 'Reviewed', '--evidence-ref', 'check:one:0',
                                       '--provenance', str(self.metadata)).returncode, 0)
        observations = json.loads(self.call('metrics').stdout)['provenance']
        self.assertCountEqual([row['session_id'] for row in observations], ['first', 'second'])

    def test_identical_host_claims_from_two_reviews_are_distinct_observations(self):
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 0)
        self.metadata.write_text(json.dumps({'session_id': 'same', 'usage': {'source': 'reported', 'input_tokens': 10}}))
        for _ in range(2):
            self.assertEqual(self.call('criterion-review', '--criterion', 'AC-1', '--verdict', 'supported',
                                       '--rationale', 'Reviewed', '--evidence-ref', 'check:one:0',
                                       '--provenance', str(self.metadata)).returncode, 0)
        report = json.loads(self.call('metrics').stdout)
        self.assertEqual(len(report['provenance']), 2)
        self.assertIsNone(report['tokens_used'])

    def test_raw_transcripts_secrets_and_invalid_counts_are_rejected_before_checks(self):
        before = (self.mission / 'state/progress.json').read_bytes()
        for value in ({'reasoning': 'private'}, {'transcript': 'private'}, {'provider': 'sk-secret-example'},
                      {'session_id': 'Bearer secret'}, {'role': 'reviewer'}, {'independent': True},
                      {'usage': {'source': 'unknown', 'input_tokens': 1}},
                      {'usage': {'source': 'estimated', 'output_tokens': True}},
                      {'usage': {'source': 'reported', 'input_tokens': -1}}):
            with self.subTest(value=value):
                result = self.verify_with(value)
                self.assertEqual(result.returncode, 2)
                self.assertNotIn('private', result.stderr)
                self.assertNotIn('secret-example', result.stderr)
                self.assertEqual((self.mission / 'state/progress.json').read_bytes(), before)


class ReviewerProvenance(PanelFixture):
    def test_reviewer_secret_fields_and_reasoning_are_not_stored(self):
        self.finished()
        answer = json.dumps({'findings': [{'title': 'sk-sensitive-key', 'location': 'app.py:2',
                                           'body': 'private transcript'}], 'overall_correctness': 'patch is incorrect'})
        self.reply('review-record', answer)
        self.reply('skeptic-record', 'VERDICT: REFUTED - token=private-value')
        stored = self.checkpoint().decode()
        for value in ('sk-sensitive-key', 'private transcript', 'private-value'):
            self.assertNotIn(value, stored)

    def test_review_binds_estimated_usage_to_current_work_without_independence_claim(self):
        self.finished()
        reply = self.work.parent / 'reply'
        reply.write_text(CLEAN)
        host = self.work.parent / 'host'
        host.write_text(json.dumps({'model': 'local-model', 'session_id': 'review-1',
                                    'usage': {'source': 'estimated', 'total_tokens': 100}}))
        self.ok('review-record', '--content', str(reply), '--provenance', str(host))
        record = json.loads(self.checkpoint())['acceptance_panel']['reviews'][0]
        meta = record['provenance']
        self.assertEqual(meta['role'], 'reviewer')
        self.assertEqual(meta['usage']['source'], 'estimated')
        self.assertEqual(meta['evidence_digest'], record['work_digest'])
        self.assertIsNone(meta['independent'])
        self.assertNotIn('overall_explanation', record)
        self.assertEqual(self.pass_review().returncode, 2)
