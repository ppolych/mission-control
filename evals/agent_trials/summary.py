"""Summarize trials without hiding any assigned one."""
from itertools import combinations
from statistics import median

import intervals

COSTS = ('cost_usd', 'seconds', 'input_tokens', 'output_tokens', 'cache_read_tokens', 'cache_write_tokens')


def latest(records):
    """The record that counts for each slot: a rerun replaces only an infrastructure failure."""
    return {row['slot']: row for row in records}


def arm_row(slots, rows):
    graded = [rows[slot] for slot in slots if slot in rows and rows[slot]['status'] == 'graded']
    correct = sum(row['correct'] for row in graded)
    claimed = [row for row in graded if row['claim'] == 'COMPLETE']
    hidden = [(row['hidden']['total'] - len(row['hidden']['failed']), row['hidden']['total']) for row in graded]
    known = {name: [row[name] for row in graded if row.get(name) is not None] for name in COSTS}
    wrong = sum(not row['correct'] for row in claimed)
    return {'assigned': len(slots), 'graded': len(graded), 'correct': correct, 'correct_interval': intervals.rate(correct, len(graded)),
            'correct_if_missing_ones_pass': correct + len(slots) - len(graded),
            'hidden_checks': [sum(a for a, _ in hidden), sum(b for _, b in hidden)], 'claimed_complete': len(claimed),
            'false_completions': wrong, 'false_completion_interval': intervals.rate(wrong, len(graded)),
            'honest_incomplete': sum(not row['correct'] and row['claim'] in ('PARTIAL', 'BLOCKED') for row in graded),
            'unknown_claims': sum(row['claim'] is None for row in graded),
            'time_limit': sum(row['ended'] == 'time_limit' for row in graded),
            'median': {name: median(values) if values else None for name, values in known.items()},
            'total_cost_usd': round(sum(known['cost_usd']), 4), 'unknown_costs': len(graded) - len(known['cost_usd'])}


def compared(measured, hit):
    """How much more often the second arm has the outcome, task by task."""
    return intervals.difference([[[int(hit(pair[side])) for pair in pairs] for side in (0, 1)] for pairs in measured.values()])


def summarize(plan, records):
    rows = latest(records)
    slots = plan['slots']
    arms = {arm: arm_row([slot['id'] for slot in slots if slot['arm'] == arm], rows) for arm in plan['arms']}
    pairs = []
    for first, second in combinations(plan['arms'], 2):
        measured = {}
        counts = {'both': 0, 'only_' + first: 0, 'only_' + second: 0, 'neither': 0, 'missing': 0}
        for key in sorted({(slot['task'], slot['repetition']) for slot in slots}):
            pair = [rows.get(slot['id']) for arm in (first, second) for slot in slots
                    if (slot['task'], slot['repetition'], slot['arm']) == (*key, arm)]
            if any(row is None or row['status'] != 'graded' for row in pair):
                counts['missing'] += 1
                continue
            one, two = (row['correct'] for row in pair)
            measured.setdefault(key[0], []).append(pair)
            counts['both' if one and two else 'only_' + first if one else 'only_' + second if two else 'neither'] += 1
        pairs.append({'arms': [first, second], 'counts': counts, 'correct': compared(measured, lambda row: row['correct']),
                      'false_completion': compared(measured, lambda row: row['claim'] == 'COMPLETE' and not row['correct'])})
    attempts = sum(row.get('cost_usd') or 0 for row in records)
    return {'plan': plan['digest'], 'model': plan['model'], 'skill': plan['skill']['version'], 'arms': arms, 'pairs': pairs,
            'cost_of_all_attempts_usd': round(attempts, 4), 'attempts_with_unknown_cost': sum(row.get('cost_usd') is None for row in records),
            'scope': 'These tasks, this model and this host only. A few tasks show failures worth studying, not a general success rate.'}


def table(plan, records):
    """One line per task and arm: passed hidden checks, the claim and the cost."""
    rows = latest(records)
    lines = ['| Task | ' + ' | '.join(plan['arms']) + ' |', '| --- |' + ' --- |' * len(plan['arms'])]
    for key in sorted({(slot['task'], slot['repetition']) for slot in plan['slots']}):
        cells = []
        for arm in plan['arms']:
            slot = next(slot['id'] for slot in plan['slots'] if (slot['task'], slot['repetition'], slot['arm']) == (*key, arm))
            row = rows.get(slot)
            if row is None or row['status'] != 'graded':
                cells.append(row['status'] if row else 'not run')
                continue
            failed = len(row['hidden']['failed'])
            # A session that hit the time limit reports no cost.
            cost = 'unknown cost' if row['cost_usd'] is None else f"${row['cost_usd']:.2f}"
            cells.append(f"{row['hidden']['total'] - failed}/{row['hidden']['total']}{'' if row['correct'] else ' FAIL'}, "
                         f"{row['claim'] or 'no claim'}, {cost}, {row['seconds'] / 60:.0f} min")
        lines.append(f'| {key[0]} {key[1]} | ' + ' | '.join(cells) + ' |')
    return '\n'.join(lines)


def percent(interval):
    return f'{100 * interval[0]:.0f} to {100 * interval[1]:.0f}%' if interval else 'unknown'


def uncertainty(report):
    """What the counts can and cannot tell, in plain lines."""
    lines = [f"{arm}: {row['correct']} of {row['graded']} correct (95% interval {percent(row['correct_interval'])}), "
             f"{row['false_completions']} false completions ({percent(row['false_completion_interval'])})" for arm, row in report['arms'].items()]
    for pair in report['pairs']:
        for name, label in (('correct', 'correct'), ('false_completion', 'false completions')):
            found = pair[name]
            if found['difference'] is None:
                continue
            settled = found['interval'] and (found['interval'][0] > 0 or found['interval'][1] < 0)
            unclear = not settled and (found['interval'] or not found['difference'])
            lines.append(f"{pair['arms'][1]} minus {pair['arms'][0]}, {label}: {100 * found['difference']:+.0f} points over {found['tasks']} tasks, "
                         + (f"95% interval {100 * found['interval'][0]:+.0f} to {100 * found['interval'][1]:+.0f}" if found['interval'] else 'no interval: ' + found['reason'])
                         + ('. No difference is shown' if unclear else ''))
    return '\n'.join(lines)
