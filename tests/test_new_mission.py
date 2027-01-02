"""New work after a finished mission: every place that says it needs a new mission names the directory to use."""
import json
import shutil

from test_acceptance_panel import PanelFixture
from test_draft_in_mission import DRAFT


class NewWork(PanelFixture):
    """The refusal only said "already initialized", and no document told a later session where the next mission goes."""
    def setUp(self):
        super().setUp()
        self.finished('observe')

    def refused(self):
        before = self.checkpoint()
        result = self.call('init', '--contract', DRAFT, '--workspace', str(self.work))
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(self.checkpoint(), before)
        return result.stderr

    def test_a_mission_without_its_goal_review_is_continued(self):
        text = self.refused()
        self.assertIn('already initialized', text)
        self.assertIn('handoff --compact', text)
        self.assertNotIn('.mission-2', text)

    def test_a_reviewed_mission_sends_new_work_to_its_own_directory(self):
        self.ok('goal-review', '--verdict', 'pass', '--rationale', 'ok')
        self.assertIn('--mission .mission-2', self.refused())
        note = json.loads(self.ok('handoff', '--compact').stdout)['next_action']['note']
        self.assertIn('--mission .mission-2', note)
        (self.work / '.mission-2').mkdir()
        self.assertIn('--mission .mission-3', self.refused())
        (self.work / '.mission-2').rmdir()
        (self.work / '.mission-2').mkdir()
        shutil.copy(self.work / DRAFT, self.work / '.mission-2/draft-contract.json')
        self.ok('init', '--mission', '.mission-2', '--contract', '.mission-2/draft-contract.json', '--workspace', str(self.work))

    def test_a_failed_goal_review_is_not_called_finished(self):
        self.call('goal-review', '--verdict', 'fail', '--rationale', 'a gap')
        self.assertNotIn('.mission-2', self.refused())
        self.assertNotIn('.mission-2', self.ok('handoff', '--compact').stdout)

    def test_a_revision_inside_its_parent_names_a_directory_beside_the_parent(self):
        from mission_control.guidance import new_work
        self.assertIn(' ' + str(self.work / '.mission-2'), new_work(self.work / '.mission/r2'))

    def test_an_unreadable_checkpoint_is_not_called_finished(self):
        path = self.work / '.mission/state/progress.json'
        path.write_text('{', encoding='utf-8')
        text = self.refused()
        self.assertIn('requires recovery', text)
        self.assertNotIn('.mission-2', text)
