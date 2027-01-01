"""One contract review per draft, and the `source` kind explained before the contract freezes."""
import re
import shlex

from test_draft_in_mission import DRAFT
from test_request_text import DIFFERS, FAITHFUL
from test_request_draft import Fixture

BRIEF = ('brief', '--role', 'contract', '--save', '--contract')


class ReviewOnce(Fixture):
    def asked(self):
        text = self.ok(*BRIEF, self.save()).stdout
        path = re.search('FILE: (.+)', text).group(1)
        with open(path, encoding='utf-8') as file:
            return path, re.findall('^DRAFT: ([0-9a-f]{12})$', file.read(), re.M)[-1]

    def again(self):
        return self.call(*BRIEF, self.save())

    def briefs(self):
        return len(list((self.work / '.mission/briefs').iterdir()))

    def test_a_corrected_draft_gets_no_second_brief(self):
        path, draft = self.asked()
        self.draft['mission'] += ' as asked'
        for reply in (None, DIFFERS):
            with self.subTest(reply):
                if reply:
                    self.review(reply, draft)
                result = self.again()
                self.assertEqual((result.returncode, result.stdout, self.briefs()), (2, '', 1))
                self.assertIn('init --contract', result.stderr)
                self.assertIn('.mission/replies/contract.txt' if reply else path, result.stderr)
        self.assertEqual(self.call(*BRIEF[:3], '--contract', self.save()).returncode, 2)
        self.assertEqual(self.init('--contract-review', '.mission/replies/contract.txt').returncode, 0)

    def test_a_change_after_a_pass_or_an_unreadable_reply_gets_a_new_brief(self):
        for number, reply in enumerate((FAITHFUL, FAITHFUL + ' - except AC-1', 'I am not sure')):
            with self.subTest(reply):
                draft = self.asked()[1]
                self.draft['mission'] += ' again'
                self.assertEqual(self.again().returncode, 2)
                self.review(reply, draft)
                self.assertIn('brief --role contract', self.validate().stderr)
                self.assertEqual(self.again().returncode, 0)
                self.assertEqual(self.briefs(), number + 2)

    def test_the_newest_question_counts(self):
        self.review(FAITHFUL, self.asked()[1])
        self.draft['mission'] += ' again'
        draft = self.asked()[1]
        self.draft['mission'] += ' and again'
        self.assertEqual(self.again().returncode, 2)
        (self.work / '.mission/replies/second.txt').write_text(f'DRAFT: {draft}\n{DIFFERS}\n', encoding='utf-8')
        self.assertEqual(self.again().returncode, 2)

    def test_the_same_draft_another_request_and_a_revision_may_ask(self):
        draft = self.asked()[1]
        self.assertEqual(self.again().returncode, 0)
        self.draft['request']['text'] += ' Now return 3.'
        self.draft['request']['background'].append('Now return 3.')
        draft = self.asked()[1]
        self.assertEqual(self.init('--contract-review', self.review(FAITHFUL, draft)).returncode, 0)
        self.draft['mission'] += ' again'
        self.assertEqual(self.again().returncode, 0)
        self.draft['mission'] += ' and again'
        self.assertEqual(self.again().returncode, 0)

    def test_a_linked_reply_is_not_followed(self):
        draft = self.asked()[1]
        outside = self.work.parent / 'reply.txt'
        outside.write_text(f'DRAFT: {draft}\n{FAITHFUL}\n', encoding='utf-8')
        (self.work / '.mission/replies').mkdir()
        (self.work / '.mission/replies/one.txt').symlink_to(outside)
        self.draft['mission'] += ' again'
        self.assertEqual(self.again().returncode, 2)


