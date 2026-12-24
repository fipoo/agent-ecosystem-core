"""Install AEC worker roles and optional per-profile model selections."""
from pathlib import Path
import json
import re
import tomllib


_CLIENTS = {
    'codex': {
        'relative_root': 'codex_home',
        'template': 'adapters/codex/agents/aec-worker.toml',
        'filename': 'aec-worker.toml',
        'blocks': (('# AEC MANAGED BEGIN', '# AEC MANAGED END'),),
    },
    'claude': {
        'relative_root': 'claude_config_dir',
        'template': 'adapters/claude/agents/aec-worker.md',
        'filename': 'aec-worker.md',
        'blocks': (
            ('# AEC MANAGED FRONTMATTER BEGIN', '# AEC MANAGED FRONTMATTER END'),
            ('<!-- AEC MANAGED INSTRUCTIONS BEGIN -->', '<!-- AEC MANAGED INSTRUCTIONS END -->'),
        ),
    },
}

_KEEP_MODEL = object()


def _block(text, start, end):
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError('missing or duplicated AEC agent profile markers')
    start_index = text.index(start)
    end_index = text.index(end)
    if end_index < start_index:
        raise ValueError('AEC agent profile markers are out of order')
    return start_index, end_index + len(end)


def _replace_managed_blocks(current, template, blocks):
    updated = current
    for start, end in blocks:
        current_start, current_end = _block(updated, start, end)
        template_start, template_end = _block(template, start, end)
        updated = updated[:current_start] + template[template_start:template_end] + updated[current_end:]
    return updated


def _validate_profile(client, text):
    spec = _CLIENTS[client]
    for start, end in spec['blocks']:
        _block(text, start, end)
    if client == 'codex':
        parsed = tomllib.loads(text)
        return (all(isinstance(parsed.get(key), str) and parsed[key].strip()
                    for key in ('name', 'description', 'developer_instructions'))
                and ('model' not in parsed or
                     (isinstance(parsed['model'], str) and parsed['model'].strip())))
    if not text.startswith('---\n'):
        return False
    parts = text.split('---', 2)
    return len(parts) == 3 and 'name: aec-worker' in parts[1]


def _managed_model(client, text):
    """Return a model only when it is inside AEC's managed profile block."""
    start, end = _CLIENTS[client]['blocks'][0]
    first, last = _block(text, start, end)
    block = text[first:last]
    if client == 'codex':
        parsed = tomllib.loads(block)
        value = parsed.get('model')
        return value if isinstance(value, str) and value.strip() else None
    match = re.search(r'^model:\s*(.+?)\s*$', block, re.MULTILINE)
    if not match:
        return None
    value = match.group(1).strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        value = value[1:-1]
    return value if value else None


def _profile_model(client, text):
    if client == 'codex':
        value = tomllib.loads(text).get('model')
    else:
        frontmatter = text[:text.find('\n---', 4)]
        match = re.search(r'^model:\s*(.+?)\s*$', frontmatter, re.MULTILINE)
        value = None
        if match:
            value = match.group(1).strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
                value = value[1:-1]
    if isinstance(value, str) and value.strip():
        return value, ('AEC_MANAGED' if _managed_model(client, text) == value else 'USER_PROFILE')
    return None, 'INHERIT'


def _strip_external_model(client, text):
    """Move a simple existing worker model override into AEC's managed selection."""
    managed_start, managed_end = _CLIENTS[client]['blocks'][0]
    managed_first, managed_last = _block(text, managed_start, managed_end)
    lines = text.splitlines(keepends=True)
    offset = 0
    changed = False
    in_toml_table = False
    for index, line in enumerate(lines):
        line_start = offset
        offset += len(line)
        if managed_first <= line_start < managed_last:
            continue
        if client == 'codex':
            if line.lstrip().startswith('['):
                in_toml_table = True
            is_model = not in_toml_table and re.match(r'^model\s*=', line) is not None
        else:
            frontmatter_end = text.find('\n---', 4)
            is_model = (frontmatter_end >= 0 and line_start < frontmatter_end
                        and re.match(r'^model\s*:', line) is not None)
        if not is_model:
            continue
        if changed:
            raise ValueError('multiple unmanaged model fields are present; preserving the profile')
        if '#' in line or '//' in line or not line.endswith('\n'):
            raise ValueError('unmanaged model field has formatting AEC cannot preserve safely')
        candidate = line.strip()
        try:
            if client == 'codex':
                parsed = tomllib.loads(candidate)
                value = parsed.get('model')
            else:
                value = candidate.partition(':')[2].strip().strip('"\'')
        except tomllib.TOMLDecodeError as exc:
            raise ValueError('unmanaged model field has unsupported formatting') from exc
        if not isinstance(value, str) or not value.strip():
            raise ValueError('unmanaged model field is not a non-empty string')
        lines[index] = ''
        changed = True
    return ''.join(lines), changed


