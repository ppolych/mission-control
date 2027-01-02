"""An independent acceptance panel: skeptic votes and a bug review, recorded from subagent replies.

The controller parses each reply itself, so an unreadable reply is inconclusive and never a
pass. Every record is bound to the current content of the declared writes: a change after the
vote makes the vote stale. The controller cannot prove a reply came from an independent agent;
it records the claim, as it records criterion reviews.
"""
import json
import re

MODES = ('observe', 'enforce')
DEFAULT_SKEPTICS = 3
BLOCKING_PRIORITY = 1
BLOCKING_CONFIDENCE = 0.5
MAX_REPLY_BYTES = 256 * 1024
MAX_FINDINGS = 200
RESULT_KEYS = ('check', 'code', 'command_exit_status', 'signal', 'error_type', 'grade', 'identity', 'census')
SHOWN_GAP = 100
VERDICT_LINE = re.compile(r'^[\W_]*VERDICT[\W_]*:[\W_]*(NOT_REFUTED|REFUTED)(?![^\W_])(.*)$')
# The two forms of the brief repeated, or a question, decide nothing.
UNDECIDED = re.compile(r'\s*\?|\W*(?:or\W+)?NOT_REFUTED\b', re.I)


def settings(contract):
    """The declared panel, or None. Validated structurally by validate_panel."""
    value = contract.get('acceptance_panel')
    if not value or value['mode'] == 'none':
        return None
    return {'mode': value['mode'], 'skeptics': value.get('skeptics', DEFAULT_SKEPTICS), 'review': value.get('review', True)}


def validate_panel(contract):
    if 'acceptance_panel' not in contract:
        return
    from .discipline import is_strict
    value = contract['acceptance_panel']
    if not is_strict(contract):
        raise ValueError('acceptance_panel requires discipline: strict')
    # 'none' records the decision that nobody else judges the work; init refuses the undecided template text.
    if isinstance(value, dict) and set(value) == {'mode'} and isinstance(value['mode'], str) and (
            value['mode'] == 'none' or value['mode'].startswith('Replace with')):
        return
    if (not isinstance(value, dict) or set(value) - {'mode', 'skeptics', 'review', 'lifecycle'} or value.get('mode') not in MODES
            or type(value.get('lifecycle', False)) is not bool or (value.get('lifecycle') and not value.get('review', True))
            or type(value.get('skeptics', DEFAULT_SKEPTICS)) is not int or not 1 <= value.get('skeptics', DEFAULT_SKEPTICS) <= 5
            or type(value.get('review', True)) is not bool):
        raise ValueError('acceptance_panel needs mode observe or enforce (or only mode none), optional skeptics 1..5 (default 3) '
                         'and optional review true or false (default true). lifecycle requires review')


def validate_records(panel):
    """Stored votes and reviews reach goal-review, so their shape is checked before any command."""
    def valid_finding(item):
        return (isinstance(item, dict) and (item.get('priority') is None or type(item.get('priority')) is int)
                and (item.get('confidence') is None or type(item.get('confidence')) in (int, float))
                and isinstance(item.get('title'), str))
    def common(item):
        return isinstance(item, dict) and all(isinstance(item.get(key), str) for key in ('work_digest', 'reply_digest', 'timestamp'))
    if (not isinstance(panel, dict) or set(panel) - {'decisions'} != {'votes', 'reviews'}
            or not isinstance(panel['votes'], list) or not isinstance(panel['reviews'], list)
            or not all(common(vote) and vote.get('verdict') in ('not_refuted', 'refuted', 'inconclusive') for vote in panel['votes'])
            or not all(common(review) and review.get('status') in ('parsed', 'inconclusive') and isinstance(review.get('findings'), list)
                       and all(valid_finding(item) for item in review['findings']) for review in panel['reviews'])):
        raise ValueError('invalid acceptance panel record')
    if 'decisions' in panel and not isinstance(panel['decisions'], list):
        raise ValueError('invalid finding decisions')


