from pathlib import Path


CONTRACT_FIELDS = {'schema_version', 'mission', 'constraints', 'budget', 'steps', 'mode', 'acceptance_panel',
                   'acceptance', 'allowed_paths', 'revision', 'discipline', 'workspace_isolation', 'request'}
STEP_FIELDS = {'id', 'description', 'depends_on', 'verify', 'verify_timeout', 'risk', 'needs_approval',
               'commands', 'acceptance_refs', 'watch', 'retry', 'effects', 'legacy_passes',
               'test_first', 'test_first_exempt', 'manual_only', 'validation'}
# A legacy contract becomes schema 2, where these names mean nothing.
SCHEMA_3_FIELDS = {'acceptance_panel', 'acceptance', 'allowed_paths', 'revision', 'discipline', 'workspace_isolation', 'request',
                   'acceptance_refs', 'watch', 'retry', 'effects', 'test_first', 'test_first_exempt', 'manual_only', 'validation'}


def read_draft(path):
    """Read a contract someone wrote; a repeated field would silently replace the first, such as a risk."""
    import json
    from collections import Counter

    def fields(pairs):
        repeated = sorted(name for name, count in Counter(name for name, _ in pairs).items() if count > 1)
        if repeated:
            raise ValueError('contract repeats a field in one object: ' + ', '.join(repeated)[:200])
        return dict(pairs)
    return json.loads(Path(path).read_text(encoding='utf-8-sig'), object_pairs_hook=fields)


def require_known_names(contract):
    """Refuse misspelled fields in new drafts; frozen contracts are not rechecked."""
    def unknown(values, allowed):
        return sorted(key for key in values if key not in allowed and not key.startswith('_'))
    names = unknown(contract, CONTRACT_FIELDS)
    for step in contract['steps']:
        if 'validation' in step and contract['schema_version'] != 3:
            raise ValueError('validation requires schema 3')
        names.extend(step['id'] + '.' + key for key in unknown(step, STEP_FIELDS))
    if names:
        nested = [name for name in ('sources', 'background', 'readings') if name in names]
        raise ValueError('unknown contract fields: ' + ', '.join(names) + '; check spelling or prefix comments with _'
                         + (''.join('; ' + name + ' belongs inside request' for name in nested)))


def validate_known_fields(contract, workspace=None):
    """What only a new draft must meet. Paths belong to workspace, or to the current directory."""
    require_known_names(contract)
    if any('validation' in step for step in contract['steps']):
        from .validation_policy import validate_exact_inputs
        validate_exact_inputs(contract, workspace)
    if 'request' in contract:
        if contract['schema_version'] != 3:
            raise ValueError('request requires schema 3')
        from .request_text import validate_draft
        validate_draft(contract, Path(workspace or Path.cwd()).resolve())
    from .discipline import validate_draft_fields
    validate_draft_fields(contract, workspace)


def relative_path(value, allow_workspace_root=False):
    if (not isinstance(value, str) or not value.strip() or '\x00' in value
            or '\\' in value or Path(value).is_absolute()
            or '..' in value.split('/')
            or (not Path(value).parts and not allow_workspace_root)):
        raise ValueError('artifact paths must be nonempty workspace-relative paths without parent traversal')
    return value


def text_list(value, label, paths=False):
    if (not isinstance(value, list) or len(value) > 256
            or not all(isinstance(v, str) and v.strip() and '\x00' not in v for v in value)
            or len(value) != len(set(value))):
        raise ValueError('invalid ' + label + ': a list of nonblank strings, each entry once')
    if paths:
        for value in value:relative_path(value)


