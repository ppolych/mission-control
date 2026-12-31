"""The user's own words in the contract, and what each criterion takes from them.

A criterion is the agent's reading of the request. When only that reading reaches the tests and the reviewers, a
misreading passes every check. The request therefore stays in the contract word for word, each criterion quotes
the words it stands for, and reviewers judge against the request. The controller compares text: it cannot know
whether the request was copied faithfully from the conversation, or whether a criterion means what it quotes."""
from pathlib import Path
import re

MAX_TEXT = 20_000
MAX_SOURCE_BYTES = 256 * 1024
MAX_PARTS = 20
# An end mark may be followed by closing quotes or emphasis; full-width marks need no space after them.
SENTENCE_END = re.compile('''[.!?;\u2026\u061f][)"'\\]*_\u00bb\u201d\u2019]*(?=\\s)|[\u3002\uff01\uff1f\uff1b][\u300d\u300f\uff09\u201d]*''')
LIST_ITEM = re.compile(r'\s*(?:[-*+\u2022\u2023\u25e6\u2013]|\(?\w{1,3}[.)])\s')
MIN_OVERLAP = 10
DRAFT_LINE = re.compile(r'^\W*DRAFT:\W*([0-9a-f]{12})\W*$', re.M)
VERDICT_LINE = re.compile(r'^\W*CONTRACT:\s*(?:(FAITHFUL)\W*|(DIFFERS)\b[\s*—:-]*(.*))$')


def plain(text):
    """Line wrapping is not part of a quote."""
    return ' '.join(text.split())


def validate_structure(contract):
    """What must hold for every contract, frozen ones included; the text itself is compared only in a draft."""
    from .contract import text_list
    quoted = [item for item in contract['acceptance'] if 'quotes' in item]
    if 'request' not in contract:
        if quoted:
            raise ValueError('acceptance quotes need a request that holds the quoted text')
        return
    value = contract['request']
    if (not isinstance(value, dict) or set(value) - {'text', 'sources', 'readings', 'background'} or not isinstance(value.get('text'), str)
            or not value['text'].strip() or len(value['text']) > MAX_TEXT):
        raise ValueError('request needs text, the user\'s words up to ' + str(MAX_TEXT) + ' characters, and optional sources, '
                         'readings and background')
    text_list(value.get('sources', []), 'request sources', paths=True)
    text_list(value.get('background', []), 'request background')
    readings = value.get('readings', [])
    if not isinstance(readings, list) or not all(
            isinstance(row, dict) and set(row) == {'quote', 'reading'}
            and all(isinstance(text, str) and text.strip() for text in row.values()) for row in readings):
        raise ValueError('request readings must be a list of {"quote": ..., "reading": ...}')
    for item in contract['acceptance']:
        text_list(item.get('quotes', []), 'quotes of ' + item['id'])
        if not item.get('quotes'):
            raise ValueError(item['id'] + ' needs quotes: the words of the request or its sources that it stands for')


def read_sources(contract, workspace):
    from .brief import read_new_file
    texts = []
    for name in contract['request'].get('sources', []):
        data = read_new_file(workspace, name, MAX_SOURCE_BYTES)
        if data is None:
            raise ValueError('request source is missing, linked, not a regular file or too large: ' + name)
        try:
            texts.append(plain(data.decode('utf-8-sig')))
        except UnicodeDecodeError:
            raise ValueError('request source ' + name + ' is not UTF-8 text; take it out of sources and copy what matters into the '
                             'criteria') from None
    return texts


def quotes(contract):
    """(owner, quote) for every criterion, stated reading and part marked as background."""
    rows = [(item['id'], quote) for item in contract['acceptance'] for quote in item['quotes']]
    rows += [('a reading', row['quote']) for row in contract['request'].get('readings', [])]
    return rows + [('background', quote) for quote in contract['request'].get('background', [])]


def validate_draft(contract, workspace):
    """Refuse a quote that is not in the request or its sources, and a sentence or source that nothing accounts for.

    A paraphrase changes a meaning and a skipped sentence loses one; neither shows in a passing test."""
    names = contract['request'].get('sources', [])
    texts = [plain(contract['request']['text']), *read_sources(contract, workspace)]
    rows = quotes(contract)
    # All problems at once: each refusal costs the agent a turn.
    problems = ['the words that ' + owner + ' quotes are not in the request or its sources: ' + repr(quote[:200])
                + '; copy them exactly' for owner, quote in rows if not any(plain(quote) in text for text in texts)][:MAX_PARTS]
    unused = [name for name, text in zip(names, texts[1:]) if not any(plain(quote) in text for _, quote in rows)]
    if unused:
        problems.append('nothing quotes ' + ', '.join(unused) + ', although the request relies on it: read it again for rules this '
                        'work must follow, such as how a failure shows, and quote them in the criteria, or take it out of sources')
    parts = unquoted_parts(contract)
    if parts:
        more = '\n- and ' + str(len(parts) - MAX_PARTS) + ' more' if len(parts) > MAX_PARTS else ''
        problems.append('no criterion accounts for these parts of the request. Cover each demand in a criterion and quote it there; '
                        'copy a part to request.background when it asks for nothing, or only for how you work or word your final '
                        'message:\n- '
                        + '\n- '.join(part[:200] for part in parts[:MAX_PARTS]) + more)
    if problems:
        raise ValueError('\n'.join(problems))


