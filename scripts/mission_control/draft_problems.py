"""Name every problem of a draft in one refusal. Each refusal costs the agent a turn that carries its whole context."""
import re

MAX_PROBLEMS = 20


def ordinary(contract, workspace):
    from .contract import validate_allowed_paths, validate_known_fields
    from .validation import validate
    validate(contract)
    validate_known_fields(contract, workspace)
    validate_allowed_paths(contract, workspace)


def with_quotes(contract):
    """A criterion without quotes is one problem; the quotes of the others can still be compared."""
    return dict(contract, acceptance=[dict(item, quotes=item.get('quotes') or []) for item in contract['acceptance']])


def own_criteria(contract, step):
    """The criteria a step names, so that rules about one step do not complain about the others; none when a type is wrong."""
    rows, refs = contract.get('acceptance'), step.get('acceptance_refs') if isinstance(step, dict) else None
    if not isinstance(rows, list) or not isinstance(refs, list):
        return []
    return [item for item in rows if isinstance(item, dict) and item.get('id') in refs]


def separate(contract, workspace):
    """The same rules in small pieces, so that one failure does not hide the next."""
    from .contract import require_known_names, validate_advanced, validate_allowed_paths, validate_known_fields
    from .discipline import validate_discipline, validate_draft_fields
    from .panel import validate_panel
    from .request_text import validate_draft
    from .validation import check_args
    steps = contract.get('steps') if isinstance(contract, dict) else None
    for step in steps if isinstance(steps, list) else ():
        checks = step.get('verify') if isinstance(step, dict) else None
        for check in checks if isinstance(checks, list) else ():
            if isinstance(check, list):
                yield lambda check=check: check_args(check)
        for rule in (validate_discipline, validate_draft_fields):
            # Rules about one step see only that step.
            extra = (workspace,) if rule is validate_draft_fields else ()
            yield lambda rule=rule, extra=extra, step=step: rule(dict(contract, steps=[step]), *extra)
        own = own_criteria(contract, step)
        if own:
            yield lambda step=step, own=own: validate_advanced(dict(contract, steps=[step], acceptance=own))
    yield lambda: validate_advanced(contract)
    yield lambda: validate_panel(contract)
    yield lambda: require_known_names(contract)
    if isinstance(contract, dict) and 'request' in contract:
        yield lambda: validate_draft(with_quotes(contract), workspace.resolve())
    yield lambda: validate_known_fields(contract, workspace)
    yield lambda: validate_allowed_paths(contract, workspace)


def source_note(contract):
    """Agents asked for `source` about files of the project, could not meet it after init and cited unrelated pages."""
    named = [item['id'] for item in contract.get('acceptance') or () if isinstance(item, dict) and 'source' in item.get('evidence_kinds', ())
             and not re.search('https?://', ' '.join([item['description'], *item.get('quotes', ())]))]
    if not named:
        return ''
    return (', '.join(named) + ': the evidence kind `source` only accepts a web address, such as an official specification. For '
            'files of this project use `behavior` or `content`; after init, changing it takes a revision.\n')


def shared_files_note(contract):
    """In one trial two steps changed the same file, so each correction had to be verified and reviewed twice."""
    from posixpath import normpath
    from .scope_check import covered
    steps = [step for step in contract.get('steps') or () if isinstance(step, dict) and isinstance(step.get('effects'), dict)]
    for index, step in enumerate(steps):
        # A first step without a test may hold the files that later tests need to compile.
        for other in steps[index + 1:] if 'test_first_exempt' not in step else ():
            first, second = ([normpath(name) for name in row['effects'].get('writes', ())] for row in (step, other))
            shared = sorted({name for name in second if covered(name, first)} | {name for name in first if covered(name, second)})
            if shared:
                return ('Steps ' + step['id'] + ', ' + other['id'] + ' change the same files (' + ', '.join(shared[:5]) + '): work on one makes '
                        'the checks and reviews of the other stale, and both must be repeated. Make them one step, unless the user wants '
                        'separate results.\n')
    return ''


def background_note(contract):
    from .request_parts import plain
    request = contract.get('request')
    if not isinstance(request, dict):
        return ''
    text = plain(request['text'])
    missing = [repr(quote[:80]) for quote in request.get('background', ()) if plain(quote) not in text]
    return ('background holds words that request.text lacks; they account for no part of the request: ' + ', '.join(missing[:5]) + '\n') if missing else ''


def draft_notes(contract):
    """Costly plans, named while the draft can still change; a wrong type is a problem that the refusal names."""
    text = ''
    for note in (source_note, shared_files_note, background_note):
        try:
            text += note(contract)
        except (TypeError, KeyError, AttributeError, ValueError):
            continue
    return text


def require_valid(contract, workspace):
    """Refuse an invalid draft with all the problems that can be found; the ordinary check alone decides."""
    try:
        ordinary(contract, workspace)
        return
    except ValueError as error:
        problems = [str(error)]
    for rule in separate(contract, workspace):
        try:
            rule()
        except ValueError as error:
            problems.append(str(error))
        except Exception:
            # Something this rule relies on is itself wrong and already named.
            continue
    # The request rules report several lines as one problem, and another rule may repeat them.
    kept = list(dict.fromkeys(problems))
    if len(kept) > MAX_PROBLEMS:
        kept[MAX_PROBLEMS:] = ['and ' + str(len(kept) - MAX_PROBLEMS) + ' more problems']
    raise ValueError('\n'.join(kept + draft_notes(contract).splitlines()))
