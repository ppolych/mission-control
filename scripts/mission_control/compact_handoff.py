"""Bounded projections of the complete read-only handoff and coverage reports."""
from collections import Counter


MAX_OPEN_CRITERIA = 10
MAX_PATHS = 5
MAX_SHOWN_TEXT = 120
OPEN_FIELDS = ('needs_revalidation', 'recovery_required', 'approval_denied')


def finished(row):
    """A completed row adds nothing to step_counts unless it still needs a decision."""
    return row['status'] == 'completed' and not any(row.get(field) for field in OPEN_FIELDS)


def compact_panel(panel):
    if not panel or 'open_findings' not in panel:
        return panel
    findings = panel['open_findings']
    return dict(panel, open_findings=findings[:5], omitted_findings=max(0, len(findings) - 5))


def compact_row(row):
    """The fields that say something, and only a count of the observed paths."""
    row = {key: value for key, value in row.items() if value not in (None, [], False) or key == 'retry_authorized'}
    if 'scope_check' in row:
        row['scope_check'] = {key: len(value) if key == 'observed' else value for key, value in row['scope_check'].items()}
    return row


def compact_handoff(report):
    steps = report['steps']
    counts = dict(Counter(row['status'] for row in steps.values()))
    ready = None
    if not report.get('stop_reason') and not report['active_steps']:
        ready = next((key for key, row in steps.items()
                      if row['suggested_action'] in ('inspect_then_start', 'inspect_then_revalidate')), None)
    selected = list(report['active_steps'])
    if ready is not None:
        selected.append(ready)
    ranked = sorted(steps, key=lambda key: (
        steps[key]['status'] == 'completed',
        steps[key]['suggested_action'] not in ('inspect_recovery', 'wait_for_approval', 'respect_denial')))
    for key in ranked:
        if len(selected) >= 5:
            break
        if key not in selected and not finished(steps[key]):
            selected.append(key)
    keys = ('installation', 'mission_directory', 'goal', 'constraints', 'workspace', 'contract_hash',
            'journal_head', 'active_steps', 'stop_reason', 'goal_review_status',
            'completion_summary', 'next_action', 'reminder')
    result = {key: report[key] for key in keys}
    summary = report['completion_summary']
    details = summary['limitations']
    shown = dict(summary, limitations=details[:5], acceptance_panel=compact_panel(summary['acceptance_panel']),
                 omitted_limitations=max(0, len(details) - 5))
    result['completion_summary'] = {key: value for key, value in shown.items() if value not in (None, [], {})
                                    and (value != 0 or not key.startswith('omitted') and key != 'open_scope_count')}
    result.update(compact=True, step_counts=counts, next_ready_step=ready,
                  steps={key: compact_row(steps[key]) for key in selected},
                  omitted_steps=len(steps) - len(selected),
                  pending_approval_count=len(report['pending_approvals']),
                  retry_authorized=False)
    if 'scope' in report:
        paths = report['scope']['open']
        result['open_scope_observations'] = paths[:MAX_PATHS]
        if len(paths) > MAX_PATHS:
            result['omitted_scope_observations'] = len(paths) - MAX_PATHS
    return result


def start_of(text):
    if len(text) <= MAX_SHOWN_TEXT:
        return text
    start = text[:MAX_SHOWN_TEXT].rpartition(' ')[0]
    return (start if len(start) >= MAX_SHOWN_TEXT // 2 else text[:MAX_SHOWN_TEXT]) + ' ...'


def compact_coverage(report):
    """Counts for every criterion, detail only for those that still need a review, and every stale step.

    An open criterion keeps its earlier verdict and the start of its texts, which the contract holds whole; quotes,
    signatures and file hashes stay in the full report."""
    rows = report['criteria']
    open_rows = [row for row in rows if row['status'] != 'supported' or row['stale']]
    criteria = []
    for row in open_rows[:MAX_OPEN_CRITERIA]:
        review = row['review']
        if review:
            review = {key: review[key] for key in ('verdict', 'rationale', 'evidence_refs')}
            review['rationale'] = start_of(review['rationale'])
        shown = {key: value for key, value in row.items() if key != 'quotes'}
        if 'description' in shown:
            shown['description'] = start_of(shown['description'])
        criteria.append(dict(shown, review=review))
    counts = Counter('stale' if row['stale'] else row['status'] for row in rows)
    return dict(report, compact=True, counts=dict(counts), criteria=criteria, omitted_open_criteria=len(open_rows) - len(criteria))
