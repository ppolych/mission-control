"""Hints during a recheck, a proof of existing work, and what revise and migrate must refuse or keep."""
import json
import os

from test_draft_in_mission import DRAFT, DraftFixture


class Hints(DraftFixture):
    def draft(self, **step):
        self.repository()
        data = json.loads((self.work / DRAFT).read_text(encoding='utf-8'))
        data['steps'][0].update(step)
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        return data

    def begin(self):
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        return self.ok('start', '--step', 'fix').stderr

    def advised(self):
        return json.loads(self.ok('status').stdout)['next_action']

    def test_a_proof_that_found_nothing_is_not_answered_with_red(self):
        """red refused with "run prove and follow the next hint", and that hint was red."""
        self.draft()
        (self.work / 'app.py').write_text('def value():\n    return 2\n', encoding='utf-8')
        self.git('commit', '-q', '-a', '-m', 'work')
        self.begin()
        self.assertIn('run prove', self.call('red', '--step', 'fix').stderr)
        self.call('prove', '--step', 'fix')
        advice = self.advised()
        self.assertEqual(advice['argv'][0], 'test-first-note')

    def test_a_proof_before_any_work_still_leads_to_red(self):
        self.draft()
        self.begin()
        self.call('prove', '--step', 'fix')
        self.assertEqual(self.advised()['argv'][0], 'red')
        self.assertIn('If it passes here, record test-first-note', self.advised()['note'])
        self.ok('red', '--step', 'fix')

    def test_an_assessment_during_a_recheck_does_not_ask_for_the_work(self):
        data = self.draft()
        step = data['steps'][0]
        step['verify'] = [{'manual': 'The mail was sent'}, *step['verify']]
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        self.begin()
        self.ok('red', '--step', 'fix')
        (self.work / 'app.py').write_text('def value():\n    return 2\n', encoding='utf-8')
        self.assertIn('Finish the work first', self.advised()['note'])
        self.ok('assess', '--step', 'fix', '--check', '0', '--verdict', 'pass', '--rationale', 'Seen')
        self.ok('verify', '--step', 'fix')
        self.ok('resume', '--rationale', 'Look again')
        hint = self.ok('start', '--step', 'fix', '--revalidate').stderr
        self.assertIn('assess --step fix', hint)
        self.assertIn('do not repeat the work', hint)
        self.assertNotIn('Finish the work', hint)


class Revision(DraftFixture):
    def test_revise_refuses_what_init_would_refuse(self):
        self.repository()
        outside = self.work.parent / 'outside'
        outside.mkdir()
        os.symlink(outside, self.work / 'link')
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        data = json.loads((self.work / DRAFT).read_text(encoding='utf-8'))
        for name, text in (('link/x', 'escapes allowed_paths'), ('.mission/notes.md', 'is inside the mission directory'), ('later', 'is inside declared path')):
            with self.subTest(name):
                proposed = json.loads(json.dumps(data))
                proposed['allowed_paths'] = ['.']
                proposed['steps'][0]['effects']['writes'].append(name)
                (self.work / '.mission/next.json').write_text(json.dumps(proposed), encoding='utf-8')
                destination = 'later/r1' if name == 'later' else '.mission/r1'
                result = self.call('revise', '--contract', '.mission/next.json', '--destination', destination, '--reason', 'More')
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn(text, result.stderr)
                self.assertFalse((self.work / destination).exists())
                self.assertFalse((self.work / '.mission/revisions.txt').exists())


class Migration(DraftFixture):
    def test_a_legacy_field_with_a_later_meaning_becomes_a_comment(self):
        (self.work / 'old').mkdir(parents=True)
        legacy = {'mission': 'x', 'request': 'as asked by mail', 'acceptance_panel': 'the team',
                  'features': [{'id': 'f1', 'steps': ['do a'], 'validation': 'QA looks', 'watch': 'the log'}]}
        (self.work / 'old/contract.json').write_text(json.dumps(legacy), encoding='utf-8')
        self.ok('migrate', '--mission', 'old', '--destination', 'new')
        contract = json.loads((self.work / 'new/contract.json').read_text(encoding='utf-8'))
        self.assertEqual((contract['_request'], contract['_acceptance_panel'], contract['steps'][0]['_validation'], contract['steps'][0]['_watch']),
                         ('as asked by mail', 'the team', 'QA looks', 'the log'))
        self.ok('init', '--mission', 'new')
        self.ok('start', '--mission', 'new', '--step', 'f1')
        self.ok('assess', '--mission', 'new', '--step', 'f1', '--check', '0', '--verdict', 'pass', '--rationale', 'ok')


class Table(DraftFixture):
    def test_the_reference_lists_every_action(self):
        import re
        from pathlib import Path
        top = Path(__file__).resolve().parents[1]
        code = (top / 'scripts/mission_control/next_action.py').read_text(encoding='utf-8')
        row = next(line for line in (top / 'references/commands-reports.md').read_text(encoding='utf-8').splitlines() if line.startswith('| `action` |'))
        actions = set(re.findall(r"_report\('(\w+)'", code)) - {'metrics'}
        self.assertGreater(len(actions), 15)
        self.assertEqual(sorted(name for name in actions if '`' + name + '`' not in row), [])
