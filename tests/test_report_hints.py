"""A hint names a command that works, and a report says what it left out."""
import json
import os
import unittest

from gate_fixture import GateBase
from decided_template import without_request
from test_acceptance_panel import DRAFT, PanelFixture
from v3_fixture import V3Fixture


class Hints(V3Fixture):
    def action(self, *command):
        return json.loads(self.call(*(command or ('status',))).stdout)['next_action']

    def test_a_source_review_hint_carries_a_source_reference(self):
        self.data['acceptance'][0]['evidence_kinds'] = ['source']
        self.init()
        self.complete()
        self.assertIn('source:URL', self.action()['argv'])

    def test_an_id_that_starts_with_a_dash_is_joined_to_its_option(self):
        self.data['steps'][0]['id'] = '-one'
        self.init()
        argv = self.action()['argv']
        self.assertIn('--step=-one', argv)
        self.assertEqual(self.call(*argv[:2]).returncode, 0)

    def test_a_changed_controller_is_named_before_a_command_it_refuses(self):
        from gate_state_helper import rewrite
        self.init()
        state = self.state()
        state['controller']['engine_fingerprint'] = '0' * 64
        rewrite(self.mission, state)
        for command in (('handoff', '--compact'), ('handoff',), ('diagnose',)):
            action = self.action(*command)
            self.assertEqual((action['argv'][0], action['requires_user']), ('controller-adopt', True), command)
        self.assertEqual(self.call('controller-adopt', '--rationale', 'upgraded').returncode, 0)
        self.assertEqual(self.action('handoff')['action'], 'start')

    def test_a_fresh_unmet_verdict_on_open_work_is_not_stale(self):
        self.init()
        self.assertEqual(self.call('criterion-review', '--criterion', 'AC-1', '--verdict', 'unmet', '--rationale', 'x').returncode, 1)
        row = json.loads(self.call('coverage').stdout)['criteria'][0]
        self.assertEqual((row['status'], row['stale']), ('unmet', False))
        self.complete()
        self.assertTrue(json.loads(self.call('coverage').stdout)['criteria'][0]['stale'])

    def test_a_supported_verdict_does_not_survive_reopened_work(self):
        self.init()
        self.complete()
        self.assertEqual(self.review().returncode, 0)
        self.assertEqual(self.call('resume').returncode, 0)
        row = json.loads(self.call('coverage').stdout)['criteria'][0]
        self.assertEqual((row['status'], row['stale']), ('unverified', True))

    def test_flags_that_would_be_dropped_are_refused(self):
        self.init()
        self.assertEqual(self.call('stop', '--reason', 'human_paused', '--rationale', 'wait').returncode, 2)
        self.assertEqual(self.call('start', '--step', 'one', '--context', 'a').returncode, 0)
        self.assertEqual(self.call('verify', '--step', 'one', '--context', 'b').returncode, 2)
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 0)

    def test_an_old_checkpoint_without_a_workspace_is_sent_to_resume(self):
        from mission_control.next_action import next_action
        contract = {'schema_version': 2, 'mission': 'm', 'steps': [{'id': 'one', 'verify': [['file', 'a']]}]}
        self.assertEqual(next_action(contract, {'steps': {}, 'attempts': 0})['argv'], ['resume', '--workspace', 'PATH'])

    def test_an_unreadable_file_does_not_stop_the_impact_scan(self):
        (self.root / 'pkg').mkdir()
        (self.root / 'a.js').write_text('x' * 70000)
        (self.root / 'pkg/a.py').write_text('import os\n\f\ndef save():\n    pass\n')
        report = json.loads(self.call('impact', '--source-root', str(self.root), '--symbol', 'save').stdout)
        self.assertEqual([item['line'] for item in report['definitions'] + report['references']], [3, 3])
        self.assertEqual((report['skipped_files'], report['truncated']), (['a.js'], True))

    def test_lessons_search_offers_no_offset_it_refuses(self):
        (self.root / 'lessons').mkdir()
        (self.root / 'lessons/a.md').write_text('needle\n' * 1049)
        search = ('lessons-search', '--lessons-root', str(self.root / 'lessons'), '--query', 'needle', '--limit', '10', '--offset')
        self.assertEqual(json.loads(self.call(*search, '990').stdout)['next_offset'], 1000)
        report = json.loads(self.call(*search, '995').stdout)
        self.assertEqual((report['next_offset'], report['truncated']), (None, True))


class StrictHints(GateBase):
    def test_a_changed_stated_path_needs_a_new_statement(self):
        self.mission_done(lambda: (self.write(), self.write('other.txt')))
        self.call('scope-note', '--path', 'other.txt', '--disposition', 'mine', '--rationale', 'r')
        self.write('other.txt', 'edited\n')
        report = json.loads(self.call('handoff', '--compact').stdout)
        self.assertEqual(report['open_scope_observations'], ['other.txt'])
        self.assertEqual(report['next_action']['action'], 'scope_note')

    def test_a_brief_names_declared_files_git_ignores(self):
        self.write('.gitignore', 'mission/\ninput.json\ngen/\n')
        self.commit(message='ignore')
        self.step['effects'].update(writes=['gen/out.txt'], uncommitted=['gen/out.txt'])
        self.step['verify'] = [['file', 'gen/out.txt']]
        self.mission_done(lambda: self.write('gen/out.txt', 'IMPORTANT\n'))
        result = self.call('brief', '--role', 'reviewer')
        brief = result.stdout
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('git ignores them; read them yourself: gen/out.txt', brief)
        self.assertNotIn('IMPORTANT', brief)


class PanelHint(PanelFixture):
    def test_replies_belong_to_the_selected_mission(self):
        self.repository()
        data = json.loads((self.work / DRAFT).read_text(encoding='utf-8'))
        without_request(data)
        data['acceptance_panel'] = {'mode': 'enforce', 'skeptics': 1}
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        root = ('--mission', os.path.join('runs', 'my mission'))
        self.ok('init', '--contract', DRAFT, *root)
        self.ok('start', '--step', 'fix', *root)
        self.ok('red', '--step', 'fix', *root)
        (self.work / 'app.py').write_text('def value():\n    return 2\n', encoding='utf-8')
        self.ok('verify', '--step', 'fix', *root)
        self.ok('criterion-review', '--criterion', 'AC-1', '--verdict', 'supported', '--rationale', 'The test passes',
                '--evidence-ref', 'check:fix:0', '--evidence-kind', 'behavior', *root)
        self.ok('finish', *root)
        note = json.loads(self.ok('status', *root).stdout)['next_action']['note']
        self.assertIn('my mission/replies/', note)
        self.assertNotIn('.mission/', note)


if __name__ == '__main__':
    unittest.main()
