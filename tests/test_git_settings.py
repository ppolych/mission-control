"""Git settings and unusual paths change neither what is certified nor what is seen."""
import os
import shutil
import unittest

from gate_fixture import GateBase


class GitSettings(GateBase):
    def begin(self):
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)

    def observed(self):
        return [item['path'] for item in self.entry()['scope_check']['observed']]

    def test_a_relative_diff_setting_hides_no_path_outside_the_workspace(self):
        top = self.root
        self.git('config', 'diff.relative', 'true')
        self.write('sub/out.txt')
        self.write('other/secret.py', 'a\n')
        self.commit(message='base files')
        (top / 'mission').mkdir()
        self.root, self.contract, self.mission = top / 'sub', top / 'mission/x.json', top / 'mission/m'
        self.mission_done(lambda: self.write('out.txt', 'new\n'))
        self.assertTrue(self.gate(self.commit('.'), 0)['certified'])
        self.root = top
        self.write('other/secret.py', 'changed\n')
        self.assertEqual(self.reasons(self.gate(self.commit('other'), 1)), {'outside_scope'})

    def test_an_ignored_file_mode_does_not_block_certification(self):
        self.git('config', 'core.fileMode', 'false')
        self.step['validation'] = {}
        self.mission_done(lambda: self.write().chmod(0o777))
        self.assertTrue(self.gate(self.commit(), 0)['certified'])
        self.git('config', 'core.fileMode', 'true')
        self.assertFalse(self.gate('HEAD', 1)['certified'])

    def test_a_retargeted_link_and_a_name_with_a_backslash_are_seen(self):
        os.symlink('a', self.root / 'link')
        self.write('we\\ird.txt')
        self.begin()
        self.write()
        (self.root / 'link').unlink()
        os.symlink('b', self.root / 'link')
        self.write('we\\ird.txt', 'changed\n')
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 0)
        self.assertEqual(self.observed(), ['link', 'we\\ird.txt'])

    def test_a_note_about_a_link_ends_when_its_target_changes(self):
        def work():
            self.write()
            os.symlink('a', self.root / 'link')
        self.mission_done(work)
        self.call('scope-note', '--path', 'link', '--disposition', 'not_mine', '--rationale', 'x')
        commit = self.commit('out.txt')
        self.gate(commit, 0)
        (self.root / 'link').unlink()
        os.symlink('/etc/passwd', self.root / 'link')
        self.assertIn('open_scope_observation', self.reasons(self.gate(commit, 1)))

    def test_a_directory_replaced_by_a_file_can_be_verified(self):
        for validation in (None, {}):
            with self.subTest(validation=validation):
                self.setUp()
                self.write('pkg/mod.txt')
                self.commit(message='pkg')
                self.step['effects']['writes'] = ['pkg/mod.txt', 'pkg']
                self.step['verify'] = [['file', 'pkg'], ['not_file', 'pkg/mod.txt']]
                if validation is not None:
                    self.step['validation'] = validation

                def work():
                    shutil.rmtree(self.root / 'pkg')
                    self.write('pkg', 'now a file\n')
                self.mission_done(work)
                self.assertTrue(self.gate(self.commit(), 0)['certified'])

    def replace_tool_by_a_directory(self, *extra):
        self.write('tool')
        self.commit(message='tool')
        self.step['effects']['writes'] = ['tool', 'tool/main.txt', *extra]
        self.step['verify'] = [['file', 'tool/main.txt']]

        def work():
            (self.root / 'tool').unlink()
            self.write('tool/main.txt', 'x\n')
            self.write('tool/more.txt', 'y\n')
        self.mission_done(work)

    def test_a_file_replaced_by_a_directory_of_declared_files_is_certified(self):
        self.replace_tool_by_a_directory('tool/more.txt')
        report = self.gate(self.commit(), 0)
        self.assertEqual(self.artifact(report, 'tool')['result'], 'files_declared')

    def test_a_directory_with_an_undeclared_file_is_not_certified(self):
        self.replace_tool_by_a_directory()
        partial = self.gate(self.commit('tool/main.txt'), 1)
        self.assertEqual(self.reasons(partial), {'unverified_directory'})
        self.assertIn('Declare each file', self.artifact(partial, 'tool')['detail'])
        self.assertEqual(self.reasons(self.gate(self.commit(), 1)), {'unverified_directory'})

    def test_an_ignored_file_keeps_its_directory_unverified_but_bytecode_does_not(self):
        self.replace_tool_by_a_directory('tool/more.txt')
        (self.root / '.git/info/exclude').write_text('.mission/\n*.log\n__pycache__/\n')
        commit = self.commit()
        self.write('tool/__pycache__/main.pyc')
        self.assertEqual(self.artifact(self.gate(commit, 0), 'tool')['result'], 'files_declared')
        self.write('tool/run.log')
        self.assertIn('unverified_directory', self.reasons(self.gate(commit, 1)))

    def test_a_removed_undeclared_file_keeps_its_directory_unverified(self):
        self.write('pkg/old.txt')
        self.commit(message='old')
        self.step['effects']['writes'] = ['pkg', 'pkg/new.txt']
        self.step['verify'] = [['file', 'pkg/new.txt']]
        self.mission_done(lambda: ((self.root / 'pkg/old.txt').unlink(), self.write('pkg/new.txt')))
        self.assertEqual(self.reasons(self.gate(self.commit(), 1)), {'unverified_directory'})

    def test_a_linked_parent_is_still_unavailable(self):
        from mission_control.observations import observe_artifact, observe_file
        self.write('real/x.txt')
        os.symlink('real', self.root / 'linked')
        for observe in (observe_file, observe_artifact):
            self.assertEqual(observe(self.root, 'linked/x.txt')['status'], 'unavailable')
            self.assertEqual(observe(self.root, 'out.txt/x')['status'], 'absent')
            self.write()
            self.assertEqual(observe(self.root, 'out.txt/x')['status'], 'absent')

    def test_the_first_commit_of_a_repository_can_happen_during_a_step(self):
        shutil.rmtree(self.root / '.git')
        self.git('init', '-q')
        (self.root / '.gitignore').unlink()
        (self.root / '.git/info/exclude').write_text('mission/\ninput.json\n')
        self.write('before.txt')

        def work():
            self.write()
            self.write('undeclared.txt')
            self.commit('.')
        self.mission_done(work)
        self.assertEqual(self.observed(), ['undeclared.txt'])

    def test_unusual_directory_and_file_names(self):
        top = self.root
        self.root = top / ' sub'
        self.root.mkdir()
        self.contract = top / 'input.json'
        self.step['effects']['writes'] = [':(x)out.txt', 'out.txt']
        self.mission_done(lambda: (self.write(), self.write(':(x)out.txt')))
        report = self.gate(self.commit('--', 'out.txt'), 1)
        self.assertEqual(self.artifact(report)['result'], 'content_match')
        self.assertEqual(self.artifact(report, ':(x)out.txt')['result'], 'not_in_commit')

    def test_exact_validation_accepts_a_tracked_name_with_a_backslash(self):
        self.write('we\\ird.txt')
        self.commit(message='odd name')
        self.step['validation'] = {}
        self.mission_done()
        self.assertTrue(self.gate(self.commit(), 0)['certified'])

    def test_prove_copies_a_file_that_became_a_directory_with_a_link(self):
        self.write('tool')
        self.write('app.py', 'x=1\n')
        self.commit(message='tool')
        command = ['python3', '-B', '-m', 'unittest', 'test_a']
        self.step.pop('test_first_exempt')
        self.step.update(test_first={'command': command, 'test_paths': ['test_a.py']}, verify=[['exit0', *command]])
        self.step['effects']['writes'] = ['app.py', 'test_a.py']
        self.begin()
        self.write('app.py', 'x=2\n')
        self.write('test_a.py', 'import unittest,app\nclass T(unittest.TestCase):\n    def test_a(self): self.assertEqual(app.x,2)\n')
        (self.root / 'tool').unlink()
        self.write('tool/r.txt')
        os.symlink('r.txt', self.root / 'tool/l')
        self.call('prove', '--step', 'one')
        self.assertEqual(self.entry()['base_proof']['result'], 'red_against_base')


if __name__ == '__main__':
    unittest.main()
