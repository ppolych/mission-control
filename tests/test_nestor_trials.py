"""Trial preparation is not a model run; imported metrics remain explicit."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]

def module():
    spec=importlib.util.spec_from_file_location('nestor_trials',ROOT/'evals/nestor_trials.py')
    value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value

class NestorTrials(unittest.TestCase):
    def test_legacy_evidence_location_remains_readable(self):
        value = module()
        with tempfile.TemporaryDirectory() as temporary:
            root = value.prepare(Path(temporary) / 'trial')
            path = root / 'review.json'
            document = json.loads(path.read_text())
            document.pop('schema', None)
            document.update(model_id='model', reviewer='operator')
            document['results'][0].update(actual_run=True, session_id='one', verdict='pass', evidence_refs=['trace.txt'])
            (root / 'trace.txt').write_text('legacy trace')
            path.write_text(json.dumps(document))
            self.assertEqual(value.summarize(path)['passed'], 1)

    def test_duplicate_sessions_and_generated_placeholder_are_refused(self):
        value = module()
        with tempfile.TemporaryDirectory() as temporary:
            root = value.prepare(Path(temporary) / 'trial')
            path = root / 'review.json'
            document = json.loads(path.read_text())
            document.update(model_id='model', reviewer='operator')
            first, second = document['results'][:2]
            first.update(actual_run=True, session_id='one', verdict='pass', evidence_refs=['operator/evidence/README.md'])
            path.write_text(json.dumps(document))
            with self.assertRaises(ValueError):
                value.summarize(path)
            for row in (first, second):
                trace = root / 'operator' / 'evidence' / row['id'] / 'trace.txt'
                trace.parent.mkdir()
                trace.write_text(row['id'])
                row.update(actual_run=True, session_id='one', verdict='pass', evidence_refs=[str(trace.relative_to(root))])
            path.write_text(json.dumps(document))
            with self.assertRaisesRegex(ValueError, 'unique session'):
                value.summarize(path)

    def test_preparation_creates_six_isolated_cases_and_no_claimed_runs(self):
        value=module()
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)/'trials';value.prepare(root)
            summary=value.summarize(root/'review.json')
            self.assertEqual(summary['actual_runs'],0)
            self.assertEqual(summary['passed'],0)
            self.assertEqual(summary['interventions']['known_runs'],0)
            self.assertIsNone(summary['interventions']['total'])
            for case in value.SCENARIOS:
                self.assertTrue((root/'workspaces'/case/'request.md').is_file())
            with self.assertRaises(FileExistsError):value.prepare(root)

    def test_passing_claim_needs_an_actual_run_and_artifacts(self):
        value=module()
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)/'trials';value.prepare(root)
            document=json.loads((root/'review.json').read_text())
            document['results'][0]['verdict']='pass'
            (root/'review.json').write_text(json.dumps(document))
            with self.assertRaises(ValueError):value.summarize(root/'review.json')

    def test_operator_run_counts_known_metrics_without_inventing_unknowns(self):
        value=module()
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)/'trials';value.prepare(root)
            document=json.loads((root/'review.json').read_text())
            document.update(model_id='actual-model',reviewer='operator')
            row=document['results'][0]
            trace=root/'operator'/'evidence'/row['id']/'trace.txt'
            trace.parent.mkdir(parents=True, exist_ok=True)
            trace.write_text('operator retained actual run evidence')
            row.update(actual_run=True,session_id='actual-session',verdict='pass',
                       evidence_refs=[str(trace.relative_to(root))],interventions=0,false_done=False)
            (root/'review.json').write_text(json.dumps(document))
            summary=value.summarize(root/'review.json')
            self.assertEqual(summary['actual_runs'],1)
            self.assertEqual(summary['interventions'],{'known_runs':1,'total':0})
            self.assertEqual(summary['false_done'],{'known_runs':1,'true':0})
            self.assertIsNone(summary['attempts_used']['total'])

    def test_negative_or_boolean_counters_are_rejected(self):
        value=module()
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)/'trials';value.prepare(root)
            document=json.loads((root/'review.json').read_text())
            for invalid in (-1,True):
                document['results'][0]['interventions']=invalid
                (root/'review.json').write_text(json.dumps(document))
                with self.assertRaises(ValueError):value.summarize(root/'review.json')
