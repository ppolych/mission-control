"""A refused draft names everything that is wrong with it, so that one correction is enough."""
import json

from decided_template import decided, without_request
from test_draft_in_mission import DRAFT, DraftFixture


class Problems(DraftFixture):
    def refused(self, change):
        if not (self.work / '.git').exists():
            self.repository()
        data = json.loads(decided('contract.json'))
        change(data)
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        result = self.call('validate', '--contract', DRAFT)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertNotIn('internal error', result.stderr)
        return result.stderr

    def test_problems_of_every_kind_are_named_together(self):
        def change(data):
            step = data['steps'][0]
            step['verify'].append(['python3', '-m', 'unittest'])
            step['test_first']['command'] = ['python3', '-m', 'unittest', 'tests.test_other']
            data['acceptance'].append({'id': 'AC-2', 'description': 'd', 'quotes': ['never said']})
            data['background'] = ['x']
            data['request']['sources'] = ['docs/none.md']
        text = self.refused(change)
        for expected in ('unknown check: python3', 'must also be declared as an exit0 check', 'must map to at least one step',
                         'background belongs inside request', 'docs/none.md'):
            self.assertIn(expected, text)
        self.assertEqual(len(text.splitlines()), len(set(text.splitlines())))

    def test_every_step_and_every_path_is_named(self):
        def change(data):
            other = json.loads(json.dumps(data['steps'][0]))
            other['id'] = 'second'
            data['steps'].append(other)
            for step in data['steps']:
                step['verify'][0][1] = step['test_first']['command'][0] = 'no-such-program'
                step['effects']['reads'] = ['docs/' + step['id'] + '.md']
            data['allowed_paths'] = ['example.py', 'tests']
        text = self.refused(change)
        for expected in ("example-001: check program 'no-such-program'", "second: check program 'no-such-program'",
                         "'docs/example-001.md', 'docs/second.md'", 'reads, watched files'):
            self.assertIn(expected, text)

    def test_one_problem_does_not_hide_the_same_kind_elsewhere(self):
        def change(data):
            data['request']['text'] = 'Return 2 always. Never delete the table.'
            data['acceptance'] = [dict(data['acceptance'][0], quotes=['never said']), {'id': 'AC-2', 'description': 'd'}]
            data['steps'][0]['acceptance_refs'] = ['AC-1', 'AC-2']
        text = self.refused(change)
        for expected in ('AC-2', 'never said', 'Never delete the table.'):
            self.assertIn(expected, text)

    def test_one_problem_in_several_steps_brings_no_invented_one(self):
        def change(data):
            other = json.loads(json.dumps(data['steps'][0]))
            other.update(id='second', acceptance_refs=['AC-2'], risk='huge')
            data['steps'].append(other)
            data['acceptance'].append(dict(data['acceptance'][0], id='AC-2'))
        self.assertNotIn('must map', self.refused(change))

    def test_the_number_of_problems_left_out_is_said(self):
        def change(data):
            data['steps'][0]['verify'] += [['unknown-' + str(number)] for number in range(25)]
        self.assertRegex(self.refused(change), r'and \d+ more problems')

    def test_a_malformed_draft_is_refused_and_never_crashes(self):
        for change in (lambda data: data.update(steps='x'), lambda data: data.update(steps=[1, {'id': 'a'}]),
                       lambda data: data.update(acceptance=[None], request=[]), lambda data: data['steps'][0].update(effects=[], verify=5)):
            self.setUp()
            self.refused(change)

    def test_a_wrong_type_does_not_hide_the_other_problems(self):
        for wrong in ({'acceptance_refs': 5}, {'acceptance_refs': True}):
            self.setUp()
            text = self.refused(lambda data, wrong=wrong: data['steps'][0].update(wrong, risk='huge'))
            self.assertIn('risk must be low, medium or high', text)
            self.assertNotIn('is not a container', text)
        self.setUp()
        self.assertIn('risk must be', self.refused(lambda data: (data.update(acceptance=5), data['steps'][0].update(risk='huge'))))

    def test_checks_that_are_no_list_are_named(self):
        for value in (None, True, 3):
            with self.subTest(value):
                text = self.refused(lambda data: data['steps'][0].update(verify=value))
                self.assertIn('verify must be', text)
                self.assertNotIn('iterable', text)

    def test_a_valid_draft_is_accepted_silently(self):
        self.repository()
        data = without_request(json.loads(decided('contract.json')))
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        result = self.call('validate', '--contract', DRAFT)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, '', ''))
