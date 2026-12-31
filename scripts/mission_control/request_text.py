"""The user's own words in the contract, and what each criterion takes from them.

A criterion is the agent's reading of the request. When only that reading reaches the tests and the reviewers, a
misreading passes every check. The request therefore stays in the contract word for word, each criterion quotes
the words it stands for, and reviewers judge against the request. The controller compares text: it cannot know
whether the request was copied faithfully from the conversation, or whether a criterion means what it quotes."""
from pathlib import Path
import re

RESERVATION = re.compile(r'^\W*CONTRACT:\s*FAITHFUL\b.*\w')
MAX_TEXT = 20_000
MAX_SOURCE_BYTES = 256 * 1024
MAX_PARTS = 20
# An end mark may be followed by closing quotes or emphasis; full-width marks need no space after them.
SENTENCE_END = re.compile('''[.!?;\u2026\u061f][)"'\\]*_\u00bb\u201d\u2019]*(?=\\s)|[\u3002\uff01\uff1f\uff1b][\u300d\u300f\uff09\u201d]*''')
LIST_ITEM = re.compile(r'\s*(?:[-*+\u2022\u2023\u25e6\u2013]|\(?\w{1,3}[.)])\s')
ABBREVIATION = re.compile(r'(?:^|[\s(])(?:e\.g|i\.e|etc|vs|cf|approx)\.$', re.I)
WRAPPED_LINE = 60
# How much of a part the quotes must hold together, unless the part is shorter: about two short words, or a few signs.
MIN_LETTERS = 6
MIN_SIGNS = 3
MAX_PART_TEXT = 1000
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
                        'message. A quote counts from about two words on:\n- '
                        + '\n- '.join(shortened(part) for part in parts[:MAX_PARTS]) + more)
    if problems:
        raise ValueError('\n'.join(problems))


def shortened(part):
    """A part as printed must work when it is copied into a quote, so it ends at a whole word and shows no dots."""
    return part if len(part) <= MAX_PART_TEXT else part[:MAX_PART_TEXT].rsplit(' ', 1)[0]


def joined_lines(text):
    """The request's lines, with a wrapped sentence, a code block, a table and indented lines each as one."""
    rows, fenced, previous = [], False, ''
    for line in text.splitlines():
        fence = line.lstrip().startswith('```')
        wrapped = len(previous) >= WRAPPED_LINE and not previous.endswith(':') and line.strip() and line.lstrip()[0].islower()
        joins = line.strip() and previous.strip() and not LIST_ITEM.match(line) and (
            wrapped or line.startswith('  ') or line.startswith('|') and previous.startswith('|'))
        if rows and (fenced or joins):
            rows[-1] += '\n' + line
        else:
            rows.append(line)
        fenced, previous = fenced != fence, line.rstrip()
    return rows


def split_parts(text):
    """Sentences, list items and lines, each one a part that something must account for."""
    for row in joined_lines(text):
        marker = LIST_ITEM.match(row)
        start = 0
        if not row.startswith(('```', '|')):
            for end in SENTENCE_END.finditer(row, marker.end() if marker else 0):
                if not ABBREVIATION.search(row[start:end.end()]):
                    yield plain(row[start:end.end()])
                    start = end.end()
        yield plain(row[start:])


def cut(text, at):
    """Whether position at lies inside a word or a number. Chinese and similar text has no case and no spaces."""
    if not 0 < at < len(text):
        return False
    before, after = text[at - 1], text[at]
    return before.isdigit() and after.isdigit() or all(letter.lower() != letter.upper() for letter in (before, after))


def unquoted_parts(contract):
    """Parts of the request of which no criterion, reading or background entry quotes whole words, or only a word or two letters."""
    whole = plain(contract['request']['text'])
    covered = set()
    for quote in {plain(quote) for _, quote in quotes(contract)}:
        for found in re.finditer(re.escape(quote), whole):
            if not cut(whole, found.start()) and not cut(whole, found.end()):
                covered.update(range(*found.span()))
    parts, cursor = [], 0
    for part in filter(None, split_parts(contract['request']['text'])):
        start = whole.index(part, cursor)
        cursor = start + len(part)
        marker = LIST_ITEM.match(part)
        letters = [at for at in range(start + (marker.end() if marker else 0), cursor) if whole[at].isalnum()]
        # A bare list number or a rule line asks for nothing.
        if not any(whole[at].isalpha() for at in letters):
            continue
        enough = MIN_LETTERS if any(whole[at].lower() != whole[at].upper() for at in letters) else MIN_SIGNS
        if sum(at in covered for at in letters) < min(enough, len(letters)):
            parts.append(part)
    return list(dict.fromkeys(parts))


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
            'End your reply with exactly these two lines, the second in one of its two forms. Add nothing after FAITHFUL:\n'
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
    if named and lines and RESERVATION.match(lines[-1]):
        raise ValueError('nothing may follow FAITHFUL in the contract review, because a pass with a remark can be a reservation: '
                         + bounded_label(lines[-1].strip(), 300) 
                         + '. Treat a real difference as DIFFERS and correct the draft, then ask once more')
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


def command(root, *argv):
    """The command as it can be run, with the mission directory when it is not the default one."""
    import shlex
    return shlex.join([*argv, *(['--mission', str(root)] if str(root) != '.mission' else [])])


def asked_before(root, contract, path):
    """What to do when a review was asked for an earlier version of the draft; empty for a first one."""
    from .brief import read_new_file
    from .brief_file import DIRECTORY, MAX_BRIEF_BYTES, MAX_BRIEFS
    names, given, root = set(), root, root.resolve()
    for brief in sorted((root / DIRECTORY).glob('contract-*.txt'))[:MAX_BRIEFS]:
        data = read_new_file(root, DIRECTORY + '/' + brief.name, MAX_BRIEF_BYTES)
        names.update(DRAFT_LINE.findall((data or b'').decode('utf-8', 'replace'))[-1:])
    current = draft_name(contract)
    if current in names or not any(name[:6] == current[:6] for name in names):
        return ''
    init = command(given, 'init', '--contract', str(path), '--contract-review', 'REPLY_FILE')
    return ('next (advisory): ' + init + ' -- The draft changed after a review was asked for. If that reply says DIFFERS, init with '
            '--contract-review and that same reply; do not ask again. Only a change after FAITHFUL needs a new brief.\n')


def print_draft_notes(contract, path, root):
    """After a valid draft: who else judges the work, and the review that init will ask for."""
    import sys
    if 'request' not in contract:
        return
    text = ''
    if contract.get('discipline') == 'strict' and 'acceptance_panel' not in contract:
        text += ('This contract does not say who judges the work (acceptance_panel), so nobody but you will judge it. If the user asked for a '
                 'panel or an independent review, add it now: after init it needs a new revision.\n')
    if review_needed(contract):
        text += asked_before(root, contract, path) or (
                 'next (advisory): ' + command(root, 'brief', '--role', 'contract', '--contract', str(path), '--save')
                 + ' -- Give the printed prompt to an explore subagent and save its whole reply under replies/ in the '
                   'mission directory; init needs --contract-review REPLY_FILE.\n')
    print(text, end='', file=sys.stderr)