def _render_model(template, client, model):
    if model is None:
        return template
    model = str(model).strip()
    if not model or len(model) > 256 or any(ord(char) < 32 for char in model):
        raise ValueError('model must be a non-empty printable model identifier of at most 256 characters')
    if client == 'codex':
        anchor = 'description = "Scoped worker that returns evidence and proposals to the AEC coordinator."\n'
        if template.count(anchor) != 1:
            raise ValueError('AEC Codex worker profile template has no unique model insertion point')
        return template.replace(anchor, anchor + 'model = ' + json.dumps(model) + '\n', 1)
    marker = '# AEC MANAGED FRONTMATTER END'
    if template.count(marker) != 1:
        raise ValueError('AEC Claude worker profile template has no unique model insertion point')
    return template.replace(marker, 'model: ' + json.dumps(model) + '\n' + marker, 1)


def _safe_target(config_root, filename):
    root = Path(config_root).expanduser().resolve()
    agents_dir = root / 'agents'
    if agents_dir.is_symlink():
        resolved_agents = agents_dir.resolve()
        try:
            resolved_agents.relative_to(root)
        except ValueError as exc:
            raise ValueError('agent profile directory symlink escapes the selected client root') from exc
    elif agents_dir.exists() and not agents_dir.is_dir():
        raise ValueError('agent profile path exists and is not a directory')
    target = agents_dir / filename
    if target.is_symlink():
        raise ValueError('agent profile target is a symlink; preserving it')
    try:
        target.resolve(strict=False).relative_to(root)
    except ValueError as exc:
        raise ValueError('agent profile target escapes the selected client root') from exc
    return root, agents_dir, target


def _selected_clients(client):
    if client == 'all':
        return ('codex', 'claude')
    if client not in _CLIENTS:
        raise ValueError('client must be codex, claude, or all')
    return (client,)


def _profile_context(root, client, config_roots):
    spec = _CLIENTS[client]
    config_root = config_roots[spec['relative_root']]
    if config_root is None:
        raise ValueError(f'{spec["relative_root"]} is required for {client}')
    resolved_root, agents_dir, target = _safe_target(config_root, spec['filename'])
    template_path = Path(root) / spec['template']
    if template_path.is_symlink() or not template_path.is_file():
        raise ValueError(f'AEC {client} worker profile template is unavailable')
    template = template_path.read_text(encoding='utf-8')
    if not _validate_profile(client, template):
        raise ValueError(f'AEC {client} worker profile template is invalid')
    return spec, resolved_root, agents_dir, target, template


def _overall(action, rows, dry_run):
    statuses = [row['status'] for row in rows]
    conflict = any(status in {'CONFLICT', 'BLOCKED', 'ERROR'} for status in statuses)
    if conflict:
        safe = any(status in {'INSTALLED', 'UPDATED', 'UNCHANGED', 'REMOVED', 'ABSENT'} for status in statuses)
        return 'PARTIAL' if safe else 'BLOCKED'
    if action == 'status':
        if all(status == 'CONFIGURED' for status in statuses):
            return 'CONFIGURED'
        if all(status == 'NOT_CONFIGURED' for status in statuses):
            return 'NOT_CONFIGURED'
        return 'PARTIAL'
    if dry_run:
        return 'DRY_RUN'
    if action == 'setup':
        return 'CONFIGURED'
    if any(status == 'REMOVED' for status in statuses):
        return 'REMOVED'
    return 'UNCHANGED'


