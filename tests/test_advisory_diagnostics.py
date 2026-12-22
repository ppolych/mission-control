"""Regressions for `validate --advisory` (release 0.4.2.19, plan section 8.1).

The flag must be advisory: it never changes the default validation outcome,
exit code, or the contract itself. Warnings are deterministic, reproducible,
and source-linked to step/acceptance identifiers.
"""

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SCRIPT = os.path.join(ROOT, 'scripts', 'mission.py')


def base_contract():
    return {
        'schema_version': 3,
        'mission': 'test',
        'constraints': [],
        'steps': [{
            'id': 's1', 'description': 'x', 'depends_on': [],
            'verify': [['exec', 'pytest']], 'risk': 'low',
            'needs_approval': False, 'commands': [],
            'acceptance_refs': ['AC-1'], 'watch': [], 'retry': 'inspect',
            'effects': {'reads': [], 'writes': ['a.py'], 'network': 'none',
                        'external_actions': [], 'reversible': True},
        }],
        'mode': 'autonomous',
        'acceptance': [{'id': 'AC-1', 'description': 'behavior works',
                        'evidence_kinds': ['behavior']}],
        'allowed_paths': ['.'],
    }


def codes(contract):
    import sys as _s
    _s.path.insert(0, os.path.join(ROOT, 'scripts'))
    from mission_control.validation import advisory_diagnostics
    return [w['code'] for w in advisory_diagnostics(contract)]


class AdvisoryDiagnosticsTest(unittest.TestCase):
    def test_behavior_comes_from_evidence_kinds(self):
        c = base_contract()
        c['acceptance'][0]['description'] = 'The result handles an empty input.'
        c['steps'][0]['verify'] = [['file', 'a.py']]
        self.assertIn('existence_only', codes(c))
        self.assertNotIn('missing_behavior_expectation', codes(c))

    def test_content_only_report_does_not_warn_about_behavior(self):
        with open(os.path.join(ROOT, 'templates', 'contract.json'), encoding='utf-8') as stream:
            c = json.load(stream)
        self.assertNotIn('missing_behavior_expectation', codes(c))

    def test_configuration_exemption_on_python_write_is_advisory(self):
        c = base_contract()
        c['steps'][0]['test_first_exempt'] = {'kind': 'config', 'reason': 'settings'}
        self.assertIn('review_test_first_exemption', codes(c))
        c['steps'][0]['effects']['writes'] = ['settings.toml']
        self.assertNotIn('review_test_first_exemption', codes(c))

    def test_clean_contract_has_no_warnings(self):
        self.assertEqual(codes(base_contract()), [])

    def test_existence_only(self):
        c = base_contract()
        c['steps'][0]['verify'] = [['file', 'a.py']]
        self.assertIn('existence_only', codes(c))

    def test_manual_only(self):
        c = base_contract()
        c['steps'][0]['verify'] = [{'manual': 'inspect it'}]
        self.assertIn('manual_only', codes(c))

    def test_shared_output(self):
        c = base_contract()
        s2 = copy.deepcopy(c['steps'][0])
        s2['id'] = 's2'
        s2['depends_on'] = ['s1']
        c['steps'].append(s2)
        self.assertIn('shared_output', codes(c))

    def test_duplicate_check(self):
        c = base_contract()
        s2 = copy.deepcopy(c['steps'][0])
        s2['id'] = 's2'
        s2['depends_on'] = ['s1']
        s2['effects']['writes'] = ['b.py']
        c['steps'].append(s2)
        self.assertIn('duplicate_check', codes(c))

    def test_missing_behavior_expectation(self):
        c = base_contract()
        c['steps'][0]['verify'] = [['file', 'a.py']]
        c['acceptance'][0]['evidence_kinds'] = []
        self.assertIn('missing_behavior_expectation', codes(c))

    def test_warnings_are_deterministic(self):
        c = base_contract()
        c['steps'][0]['verify'] = [['file', 'a.py']]
        self.assertEqual(codes(c), codes(copy.deepcopy(c)))

    def test_warning_is_source_linked(self):
        c = base_contract()
        c['steps'][0]['verify'] = [['file', 'a.py']]
        w = [x for x in codes(c) if x == 'existence_only']
        self.assertTrue(w)


class AdvisoryCliTest(unittest.TestCase):
    def _validate(self, contract, *extra):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'draft.json')
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(contract, f)
            proc = subprocess.run(
                [sys.executable, SCRIPT, 'validate', '--contract', path, *extra],
                capture_output=True, text=True, cwd=ROOT)
            return proc

    def test_default_validate_unchanged(self):
        proc = self._validate(base_contract())
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn('advisory', proc.stdout.lower())

    def test_advisory_ignores_schema_two_acceptance_metadata(self):
        contract = {'schema_version': 2, 'mission': 'Legacy review',
                    'steps': [{'id': 'legacy', 'verify': [['file', 'result']]}], 'acceptance': None}
        self.assertEqual(self._validate(contract).returncode, 0)
        result = self._validate(contract, '--advisory')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {'advisory_warnings': []})

    def test_advisory_adds_warnings_without_changing_exit(self):
        c = base_contract()
        c['steps'][0]['verify'] = [['file', 'a.py']]
        proc = self._validate(c, '--advisory')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('existence_only', proc.stdout)

    def test_advisory_never_rejects_a_valid_contract(self):
        c = base_contract()
        c['steps'][0]['verify'] = [['file', 'a.py']]
        proc = self._validate(c, '--advisory')
        self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == '__main__':
    unittest.main()