def split_parts(text):
    """Sentences, list items and lines. A line that goes on in lower case is a wrapped sentence, not a part of its own."""
    rows = []
    for line in text.splitlines():
        if rows and rows[-1] and line.strip() and not LIST_ITEM.match(line) and line.lstrip()[0].islower():
            rows[-1] += '\n' + line
        else:
            rows.append(line)
    for row in rows:
        start = 0
        for end in SENTENCE_END.finditer(row):
            yield plain(row[start:end.end()])
            start = end.end()
        yield plain(row[start:])


def unquoted_parts(contract):
    """Parts of the request that no criterion, reading or background entry touches with whole words."""
    whole = plain(contract['request']['text'])
    covered = []
    for quote in {plain(quote) for _, quote in quotes(contract)}:
        # Chinese and similar text has no spaces, so only a cut through a cased word is no match.
        edges = [r'(?<!\w)' if quote[0].lower() != quote[0].upper() else '', r'(?!\w)' if quote[-1].lower() != quote[-1].upper() else '']
        covered += [found.span() for found in re.finditer(edges[0] + re.escape(quote) + edges[1], whole)]
    parts, cursor = [], 0
    for part in filter(None, split_parts(contract['request']['text'])):
        start = whole.index(part, cursor)
        cursor = start + len(part)
        # A bare list number or a rule line asks for nothing.
        if any(map(str.isalpha, part)) and not any(
                min(high, cursor) - max(low, start) >= min(MIN_OVERLAP, len(part)) for low, high in covered):
            parts.append(part)
    return parts


def block(contract):
    """The request as every subagent sees it, above the criteria; empty for a contract without one."""
    if 'request' not in contract:
        return ''
    value = contract['request']
    text = 'The user\'s request, word for word:\n<request>\n' + value['text'].strip() + '\n</request>\n'
    if value.get('sources'):
        text += 'Documents it relies on; read them: ' + ', '.join(value['sources']) + '\n'
    if value.get('readings'):
        text += 'Where the words allow more than one result, the agent chose:\n' + ''.join(
            '- "' + plain(row['quote']) + '" is read as: ' + row['reading'] + '\n' for row in value['readings'])
    return text + ('The criteria below are another agent\'s summary of it. Where they disagree, the request wins: name the '
                   'wrong criterion, and never count work as wrong for doing what the request asks.\n\n')


def draft_name(contract):
    """Twelve digits that a review repeats: six for the request, six for the draft without comments and revision lineage."""
    from .publication import digest

    def decided(row):
        return {key: value for key, value in row.items() if not key.startswith('_')}
    draft = decided({key: value for key, value in contract.items() if key != 'revision'})
    draft['steps'] = [decided(step) for step in contract['steps']]
    return digest(contract['request']['text'])[:6] + digest(draft)[:6]


def review_brief(contract, workspace=None):
    """The prompt for a reader who compares the draft with the request before any work starts."""
    if 'request' not in contract:
        raise ValueError('brief --role contract needs a request in the contract: the user\'s words, copied exactly')
    value = contract['request']
    rows = ''.join('- ' + item['id'] + ': ' + item['description'] + '\n' + ''.join(
        '  quotes: "' + plain(quote) + '"\n' for quote in item['quotes']) for item in contract['acceptance'])
    steps = ''.join('- ' + step['id'] + ': ' + step.get('description', '') + ' (changes: '
                    + (', '.join(step['effects']['writes']) or 'nothing') + ')\n' for step in contract['steps'])
    readings = ''.join('- "' + plain(row['quote']) + '" is read as: ' + row['reading'] + '\n' for row in value.get('readings', []))
    return ('You compare a work contract with the request it was written from, before any work starts. You see nothing of the '
            'conversation and cannot ask questions. Do not edit any file.\n\nThe user\'s request, word for word:\n<request>\n'
            + value['text'].strip() + '\n</request>\nDocuments it relies on: ' + (', '.join(value.get('sources', [])) or '(none named)')
            + '\nTheir paths start in the workspace: ' + str(workspace or Path.cwd()) + '\n\nThe contract\nGoal: ' + contract['mission'] + '\nConstraints:\n'
            + (''.join('- ' + text + '\n' for text in contract.get('constraints', [])) or '- (none)\n')
            + 'Criteria:\n' + rows + 'Steps:\n' + steps + 'Stated readings:\n' + (readings or '- (none)\n') + '\n'
            + 'Marked as background, which asks for nothing:\n' + (''.join('- "' + plain(text) + '"\n' for text in value.get(
                'background', [])) or '- (none)\n') + '\nRead the documents and the code the request names. Then look only for:\n'
            '1. A criterion or constraint that contradicts the request or its documents, also in part.\n'
            '2. A demand of the request or its documents, for this work, that no criterion covers, such as what happens on failure, '
            'or that a criterion quotes without saying it.\n'
            '3. Work in the contract that the request excludes, or that goes well beyond it.\n'
            'Report a difference only when the user would say "that is not what I asked for". Where the request and its documents '
            'are silent, the agent decides, so a detail that it settled is not a difference, and neither are different wording with '
            'the same meaning, style, the split into steps or rules about how to run the work. Give at most three, the most '
            'serious first: the words of the request, what the contract says, and a case in ordinary use where the two give '
            'different results. There is no second review, so be complete within these limits. '
            'End your reply with exactly these two lines, the second in one of its two forms:\n'
            'DRAFT: ' + draft_name(contract) + '\nCONTRACT: FAITHFUL\nCONTRACT: DIFFERS - <the differences, in short>\n')


