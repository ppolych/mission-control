"""Normal continuation can use the current transition's existing advisory."""
import json
from pathlib import Path
import shlex

from v3_fixture import V3Fixture


class PromptContext(V3Fixture):
    def test_normal_flow_matches_status_and_requires_less_text(self):
        self.init()
        for command in (('start', '--step', 'one'), ('verify', '--step', 'one'),
                        ('criterion-review', '--criterion', 'AC-1', '--evidence-ref', 'check:one:0',
                         '--verdict', 'supported', '--rationale', 'Checked the requirement'), ('finish',)):
            result = self.call(*command)
            self.assertEqual(result.returncode, 0, result.stderr)
            status = self.call('status').stdout
            expected = json.loads(status)['next_action']
            self.assertIn('next (advisory): ' + shlex.join(expected['argv']) + ' -- ', result.stderr)
            self.assertLess(len(result.stderr.encode()), len(status.encode()))

    def test_skill_directs_normal_continuation_and_recovery(self):
        skill = ' '.join(Path('SKILL.md').read_text(encoding='utf-8').split())
        for instruction in ('Use the latest hint in a continuous session', 'handoff --compact', 'after interruption'):
            self.assertIn(instruction, skill)
