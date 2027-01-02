"""Undeclared changes stay visible across interruptions, checks-only runs and revisions, and only those."""
import copy
import json
from pathlib import Path
import sys

from test_draft_in_mission import DraftFixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mission_control import settings  # noqa: E402

DRAFT = '.mission/draft-contract.json'


def step(name, **changes):
    value = {'id': name, 'description': 'write ' + name, 'verify': [['file', name + '.txt']], 'acceptance_refs': ['AC-' + name],
             'effects': {'reads': [], 'writes': [name + '.txt'], 'network': 'none', 'external_actions': [], 'reversible': True},
             'test_first_exempt': {'kind': 'docs', 'reason': 'text'}, 'retry': 'inspect'}
    return dict(value, **changes)


class CarriedScope(DraftFixture):
    def begin(self, *steps, **changes):
        self.repository()
        self.data = {'schema_version': 3, 'discipline': 'strict', 'mission': 'm', 'steps': list(steps),
                     'acceptance': [{'id': 'AC-' + item['id'], 'description': 'd'} for item in steps], **changes}
        (self.work / DRAFT).write_text(json.dumps(self.data), encoding='utf-8')
        self.ok('init', '--contract', DRAFT)

    def write(self, name, text='x\n'):
        (self.work / name).write_text(text, encoding='utf-8')

    def recover(self, name, resolution, *mission):
        digest = json.loads(self.ok('recovery', '--step', name, *mission).stdout)['digest']
        self.ok('recover', '--step', name, '--digest', digest, '--resolution', resolution, '--rationale', 'inspected', *mission)

    def certify(self, *names, mission=()):
        for name in names:
            self.ok('criterion-review', '--criterion', 'AC-' + name, '--verdict', 'supported', '--rationale', 'seen',
                    '--evidence-ref', 'check:' + name + ':0', *mission)
        self.ok('finish', *mission)
        self.ok('goal-review', '--verdict', 'pass', '--rationale', 'seen', *mission)
        self.git('add', *(name + '.txt' for name in names))
        self.git('commit', '-qm', 'work')
        report = json.loads(self.call('gate', '--commit', 'HEAD', *mission).stdout)
        return {problem['reason'] for problem in report['not_certified']}

    def revise(self, number, data, *parent):
        name = '.mission/r' + str(number)
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        self.ok('revise', '--contract', DRAFT, '--destination', name, '--reason', 'r', *parent)
        self.ok('init', '--workspace', str(self.work), '--mission', name)
        return '--mission', name

    def test_a_revision_keeps_what_an_older_release_left_as_a_bare_snapshot(self):
        from gate_state_helper import rewrite
        self.begin(step('a'))
        self.ok('start', '--step', 'a')
        self.write('stray.txt')
        path = self.work / '.mission/state/progress.json'
        start = json.loads(path.read_text(encoding='utf-8'))['steps']['a']['scope_start']
        self.ok('resume')
        state = json.loads(path.read_text(encoding='utf-8'))
        state['steps']['a'].pop('scope_carried')
        state['steps']['a']['scope_start'] = start
        rewrite(self.work / '.mission', state)
        mission = self.revise(2, dict(self.data, mission='m2'))
        self.ok('start', '--step', 'a', *mission)
        self.write('a.txt')
        self.ok('verify', '--step', 'a', *mission)
        self.assertIn('open_scope_observation', self.certify('a', mission=mission))

    def test_checks_alone_do_not_blame_the_work_of_another_step(self):
        self.begin(step('a'), step('b'), workspace_isolation='dedicated')
        self.ok('start', '--step', 'a')
        self.write('a.txt')
        self.ok('resume')
        self.ok('start', '--step', 'b')
        self.write('b.txt')
        self.ok('verify', '--step', 'b')
        self.recover('a', 'completed')
        self.ok('start', '--step', 'a', '--revalidate')
        self.ok('verify', '--step', 'a')
        self.assertEqual(self.certify('a', 'b'), set())

    def test_a_snapshot_left_by_an_older_release_still_counts(self):
        self.begin(step('a'), step('b'))
        self.ok('start', '--step', 'a')
        self.write('a.txt')
        self.write('b.txt')
        self.write('other.txt')
        from mission_control import scope_check
        state = json.loads((self.work / '.mission/state/progress.json').read_text())
        entry = dict(state['steps']['a'], status='pending')
        scope_check.begin_step(self.data, entry, state, self.work / '.mission')
        self.assertEqual([item['paths'] for item in entry['scope_carried']], [['other.txt']])

    def test_removing_the_leftover_of_another_step_is_not_a_change(self):
        self.begin(step('a'), step('b'), workspace_isolation='dedicated')
        self.ok('start', '--step', 'b')
        self.write('junk.txt')
        self.ok('block', '--step', 'b', '--reason', 'r')
        self.ok('start', '--step', 'a')
        self.write('a.txt')
        (self.work / 'junk.txt').write_text('other')
        self.assertIn('junk.txt', self.call('verify', '--step', 'a').stderr)
        (self.work / 'junk.txt').unlink()
        self.ok('verify', '--step', 'a')

    def test_an_older_snapshot_of_another_step_shows_what_was_put_back(self):
        self.begin(step('a'), step('b'), workspace_isolation='dedicated')
        self.ok('start', '--step', 'b')
        path = self.work / '.mission/state/progress.json'
        left = json.loads(path.read_text())['steps']['b']['scope_start']
        self.write('junk.txt')
        self.ok('block', '--step', 'b', '--reason', 'r')
        self.ok('start', '--step', 'a')
        self.write('a.txt')
        (self.work / 'junk.txt').unlink()
        from mission_control import scope_check
        state = json.loads(path.read_text())
        state['steps']['b'].pop('scope_carried')
        observed = scope_check.observe_attempts(self.data['steps'][0], state['steps']['a'], state, self.work / '.mission')['observed']
        self.assertEqual([seen['path'] for seen in observed], ['junk.txt'])
        state['steps']['b']['scope_start'] = left
        observed = scope_check.observe_attempts(self.data['steps'][0], state['steps']['a'], state, self.work / '.mission')['observed']
        self.assertEqual(observed, [])

    def test_an_undeclared_change_during_checks_that_never_passed_is_kept(self):
        self.begin(step('a'))
        self.ok('start', '--step', 'a')
        self.ok('resume')
        self.recover('a', 'completed')
        self.ok('start', '--step', 'a', '--revalidate')
        self.write('undeclared.txt')
        self.ok('block', '--step', 'a', '--reason', 'r')
        self.recover('a', 'not_applied')
        self.ok('start', '--step', 'a')
        self.write('a.txt')
        self.ok('verify', '--step', 'a')
        self.assertEqual(self.certify('a'), {'open_scope_observation'})

    def test_a_change_to_the_file_of_another_step_during_such_checks_is_kept(self):
        self.begin(step('a'), step('b'))
        self.ok('start', '--step', 'a')
        self.ok('resume')
        self.recover('a', 'completed')
        self.ok('start', '--step', 'a', '--revalidate')
        self.write('b.txt')
        self.ok('block', '--step', 'a', '--reason', 'r')
        carried = json.loads(self.ok('status').stdout)['steps']['a']['scope_carried']
        self.assertEqual([item['paths'] for item in carried], [['b.txt']])

    def test_the_hint_leaves_checks_that_cannot_pass(self):
        self.begin(step('a', retry='safe'))
        self.ok('start', '--step', 'a')
        self.ok('resume')
        self.ok('start', '--step', 'a', '--revalidate')
        refused = self.call('verify', '--step', 'a')
        self.assertIn('start it again without --revalidate', refused.stderr)
        self.ok('block', '--step', 'a', '--reason', 'nothing was done')
        self.assertEqual(json.loads(self.ok('status').stdout)['next_action']['argv'], ['start', '--step', 'a'])
        self.ok('start', '--step', 'a')

    def test_a_safe_step_interrupted_by_an_older_release_can_start_again(self):
        self.begin(step('a', retry='safe'))
        self.ok('start', '--step', 'a')
        self.ok('resume')
        from argparse import Namespace
        from mission_control.lifecycle_start import start_step
        path = self.work / '.mission/state/progress.json'
        state = json.loads(path.read_text())
        entry = state['steps']['a']
        entry.pop('attempt_interrupted')
        from mission_control.guidance import step_guidance
        failed = dict(entry, failed_verification=True)
        advice = step_guidance(self.data, dict(state, steps={'a': failed}), self.data['steps'][0])
        self.assertEqual(advice['suggested_action'], 'inspect_then_start')
        self.assertIsNone(start_step(self.data, state, self.data['steps'][0], entry, Namespace(revalidate=False, context=None), path))
        self.assertEqual(entry['attempts'], 2)

    def test_a_revision_keeps_that_an_attempt_was_not_observed(self):
        self.begin(step('a'))
        extra = [self.work / ('extra' + str(index)) for index in range(settings.MAX_SCOPE_PATHS + 1)]
        for path in extra:
            path.touch()
        self.ok('start', '--step', 'a')
        for path in extra:
            path.unlink()
        self.write('app.py', 'changed\n')
        self.ok('block', '--step', 'a', '--reason', 'r')
        mission = self.revise(2, self.data)
        self.ok('start', '--step', 'a', *mission)
        self.write('a.txt')
        self.ok('verify', '--step', 'a', *mission)
        self.assertEqual(self.certify('a', mission=mission), {'scope_check_not_performed'})

    def test_a_path_declared_only_for_one_revision_is_reported_again(self):
        self.begin(step('a'))
        self.ok('start', '--step', 'a')
        self.write('u.txt')
        self.ok('block', '--step', 'a', '--reason', 'r')
        wider = copy.deepcopy(self.data)
        wider['steps'][0]['effects']['writes'].append('u.txt')
        second = self.revise(2, wider)
        self.assertEqual(json.loads(self.ok('handoff', '--compact', *second).stdout)['open_scope_observations'], [])
        third = self.revise(3, self.data, *second)
        self.assertEqual(json.loads(self.ok('handoff', '--compact', *third).stdout)['open_scope_observations'], ['u.txt'])

    def test_status_names_a_changed_controller_first(self):
        self.begin(step('a'))
        path = self.work / '.mission/state/progress.json'
        from mission_control.guidance import installation_identity
        from mission_control.guidance import with_controller
        from mission_control.next_action import next_action
        state = json.loads(path.read_text())
        state['controller'].update(version='0.0.1', engine_fingerprint='0' * 64)
        found = with_controller(next_action(self.data, state, Path('.mission')), state, installation_identity(), Path('.mission'))
        self.assertEqual(found['action'], 'controller_adopt')
        from unittest.mock import patch
        import contextlib
        import io
        from mission_control import cli
        output = io.StringIO()
        arguments = type('Arguments', (), {'command': 'status', 'compact': False})
        with contextlib.redirect_stdout(output), patch.dict(state):
            cli.run_report(self.data, state, arguments, Path('.mission'))
        self.assertEqual(json.loads(output.getvalue())['next_action']['action'], 'controller_adopt')