def review_needed(contract):
    return 'request' in contract and (contract.get('acceptance_panel') or {}).get('mode') == 'enforce'


def read_review(contract, path):
    """What init records about the draft review: this draft is faithful, or it was corrected after the review.

    One review, never a loop: a reader who is asked again keeps finding new details, and no work gets done."""
    from .panel import MAX_REPLY_BYTES
    from .provenance import bounded_label
    from .publication import digest, now
    from .store import read_bounded
    if path is None:
        if review_needed(contract):
            raise ValueError('an enforced panel also compares the contract with the request before it freezes: give the prompt of '
                             'brief --role contract --contract FILE --save to an explore subagent, save its whole reply under '
                             'replies/ in the mission directory, then init with --contract-review REPLY_FILE')
        return None
    if 'request' not in contract:
        raise ValueError('--contract-review needs a request in the contract')
    reply = read_bounded(Path(path), MAX_REPLY_BYTES)[0].decode('utf-8', 'replace')
    lines = [line for line in reply.splitlines() if line.strip()]
    verdict = VERDICT_LINE.match(lines[-1]) if lines else None
    named = DRAFT_LINE.findall(reply)
    if not verdict or not named:
        raise ValueError('the contract review holds no readable verdict; it must end with DRAFT: and CONTRACT: lines, so ask again')
    same, differs = named[-1] == draft_name(contract), verdict.group(2) == 'DIFFERS'
    gap = bounded_label(verdict.group(3).strip() or 'see the reply', 500) if differs else None
    if named[-1][:6] != draft_name(contract)[:6]:
        raise ValueError('the contract review compared a draft with another request text (' + named[-1] + ', current '
                         + draft_name(contract) + '); print a new brief and ask again')
    if same and differs:
        raise ValueError('the contract differs from the request: ' + gap + '. Correct the criteria, or state your reading under '
                         'request.readings when the words allow it. Then init with this same review; a second one is not needed')
    if not same and not differs:
        raise ValueError('the contract review judged another version of the draft (' + named[-1] + ', current ' + draft_name(contract)
                         + '); print a new brief and ask again')
    return {'verdict': 'corrected' if differs else 'faithful', 'gap': gap, 'draft': named[-1], 'reply_digest': digest(reply), 'timestamp': now()}


def asked_before(root, contract):
    """What to do when a review was asked for an earlier version of the draft; empty for a first one."""
    from .brief import read_new_file
    from .brief_file import DIRECTORY, MAX_BRIEF_BYTES, MAX_BRIEFS
    names = set()
    for path in sorted((root / DIRECTORY).glob('contract-*.txt'))[:MAX_BRIEFS]:
        data = read_new_file(root, DIRECTORY + '/' + path.name, MAX_BRIEF_BYTES)
        names.update(DRAFT_LINE.findall((data or b'').decode('utf-8', 'replace'))[-1:])
    current = draft_name(contract)
    if current in names or not any(name[:6] == current[:6] for name in names):
        return ''
    return ('next (advisory): init --contract-review REPLY_FILE -- The draft changed after a review was asked for. If that reply says '
            'DIFFERS, init with --contract-review and that same reply; do not ask again. Only a change after FAITHFUL needs a new brief.\n')


def print_draft_notes(contract, path, root):
    """After a valid draft: who else judges the work, and the review that init will ask for."""
    import shlex
    import sys
    if 'request' not in contract:
        return
    text = ''
    if contract.get('discipline') == 'strict' and 'acceptance_panel' not in contract:
        text += ('This contract does not say who judges the work (acceptance_panel), so nobody but you will judge it. If the user asked for a '
                 'panel or an independent review, add it now: after init it needs a new revision.\n')
    if review_needed(contract):
        text += asked_before(root, contract) or (
                 'next (advisory): ' + shlex.join(['brief', '--role', 'contract', '--contract', str(path), '--save',
                                                   *(['--mission', str(root)] if str(root) != '.mission' else [])])
                 + ' -- Give the printed prompt to an explore subagent and save its whole reply under replies/ in the '
                   'mission directory; init needs --contract-review REPLY_FILE.\n')
    print(text, end='', file=sys.stderr)