def content_digest(contract, state):
    """Content identity excludes timestamps, review replies and verification run IDs."""
    from .observations import artifact_observations
    from .publication import digest
    names = sorted({name for step in contract['steps'] for name in step['effects']['writes']})
    artifacts = artifact_observations(state['workspace'], names)
    if contract.get('acceptance_panel', {}).get('lifecycle'):
        exact = [state['steps'].get(step['id'], {}).get('validation_receipt', {}).get('content')
                 for step in contract['steps'] if 'validation' in step]
        return digest([artifacts, exact])
    return digest(artifacts)


def work_digest(contract, state):
    """Bind the panel to the current work and, for opt-in validation, the checks it saw."""
    from .publication import digest
    content = content_digest(contract, state)
    if contract.get('acceptance_panel', {}).get('lifecycle') or any('validation' in step for step in contract['steps']):
        from .coverage import shared_observation, verification_is_current
        observed = shared_observation(contract, state)
        evidence = {step['id']: state['steps'].get(step['id'], {}).get('evidence', []) for step in contract['steps']}
        current = {step['id']: verification_is_current(step, state, observed) for step in contract['steps']}
        # Earlier releases hashed the time of each check too; their records keep the name they were made under.
        records = state.get('acceptance_panel', {})
        earlier = digest([content, {name: [current[name], rows] for name, rows in evidence.items()}])
        if any(row['work_digest'] == earlier for row in records.get('votes', []) + records.get('reviews', [])):
            return earlier
        # Running the same checks again on the same work is no new version: it would reopen a settled refutation.
        return digest([content, {name: [current[name], [{key: row[key] for key in RESULT_KEYS if key in row} for row in rows]]
                                 for name, rows in evidence.items()}])
    return content


def parse_vote(text):
    """Only the last line votes: a verdict followed by second thoughts is not a vote.

    An acceptance with a remark can be a reservation, so it is unreadable. An objection counts however it goes on,
    because a lost one could be replaced by a new vote."""
    from .provenance import bounded_label
    lines = [line for line in text.splitlines() if line.strip('`~ \t')]
    match = VERDICT_LINE.fullmatch(lines[-1]) if lines else None
    verdict, rest = match.groups() if match else ('', '')
    if not match or (re.search(r'[^\W_]', rest) if verdict == 'NOT_REFUTED' else UNDECIDED.match(rest)):
        return {'verdict': 'inconclusive', 'gap': None}
    return {'verdict': verdict.lower(), 'gap': bounded_label(rest.strip(' \t.,:*_`-\u2013\u2014'), 500) or None}


def last_review(text, attempts=200):
    """The last JSON object with findings, as the last line of a vote counts: a reviewer may correct an earlier one.

    Bounded tries; with more the reply is unreadable, and deep nesting is unreadable too, not a crash."""
    found, rest, start = None, '', text.find('{')
    while start != -1:
        if not attempts:
            return None
        attempts, end = attempts - 1, start + 1
        try:
            value, end = json.JSONDecoder().raw_decode(text, start)
            if isinstance(value, dict) and 'findings' in value:
                found, rest = value, text[end:]
        except (ValueError, RecursionError):
            pass
        start = text.find('{', end)
    # A later one that cannot be read may hold a correction.
    return None if '"findings"' in rest else found


def parse_review(text, lifecycle=False):
    from .provenance import bounded_label
    value = last_review(text)
    if not value or not isinstance(value.get('findings'), list) or value.get('overall_correctness') not in (
            'patch is correct', 'patch is incorrect'):
        return {'status': 'inconclusive', 'findings': []}
    if len(value['findings']) > MAX_FINDINGS:
        return {'status': 'inconclusive', 'findings': []}
    findings = []
    for item in value['findings']:
        if not isinstance(item, dict):
            return {'status': 'inconclusive', 'findings': []}
        priority, confidence = item.get('priority'), item.get('confidence_score')
        findings.append({'title': bounded_label(item.get('title'), 200), 'location': bounded_label(item.get('location'), 200),
                         'priority': priority if type(priority) is int and 0 <= priority <= 3 else None,
                         'confidence': confidence if type(confidence) in (int, float) and 0 <= confidence <= 1 else None})
    if lifecycle:
        from .findings import identify_all
        findings = identify_all(findings, value['findings'])
    return {'status': 'parsed', 'findings': findings, 'correct': value['overall_correctness'] == 'patch is correct'}