class WayOn(Fixture):
    """A session asked four readers about one brief and then stopped, although its first saved reply was enough."""
    asked = ReviewOnce.asked

    def saved(self, name, reply, draft):
        folder = self.work / '.mission/replies'
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(f'DRAFT: {draft}\n{reply}\n', encoding='utf-8')

    def init_in(self, text):
        """The one init command that the text shows, as a shell reads it."""
        found = re.findall(r'next \(advisory\): (init .*?) -- ', text)
        self.assertEqual(len(found), 1, text)
        return shlex.split(found[0])

    def test_a_saved_difference_is_named_in_a_command_that_works(self):
        draft = self.asked()[1]
        self.saved('first try.txt', DIFFERS, draft)
        self.draft['mission'] += ' as asked'
        argv = self.init_in(self.validate().stderr)
        self.assertEqual(argv, ['init', '--contract', DRAFT, '--contract-review', '.mission/replies/first try.txt'])
        self.assertEqual(self.init_in(self.call(*BRIEF, self.save()).stderr), argv)
        self.ok(*argv)

    def test_the_command_keeps_the_workspace_that_was_named(self):
        draft = self.asked()[1]
        self.saved('1.txt', DIFFERS, draft)
        self.draft['mission'] += ' as asked'
        argv = self.init_in(self.call(*BRIEF, self.save(), '--workspace', str(self.work)).stderr)
        self.assertEqual(argv[-2:], ['--workspace', str(self.work)])
        self.ok(*argv)

    def test_a_declared_path_that_init_refuses_spends_no_review(self):
        self.draft['steps'][0]['effects']['writes'].append('.mission/notes.md')
        self.assertIn('init will refuse this draft: declared path .mission/notes.md', self.validate().stderr)
        refused = self.call(*BRIEF, self.save())
        self.assertEqual((refused.returncode, refused.stdout), (2, ''))
        self.assertIn('inside the mission directory', refused.stderr)

    def test_a_pass_for_an_older_draft_leads_to_the_saved_difference(self):
        draft = self.asked()[1]
        self.saved('1.txt', DIFFERS, draft)
        self.saved('4.txt', FAITHFUL, draft)
        self.draft['mission'] += ' as asked'
        refused = self.init('--contract-review', '.mission/replies/4.txt')
        self.assertEqual(refused.returncode, 2)
        self.assertNotIn('print a new brief', refused.stderr)
        self.ok(*self.init_in(refused.stderr))

    def test_a_pass_for_an_older_draft_alone_leads_to_a_new_brief_that_is_printed(self):
        draft = self.asked()[1]
        self.saved('1.txt', FAITHFUL, draft)
        self.draft['mission'] += ' again'
        refused = self.init('--contract-review', '.mission/replies/1.txt').stderr
        self.assertIn('print a new brief', refused)
        self.assertEqual(self.call(*BRIEF, self.save()).returncode, 0)

    def test_without_a_saved_reply_saving_it_comes_first(self):
        path, _ = self.asked()
        self.draft['mission'] += ' as asked'
        note = self.validate().stderr
        self.assertLess(note.index('ave that whole reply'), note.index('FAITHFUL'))
        self.assertIn(path, note)

    def test_a_difference_about_another_request_is_not_offered(self):
        self.saved('1.txt', DIFFERS, self.asked()[1])
        self.draft['request']['text'] += ' Now return 3.'
        self.draft['request']['background'].append('Now return 3.')
        draft = self.asked()[1]
        self.saved('2.txt', FAITHFUL, draft)
        self.draft['mission'] += ' again'
        self.assertNotIn('1.txt', self.init('--contract-review', '.mission/replies/2.txt').stderr)


class SourceKind(Fixture):
    NOTE = 'only accepts a web address'

    def test_validate_explains_the_source_kind_before_the_contract_freezes(self):
        self.assertNotIn(self.NOTE, self.validate().stderr)
        item = self.draft['acceptance'][0]
        item['evidence_kinds'] = ['behavior', 'source']
        result = self.validate()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stderr, 'AC-1.*' + self.NOTE)
        item['description'] += ' as in https://example.invalid/spec'
        self.assertNotIn(self.NOTE, self.validate().stderr)

    def test_the_refusal_names_the_way_out(self):
        self.draft['acceptance'][0]['evidence_kinds'] = ['behavior', 'source']
        self.draft['acceptance_panel'] = {'mode': 'none'}
        self.assertEqual(self.init().returncode, 0)
        for refs in ((), ('--evidence-ref', 'source:docs/rules.md')):
            result = self.call('criterion-review', '--criterion', 'AC-1', '--verdict', 'unverified', '--rationale', 'x',
                               '--evidence-kind', 'source', *refs)
            self.assertEqual(result.returncode, 2)
            self.assertIn('revise', result.stderr)
            self.assertIn('unverified', result.stderr)
