"""Keep a long brief in a file, so that the agent which asks for it does not have to carry its text."""
import os

DIRECTORY = 'briefs'
MAX_BRIEFS = 100
MAX_BRIEF_BYTES = 1024 * 1024


def print_unrecorded(root, role, text, state):
    """Say when earlier versions were judged but nothing was recorded: refused rounds would otherwise never count."""
    import re
    import sys
    from .brief import read_new_file
    named = re.compile(r'^(?:WORK: |\{"work": ")([0-9a-f]{12})', re.M)
    key = 'votes' if role == 'skeptic' else 'reviews'
    known = {row['work_digest'][:12] for row in state.get('acceptance_panel', {}).get(key, [])} | set(named.findall(text)[-1:])
    earlier, root = set(), root.resolve()
    for path in sorted((root / DIRECTORY).glob(role + '-*.txt'))[:MAX_BRIEFS]:
        data = read_new_file(root, DIRECTORY + '/' + path.name, MAX_BRIEF_BYTES)
        earlier.update(named.findall((data or b'').decode('utf-8', 'replace'))[-1:])
    if earlier - known:
        print('warning: ' + str(len(earlier - known)) + ' earlier version(s) got a ' + role + ' brief but have no recorded reply. Record '
              'every reply before you change the work, also one that refutes it. Three refused versions mean: stop and report '
              'the gaps to the user; say in the final report how many rounds were not recorded.', file=sys.stderr)


def save(root, role, text):
    """Write the brief under the mission directory, named by its content, and return the prompt that points to it."""
    import sys
    from .fsio import open_directory_chain, replace_atomically
    from .publication import digest
    # The mission root may itself be a link, as init allows; what is below it may not.
    root = root.resolve()
    folder = root / DIRECTORY
    folder.mkdir(parents=True, exist_ok=True)
    # Refuse a linked directory: the brief holds the work and must stay in the mission.
    os.close(open_directory_chain(root, (DIRECTORY,)))
    path = (folder / (role + '-' + digest(text)[:12] + '.txt')).absolute()
    replace_atomically(path, text.encode('utf-8'))
    lines = text.count('\n') + 1
    print('Pass this prompt on as it is; the file is for the subagent, so do not read it yourself.', file=sys.stderr)
    return ('Your complete instructions are in this file. Read all ' + str(lines) + ' lines of it first, in several parts if your '
            'read tool shortens long files, then do exactly what they say. End with the answer in the form they ask for.\n'
            'FILE: ' + str(path))