def blocking(finding):
    """P0/P1 with confidence at or above the threshold; an unknown priority or confidence blocks, never passes."""
    priority, confidence = finding.get('priority'), finding.get('confidence')
    return (priority is None or confidence is None
            or (priority <= BLOCKING_PRIORITY and confidence >= BLOCKING_CONFIDENCE))


def read_reply(args):
    from pathlib import Path
    from .store import read_bounded
    if not args.content:
        raise ValueError(args.command + ' requires --content FILE holding the subagent\'s whole reply, saved verbatim under replies/ in the mission directory')
    data, _ = read_bounded(Path(args.content), MAX_REPLY_BYTES)
    return data.decode('utf-8', 'replace')


def require_current(contract, state):
    from .coverage import stale_steps
    open_steps = [step['id'] for step in contract['steps'] if state['steps'].get(step['id'], {}).get('status') != 'completed']
    if open_steps:
        raise ValueError('the panel judges finished work; complete these steps first: ' + ', '.join(open_steps))
    if contract['acceptance_panel'].get('lifecycle') or any('validation' in step for step in contract['steps']):
        if stale_steps(contract, state):
            raise ValueError('the panel requires current verification evidence')


def record(contract, state, args):
    from .publication import digest, now
    from .provenance import attach
    if not settings(contract):
        raise ValueError(args.command + ' requires an acceptance_panel in the contract')
    require_current(contract, state)
    reply = read_reply(args)
    lifecycle = contract['acceptance_panel'].get('lifecycle', False)
    from .panel_rounds import require_open_vote, require_same_work
    work = work_digest(contract, state)
    work_named = require_same_work(args.command, reply, work)
    if args.command == 'skeptic-record':
        require_open_vote(contract, state, work)
        if any(vote['work_digest'] == work and vote['reply_digest'] == digest(reply)
               for vote in state.get('acceptance_panel', {}).get('votes', [])):
            import sys
            print('This reply is the same as an earlier vote, so it adds none; record each subagent\'s own words.', file=sys.stderr)
    parsed = parse_vote(reply) if args.command == 'skeptic-record' else parse_review(reply, lifecycle)
    if lifecycle:
        from .findings import check_references
        for finding in parsed.get('findings', []):
            try:
                if finding.get('invalid_evidence'):
                    raise ValueError('unreadable finding evidence')
                check_references(contract, state, finding['evidence_refs'])
            except ValueError:
                # Reject the citation, retain the blocker and invalidate any previous pass.
                finding['evidence_refs'] = []
                finding['invalid_evidence'] = True
                parsed['status'] = 'inconclusive'
    entry = dict(parsed, reply_digest=digest(reply), work_digest=work, work_named=work_named, timestamp=now())
    if lifecycle:
        entry['content_digest'] = content_digest(contract, state)
    attach(entry, getattr(args, 'host_metadata', None), entry['work_digest'])
    key = 'votes' if args.command == 'skeptic-record' else 'reviews'
    state.setdefault('acceptance_panel', {'votes': [], 'reviews': []})[key].append(entry)
    invalidate_pass(contract, state)
    return entry


def invalidate_pass(contract, state):
    if state.get('goal_review', {}).get('verdict') == 'pass' and blocking_panel(contract, state):
        state.setdefault('goal_review_history', []).append(state.pop('goal_review'))


def joined_gaps(votes):
    gaps = [vote['gap'] for vote in votes if vote['verdict'] == 'refuted' and vote['gap']]
    return '; gaps: ' + ' | '.join(gaps[:3]) if gaps else ''


