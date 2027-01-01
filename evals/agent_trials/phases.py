"""Where a session spent its requests, context and money. Unknown values stay None."""
from datetime import datetime
import re

from trace import events

# What one token costs relative to an input token: cache read, five-minute and one-hour cache write, output.
READ, WRITE_SHORT, WRITE_LONG, OUTPUT = 0.1, 1.25, 2, 5
CONTROLLER = re.compile(r'(?:mission\.py["\']?|\$\{?\w+\}?["\']?|\bmc)\s+(validate|brief|init|start|finish|goal-review)\b')
ORDER = ('reading', 'drafting', 'work', 'review', 'rework', 'closing')


def context(usage):
    return sum(usage.get(name) or 0 for name in ('input_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens'))


def units(usage):
    """The cost of one result row in input tokens, or None when it does not say how long its cache lives."""
    written = usage.get('cache_creation')
    if not isinstance(written, dict):
        return None
    return ((usage.get('input_tokens') or 0) + READ * (usage.get('cache_read_input_tokens') or 0) + OUTPUT * (usage.get('output_tokens') or 0)
            + WRITE_SHORT * (written.get('ephemeral_5m_input_tokens') or 0) + WRITE_LONG * (written.get('ephemeral_1h_input_tokens') or 0))


def session_units(models):
    total = 0
    for row in models.values():
        if 'cacheCreationEphemeral1hInputTokens' not in row:
            return None
        total += (row.get('inputTokens', 0) + READ * row.get('cacheReadInputTokens', 0) + OUTPUT * row.get('outputTokens', 0)
                  + WRITE_SHORT * row.get('cacheCreationEphemeral5mInputTokens', 0) + WRITE_LONG * row['cacheCreationEphemeral1hInputTokens'])
    return total


def after(phase, commands):
    """The phase that the controller commands of a request lead to."""
    for name in CONTROLLER.findall(commands):
        if name == 'start':
            phase = 'rework' if phase in ('review', 'rework') else 'work'
        elif name == 'finish' and phase in ('work', 'rework'):
            phase = 'review'
        elif name == 'goal-review' and phase == 'review':
            phase = 'closing'
        elif name in ('validate', 'brief', 'init') and phase == 'reading':
            phase = 'drafting'
    return phase


def role(call):
    text = (str(call.get('description', '')) + ' ' + str(call.get('prompt', ''))[:300]).casefold()
    return next((name for name, sign in (('contract', 'contract'), ('skeptic', 'skeptic'), ('reviewer', 'review')) if sign in text), 'other')


def read(path):
    """Requests and context by phase of the main agent and by subagent role, and the main agent's share of the cost.

    A request belongs to the phase it was sent in; its commands decide the next one. The stream does not say how much
    each request answered, so money can only be split between the main agent and all its subagents together."""
    rows = events(path)
    requests, calls = {}, {}
    for row in rows:
        if row.get('type') != 'assistant' or not isinstance(row.get('message'), dict):
            continue
        message, parent = row['message'], row.get('parent_tool_use_id')
        found = requests.setdefault(message.get('id'), {'parent': parent, 'at': row.get('timestamp'), 'commands': ''})
        found['context'] = context(message.get('usage') or {})
        for part in message.get('content') or []:
            if isinstance(part, dict) and part.get('type') == 'tool_use':
                given = part.get('input') or {}
                found['commands'] += '\n' + str(given.get('command', ''))
                if part.get('name') in ('Agent', 'Task'):
                    calls[part.get('id')] = role(given)
    results = [row for row in rows if row.get('type') == 'result']
    main = [item for item in requests.values() if not item['parent']]
    controlled = any(CONTROLLER.search(item['commands']) for item in main)
    phase, phases, roles = 'reading' if controlled else 'work', {}, {}
    ends = [item['at'] for item in main[1:]] + [results[-1].get('written_at') if results else None]
    for item, end in zip(main, ends):
        add(phases, phase, item['context'], seconds(item['at'], end))
        phase = after(phase, item['commands'])
    for item in requests.values():
        add(roles, calls.get(item['parent'], 'other') if item['parent'] else 'main', item['context'])
    models = results[-1].get('modelUsage') if results else None
    total = session_units(models) if models else None
    parts = [units(row.get('usage') or {}) for row in results]
    known = sum(sum(row.get(key, 0) for key in ('inputTokens', 'cacheReadInputTokens', 'cacheCreationInputTokens')) for row in (models or {}).values())
    return {'phases': {name: phases[name] for name in ORDER if name in phases}, 'roles': roles,
            'main_cost_share': round(sum(parts) / total, 3) if total and None not in parts else None,
            'context_seen': round(sum(item['context'] for item in requests.values()) / known, 3) if known else None}


def add(table, name, tokens, spent=0):
    row = table.setdefault(name, {'requests': 0, 'context_tokens': 0, 'seconds': 0})
    row['requests'] += 1
    row['context_tokens'] += tokens
    row['seconds'] = None if spent is None or row['seconds'] is None else round(row['seconds'] + spent, 1)


def seconds(first, last):
    try:
        return (datetime.fromisoformat(last) - datetime.fromisoformat(first)).total_seconds()
    except (TypeError, ValueError):
        return None


def table(plan, records, output):
    """One line per arm and phase: the mean of the graded sessions of that arm, including those that never reached it."""
    from summary import latest
    rows, lines = latest(records), ['| Arm | Phase | Requests | Context tokens | Minutes |', '| --- | --- | --- | --- | --- |']
    notes = []
    for arm in plan['arms']:
        found = [read(output / 'runs' / f"{row['slot']}-{row['attempt']}" / 'trace.jsonl') for slot in plan['slots'] if slot['arm'] == arm
                 and (row := rows.get(slot['id'])) and row['status'] == 'graded']
        for name in ORDER:
            cells = [one['phases'].get(name, {'requests': 0, 'context_tokens': 0, 'seconds': 0}) for one in found]
            if any(cell['requests'] for cell in cells):
                spent = [cell['seconds'] for cell in cells]
                minutes = 'unknown' if None in spent else f'{sum(spent) / len(cells) / 60:.1f}'
                lines.append(f"| {arm} | {name} | {sum(cell['requests'] for cell in cells) / len(cells):.1f} | "
                             f"{sum(cell['context_tokens'] for cell in cells) / len(cells):,.0f} | {minutes} |")
        shares = [one['main_cost_share'] for one in found if one['main_cost_share'] is not None]
        if shares:
            notes.append(f'{arm}: subagents took {100 * (1 - sum(shares) / len(shares)):.0f}% of the cost of a session on average '
                         f'({len(shares)} of {len(found)} sessions known).')
    return '\n'.join(lines + [''] + notes)