def validate_advanced(contract):
    from .approvals import valid_digest
    from .quality import evidence_kinds
    if contract['schema_version'] != 3:return
    def artifact_paths(value, label):
        try:
            text_list(value, label, paths=True)
        except ValueError as error:
            if 'allowed_paths' in contract:
                raise ValueError('escapes allowed_paths or invalid ' + label + ': ' + str(error)) from error
            raise
    acceptance = contract.get('acceptance')
    if not isinstance(acceptance, list) or not 0 < len(acceptance) <= 128:
        raise ValueError('schema 3 requires 1..128 acceptance items')
    ids = []
    for item in acceptance:
        if (not isinstance(item, dict) or not {'id','description'}<=set(item) or set(item)-{'id','description','evidence_kinds','quotes'}
                or not all(isinstance(item.get(k), str) and item[k].strip() for k in ('id','description'))):
            raise ValueError('invalid acceptance item')
        evidence_kinds(item.get('evidence_kinds',[]))
        ids.append(item['id'])
    if len(ids) != len(set(ids)):raise ValueError('duplicate acceptance ID')
    if 'request' in contract or any('quotes' in item for item in acceptance):
        from .request_text import validate_structure
        validate_structure(contract)
    mapped = set()
    for step in contract['steps']:
        if 'validation' in step:
            from .validation_policy import validate_policy
            validate_policy(step)
        refs = step.get('acceptance_refs', [])
        text_list(refs, 'acceptance_refs')
        if set(refs) - set(ids):raise ValueError('unknown acceptance reference')
        mapped.update(refs)
        artifact_paths(step.get('watch', []), 'watch')
        effects = step.get('effects')
        keys = {'reads', 'writes', 'network', 'external_actions', 'reversible'}
        optional = {'uncommitted'} if contract.get('discipline') == 'strict' else set()
        if not isinstance(effects, dict) or set(effects) - optional != keys:
            raise ValueError('schema 3 requires explicit reads/writes/network/external_actions/reversible effects')
        for name in ('reads', 'writes'):artifact_paths(effects[name], name)
        text_list(effects['external_actions'], 'external_actions')
        if effects['network'] not in ('none', 'self_hosted', 'external'):
            raise ValueError('step ' + str(step['id']) + ': network must be one of none, self_hosted, external; got '
                             + repr(effects['network']))
        if type(effects['reversible']) is not bool:
            raise ValueError('step ' + str(step['id']) + ': reversible must be true or false')
        if step.get('retry', 'inspect') not in ('safe', 'inspect'):raise ValueError('retry must be safe or inspect')
        if step.get('retry') == 'safe' and (effects['network'] != 'none' or effects['external_actions'] or not effects['reversible']):
            raise ValueError('safe retry cannot declare network, external actions, or irreversible effects')
    if set(ids) - mapped:raise ValueError('every acceptance item must map to at least one step')
    validate_allowed_paths(contract)
    if 'revision' in contract:
        revision = contract['revision']
        if (not isinstance(revision, dict) or type(revision.get('number')) is not int or revision['number'] < 1
                or not valid_digest(revision.get('parent_contract_hash'))
                or not valid_digest(revision.get('parent_checkpoint_hash'))
                or not isinstance(revision.get('reason'), str) or not revision['reason'].strip()
                or not isinstance(revision.get('parent_mission'), str)
                or not Path(revision['parent_mission']).is_absolute()
                or not isinstance(revision.get('timestamp'), str) or not isinstance(revision.get('changes'), list)):
            raise ValueError('invalid revision lineage')


def validate_allowed_paths(contract, workspace=None):
    """Contain declared schema-3 artifacts; this does not sandbox commands."""
    if contract.get('schema_version') != 3 or 'allowed_paths' not in contract:
        return
    prefixes = contract['allowed_paths']
    text_list(prefixes, 'allowed_paths')
    if not prefixes:
        raise ValueError('allowed_paths must be a nonempty list')
    for prefix in prefixes:
        if prefix != '.':
            try:
                relative_path(prefix, allow_workspace_root=True)
            except ValueError as error:
                raise ValueError('invalid allowed_paths: ' + str(error)) from error
    paths = []
    for step in contract['steps']:
        paths.extend(step.get('watch', []))
        for name in ('reads', 'writes'):
            paths.extend(step['effects'][name])
        for check in step['verify']:
            if isinstance(check, list) and check[0] in ('file', 'not_file', 'grep', 'not_grep'):
                paths.append(check[-1])
    def resolved_path(path):
        try:
            try:
                return path.resolve(strict=True)
            except (FileNotFoundError, NotADirectoryError):
                return path.resolve()
        except (OSError, RuntimeError) as error:
            raise ValueError('escapes allowed_paths or cannot resolve artifact path') from error
    root = resolved_path(Path(workspace)) if workspace is not None else None
    allowed = [Path(prefix) for prefix in prefixes]
    resolved_prefixes = ([resolved_path(root / prefix) for prefix in allowed]
                         if root is not None and paths else [])
    outside = []
    for path in paths:
        try:
            relative_path(path, allow_workspace_root=True)
        except ValueError as error:
            raise ValueError('escapes allowed_paths: ' + repr(path) + '; ' + str(error)) from error
        candidate = Path(path)
        if not any(candidate.is_relative_to(prefix) for prefix in allowed):
            outside.append(repr(path))
            continue
        if root is not None:
            resolved = resolved_path(root / candidate)
            if (not resolved.is_relative_to(root)
                    or not any(prefix.is_relative_to(root) and resolved.is_relative_to(prefix)
                               for prefix in resolved_prefixes)):
                raise ValueError('escapes allowed_paths after workspace resolution: ' + repr(path))
    if outside:
        raise ValueError('escapes allowed_paths: ' + ', '.join(dict.fromkeys(outside)) + '; it holds for reads, watched files and file '
                         'checks too, so add them to it, or use ["."] unless the user limits where you may work')
