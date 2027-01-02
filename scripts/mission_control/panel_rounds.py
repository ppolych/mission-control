"""Which votes count for one version of the work, and how many versions the panel refused.

A brief names the version of the work it shows, and the reply repeats that name. The controller can then refuse a
reply about another version. Votes on unchanged work are settled once enough of them are readable: asking more
voters until a majority agrees would turn a refutation into a pass."""
import re

TICKET_LENGTH = 12
TICKET = re.compile(r'^(?:[^\w\n]|_)*WORK[\W_]*:[\W_]*([0-9a-f]{12})(?![^\W_])', re.M | re.I)
MAX_REFUSED_VERSIONS = 3


def ticket(contract, state):
    """The short name of the current work, or None when it cannot be observed."""
    from .panel import work_digest
    try:
        return work_digest(contract, state)[:TICKET_LENGTH]
    except (OSError, ValueError):
        return None


def named_work(command, reply):
    """The version of the work a reply says it judged, or None when it names none."""
    if command == 'skeptic-record':
        found = TICKET.findall(reply)
        return found[-1].lower() if found else None
    from .panel import last_review
    from .provenance import bounded_label
    value = (last_review(reply) or {}).get('work')
    # Another word there is a name too, and never the current one.
    return bounded_label(value.strip().lower(), 40) or None if isinstance(value, str) else None


def require_same_work(command, reply, current):
    """Whether the reply names the current work; a reply about another version is refused.

    The refusal does not print the expected name: with it, the reply could be edited until it fits."""
    named = named_work(command, reply)
    if named is not None and named != current[:TICKET_LENGTH]:
        raise ValueError('the reply judges another version of the work or its checks (' + named + '); print a new '
                         'brief and ask again')
    return named is not None


def counted_votes(records, work, required):
    """(votes that count for this version, whether they refuted it for good), in the order they were recorded.

    A majority that refutes is final. A majority that does not can still be overturned, so a late objection counts."""
    votes = list({vote['reply_digest']: vote for vote in records['votes'] if vote['work_digest'] == work}.values())
    readable = [vote for vote in votes if vote['verdict'] != 'inconclusive']
    if len(readable) < required:
        return votes, False
    for count in range(required, len(readable) + 1):
        if sum(vote['verdict'] == 'refuted' for vote in readable[:count]) * 2 > count:
            return readable[:count], True
    return readable, False


def require_open_vote(contract, state, work):
    from .panel import settings
    if counted_votes(state.get('acceptance_panel', {'votes': []}), work, settings(contract)['skeptics'])[1]:
        from .next_action import panel_step
        advice = panel_step(contract, state, None)
        raise ValueError('the votes on this version of the work are already decided: refuted. More votes cannot change that. '
                         + (advice['note'] if advice else 'Print a new brief after a change'))


def refused_versions(records, required):
    """How many different versions of the work were refuted, or called incorrect or blocked by a finding in their latest review."""
    from .panel import blocking
    versions = list(dict.fromkeys(row['work_digest'] for row in records['votes'] + records['reviews']))
    latest = {review['work_digest']: review for review in records['reviews']}
    return sum(counted_votes(records, work, required)[1]
               or latest.get(work, {}).get('correct') is False
               or any(blocking(finding) for finding in latest.get(work, {}).get('findings', [])) for work in versions)


def earlier_findings(contract, state, limit=10):
    """Blocking findings of the latest review of an earlier version: other reviewers' words, never the parent's."""
    from .panel import blocking, work_digest
    reviews = state.get('acceptance_panel', {}).get('reviews', [])
    if not reviews:
        return []
    current = work_digest(contract, state)
    earlier = [review for review in reviews if review['work_digest'] != current and review['status'] == 'parsed']
    found = [finding for finding in earlier[-1]['findings'] if blocking(finding)] if earlier else []
    withheld = 'a finding whose title was withheld because it names something like a token or a password'
    return [(withheld if finding['title'] == '[redacted]' else finding['title'])
            + (' (' + finding['location'] + ')' if finding.get('location') else '') for finding in found[:limit]]
