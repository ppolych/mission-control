"""Optional host metadata, never a source of approval or proof of independence."""
import json
from pathlib import Path
import re

from .publication import digest

ROLES = {'verify': 'verifier', 'review-record': 'reviewer', 'skeptic-record': 'skeptic',
         'finding-record': 'finding-reviewer', 'criterion-review': 'criterion-reviewer', 'goal-review': 'goal-reviewer'}
IDENTIFIERS = ('provider', 'model', 'session_id')
COUNTS = ('input_tokens', 'output_tokens', 'total_tokens')
SECRET = re.compile(r'(?i)(?:\bsk[-_]|\bgh[pousr]_|\bgithub_pat_|\bglpat-|\bxox[baprs]-|\bAKIA|\beyJ'
                    r'|bearer|password|secret|token|credential|api[-_]?key|private[-_ ]key)')


def bounded_label(value, limit):
    """Keep only a short label from review text, never an arbitrary object or credential."""
    if not isinstance(value, str):
        return ''
    if SECRET.search(value) or any(ord(char) < 32 for char in value):
        return '[redacted]'
    return value[:limit]


def safe_identifier(value):
    return isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/@+\-]{0,95}', value) and not SECRET.search(value)


def read_metadata(path, command):
    from .fsio import read_bounded
    from .publication import unique_fields
    raw, _ = read_bounded(Path(path), 4096)
    try:
        value = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique_fields)
    except (ValueError, RecursionError):
        raise ValueError('invalid provenance JSON') from None
    if not isinstance(value, dict) or set(value) - {*IDENTIFIERS, 'usage', 'role'}:
        raise ValueError('provenance accepts only provider, model, session_id, role and usage')
    if value.get('role', ROLES[command]) != ROLES[command]:
        raise ValueError('provenance role disagrees with command')
    data = {field: value.get(field) for field in IDENTIFIERS}
    if any(v is not None and not safe_identifier(v) for v in data.values()):
        raise ValueError('invalid or sensitive provenance identifier')
    usage = value.get('usage', {})
    if not isinstance(usage, dict) or set(usage) - {*COUNTS, 'source'}:
        raise ValueError('invalid provenance usage fields')
    source = usage.get('source', 'unknown')
    counts = {key: usage.get(key) for key in COUNTS}
    if (source not in ('reported', 'estimated', 'unknown')
            or any(v is not None and (type(v) is not int or not 0 <= v < 2**63) for v in counts.values())
            or (source == 'unknown') != all(v is None for v in counts.values())):
        raise ValueError('usage needs reported or estimated nonnegative counts, or unknown with null counts')
    return dict(data, role=ROLES[command], independent=None, usage=dict(counts, source=source))


def attach(record, metadata, evidence_digest):
    if metadata is not None:
        record['provenance'] = dict(metadata, evidence_digest=evidence_digest)


def attach_verification(results, metadata, binding, state):
    if metadata is not None:
        identity = digest([state['contract_hash'], binding, results])
        attach(results[0], metadata, identity)


def observations(state):
    """Report each supplied observation once. Partial usage is never a mission total."""
    # The journal owns each criterion review. Its latest copy in the checkpoint
    # is a projection, while separate events may carry identical host claims.
    records = []
    recorded = set()
    for event in state.get('journal', []):
        if 'provenance' in event:
            records.append(event)
            recorded.add(event.get('criterion'))
    records.extend(review for name, review in state.get('acceptance_reviews', {}).items() if name not in recorded)
    records.extend(state.get('goal_review_history', []))
    if state.get('goal_review'):
        records.append(state['goal_review'])
    for group in state.get('acceptance_panel', {}).values():
        records.extend(group)
    for entry in state['steps'].values():
        records.extend(entry.get('evidence', []))
        records.extend(entry.get('fast_validation', {}).get('evidence', []))
        for previous in entry.get('history', []):
            records.extend(previous.get('evidence', []))
            records.extend(previous.get('fast_validation', {}).get('evidence', []))
    return [record['provenance'] for record in records if 'provenance' in record]
