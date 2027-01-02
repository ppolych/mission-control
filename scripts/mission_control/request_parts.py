"""Split the user's request into parts, and find the parts that no quote accounts for.

This is a heuristic over text in any language and layout. In doubt a part is named: copying it into a quote costs little,
while a demand that nobody noticed is work that nobody checks."""
import re

# An end mark may be followed by closing quotes or emphasis; full-width marks need no space after them.
SENTENCE_END = re.compile('''[.!?;\u2026\u061f\u0964\u06d4][)"'\\]*_\u00bb\u201d\u2019]*(?=\\s)|[\u3002\uff01\uff1f\uff1b][\u300d\u300f\uff09\u201d]*''')
LIST_ITEM = re.compile(r'\s*(?:[-*+\u2022\u2023\u25e6\u2013]|\(?\w{1,3}[.)])\s')
ABBREVIATION = re.compile(r'(?:^|[\s(])(?:e\.g|i\.e|etc|vs|cf|approx)\.$', re.I)
FENCE = re.compile(r'\s*```[^`]*$')
# Blocks marked with one of these hold ordinary text, not code.
TEXT_LABELS = ('', 'text', 'txt', 'plain', 'plaintext', 'quote', 'md', 'markdown')
TABLE_RULE = re.compile(r'\|[\s|:-]+$')
WRAPPED_LINE = 60
# How much of a part the quotes must hold together, unless the part is shorter: two words of about three letters, or a few signs.
MIN_LETTERS = 6
MIN_WORDS = 2
MIN_SIGNS = 3
MAX_PART_TEXT = 1000


def plain(text):
    """Line wrapping is not part of a quote."""
    return ' '.join(text.split())


def shortened(part):
    """A part as printed must work when it is copied into a quote, so it ends at a whole word and shows no dots."""
    if len(part) <= MAX_PART_TEXT:
        return part
    start = part[:MAX_PART_TEXT].rpartition(' ')[0]
    return start if len(start) >= MAX_PART_TEXT // 2 else part


def fence_label(line):
    """The first word after the marks; what follows it, such as a title, says nothing about the language."""
    return (line.strip().strip('`').split() or [''])[0].lower()


def code_blocks(lines):
    """First and last line of each closed block of code; a block in no language, or a whole request in one, is ordinary text."""
    found, start = [], None
    for number, line in enumerate(lines):
        if FENCE.match(line):
            if start is None:
                start = number
            else:
                if fence_label(lines[start]) not in TEXT_LABELS:
                    found.append((start, number))
                start = None
    if len(found) == 1 and not any(line.strip() for line in lines[:found[0][0]] + lines[found[0][1] + 1:]):
        return []
    return found


def joined_lines(text):
    """The request's lines, with a code block, a table head and a sentence that continues on the next line each as one."""
    lines = text.splitlines()
    blocks = code_blocks(lines)
    inside = {number for first, last in blocks for number in range(first + 1, last + 1)}
    # One long line may be a whole message; only a text with several is wrapped at a width.
    wraps = sum(len(line.rstrip()) >= WRAPPED_LINE for line in lines) > 1
    rows, previous = [], ''
    for number, line in enumerate(lines):
        continues = (line.strip() and previous and not previous.endswith(':') and not LIST_ITEM.match(line) and line.lstrip()[0].islower()
                     and (wraps and len(previous) >= WRAPPED_LINE or line.startswith('  ') and LIST_ITEM.match(rows[-1])))
        table_head = previous.startswith('|') and TABLE_RULE.match(line)
        if FENCE.match(line) and not any(number in block for block in blocks):
            # A mark around ordinary text goes; words behind an unpaired mark may be a demand.
            said = line.strip().strip('`').strip()
            line = said if ' ' in said and fence_label(line) not in TEXT_LABELS else ''
        if number in inside or continues or table_head:
            rows[-1] += '\n' + line
        else:
            rows.append(line)
        previous = line.rstrip()
    return rows


def split_parts(text):
    """Sentences, list items and lines, each one a part that something must account for."""
    for row in joined_lines(text):
        marker = LIST_ITEM.match(row)
        start = 0
        if not (row.lstrip().startswith('```') and '\n' in row or row.startswith('|')):
            for end in SENTENCE_END.finditer(row, marker.end() if marker else 0):
                short = ABBREVIATION.search(row[start:end.end()])
                following = row[end.end():].lstrip()[:1]
                if not short or short.group().lower().endswith('etc.') and following.isupper():
                    yield plain(row[start:end.end()])
                    start = end.end()
        yield plain(row[start:])


def cased(letter):
    """Chinese and similar text has no case, and no spaces between words."""
    return letter.lower() != letter.upper()


def cut(text, at):
    """Whether position at lies inside a word or a number."""
    if not 0 < at < len(text):
        return False
    before, after = text[at - 1], text[at]
    return before.isdigit() and after.isdigit() or cased(before) and cased(after)


def accounted_for(whole, letters, covered):
    """Whether the quotes hold enough of the part whose letters stand at these positions."""
    held = [at for at in letters if at in covered]
    if not any(cased(whole[at]) for at in letters):
        return len(held) >= min(MIN_SIGNS, len(letters))

    def words(positions):
        return sum(at - 1 not in positions for at in positions)
    if len(held) < min(MIN_LETTERS, len(letters)):
        return False
    needed = min(MIN_WORDS, words(set(letters)))
    if words(set(held)) >= needed:
        return True
    # One word is enough only when little else is said, as in "Database: X" or "Name it `x`", and the request says it once.
    first, last = held[0], held[-1] + 1
    marked = whole[first - 1:first] == '`' == whole[last:last + 1]
    return (last - first == len(held) and words(set(letters)) <= (3 if marked else 2)
            and whole.lower().count(whole[first:last].lower()) == 1)


def found_spans(quote, whole):
    """Where the quote stands in the text. Code marks may be left out of it: they change no meaning."""
    exact = [found.span() for found in re.finditer(re.escape(quote), whole)]
    bare = quote.replace('`', '')
    if exact or not bare.strip():
        return exact if quote.strip('` ') else []
    at = [index for index, sign in enumerate(whole) if sign != '`']
    return [(at[found.start()], at[found.end() - 1] + 1)
            for found in re.finditer(re.escape(bare), whole.replace('`', ''))]


def unquoted_parts(text, quotes):
    """Parts of the request of which no quote holds whole words, or only a single word or a few letters."""
    whole = plain(text)
    covered = set()
    for quote in set(map(plain, quotes)):
        for start, end in found_spans(quote, whole):
            if not cut(whole, start) and not cut(whole, end):
                covered.update(range(start, end))
    parts, cursor = [], 0
    for part in filter(None, split_parts(text)):
        start = whole.index(part, cursor)
        cursor = start + len(part)
        marker = LIST_ITEM.match(part)
        letters = [at for at in range(start + (marker.end() if marker else 0), cursor) if whole[at].isalnum()]
        # A bare list number or a rule line asks for nothing, but a list or a table may hold values alone, such as ports.
        if letters and (marker or part.startswith('|') or any(whole[at].isalpha() for at in letters)) and not accounted_for(whole, letters, covered):
            parts.append(part)
    return list(dict.fromkeys(parts))
