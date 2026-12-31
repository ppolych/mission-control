"""The gate reads commit entries in one bounded listing, with the same answer for every kind of entry."""
import hashlib
from pathlib import Path
import sys
from unittest.mock import patch

from strict_fixture import StrictFixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mission_control import gate, git_read, settings  # noqa: E402


class CommitEntries(StrictFixture):
    def setUp(self):
        super().setUp()
        self.init_repo()

    def commit(self):
        self.git('add', '-A')
        self.git('commit', '-qm', 'work')
        return self.git('rev-parse', 'HEAD')

    def git_calls(self, action):
        with patch.object(git_read, '_run', wraps=git_read._run) as run:
            value = action()
        return value, [call.args[0] for call in run.call_args_list if 'ls-tree' in call.args[0]]

    def test_one_listing_serves_every_declared_path(self):
        names = ['pkg/deep/dir/file' + str(index) for index in range(12)]
        for name in names:
            self.write(name)
        commit = self.commit()
        git_read._SETTINGS.clear()
        entries, calls = self.git_calls(lambda: gate.commit_entries(self.root, commit, names))
        self.assertEqual(len(calls), 1)
        for name in names:
            self.assertEqual(gate.tree_entry(entries, name)[:2], ('100644', self.git('rev-parse', commit + ':' + name)))

    def test_every_kind_of_entry_keeps_its_meaning(self):
        self.write('real/file')
        (self.root / 'link').symlink_to('real')
        self.write('sp ace/\u00fc*[1]', 'odd')
        self.write('tool').chmod(0o755)
        commit = self.commit()
        names = ['real', 'real/file', 'link', 'link/file', 'sp ace/\u00fc*[1]', 'tool', 'none', 'none/below', 'real/file/below']
        entries = gate.commit_entries(self.root, commit, names)
        modes = {name: (gate.tree_entry(entries, name) or [None])[0] for name in names}
        self.assertEqual(modes, {'real': '040000', 'real/file': '100644', 'link': '120000', 'link/file': '120000',
                                 'sp ace/\u00fc*[1]': '100644', 'tool': '100755', 'none': None, 'none/below': None,
                                 'real/file/below': None})

    def test_many_paths_are_split_into_bounded_commands(self):
        names = ['d/file' + str(index) for index in range(7)]
        for name in names:
            self.write(name)
        commit = self.commit()
        with patch.object(gate, 'LISTED_PATHS', 3):
            entries, calls = self.git_calls(lambda: gate.commit_entries(self.root, commit, names))
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(gate.tree_entry(entries, name) for name in names))

    def test_no_declared_path_lists_nothing(self):
        commit = self.commit() if self.write('any') else None
        entries, calls = self.git_calls(lambda: gate.commit_entries(self.root, commit, []))
        self.assertEqual((entries, calls), ({}, []))

    def test_an_oversized_blob_is_refused_without_reading_it(self):
        self.write('big', 'x' * 64)
        commit = self.commit()
        entries = gate.commit_entries(self.root, commit, ['big'])
        receipt = {'status': 'present', 'sha256': '0' * 64, 'mode': 0o644}
        with patch.object(settings, 'MAX_OBSERVED_BYTES', 63), patch.object(git_read, 'run_git') as run:
            digests = gate.blob_digests(self.root, entries, '', ['big'], {'big': receipt})
            result = gate.artifact_result(self.root, '', entries, 'big', receipt, set(), digests)
        self.assertEqual(result, 'unverified_oversized')
        run.assert_not_called()

    def test_contents_are_read_once_per_object_in_bounded_batches(self):
        contents = {'empty': b'', 'same': b'x\n', 'again': b'x\n', 'lines': b'\n\nblob 3\n', 'binary': bytes(range(256)) * 9}
        for name, content in contents.items():
            (self.root / name).write_bytes(content)
        commit = self.commit()
        entries = gate.commit_entries(self.root, commit, list(contents))
        receipts = {name: {'sha256': ''} for name in contents}
        for limit, calls in ((gate.BATCH_BYTES, 1), (1, 3)):
            with patch.object(gate, 'BATCH_BYTES', limit), patch.object(git_read, '_run', wraps=git_read._run) as run:
                digests = gate.blob_digests(self.root, entries, '', list(contents), receipts)
            self.assertEqual(sum('cat-file' in call.args[0] for call in run.call_args_list), calls)
            self.assertEqual({name: digests[entries[name][1]] for name in contents},
                             {name: hashlib.sha256(content).hexdigest() for name, content in contents.items()})

    def test_an_object_that_is_not_a_blob_is_never_taken_as_content(self):
        self.write('d/file')
        commit = self.commit()
        for name in (self.git('rev-parse', commit + ':d'), '0' * 40):
            with self.assertRaises(git_read.GitError):
                list(git_read.blobs(self.root, [name]))

    def test_head_and_prefix_come_from_one_answer(self):
        place = self.root / 'odd\nname'
        place.mkdir()
        commit = self.commit() if self.write('any') else None
        self.assertEqual(git_read.head_with(place, '--show-prefix'), ('odd\nname/', commit))
        self.git('checkout', '-q', '--orphan', 'new')
        self.assertEqual(git_read.head_with(self.root, '--show-prefix'), ('', None))
        self.assertEqual(git_read.head_with(self.root, '--show-object-format'), ('sha1', None))
