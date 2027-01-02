"""Refusals and hints name a command that works at that moment, also for unusual names."""
import json
from pathlib import Path
import shlex

from test_acceptance_panel import CLEAN, PanelFixture
from test_draft_in_mission import DRAFT, DraftFixture


class WayOn(PanelFixture):
    """A session asked four times about a finished step, because each refusal only said that nothing was left there."""
    def refused(self, *args):
        before = self.checkpoint()
        result = self.call(*args)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(self.checkpoint(), before)
        return result.stderr

    def test_a_current_step_names_the_next_command_instead_of_start(self):
        self.repository()
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        self.ok('start', '--step', 'fix')
        self.ok('red', '--step', 'fix')
        (self.work / 'app.py').write_text('def value():\n    return 2\n', encoding='utf-8')
        self.ok('verify', '--step', 'fix')
        for args in (('verify',), ('start',), ('start', '--revalidate')):
            with self.subTest(args):
                text = self.refused(*args, '--step', 'fix')
                self.assertIn('the next command is criterion-review --criterion AC-1', text)
                self.assertNotIn('start --step', text)

    def test_a_finished_mission_names_its_next_command(self):
        self.finished()
        self.assertIn('the next command is brief --role skeptic --save', self.refused('start', '--step', 'fix', '--revalidate'))

    def test_a_changed_step_is_sent_to_revalidation(self):
        self.repository()
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        self.ok('start', '--step', 'fix')
        self.ok('red', '--step', 'fix')
        (self.work / 'app.py').write_text('def value():\n    return 2\n', encoding='utf-8')
        self.ok('verify', '--step', 'fix')
        (self.work / 'app.py').write_text('def value():\n    return 1 + 1\n', encoding='utf-8')
        self.assertIn('start --step fix --revalidate', self.refused('verify', '--step', 'fix'))
        self.ok('start', '--step', 'fix', '--revalidate')

    def test_another_active_step_is_named_first(self):
        self.repository()
        data = json.loads((self.work / DRAFT).read_text(encoding='utf-8'))
        data['steps'].append(dict(data['steps'][0], id='two'))
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        self.ok('start', '--step', 'two')
        for args in (('verify',), ('red',), ('prove',)):
            with self.subTest(args):
                self.assertIn('finish step two first, then start --step fix', self.refused(*args, '--step', 'fix'))

    def test_red_after_a_change_of_unconfirmed_work_names_the_start(self):
        self.repository()
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        self.ok('start', '--step', 'fix')
        (self.work / 'app.py').write_text('def value():\n    return 2\n', encoding='utf-8')
        self.ok('test-first-note', '--step', 'fix', '--reason', 'Written first')
        self.ok('verify', '--step', 'fix')
        self.assertIn('prove --step fix can still show', self.refused('red', '--step', 'fix'))
        (self.work / 'app.py').write_text('def value():\n    return 1 + 1\n', encoding='utf-8')
        self.assertIn('start --step fix --revalidate, then prove --step fix', self.refused('red', '--step', 'fix'))

    def test_work_that_was_resumed_is_sent_to_the_start_that_is_accepted(self):
        self.finished()
        self.assertEqual(self.call('goal-review', '--verdict', 'fail', '--rationale', 'Not yet').returncode, 1)
        self.ok('resume', '--rationale', 'Look again')
        for args in (('verify',), ('red',), ('prove',)):
            with self.subTest(args):
                self.assertIn('start --step fix --revalidate', self.refused(*args, '--step', 'fix'))
        self.ok('start', '--step', 'fix', '--revalidate')

    def test_an_answer_to_an_old_approval_request_leads_to_a_new_one(self):
        self.repository()
        data = json.loads((self.work / DRAFT).read_text(encoding='utf-8'))
        data['mode'] = 'controlled'
        data['steps'][0].update(risk='high', watch=['input.txt'])
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        (self.work / 'input.txt').write_text('a', encoding='utf-8')
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        self.assertEqual(self.call('start', '--step', 'fix').returncode, 3)
        old = self.advised()
        self.assertEqual(old[0], 'approve')
        (self.work / 'input.txt').write_text('b', encoding='utf-8')
        self.assertIn('a watched input changed', self.refused(*[word if word != 'TEXT' else 'yes' for word in old]))
        self.assertEqual(self.advised(), ['start', '--step', 'fix'])
        self.assertEqual(self.call(*self.advised()).returncode, 3)
        new = self.advised()
        self.assertEqual((new[0], new == old), ('approve', False))
        self.ok(*[word if word != 'TEXT' else 'yes' for word in new])

    def advised(self):
        return json.loads(self.ok('status').stdout)['next_action']['argv']

    def test_a_mission_directory_that_looks_like_an_option_works_in_hints(self):
        self.repository()
        hint = self.ok('init', '--mission=-m', '--contract', DRAFT, '--workspace', str(self.work)).stderr
        self.ok(*shlex.split(hint.split('next (advisory): ')[1].split(' -- ')[0]))

    def test_minor_findings_of_an_accepted_version_need_no_record(self):
        self.finished()
        self.votes()
        self.assertIn('where they need no record', self.reply('review-record', CLEAN).stderr)


class UnusualNames(DraftFixture):
    def test_a_refusal_quotes_the_step_and_the_mission_directory(self):
        self.repository()
        data = json.loads((self.work / DRAFT).read_text(encoding='utf-8'))
        data['steps'][0]['id'] = '-fix'
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        mission = ('--mission', 'my mission')
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work), *mission)
        for args in (('verify',), ('red',), ('prove',), ('brief', '--role', 'worker')):
            with self.subTest(args):
                text = self.call(*args, '--step=-fix', *mission).stderr
                self.assertIn('start --step=-fix', text)
                self.assertNotIn('--step -fix', text)
        hint = self.ok('start', '--step=-fix', *mission).stderr
        if 'Add --mission' in hint:
            words = shlex.split(hint.split(' Add ', 1)[1].split(' to every command')[0])
            self.assertEqual(words, list(mission))


class LargeDiff(DraftFixture):
    def test_a_diff_is_cut_by_bytes_and_stays_readable(self):
        from test_untrusted_workspace import DIFF_BYTES
        self.repository()
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        self.ok('start', '--step', 'fix')
        # Two bytes for each letter, after one more byte so that the cut falls inside a letter for one of the two sizes.
        for extra in ('', 'x'):
            with self.subTest(extra):
                (self.work / 'app.py').write_text('# ' + extra + 'é' * DIFF_BYTES + '\n', encoding='utf-8')
                text = self.ok('brief', '--role', 'skeptic').stdout
                self.assertIn('[diff cut at ' + str(DIFF_BYTES) + ' bytes]', text)
                self.assertLess(text.count('é'), DIFF_BYTES // 2 + 1)
                self.assertNotIn('\N{REPLACEMENT CHARACTER}', text)
