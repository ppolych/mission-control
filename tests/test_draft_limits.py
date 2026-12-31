"""A new draft is refused early when the controller could never read or verify it."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

from strict_fixture import StrictFixture
from v3_fixture import V3Fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mission_control import settings, storage, workspace_identity  # noqa: E402


class DraftLimits(V3Fixture):
    def refused(self, text, command='init'):
        result = self.call(command, '--contract', str(self.contract), *(['--workspace', str(self.root)] if command == 'init' else []))
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn(text, result.stderr)
        self.assertFalse(self.mission.exists())

    def draft(self, **step):
        self.data['steps'][0].update(step)
        self.contract.write_text(json.dumps(self.data), encoding='utf-8')

    def test_a_contract_that_could_not_be_read_back_is_refused(self):
        self.data['constraints'] = ['x' * 1000 + str(index) for index in range(8400)]
        self.draft()
        self.refused('readable size limit')

    def test_a_deeply_nested_contract_is_refused_without_a_crash(self):
        self.draft()
        self.contract.write_text(self.contract.read_text()[:-1] + ', "_x": ' + '[' * 200000 + ']' * 200000 + '}')
        result = self.call('validate', '--contract', str(self.contract))
        self.assertNotIn('internal error', result.stderr)
        self.assertNotEqual(self.call('init', '--contract', str(self.contract), '--workspace', str(self.root)).returncode, 0)
        self.assertFalse(self.mission.exists())

    def test_a_large_revision_publishes_nothing(self):
        with patch.object(storage, 'MAX_STATE_BYTES', 50):
            with self.assertRaisesRegex(ValueError, 'contract write exceeds'):
                storage.atomic(self.root / 'contract.json', {'a': 'x' * 60})
        self.assertFalse((self.root / 'contract.json').exists())
        self.assertGreater(settings.MAX_STATE_BYTES, 50)

    def test_a_repeated_field_is_refused(self):
        self.draft(risk='high')
        self.contract.write_text(self.contract.read_text().replace('"risk": "high"', '"risk": "high", "risk": "low"'))
        for command in ('validate', 'init'):
            self.refused('repeats a field in one object: risk', command)

    def test_exact_validation_inputs_that_can_never_verify_are_refused(self):
        (self.root / 'folder').mkdir()
        for name, text in (('/etc/passwd', 'workspace-relative'), ('../x', 'workspace-relative'), ('folder', 'not directories: folder')):
            self.draft(validation={}, verify=[['file', name]])
            self.refused(text)
        self.draft(validation={}, verify=[['not_file', 'mission/x']])
        self.refused('inside the mission directory')
        self.draft(validation={'tools': ['no-such-tool-here']}, verify=[['file', 'x']])
        self.refused("'no-such-tool-here' is not on PATH")
        self.draft(validation={}, verify=[['file', 'x']])
        self.assertEqual(self.call('init', '--contract', str(self.contract), '--workspace', str(self.root)).returncode, 0)


class Migration(V3Fixture):
    def test_a_migrated_contract_is_a_valid_draft(self):
        self.mission.mkdir()
        (self.mission / 'contract.json').write_text(json.dumps(
            {'mission': 'm', 'owner': 'someone', 'features': [{'id': 'a', 'description': 'd', 'steps': ['it works'], 'passes': True, 'note': 'n'}]}))
        target = self.root / 'new'
        result = self.call('migrate', '--destination', str(target))
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.call('validate', '--contract', str(target / 'contract.json'))
        self.assertEqual(result.returncode, 0, result.stderr)
        migrated = json.loads((target / 'contract.json').read_text())
        self.assertEqual((migrated['_owner'], migrated['steps'][0]['_note']), ('someone', 'n'))


class Bytecode(StrictFixture):
    def files(self, fmt):
        return set(workspace_identity.workspace_files(self.root, None, fmt))

    def test_new_bytecode_is_no_input_but_a_tracked_file_is(self):
        self.write('pkg/a.py')
        self.write('pkg/__pycache__/a.pyc')
        self.assertIn('pkg/a.py', self.files(None))
        self.assertNotIn('pkg/__pycache__/a.pyc', self.files(None))
        self.init_repo()
        self.assertNotIn('pkg/__pycache__/a.pyc', self.files('sha1'))
        self.assertIn('pkg/a.py', self.files('sha1'))
        self.git('add', '-f', 'pkg/__pycache__/a.pyc')
        self.assertIn('pkg/__pycache__/a.pyc', self.files('sha1'))