def gaps_text(contract, state):
    """The gaps as evaluate() lists them for the current work."""
    from .panel_rounds import counted_votes
    records = state.get('acceptance_panel', {'votes': [], 'reviews': []})
    return joined_gaps(counted_votes(records, work_digest(contract, state), settings(contract)['skeptics'])[0])


def receipt(entry):
    """What the controller read in a reply. The agent has the reply itself, so its text is only recognisable here."""
    shown = {key: entry[key] for key in entry if key not in ('reply_digest', 'work_digest', 'content_digest', 'timestamp')}
    if shown.get('gap') and len(shown['gap']) > SHOWN_GAP:
        shown['gap'] = shown['gap'][:SHOWN_GAP] + '...'
    return shown


def evaluate(contract, state):
    """What the panel shows for the current work; satisfied only on decisive, current, passing records."""
    declared = settings(contract)
    if not declared:
        return None
    current = work_digest(contract, state)
    records = state.get('acceptance_panel', {'votes': [], 'reviews': []})
    from .panel_rounds import counted_votes, refused_versions
    votes, refuted = counted_votes(records, current, declared['skeptics'])
    counts = {name: sum(vote['verdict'] == name for vote in votes) for name in ('not_refuted', 'refuted', 'inconclusive')}
    missing = []
    if len(votes) < declared['skeptics']:
        missing.append(str(declared['skeptics'] - len(votes)) + ' more skeptic vote(s) on the current work, each a different reply')
    elif counts['not_refuted'] * 2 <= len(votes):
        missing.append('a majority of NOT_REFUTED votes (refuted: ' + str(counts['refuted']) + ', inconclusive: '
                       + str(counts['inconclusive']) + ')' + joined_gaps(votes))
    reviews = [review for review in records['reviews'] if review['work_digest'] == current]
    open_findings = []
    lifecycle = contract['acceptance_panel'].get('lifecycle', False)
    if lifecycle:
        from .findings import project
        findings = project(records, current)
        open_findings = [item for item in findings if item['blocking'] and item['disposition'] in ('confirmed', 'stale')]
    if declared['review']:
        if not reviews or reviews[-1]['status'] != 'parsed':
            missing.append('a readable bug review of the current work')
        else:
            if not lifecycle:
                open_findings = [item for item in reviews[-1]['findings'] if blocking(item)]
            if reviews[-1].get('correct') is False and not open_findings:
                missing.append('a review that does not call the work incorrect')
        if open_findings:
            missing.append(str(len(open_findings)) + ' open P0/P1 finding(s): '
                           + ' | '.join(item['title'] for item in open_findings[:3]))
    result = {'mode': declared['mode'], 'incorrect': bool(reviews) and reviews[-1].get('correct') is False,
              'votes': counts, 'current_votes': len(votes), 'required_votes': declared['skeptics'],
              'refuted': refuted, 'refused_versions': refused_versions(records, declared['skeptics']),
              'open_findings': open_findings, 'satisfied': not missing, 'missing': missing}
    if lifecycle:
        from .publication import digest
        result.update(findings=findings, work_digest=current,
                      evidence_digest=digest([current, records]))
    return result


def blocking_panel(contract, state):
    """Only an enforced panel can invalidate a previously passing goal review."""
    if contract.get('acceptance_panel', {}).get('mode') == 'enforce':
        result = evaluate(contract, state)
        if not result['satisfied']:
            return result
    return None


def require_for_pass(contract, state, root=None):
    """goal-review --verdict pass: enforce refuses an unsatisfied panel; observe only reports it."""
    result = evaluate(contract, state)
    if not result or result['satisfied']:
        return
    import shlex
    from .next_action import panel_step
    advice = panel_step(contract, state, root)
    text = ('acceptance panel needs ' + '; '.join(result['missing']) + '. ' + (shlex.join(advice['argv']) + ' -- ' if advice['argv'] else '')
            + advice['note'] + ' See references/acceptance-panel.md')
    if result['mode'] == 'enforce':
        raise ValueError(text)
    print('acceptance panel (observe, not enforced): ' + text)
