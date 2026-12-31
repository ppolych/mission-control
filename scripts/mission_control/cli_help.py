"""Short help: one line per command, and per command only the options it reads. An agent pays for every line it asks for."""
from .cli_parser import COMMAND_GROUPS, FLAGS
from .lifecycle_rules import OPERATOR_STOP_REASONS

# Command -> what it does, then the options it reads besides --mission.
ABOUT = {
    'validate': ('check a contract draft and name all problems', 'contract advisory'),
    'init': ('freeze the contract and pin the workspace', 'contract contract-review workspace'),
    'start': ('begin a step, or reopen it for checks only', 'step revalidate context'),
    'red': ('run the test_first command, which must fail, before the work', 'step'),
    'test-first-note': ('explain why red/green cannot be shown', 'step reason rationale'),
    'prove': ('show in a temporary copy that the tests fail without the work', 'step'),
    'assess': ('record the result of a manual check', 'step check verdict rationale'),
    'verify': ('run the checks of the active step', 'step fast already-satisfied rationale provenance'),
    'block': ('end the active attempt', 'step reason'),
    'stop': ('stop the mission; --reason is one of: ' + ', '.join(OPERATOR_STOP_REASONS), 'reason'),
    'resume': ('reopen every step for checks after a stop', 'rationale workspace'),
    'criterion-review': ('record what the evidence shows for one criterion',
                         'criterion verdict rationale evidence-ref evidence-kind provenance'),
    'finish': ('close the mission when every criterion is supported', ''),
    'goal-review': ('judge the combined result against the original goal', 'verdict rationale provenance'),
    'approve': ("record the user's approval of the current request", 'step digest rationale'),
    'deny': ("record the user's denial", 'step digest rationale'),
    'brief': ('print a prompt for a subagent', 'role step query contract workspace save'),
    'skeptic-record': ("record a skeptic's whole reply", 'content provenance'),
    'review-record': ("record a reviewer's whole reply", 'content provenance'),
    'finding-record': ('decide about a panel finding', 'finding disposition rationale evidence-ref digest provenance'),
    'recovery': ('report what an interrupted attempt left', 'step'),
    'recover': ('record the outcome of an interrupted attempt', 'step digest resolution rationale'),
    'revision-diff': ('compare a proposed contract with this one', 'contract'),
    'revise': ('publish a changed contract as a new mission', 'contract destination reason'),
    'migrate': ('copy an unversioned contract to schema 2', 'destination'),
    'scope-note': ('state whose an undeclared change is', 'path disposition rationale reason'),
    'controller-adopt': ('accept a changed controller, with the user', 'rationale'),
    'status': ('the whole checkpoint; use --compact for the current state', 'compact'),
    'history': ('the journal of transitions', ''),
    'coverage': ('the state of each criterion', 'compact'),
    'metrics': ('one line of counts for the finished mission', ''),
    'handoff': ('the current state and the next command', 'compact'),
    'evidence-audit': ('gaps in the kinds of evidence', ''),
    'diagnose': ('sort failures by likely cause', ''),
    'gate': ('compare a commit with the recorded evidence', 'commit remote-sha'),
    'impact': ('list code that may use a symbol', 'source-root symbol'),
    'lessons-search': ('search recorded lessons', 'lessons-root query limit offset diverse'),
    'lesson-audit': ('check one lesson record', 'record as-of'),
    'store-read': ('read a shared store and its digest', 'store'),
    'store-publish': ('replace a shared store if its digest still matches', 'store content base-hash'),
    'service-status': ('health of a service', 'health-file service'),
    'service-probe': ('ask whether a service may be called now', 'health-file service'),
    'service-record': ('record the outcome of a call', 'health-file service outcome http-status retry-after'),
    'analysis-key': ('key of a cached analysis', 'source-root query policy input max-age'),
    'cache-save': ('save a derived report', 'source-root query policy input cache report redacted max-age'),
    'cache-check': ('look up a derived report', 'source-root query policy input cache max-age'),
}


def overview():
    lines = ['usage: mission.py COMMAND [options]', 'mission.py COMMAND --help lists the options of one command.', '']
    for name, commands in COMMAND_GROUPS:
        lines += [name + ':', *('  ' + command + ': ' + ABOUT[command][0] for command in commands)]
    return '\n'.join(lines + [
        '', 'Normal flow: validate, init, start, red, work, assess, verify, criterion-review, finish, goal-review.',
        'Exit codes: 0 success; 1 refusal, check failure or exhausted work; 2 invalid input or transition; 3 waiting for a '
        'controlled-step decision.',
        'VERIFY_TIMEOUT sets the check timeout (60 seconds); step verify_timeout overrides it.'])


def command_help(command):
    about, names = ABOUT[command]
    options = dict(FLAGS)
    lines = ['usage: mission.py ' + command + ' [options]', about]
    for name in ['--' + word for word in names.split()] + ['--mission']:
        value = options[name]
        choices = value.get('choices')
        shown = '' if value.get('action') == 'store_true' else ' ' + ('|'.join(choices) if choices else name[2:].upper().replace('-', '_'))
        lines.append('  ' + name + shown + '  ' + value['help'] + (' (repeatable)' if value.get('action') == 'append' else ''))
    return '\n'.join(lines)


def requested(argv):
    """The help text asked for, or None. Only a leading command or no command is recognised; argparse handles the rest."""
    if '-h' not in argv and '--help' not in argv:
        return None
    return command_help(argv[0]) if argv[0] in ABOUT else overview()
