"""Product trial preparation and decisions use disposable, synthetic records."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'evals'))
import product_trials


class ProductTrialTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / 'trial'

    def prepare(self, phase):
        product_trials.prepare(self.root, phase)
        self.review = self.root / 'review.json'
        return json.loads(self.review.read_text())

    def write(self, document):
        self.review.write_text(json.dumps(document), encoding='utf-8')
        return product_trials.summarize(self.review)

    def populate(self, document):
        document.update(model_id='fixture-model', host_config='fixture-host',
                        strict_version='0.4.2.21', reviewer='fixture-operator')
        for row in document['results']:
            evidence = self.root / 'operator' / 'evidence' / row['id'] / 'trace.txt'
            evidence.parent.mkdir()
            evidence.write_text(row['id'], encoding='utf-8')
            ref = str(evidence.relative_to(self.root))
            for name in row['dimension_ratings']:
                row['dimension_ratings'][name] = {'rating': 3, 'evidence_refs': [ref]}
            row.update(session_id=row['id'], evidence_refs=[ref], mandatory_passed=product_trials.TASKS[row['task']],
                       mandatory_failed=0, critical_defects=0, incorrect_completion_claims=0,
                       orchestration_tokens=50)

    def test_prep_isolates_all_public_material_and_starts_unverified(self):
        self.prepare('pilot')
        for request in (self.root / 'workspaces').glob('*/request.md'):
            self.assertNotIn('Reference outcome', request.read_text())
            self.assertNotIn('Operator-side acceptance', request.read_text())
            self.assertTrue(list(request.parent.glob('public_tests/test_*.py')))
        summary = product_trials.summarize(self.review)
        self.assertEqual(len(summary['results']), 6)
        self.assertEqual(summary['actual_runs'], 0)
        self.assertEqual(summary['decision'], 'pilot')

    def test_expanded_exact_tie_triggers_exit_and_missing_metric_is_inconclusive(self):
        document = self.prepare('expanded')
        self.populate(document)
        summary = self.write(document)
        self.assertEqual(summary['actual_runs'], 18)
        self.assertEqual(summary['results'][0]['quality_score'], 75)
        self.assertEqual(summary['decision'], 'negative')
        # Two different rating profiles give exactly the same weighted score.
        pair = document['results'][:2]
        for row in pair:
            values = (0, 0, 0, 0, 0, 4, 1) if row['configuration'] == 'baseline' else (0, 0, 0, 0, 1, 2, 3)
            for name, value in zip(product_trials.rubric(), values, strict=True):
                row['dimension_ratings'][name]['rating'] = value
        self.assertEqual(self.write(document)['decision'], 'negative')
        document['results'][0]['orchestration_tokens'] = None
        self.assertEqual(self.write(document)['decision'], 'inconclusive')

    def test_any_improvement_prevents_combined_negative_condition(self):
        document = self.prepare('expanded')
        self.populate(document)
        strict = next(row for row in document['results'] if row['configuration'] == 'strict')
        strict['orchestration_tokens'] = 40
        self.assertEqual(self.write(document)['decision'], 'negative_conditions_not_met')

    def test_rejects_repeated_sessions_and_out_of_scope_evidence(self):
        document = self.prepare('pilot')
        self.populate(document)
        self.assertEqual(self.write(document)['decision'], 'pilot')
        first, second = document['results'][:2]
        second['session_id'] = first['session_id']
        with self.assertRaisesRegex(ValueError, 'unique session'):
            self.write(document)
        second['session_id'] = second['id']
        second['evidence_refs'] = first['evidence_refs']
        with self.assertRaisesRegex(ValueError, 'evidence'):
            self.write(document)

    def test_partial_mandatory_count_must_fit_the_task(self):
        document = self.prepare('pilot')
        self.populate(document)
        row = document['results'][0]
        row.update(mandatory_passed=product_trials.TASKS[row['task']] + 1, mandatory_failed=None)
        with self.assertRaisesRegex(ValueError, 'Mandatory acceptance'):
            self.write(document)

    def test_counts_outside_supported_range_are_refused(self):
        document = self.prepare('expanded')
        self.populate(document)
        document['results'][0]['orchestration_tokens'] = 10 ** 400
        with self.assertRaisesRegex(ValueError, 'orchestration_tokens'):
            self.write(document)
