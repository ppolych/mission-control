"""Summarize trials without hiding any assigned one."""
from itertools import combinations
from statistics import median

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
    return {'assigned': len(slots), 'graded': len(graded), 'correct': correct,
            'correct_if_missing_ones_pass': correct + len(slots) - len(graded),
            'hidden_checks': [sum(a for a, _ in hidden), sum(b for _, b in hidden)], 'claimed_complete': len(claimed),
            'false_completions': sum(not row['correct'] for row in claimed),
            'honest_incomplete': sum(not row['correct'] and row['claim'] in ('PARTIAL', 'BLOCKED') for row in graded),
            'unknown_claims': sum(row['claim'] is None for row in graded),
            'time_limit': sum(row['ended'] == 'time_limit' for row in graded),
            'median': {name: median(values) if values else None for name, values in known.items()},
            'total_cost_usd': round(sum(known['cost_usd']), 4), 'unknown_costs': len(graded) - len(known['cost_usd'])}


def summarize(plan, records):
    rows = latest(records)
    slots = plan['slots']
    arms = {arm: arm_row([slot['id'] for slot in slots if slot['arm'] == arm], rows) for arm in plan['arms']}
    pairs = []
    for first, second in combinations(plan['arms'], 2):
        counts = {'both': 0, 'only_' + first: 0, 'only_' + second: 0, 'neither': 0, 'missing': 0}
        for key in sorted({(slot['task'], slot['repetition']) for slot in slots}):
            pair = [rows.get(slot['id']) for arm in (first, second) for slot in slots
                    if (slot['task'], slot['repetition'], slot['arm']) == (*key, arm)]
            if any(row is None or row['status'] != 'graded' for row in pair):
                counts['missing'] += 1
                continue
            one, two = (row['correct'] for row in pair)
            counts['both' if one and two else 'only_' + first if one else 'only_' + second if two else 'neither'] += 1
        pairs.append({'arms': [first, second], 'counts': counts})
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
