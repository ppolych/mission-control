"""Drafts are refused only for what would change the work, and costly plans are named while they can still change."""
import json

from test_next_step_advice import Fixture
from test_draft_in_mission import DRAFT
from test_request_draft import Fixture as RequestFixture


class Background(RequestFixture):
    def test_background_words_that_the_text_lacks_are_noted_and_not_refused(self):
        self.draft['request']['background'].append('End with one STATUS line.')
        result = self.validate()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("background holds words that request.text lacks; they account for no part of the request: 'End with one STATUS line.'", result.stderr)

    def test_a_near_copy_still_leaves_the_real_sentence_open(self):
        self.draft['request']['background'] = ['Keep its name.']
        result = self.validate()
        self.assertEqual(result.returncode, 2)
        self.assertIn('- Keep the name.', result.stderr)
        self.assertNotIn('copy them exactly', result.stderr)

    def test_the_contract_reader_sees_which_background_is_not_in_the_request(self):
        from mission_control.request_text import review_brief
        self.draft['request']['background'].append('End with one STATUS line.')
        text = review_brief(self.draft)
        self.assertIn('- "Keep the name."\n', text)
        self.assertIn('- "End with one STATUS line." (not in the request above)\n', text)


class SharedFiles(Fixture):
    def draft(self, **fields):
        self.repository()
        data = json.loads((self.work / DRAFT).read_text(encoding='utf-8'))
        self.second(data, **fields)
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        return self.call('validate', '--contract', DRAFT)

    def test_steps_that_change_the_same_files_are_named(self):
        result = self.draft()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Steps fix, second change the same files (app.py, test_app.py)', result.stderr)

    def test_a_refused_draft_names_them_at_once(self):
        result = self.draft(risk='none')
        self.assertEqual(result.returncode, 2)
        self.assertIn('Steps fix, second change the same files', result.stderr)

    def test_a_directory_shares_the_files_inside_it_in_either_order(self):
        from mission_control.draft_problems import shared_files_note
        rows = [{'id': 'a', 'effects': {'writes': ['pkg/one.py']}}, {'id': 'b', 'effects': {'writes': ['./pkg']}}]
        for steps in (rows, rows[::-1]):
            self.assertIn('(pkg/one.py)', shared_files_note({'steps': steps}))
        self.assertEqual(shared_files_note({'steps': [rows[0], {'id': 'c', 'effects': {'writes': ['pkg/one']}}]}), '')

    def test_separate_files_get_no_note(self):
        result = self.draft(effects={'reads': [], 'writes': ['b.py', 'test_b.py'], 'network': 'none', 'external_actions': [], 'reversible': True},
                            test_first={'command': ['python3', '-B', '-m', 'unittest'], 'test_paths': ['test_b.py']})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('the same files', result.stderr)
