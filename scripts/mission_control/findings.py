"""Derive current finding dispositions from panel reviews and explicit decisions."""
import re

from .publication import digest


def identify(finding, item):
    """Use a supplied stable key or a title and path with the line number removed.

    Only the digest is stored, so the reviewer's own words decide the identity even when the label is redacted.
    A missing or malformed field never discards the finding: a lost blocker would let a clean review pass."""
    key, title, location = (item.get(name) if isinstance(item.get(name), str) else '' for name in ('finding_id', 'title', 'location'))
    if key.strip():
        identity = ['key', key]
    elif title.strip():
        identity = ['location', re.sub(r':\d+(?::\d+)?$', '', location), ' '.join(title.casefold().split())]
    else:
        identity = ['item', item]
    refs = item.get('evidence_refs')
    refs = [] if refs is None else refs
    valid = (isinstance(refs, list) and len(refs) <= 16
             and all(isinstance(ref, str) and ref.strip() and len(ref) <= 200 for ref in refs))
    priority = finding['priority']
    row = dict(finding, id=digest(identity), severity='P' + str(priority) if priority is not None else 'unknown',
               evidence_refs=refs if valid else [])
    return row if valid else dict(row, invalid_evidence=True)


def identify_all(findings, items):
    """Identify one review's findings; the same title at another line of a file is another finding."""
    rows, seen = [], {}
    for finding, item in zip(findings, items):
        row = identify(finding, item)
        same = seen.setdefault(row['id'], [])
        if item in same:
            # The same finding listed twice is one finding; refusing the review would lose its blockers.
            continue
        same.append(item)
        rows.append(dict(row, id=digest([row['id'], len(same)])) if len(same) > 1 else row)
    return rows


def check_references(contract, state, refs):
    """Only passed, current automated checks can support an explicit disposition."""
    from .coverage import verification_is_current
    from .contract import text_list
    text_list(refs, 'finding evidence references')
    steps = {step['id']: step for step in contract['steps']}
    for ref in refs:
        parts = ref[6:].rsplit(':', 1)
        if (not ref.startswith('check:') or len(parts) != 2 or parts[0] not in steps or not parts[1].isascii()
                or not parts[1].isdigit() or len(parts[1]) > 8):
            raise ValueError('finding evidence must name a current check:STEP:INDEX')
        step, index = steps[parts[0]], int(parts[1])
        if (index >= len(step['verify']) or not isinstance(step['verify'][index], list)
                or not verification_is_current(step, state)
                or not any(e.get('check') == index and e.get('code') == 0
                           for e in state['steps'][step['id']].get('evidence', []))):
            raise ValueError('finding evidence needs a current passed automated check')


def project(panel, current):
    """Keep the original review and all later decisions, including after a clean review."""
    from .panel import blocking
    rows = {}
    decisions = iter(panel.get('decisions', []))
    decision = next(decisions, None)
    for number, review in enumerate(panel.get('reviews', []), 1):
        for finding in review['findings']:
            previous = rows.get(finding['id'], {})
            event = {'disposition': 'confirmed', 'work_digest': review['work_digest'], 'timestamp': review['timestamp'],
                     'content_digest': review['content_digest'],
                     'evidence_refs': finding['evidence_refs'], 'review': number, 'severity': finding['severity']}
            rows[finding['id']] = dict(finding, history=previous.get('history', []) + [event],
                                       blocking=blocking(finding) or previous.get('blocking', False))
        while decision and decision['after_review'] == number:
            row = rows[decision['id']]
            row['history'].append(decision)
            decision = next(decisions, None)
    for row in rows.values():
        latest = row['history'][-1]
        row['disposition'] = latest['disposition'] if latest['work_digest'] == current else 'stale'
        row['evidence_refs'] = latest['evidence_refs']
    return list(rows.values())


def record_decision(contract, state, args):
    from .panel import content_digest, evaluate, invalidate_pass, require_current
    from .provenance import attach, bounded_label
    from .publication import now
    if not contract.get('acceptance_panel', {}).get('lifecycle'):
        raise ValueError('finding-record requires acceptance_panel.lifecycle')
    if state.get('stop_reason') != 'done_verified':
        raise ValueError('finish before recording a finding disposition')
    require_current(contract, state)
    panel = evaluate(contract, state)
    if args.digest != panel['evidence_digest']:
        raise ValueError('finding-record needs the current panel evidence digest from handoff --compact')
    finding = next((row for row in panel['findings'] if row['id'] == args.finding), None)
    if not finding:
        raise ValueError('unknown finding ID')
    if args.disposition not in ('confirmed', 'false', 'resolved'):
        raise ValueError('finding disposition must be confirmed, false or resolved')
    if (not args.rationale or not args.rationale.strip() or bounded_label(args.rationale, 500) != args.rationale
            or not args.evidence_ref):
        raise ValueError('finding-record needs bounded rationale and current --evidence-ref')
    check_references(contract, state, args.evidence_ref)
    content = content_digest(contract, state)
    last_confirmation = next(event for event in reversed(finding['history']) if event['disposition'] == 'confirmed')
    if args.disposition == 'resolved' and last_confirmation['content_digest'] == content:
        raise ValueError('resolved needs changed work and a current check. Use false for a mistaken finding.')
    records = state['acceptance_panel']
    entry = {'id': args.finding, 'disposition': args.disposition, 'evidence_refs': args.evidence_ref,
             'rationale': args.rationale, 'work_digest': panel['work_digest'], 'content_digest': content,
             'timestamp': now(), 'after_review': len(records['reviews'])}
    attach(entry, args.host_metadata, args.digest)
    records.setdefault('decisions', []).append(entry)
    invalidate_pass(contract, state)
    return entry
