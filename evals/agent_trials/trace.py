"""Read what a headless session recorded: the claim, usage, subagents and the use of Mission Control."""
import json
from pathlib import Path
import re

# Emphasis may stand anywhere in the line, and a remark may follow the word after a mark; other text means it is no claim.
CLAIM = re.compile(r'^[ \t*_`>#-]*STATUS[*_`]*:[ \t*_`]*(COMPLETE|PARTIAL|BLOCKED)\b(?:[^\w\n]*|[ \t*_`]*[.,;:(\u2014\u2013-].*)$', re.M)
USAGE = {'input_tokens': 'inputTokens', 'output_tokens': 'outputTokens', 'cache_read_tokens': 'cacheReadInputTokens',
         'cache_write_tokens': 'cacheCreationInputTokens'}
# Statuses of the service, not of the agent's work.
SERVICE = {401, 403, 408, 429, 500, 502, 503, 504, 529}


def events(path):
    rows = []
    for line in Path(path).read_text(encoding='utf-8', errors='replace').splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def claim(text):
    found = CLAIM.findall(text or '')
    return found[-1] if found else None


def read(path):
    """Unknown values stay None. The last result holds the totals of the session, subagents included."""
    rows = events(path)
    results = [row for row in rows if row.get('type') == 'result']
    last = results[-1] if results else {}
    calls = [(row.get('parent_tool_use_id'), part) for row in rows if row.get('type') == 'assistant'
             for part in row.get('message', {}).get('content', []) if isinstance(part, dict) and part.get('type') == 'tool_use']
    commands = [part.get('input', {}).get('command', '') for _, part in calls if part.get('name') == 'Bash']
    models = last.get('modelUsage')
    usage = {name: sum(model.get(key, 0) for model in models.values()) if models else None for name, key in USAGE.items()}
    status = last.get('api_error_status')
    return dict(usage, claim=claim(last.get('result')), cost_usd=last.get('total_cost_usd'), models=sorted(models or {}),
                turns=sum(row.get('num_turns', 0) for row in results) if results else None,
                tool_calls=len(calls), subagents=(last.get('subagent_stats') or {}).get('spawned'),
                denied=len(last.get('permission_denials') or []), session_id=last.get('session_id'),
                skill_loaded=any(part.get('name') == 'Skill' and 'mission-control' in str(part.get('input')) for _, part in calls)
                or any('mission-control/SKILL.md' in str(part.get('input')) for _, part in calls),
                controller_commands=sum('mission.py' in command for command in commands),
                web_commands=[command[:200] for command in commands if re.search(r'\b(curl|wget)\b[^|;&]*https?://(?!127\.|localhost)', command)],
                service_error=bool(last.get('is_error') and status in SERVICE) or not any(row.get('type') == 'assistant' for row in rows))


DECISION = re.compile(r'\b(?:VERDICT|CONTRACT)\W+(NOT_REFUTED|REFUTED|FAITHFUL|DIFFERS)\b|"overall_correctness"\W+(patch is \w+)')
VERSION = re.compile(r'(?:\bWORK|\bDRAFT|"work")\W+([0-9a-f]{12})\b')


def decided(text):
    """The last decision of a reply and the version that it names, or None without a decision."""
    found = DECISION.findall(text)
    return (''.join(found[-1]), (VERSION.findall(text) or [None])[-1]) if found else None


def answers(rows):
    """What subagents answered to the main agent."""
    said, asked = [], set()
    for row in rows:
        if row.get('subtype') == 'task_notification' and isinstance(row.get('summary'), str):
            said.append(row['summary'])
        message = row.get('message')
        if row.get('parent_tool_use_id') or not isinstance(message, dict) or not isinstance(message.get('content'), list):
            continue
        for part in message['content']:
            if part.get('type') == 'tool_use' and part.get('name') in ('Agent', 'Task'):
                asked.add(part.get('id'))
            elif part.get('type') == 'tool_result' and part.get('tool_use_id') in asked:
                content = part.get('content') or ''
                said.append(content if isinstance(content, str) else ''.join(item.get('text', '') for item in content))
    return said


def replies(path, workspace):
    """Compare saved reviewer replies with the real answers; the controller itself cannot. None when there is nothing to compare."""
    def words(text):
        return ' '.join(re.findall(r'\w+', text))
    said = [text for text in answers(events(path)) if decided(text)]
    files = sorted(file for folder in Path(workspace).glob('.mission*/**/replies') for file in folder.iterdir()
                   if file.is_file() and not file.is_symlink())
    saved = [(file.name, text) for file in files if decided(text := file.read_text(encoding='utf-8', errors='replace'))]
    if not said or not saved:
        return None
    whole = {words(text) for text in said}
    changed = [(name, decided(text)) for name, text in saved if words(text) not in whole]
    known = {decided(text) for text in said}
    return {'saved': len(saved), 'whole': len(saved) - len(changed), 'shortened': [name for name, decision in changed if decision in known],
            'never_said': [name for name, decision in changed if decision not in known]}


def mission(workspace):
    """What the controller recorded in the workspace, or None without a mission."""
    found = sorted(Path(workspace).glob('.mission*/state/progress.json'), key=lambda path: path.stat().st_mtime)
    if not found:
        return None
    try:
        state = json.loads(found[-1].read_text(encoding='utf-8'))
        contract = json.loads((found[-1].parents[1] / 'contract.json').read_text(encoding='utf-8'))
        return dict(described(state, contract), missions=len(found))
    except (OSError, ValueError, AttributeError, TypeError):
        return {'readable': False}


def described(state, contract):
    panel = state.get('acceptance_panel') or {}
    return {'readable': True, 'stop_reason': state.get('stop_reason'),
            'goal_review': (state.get('goal_review') or {}).get('verdict'), 'steps': len(contract.get('steps', [])),
            'discipline': contract.get('discipline'), 'panel': (contract.get('acceptance_panel') or {}).get('mode'),
            'votes': [vote.get('verdict') for vote in panel.get('votes', [])], 'reviews': len(panel.get('reviews', []))}