def run_agent_profile_action(action, client, root, codex_home, claude_config_dir,
                             dry_run=False, backup=None, atomic_write=None,
                             selected_model=_KEEP_MODEL):
    """Inspect, install, or remove AEC roles; an explicit model pins that worker."""
    if action not in {'status', 'setup', 'remove'}:
        raise ValueError('action must be status, setup, or remove')
    selected = _selected_clients(client)
    roots = {'codex_home': codex_home, 'claude_config_dir': claude_config_dir}
    contexts = {}
    rows = []
    for name in selected:
        try:
            spec, resolved_root, agents_dir, target, base_template = _profile_context(root, name, roots)
            current = target.read_text(encoding='utf-8') if target.exists() else None
            model = (_managed_model(name, current)
                     if selected_model is _KEEP_MODEL and current is not None
                     else None if selected_model is _KEEP_MODEL else selected_model)
            template = _render_model(base_template, name, model)
            contexts[name] = (spec, resolved_root, agents_dir, target, template, base_template)
            path = str(target)
            if not target.exists():
                if action == 'status':
                    status = 'NOT_CONFIGURED'
                elif action == 'remove':
                    status = 'ABSENT'
                else:
                    status = 'WOULD_INSTALL' if dry_run else 'READY'
                rows.append({'client': name, 'status': status, 'path': path})
                continue
            try:
                valid = _validate_profile(name, current)
            except ValueError:
                valid = False
            if not valid:
                rows.append({'client': name, 'status': 'CONFLICT', 'path': path,
                             'reason': 'existing file is not a valid AEC-managed worker profile'})
                continue
            if action == 'status':
                current_model, model_source = _profile_model(name, current)
                rows.append({'client': name, 'status': 'CONFIGURED', 'path': path,
                             'selected_model': current_model, 'model_source': model_source})
            elif action == 'setup':
                update_source = current
                if selected_model is not _KEEP_MODEL:
                    update_source, _ = _strip_external_model(name, current)
                updated = _replace_managed_blocks(update_source, template, spec['blocks'])
                if not _validate_profile(name, updated):
                    raise ValueError('updated worker profile is invalid')
                status = 'UNCHANGED' if updated == current else ('WOULD_UPDATE' if dry_run else 'READY')
                effective_model, model_source = _profile_model(name, updated)
                rows.append({'client': name, 'status': status, 'path': path,
                             'selected_model': effective_model, 'model_source': model_source})
            else:
                normalized = _replace_managed_blocks(current, base_template, spec['blocks'])
                if normalized.rstrip() == base_template.rstrip():
                    rows.append({'client': name,
                                 'status': 'WOULD_REMOVE' if dry_run else 'READY_REMOVE',
                                 'path': path})
                else:
                    rows.append({'client': name, 'status': 'CONFLICT', 'path': path,
                                 'reason': 'profile has user changes outside the AEC template; preserving it'})
        except (OSError, UnicodeError, ValueError) as exc:
            rows.append({'client': name, 'status': 'BLOCKED', 'error': str(exc)})

    # Removal is all-or-nothing at preflight, so a conflict never removes only one client profile.
    if action == 'remove' and any(row['status'] in {'CONFLICT', 'BLOCKED'} for row in rows):
        return {'status': _overall(action, rows, dry_run), 'clients': rows}
    if action == 'status':
        return {'status': _overall(action, rows, dry_run), 'clients': rows}
    if dry_run:
        return {'status': _overall(action, rows, dry_run), 'clients': rows}
    if backup is None or atomic_write is None:
        raise ValueError('setup and remove require AEC backup and atomic-write handlers')

    changed = [row for row in rows if row['status'] in {'READY', 'READY_REMOVE'}]
    for row in changed:
        name = row['client']
        _, _, agents_dir, target, template, _ = contexts[name]
        try:
            backup([target], 'native-agent-profile-'+name)
            if action == 'setup':
                existed = target.exists()
                current = target.read_text(encoding='utf-8') if existed else template
                original = current
                if existed and selected_model is not _KEEP_MODEL:
                    current, _ = _strip_external_model(name, current)
                updated = _replace_managed_blocks(current, template, _CLIENTS[name]['blocks']) if existed else template
                agents_dir.mkdir(parents=True, exist_ok=True)
                atomic_write(target, updated)
                row['status'] = 'UNCHANGED' if existed and original == updated else ('UPDATED' if existed else 'INSTALLED')
            else:
                target.unlink()
                row['status'] = 'REMOVED'
        except (OSError, UnicodeError, ValueError) as exc:
            row['status'] = 'ERROR'
            row['error'] = str(exc)
    return {'status': _overall(action, rows, dry_run), 'clients': rows}
