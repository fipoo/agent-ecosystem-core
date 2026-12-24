"""Read-only inventory of model values exposed by supported native clients."""

import ipaddress
import errno
import json
import os
import queue
import re
import signal
import shutil
import subprocess
import tempfile
import threading
import time
import tomllib
from pathlib import Path
from urllib.parse import urlsplit
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener


_CLIENTS = {
    'codex': {
        'label': 'Codex',
        'executable': 'codex',
        'surfaces': ('Codex CLI', 'Codex for VS Code'),
        'vscode_status': 'SHARED_CLIENT_CONFIG; IDE_SESSION_NOT_INSPECTED',
        'catalog_status': 'NATIVE_MODEL_LIST',
        'default_behavior': 'Native subagents inherit the parent model unless Codex configuration or spawn options set an override.',
        'note': 'Queries the installed Codex app-server model/list catalog and lists local worker settings. A catalog entry does not prove account entitlement or subagent compatibility.',
    },
    'claude': {
        'label': 'Claude Code',
        'executable': 'claude',
        'surfaces': ('Claude Code CLI', 'Claude Code for VS Code'),
        'vscode_status': 'CAPABILITY_GATED; IDE_SESSION_NOT_INSPECTED',
        'catalog_status': 'CONFIG_ONLY',
        'default_behavior': 'Native subagents inherit the parent model unless a subagent definition or CLAUDE_CODE_SUBAGENT_MODEL overrides it.',
        'note': 'Lists local agent/settings values. Anthropic model catalogs require provider authentication and are not queried; managed, project, and session settings may override these values.',
    },
}

_MAX_CONFIG_BYTES = 1024 * 1024
_MAX_PROFILE_FILES = 256
_MAX_LOCAL_RESPONSE_BYTES = 1024 * 1024
_LOCAL_PROVIDER_IDS = {'ollama', 'lmstudio'}


def _display_path(path):
    path = str(path)
    home = str(Path.home())
    if path == home:
        return '~'
    if path.startswith(home + os.sep):
        path = '~' + path[len(home):]
    return ' '.join(path.split())


def _safe_file(root, path):
    root = Path(root).expanduser().resolve()
    path = Path(path).expanduser()
    resolved = path.resolve(strict=False)
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError('path resolves outside the selected client configuration root') from exc
    return resolved


def _read_small_text(root, path, issues, limit=_MAX_CONFIG_BYTES):
    try:
        resolved = _safe_file(root, path)
        if not resolved.exists():
            return None
        if not resolved.is_file():
            issues.append({'path': _display_path(resolved), 'reason': 'not a regular file'})
            return None
        with resolved.open('rb') as stream:
            content = stream.read(limit + 1)
        if len(content) > limit:
            issues.append({'path': _display_path(resolved), 'reason': f'exceeds the {limit}-byte read limit'})
            return None
        return content.decode('utf-8')
    except (OSError, UnicodeError, ValueError) as exc:
        issues.append({'path': _display_path(path), 'reason': str(exc)})
        return None


def _model_name(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value or len(value) > 256 or any(ord(char) < 32 for char in value):
        return None
    return value


def _endpoint_details(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 2048:
        return None, None
    try:
        parsed = urlsplit(value.strip())
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        return None, None
    if not host:
        return None, None
    local = host.casefold() == 'localhost' or host.casefold().endswith('.localhost')
    try:
        local = local or ipaddress.ip_address(host.split('%', 1)[0]).is_loopback
    except ValueError:
        pass
    shown_host = f'[{host}]' if ':' in host and not host.startswith('[') else host
    endpoint = f'{parsed.scheme or "http"}://{shown_host}'
    if port:
        endpoint += f':{port}'
    return local, endpoint


def _is_local_provider(provider):
    normalized = str(provider or '').strip().casefold().replace('-', '').replace('_', '')
    return normalized in _LOCAL_PROVIDER_IDS


def _add_local_provider(signals, provider, endpoint, source, selection='configured'):
    provider_id = str(provider or '').strip()
    if not provider_id:
        return
    is_local, safe_endpoint = _endpoint_details(endpoint)
    known_local = _is_local_provider(provider_id)
    if is_local is True or (known_local and endpoint is None):
        item = {
            'provider': provider_id,
            'endpoint': safe_endpoint,
            'selection': selection,
            'source': source,
            'runtime_status': 'NOT_PROBED',
        }
        if item not in signals:
            signals.append(item)


def _local_llm_report(signals):
    if any(item['selection'] == 'default_provider' for item in signals):
        status = 'CONFIGURED_DEFAULT'
    elif signals:
        status = 'CONFIGURED_OPTION'
    else:
        status = 'NOT_DETECTED_FROM_CONFIG'
    return {
        'status': status,
        'providers': signals,
        'runtime_status': 'NOT_PROBED',
        'note': 'Detection uses client settings and the current process environment; it does not confirm that a local server is running or a model is loaded.',
    }


def _read_loopback_json(port, path, timeout=0.3):
    """Read a bounded JSON response from a known localhost model endpoint."""
    url = f'http://127.0.0.1:{port}{path}'
    opener = build_opener(ProxyHandler({}))
    request = Request(url, headers={'Accept': 'application/json'})
    with opener.open(request, timeout=timeout) as response:
        content = response.read(_MAX_LOCAL_RESPONSE_BYTES + 1)
    if len(content) > _MAX_LOCAL_RESPONSE_BYTES:
        raise ValueError('local model catalog response exceeded the read limit')
    payload = json.loads(content.decode('utf-8'))
    if not isinstance(payload, dict):
        raise ValueError('local model catalog response was not an object')
    return payload


def _local_probe_status(exc):
    reason = exc.reason if isinstance(exc, URLError) else exc
    code = getattr(reason, 'errno', None)
    if isinstance(reason, PermissionError) or code in {errno.EPERM, errno.EACCES}:
        return 'PROBE_BLOCKED'
    if isinstance(reason, TimeoutError):
        return 'NO_RESPONSE'
    if isinstance(reason, ConnectionRefusedError):
        return 'NOT_RESPONDING'
    return 'PROBE_FAILED'


def _probe_local_model_servers():
    """Detect common local runtimes using read-only, loopback-only requests."""
    results = []

    ollama = {'provider': 'Ollama', 'endpoint': 'http://127.0.0.1:11434',
              'status': 'NOT_RUNNING', 'available_models': [], 'loaded_models': []}
    try:
        payload = _read_loopback_json(11434, '/api/tags')
        models = payload.get('models', [])
        if not isinstance(models, list):
            raise ValueError('Ollama returned an invalid model list')
        ollama['status'] = 'RUNNING'
        ollama['available_models'] = sorted({
            name for item in models if isinstance(item, dict)
            for name in [item.get('name') or item.get('model')]
            if isinstance(name, str) and name.strip()
        }, key=str.casefold)
        try:
            running = _read_loopback_json(11434, '/api/ps')
            running_models = running.get('models', [])
            if isinstance(running_models, list):
                ollama['loaded_models'] = sorted({
                    name for item in running_models if isinstance(item, dict)
                    for name in [item.get('name') or item.get('model')]
                    if isinstance(name, str) and name.strip()
                }, key=str.casefold)
        except (HTTPError, URLError, OSError, ValueError, UnicodeError, json.JSONDecodeError) as exc:
            if isinstance(exc, (URLError, OSError)):
                ollama['loaded_status'] = _local_probe_status(exc)
    except HTTPError as exc:
        if exc.code in {401, 403}:
            ollama['status'] = 'AUTH_REQUIRED'
        else:
            ollama['status'] = 'UNRECOGNIZED_RESPONSE'
    except (URLError, OSError, TimeoutError) as exc:
        ollama['status'] = _local_probe_status(exc)
    except (ValueError, UnicodeError, json.JSONDecodeError):
        ollama['status'] = 'UNRECOGNIZED_RESPONSE'
    results.append(ollama)

    lmstudio = {'provider': 'LM Studio', 'endpoint': 'http://127.0.0.1:1234',
                'status': 'NOT_RUNNING', 'available_models': [], 'loaded_models': []}
    payload = None
    try:
        payload = _read_loopback_json(1234, '/api/v1/models')
    except HTTPError as exc:
        if exc.code in {401, 403}:
            lmstudio['status'] = 'AUTH_REQUIRED'
    except (URLError, OSError, TimeoutError) as exc:
        lmstudio['status'] = _local_probe_status(exc)
    except (ValueError, UnicodeError, json.JSONDecodeError):
        lmstudio['status'] = 'UNRECOGNIZED_RESPONSE'
    if payload is None and lmstudio['status'] in {'NOT_RUNNING', 'NOT_RESPONDING', 'NO_RESPONSE'}:
        try:
            payload = _read_loopback_json(1234, '/v1/models')
        except HTTPError as exc:
            if exc.code in {401, 403}:
                lmstudio['status'] = 'AUTH_REQUIRED'
            else:
                lmstudio['status'] = 'UNRECOGNIZED_RESPONSE'
        except (URLError, OSError, TimeoutError) as exc:
            lmstudio['status'] = _local_probe_status(exc)
        except (ValueError, UnicodeError, json.JSONDecodeError):
            lmstudio['status'] = 'UNRECOGNIZED_RESPONSE'
    if payload is not None:
        lmstudio['status'] = 'RUNNING'
        models = payload.get('models', payload.get('data', []))
        if isinstance(models, list):
            for item in models:
                if not isinstance(item, dict) or item.get('type') == 'embedding':
                    continue
                name = item.get('key') or item.get('id') or item.get('model')
                if isinstance(name, str) and name.strip():
                    lmstudio['available_models'].append(name.strip())
                instances = item.get('loaded_instances', [])
                if isinstance(instances, list) and instances and isinstance(name, str):
                    lmstudio['loaded_models'].append(name.strip())
        lmstudio['available_models'] = sorted(set(lmstudio['available_models']), key=str.casefold)
        lmstudio['loaded_models'] = sorted(set(lmstudio['loaded_models']), key=str.casefold)
    results.append(lmstudio)
    return {
        'status': ('DETECTED' if any(item['status'] in {'RUNNING', 'AUTH_REQUIRED'} for item in results)
                   else 'PROBE_BLOCKED' if any(item['status'] == 'PROBE_BLOCKED' for item in results)
                   else 'UNKNOWN' if any(item['status'] in {'PROBE_FAILED', 'UNRECOGNIZED_RESPONSE'}
                                         for item in results)
                   else 'NOT_DETECTED'),
        'scope': 'read-only checks of Ollama and LM Studio on 127.0.0.1; no remote hosts or credentials',
        'servers': results,
    }


def _codex_model_catalog(executable, codex_home, provider=None, timeout=4.0):
    """Ask the installed Codex app-server for its native model-picker catalog."""
    if not executable:
        return {'status': 'CLI_NOT_INSTALLED', 'source': 'Codex app-server model/list', 'models': []}
    messages = queue.Queue()
    process = None
    reader = None
    stderr_reader = None
    log_dir = None
    stderr_lines = []
    stderr_size = [0]

    def read_messages(stream):
        try:
            for line in stream:
                try:
                    messages.put(json.loads(line))
                except (json.JSONDecodeError, UnicodeError):
                    messages.put({'_invalid_message': True})
        finally:
            messages.put(None)

    def send(message):
        process.stdin.write(json.dumps(message, separators=(',', ':')) + '\n')
        process.stdin.flush()

    def read_stderr(stream):
        for line in stream:
            if stderr_size[0] < 4096:
                remaining = 4096 - stderr_size[0]
                fragment = line[:remaining]
                stderr_lines.append(fragment)
                stderr_size[0] += len(fragment)

    def unavailable(detail):
        return {
            'status': 'UNAVAILABLE',
            'source': 'Codex app-server model/list',
            'models': [],
            'detail': detail,
        }

    def response(request_id, seconds):
        deadline = time.monotonic() + seconds
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('Codex app-server response timed out')
            try:
                message = messages.get(timeout=remaining)
            except queue.Empty as exc:
                raise TimeoutError('Codex app-server response timed out') from exc
            if message is None:
                raise RuntimeError('Codex app-server exited before returning the catalog')
            if isinstance(message, dict) and message.get('id') == request_id:
                return message

    try:
        child_env = dict(os.environ)
        child_env['CODEX_HOME'] = str(Path(codex_home).expanduser())
        log_dir = tempfile.TemporaryDirectory(prefix='aec-subagent-model-list-')
        process_args = [executable, 'app-server', '--listen', 'stdio://', '--log-dir', log_dir.name]
        process_options = {'start_new_session': True} if os.name != 'nt' else {
            'creationflags': getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
        }
        process = subprocess.Popen(
            process_args,
            cwd=str(Path.home()), env=child_env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding='utf-8', bufsize=1, **process_options,
        )
        reader = threading.Thread(target=read_messages, args=(process.stdout,), daemon=True)
        stderr_reader = threading.Thread(target=read_stderr, args=(process.stderr,), daemon=True)
        reader.start()
        stderr_reader.start()
        send({
            'method': 'initialize', 'id': 0,
            'params': {'clientInfo': {'name': 'aec', 'title': 'AEC model inventory', 'version': '1'}},
        })
        initialized = response(0, timeout)
        if initialized.get('error') or not isinstance(initialized.get('result'), dict):
            return unavailable('Codex app-server did not complete initialization.')
        send({'method': 'initialized', 'params': {}})
        params = {'limit': 100, 'includeHidden': False}
        if provider and provider != 'openai':
            params['modelProvider'] = provider
        send({'method': 'model/list', 'id': 1, 'params': params})
        first = response(1, timeout)
        if first.get('error'):
            return unavailable('Codex app-server rejected the model-list request.')
        result = first.get('result')
        if not isinstance(result, dict):
            return {'status': 'INVALID_RESPONSE', 'source': 'Codex app-server model/list', 'models': [],
                    'detail': 'Codex app-server returned an unexpected response.'}
        models = result.get('data', [])
        if not isinstance(models, list):
            return {'status': 'INVALID_RESPONSE', 'source': 'Codex app-server model/list', 'models': [],
                    'detail': 'Codex app-server returned an unexpected model list.'}
        models = [item for item in models if isinstance(item, dict)]
        cursor = result.get('nextCursor')
        page = 0
        while isinstance(cursor, str) and cursor and page < 8:
            page += 1
            params = {'limit': 100, 'includeHidden': False, 'cursor': cursor}
            if provider and provider != 'openai':
                params['modelProvider'] = provider
            request_id = page + 1
            send({'method': 'model/list', 'id': request_id, 'params': params})
            page_response = response(request_id, timeout)
            page_result = page_response.get('result')
            if page_response.get('error') or not isinstance(page_result, dict):
                break
            page_models = page_result.get('data', [])
            if isinstance(page_models, list):
                models.extend(item for item in page_models if isinstance(item, dict))
            cursor = page_result.get('nextCursor')
        normalized = []
        seen = set()
        for item in models:
            model_id = item.get('model') or item.get('id')
            if not isinstance(model_id, str) or not model_id.strip() or model_id in seen:
                continue
            seen.add(model_id)
            normalized.append({
                'id': model_id,
                'display_name': item.get('displayName') or model_id,
                'hidden': bool(item.get('hidden', False)),
                'is_default': bool(item.get('isDefault', False)),
                'supported_reasoning_efforts': [
                    effort.get('reasoningEffort') for effort in item.get('supportedReasoningEfforts', [])
                    if isinstance(effort, dict) and isinstance(effort.get('reasoningEffort'), str)
                ],
            })
        return {
            'status': 'OK', 'source': 'Codex app-server model/list',
            'provider': provider or 'default', 'models': normalized,
        }
    except (OSError, RuntimeError, TimeoutError, ValueError, BrokenPipeError) as exc:
        if isinstance(exc, TimeoutError):
            detail = 'Codex app-server did not respond before the timeout.'
        else:
            if process is not None and process.poll() is not None:
                try:
                    process.wait(timeout=0.2)
                except subprocess.TimeoutExpired:
                    pass
            if stderr_reader is not None:
                stderr_reader.join(timeout=0.2)
            diagnostic = ''.join(stderr_lines).casefold()
            if 'user namespaces' in diagnostic or 'bubblewrap' in diagnostic:
                detail = 'This Linux environment blocks the Codex sandbox from creating user namespaces.'
            elif 'read-only file system' in diagnostic:
                detail = 'Codex app-server could not write its required local runtime state.'
            elif process is not None and process.poll() is not None:
                detail = 'Codex app-server exited before returning its model list.'
            else:
                detail = 'Codex app-server could not return its model list.'
        return unavailable(detail)
    finally:
        if process is not None:
            try:
                if process.stdin and not process.stdin.closed:
                    process.stdin.close()
            except OSError:
                pass
            if process.poll() is None:
                try:
                    if os.name != 'nt':
                        os.killpg(process.pid, signal.SIGTERM)
                    else:
                        process.terminate()
                except OSError:
                    process.terminate()
                try:
                    process.wait(timeout=0.8)
                except subprocess.TimeoutExpired:
                    try:
                        if os.name != 'nt':
                            os.killpg(process.pid, signal.SIGKILL)
                        else:
                            process.kill()
                    except OSError:
                        process.kill()
                    process.wait(timeout=0.8)
            if process.stdout:
                process.stdout.close()
            if process.stderr:
                process.stderr.close()
        if reader is not None:
            reader.join(timeout=0.8)
        if stderr_reader is not None:
            stderr_reader.join(timeout=0.8)
        if log_dir is not None:
            log_dir.cleanup()


def _add_entry(entries, model, kind, source, role=None, label=None):
    model = _model_name(model)
    if model is None:
        return
    entry = {'model': model, 'kind': kind, 'source': source}
    entry['account_availability'] = 'NOT_VERIFIED'
    if role:
        entry['role'] = ' '.join(str(role).split())[:160]
    if isinstance(label, str) and label.strip():
        entry['label'] = ' '.join(label.split())[:160]
    if entry not in entries:
        entries.append(entry)


def _load_toml(root, path, issues):
    content = _read_small_text(root, path, issues)
    if content is None:
        return None
    try:
        return tomllib.loads(content)
    except tomllib.TOMLDecodeError as exc:
        issues.append({'path': _display_path(path), 'reason': f'invalid TOML: {exc}'})
        return None


def _codex_catalog(root, config, config_path, entries, issues):
    value = config.get('model_catalog_json')
    if not isinstance(value, str) or not value.strip():
        return
    catalog_path = Path(value.strip()).expanduser()
    if not catalog_path.is_absolute():
        catalog_path = Path(config_path).parent / catalog_path
    catalog_root = Path(root).expanduser().resolve()
    try:
        _safe_file(catalog_root, catalog_path)
    except ValueError:
        catalog_root = Path.home().expanduser().resolve()
        try:
            _safe_file(catalog_root, catalog_path)
        except ValueError as exc:
            issues.append({'path': _display_path(catalog_path), 'reason': str(exc)})
            return
    content = _read_small_text(catalog_root, catalog_path, issues)
    if content is None:
        return
    try:
        catalog = json.loads(content)
    except json.JSONDecodeError as exc:
        issues.append({'path': _display_path(catalog_path), 'reason': f'invalid model catalog JSON: {exc}'})
        return
    models = catalog.get('models') if isinstance(catalog, dict) else None
    if not isinstance(models, list):
        issues.append({'path': _display_path(catalog_path), 'reason': 'model catalog has no models array'})
        return
    source = _display_path(catalog_path)
    for index, model in enumerate(models):
        if not isinstance(model, dict):
            continue
        _add_entry(entries, model.get('slug') or model.get('id') or model.get('model'),
                   'client_catalog', source + f'#models[{index}]',
                   label=model.get('display_name') or model.get('displayName'))


def _profile_files(root, directory, suffix, issues):
    root = Path(root).expanduser().resolve()
    directory = Path(directory)
    try:
        resolved_dir = _safe_file(root, directory)
        if not resolved_dir.exists():
            return []
        if not resolved_dir.is_dir():
            issues.append({'path': _display_path(resolved_dir), 'reason': 'agent profile path is not a directory'})
            return []
        files = []
        capped = False
        for item in resolved_dir.iterdir():
            if item.name.endswith(suffix):
                if len(files) == _MAX_PROFILE_FILES:
                    capped = True
                    break
                files.append(item)
        if capped:
            issues.append({'path': _display_path(resolved_dir), 'reason': f'profile scan capped at {_MAX_PROFILE_FILES} files'})
        return sorted(files, key=lambda item: item.name.casefold())
    except (OSError, ValueError) as exc:
        issues.append({'path': _display_path(directory), 'reason': str(exc)})
        return []


def _codex_inventory(home, issues):
    home = Path(home).expanduser().resolve()
    entries = []
    local_providers = []
    config_path = home / 'config.toml'
    config = _load_toml(home, config_path, issues) if config_path.exists() else {}
    if not isinstance(config, dict):
        config = {}

    source = _display_path(config_path)
    _add_entry(entries, config.get('model'), 'parent_session_default', source + '#model')
    _codex_catalog(home, config, config_path, entries, issues)
    active_provider = _model_name(config.get('model_provider')) or 'openai'
    providers = config.get('model_providers', {})
    if isinstance(providers, dict):
        for provider, definition in providers.items():
            if isinstance(definition, dict):
                _add_local_provider(
                    local_providers, provider, definition.get('base_url'),
                    source + f'#model_providers.{provider}',
                    'default_provider' if provider == active_provider else 'configured_option')
    elif 'model_providers' in config:
        issues.append({'path': source, 'reason': 'model_providers is not a table'})
    if _is_local_provider(active_provider) and not (
            isinstance(providers, dict) and active_provider in providers):
        _add_local_provider(local_providers, active_provider, None,
                            source + '#model_provider', 'default_provider')
    oss_provider = config.get('oss_provider')
    if isinstance(oss_provider, str):
        _add_local_provider(local_providers, oss_provider, None,
                            source + '#oss_provider', 'oss_option')

    inline_profiles = config.get('profiles', {})
    if isinstance(inline_profiles, dict):
        for profile_name, profile_config in inline_profiles.items():
            if not isinstance(profile_config, dict):
                continue
            profile_source = source + f'#profiles.{profile_name}'
            _add_entry(entries, profile_config.get('model'), 'profile_model',
                       profile_source + '.model', role=str(profile_name))
            profile_agents = profile_config.get('agents', {})
            if isinstance(profile_agents, dict):
                _add_entry(entries, profile_agents.get('default_subagent_model'),
                           'profile_subagent_default',
                           profile_source + '.agents.default_subagent_model',
                           role=str(profile_name))
                for role, definition in profile_agents.items():
                    if isinstance(definition, dict):
                        _add_entry(entries, definition.get('model'), 'profile_agent_override',
                                   profile_source + f'.agents.{role}.model',
                                   role=f'{profile_name}/{role}')
            _codex_catalog(home, profile_config, config_path, entries, issues)
            profile_provider = _model_name(profile_config.get('model_provider')) or 'openai'
            profile_providers = profile_config.get('model_providers', {})
            if isinstance(profile_providers, dict):
                for provider, definition in profile_providers.items():
                    if isinstance(definition, dict):
                        _add_local_provider(local_providers, provider, definition.get('base_url'),
                                            profile_source + f'.model_providers.{provider}',
                                            'configured_profile')
            if _is_local_provider(profile_provider) and not (
                    isinstance(profile_providers, dict) and profile_provider in profile_providers):
                _add_local_provider(local_providers, profile_provider, None,
                                    profile_source + '.model_provider', 'configured_profile')

    for profile_file in _profile_files(home, home, '.config.toml', issues):
        profile = _load_toml(home, profile_file, issues)
        if not isinstance(profile, dict):
            continue
        profile_name = profile_file.name.removesuffix('.config.toml')
        profile_source = _display_path(profile_file)
        _add_entry(entries, profile.get('model'), 'profile_model',
                   profile_source + '#model', role=profile_name)
        profile_agents = profile.get('agents', {})
        if isinstance(profile_agents, dict):
            _add_entry(entries, profile_agents.get('default_subagent_model'),
                       'profile_subagent_default',
                       profile_source + '#agents.default_subagent_model', role=profile_name)
            for role, definition in profile_agents.items():
                if isinstance(definition, dict):
                    _add_entry(entries, definition.get('model'), 'profile_agent_override',
                               profile_source + f'#agents.{role}.model', role=str(role))
        _codex_catalog(home, profile, profile_file, entries, issues)
        profile_provider = _model_name(profile.get('model_provider')) or 'openai'
        profile_providers = profile.get('model_providers', {})
        if isinstance(profile_providers, dict):
            for provider, definition in profile_providers.items():
                if isinstance(definition, dict):
                    _add_local_provider(local_providers, provider, definition.get('base_url'),
                                        profile_source + f'#model_providers.{provider}',
                                        'configured_profile')
        if _is_local_provider(profile_provider) and not (
                isinstance(profile_providers, dict) and profile_provider in profile_providers):
            _add_local_provider(local_providers, profile_provider, None,
                                profile_source + '#model_provider', 'configured_profile')

    agents = config.get('agents', {})
    if isinstance(agents, dict):
        _add_entry(entries, agents.get('default_subagent_model'), 'subagent_default',
                   source + '#agents.default_subagent_model')
        for role, definition in agents.items():
            if not isinstance(definition, dict):
                continue
            _add_entry(entries, definition.get('model'), 'custom_agent',
                       source + f'#agents.{role}.model', role=str(role))
            config_file = definition.get('config_file')
            if isinstance(config_file, str) and config_file.strip():
                candidate = Path(config_file.strip()).expanduser()
                if not candidate.is_absolute():
                    candidate = config_path.parent / candidate
                layer = _load_toml(home, candidate, issues)
                if isinstance(layer, dict):
                    layer_source = _display_path(candidate)
                    layer_provider = _model_name(layer.get('model_provider')) or 'openai'
                    layer_providers = layer.get('model_providers', {})
                    if isinstance(layer_providers, dict):
                        for provider, layer_definition in layer_providers.items():
                            if isinstance(layer_definition, dict):
                                _add_local_provider(
                                    local_providers, provider, layer_definition.get('base_url'),
                                    layer_source + f'#model_providers.{provider}',
                                    'agent_config_layer')
                    if _is_local_provider(layer_provider) and not (
                            isinstance(layer_providers, dict) and layer_provider in layer_providers):
                        _add_local_provider(local_providers, layer_provider, None,
                                            layer_source + '#model_provider', 'agent_config_layer')
                    _add_entry(entries, layer.get('model'), 'agent_config_layer',
                               layer_source + '#model', role=str(role))
                    layer_agents = layer.get('agents')
                    if isinstance(layer_agents, dict):
                        _add_entry(entries, layer_agents.get('default_subagent_model'),
                                   'agent_config_layer_default',
                                   layer_source + '#agents.default_subagent_model', role=str(role))
    elif agents is not None:
        issues.append({'path': _display_path(config_path), 'reason': 'agents setting is not a table'})

    for profile in _profile_files(home, home / 'agents', '.toml', issues):
        parsed = _load_toml(home, profile, issues)
        if isinstance(parsed, dict):
            _add_entry(entries, parsed.get('model'), 'custom_agent_profile',
                       _display_path(profile) + '#model', role=parsed.get('name') or profile.stem)

    return entries, _local_llm_report(local_providers)


def _frontmatter_model(root, path, issues):
    content = _read_small_text(root, path, issues, limit=8192)
    if content is None or not content.startswith('---'):
        return None
    lines = content.splitlines()
    if not lines or lines[0].strip() != '---':
        return None
    for line in lines[1:]:
        if line.strip() == '---':
            break
        match = re.match(r'^\s*model\s*:\s*(.*?)\s*$', line)
        if match:
            value = match.group(1).strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
                value = value[1:-1]
            return value
    return None


def _claude_inventory(home, environ, issues):
    home = Path(home).expanduser().resolve()
    entries = []
    settings_path = home / 'settings.json'
    raw_settings = _read_small_text(home, settings_path, issues)
    settings = {}
    if raw_settings is not None:
        try:
            settings = json.loads(raw_settings)
            if not isinstance(settings, dict):
                issues.append({'path': _display_path(settings_path), 'reason': 'settings root is not an object'})
                settings = {}
        except json.JSONDecodeError as exc:
            issues.append({'path': _display_path(settings_path), 'reason': f'invalid JSON: {exc}'})

    source = _display_path(settings_path)
    _add_entry(entries, settings.get('model'), 'parent_session_default', source + '#model')
    allowed = settings.get('availableModels', [])
    if isinstance(allowed, list):
        for index, model in enumerate(allowed):
            _add_entry(entries, model, 'allowlisted', source + f'#availableModels[{index}]')
    elif 'availableModels' in settings:
        issues.append({'path': _display_path(settings_path), 'reason': 'availableModels is not an array'})

    picker = settings.get('modelPicker')
    if isinstance(picker, dict):
        options = picker.get('options', [])
        if isinstance(options, list):
            for index, option in enumerate(options):
                if isinstance(option, dict):
                    _add_entry(entries, option.get('model'), 'picker_option',
                               source + f'#modelPicker.options[{index}]', label=option.get('label'))
        elif 'options' in picker:
            issues.append({'path': _display_path(settings_path), 'reason': 'modelPicker.options is not an array'})

    process_env = environ or {}
    settings_env = settings.get('env', {})
    if not isinstance(settings_env, dict):
        issues.append({'path': _display_path(settings_path), 'reason': 'env setting is not an object'})
        settings_env = {}
    for variable, kind in (
            ('ANTHROPIC_MODEL', 'parent_environment_override'),
            ('CLAUDE_CODE_SUBAGENT_MODEL', 'subagent_environment_default')):
        _add_entry(entries, settings_env.get(variable), kind,
                   source + f'#env.{variable}')
        _add_entry(entries, process_env.get(variable), kind,
                   'environment:' + variable)

    local_providers = []
    process_base_url = process_env.get('ANTHROPIC_BASE_URL')
    settings_base_url = settings_env.get('ANTHROPIC_BASE_URL')
    if process_base_url:
        _add_local_provider(local_providers, 'Anthropic-compatible endpoint',
                            process_base_url, 'environment:ANTHROPIC_BASE_URL',
                            'default_provider')
    elif settings_base_url:
        _add_local_provider(local_providers, 'Anthropic-compatible endpoint',
                            settings_base_url, source + '#env.ANTHROPIC_BASE_URL',
                            'default_provider')

    for profile in _profile_files(home, home / 'agents', '.md', issues):
        model = _frontmatter_model(home, profile, issues)
        if model:
            _add_entry(entries, model, 'custom_agent_profile',
                       _display_path(profile) + '#frontmatter.model', role=profile.stem)

    return entries, _local_llm_report(local_providers)


def list_subagent_models(client='all', codex_home=None, claude_config_dir=None,
                         environ=None, which=None):
    """Inventory client model choices and probe only known local model endpoints."""
    selected = ('codex', 'claude') if client == 'all' else (client,)
    if any(name not in _CLIENTS for name in selected):
        raise ValueError('client must be codex, claude, or all')
    environ = os.environ if environ is None else environ
    which = shutil.which if which is None else which
    roots = {
        'codex': codex_home or environ.get('CODEX_HOME') or Path.home() / '.codex',
        'claude': claude_config_dir or environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude',
    }
    clients = []
    all_issues = []
    for name in selected:
        spec = _CLIENTS[name]
        root = Path(roots[name]).expanduser().resolve()
        issues = []
        entries, local_llm = (_codex_inventory(root, issues) if name == 'codex'
                              else _claude_inventory(root, environ, issues))
        executable_path = which(spec['executable'])
        if name == 'codex':
            live_catalog = _codex_model_catalog(executable_path, root)
        else:
            live_catalog = {
                'status': 'CONFIG_ONLY',
                'source': 'Claude Code settings, allowlist, model picker, and agent definitions',
                'models': [],
                'note': 'Claude Code does not expose a shared account catalog API; configured choices are shown below.',
            }
        clients.append({
            'client': name,
            'label': spec['label'],
            'surfaces': list(spec['surfaces']),
            'runtime_status': 'INSTALLED' if executable_path else 'NOT_INSTALLED',
            'surface_status': {
                'cli': 'INSTALLED' if executable_path else 'NOT_INSTALLED',
                'vscode': spec['vscode_status'],
            },
            'configuration_root': _display_path(root),
            'catalog_status': spec['catalog_status'],
            'live_catalog': live_catalog,
            'account_availability': 'NOT_VERIFIED',
            'default_behavior': spec['default_behavior'],
            'local_llm': local_llm,
            'model_entries': sorted(entries, key=lambda item: (item['model'].casefold(), item['kind'], item['source'])),
            'note': spec['note'],
            'issues': issues,
        })
        all_issues.extend(issues)
    local_runtime = _probe_local_model_servers()
    catalog_unavailable = any(
        client['client'] == 'codex'
        and client['runtime_status'] == 'INSTALLED'
        and client['live_catalog']['status'] != 'OK'
        for client in clients
    )
    return {
        'status': 'PARTIAL' if all_issues or catalog_unavailable else 'OK',
        'scope': 'user-level client settings and agent profiles; Codex native model/list catalog when installed; read-only Ollama/LM Studio checks on 127.0.0.1',
        'account_availability': 'NOT_VERIFIED',
        'clients': clients,
        'local_runtime': local_runtime,
        'issues': all_issues,
    }


_KIND_LABELS = {
    'parent_session_default': 'parent default',
    'subagent_default': 'worker default',
    'custom_agent': 'agent override',
    'agent_config_layer': 'agent config',
    'agent_config_layer_default': 'agent worker default',
    'custom_agent_profile': 'agent profile',
    'allowlisted': 'allowlisted',
    'picker_option': 'model picker option',
    'subagent_environment_default': 'worker environment override',
    'parent_environment_override': 'parent environment override',
    'client_catalog': 'Codex catalog',
    'profile_model': 'profile model',
    'profile_subagent_default': 'profile worker default',
    'profile_agent_override': 'profile agent override',
}


def _friendly_source(source):
    if source.startswith('environment:'):
        return 'environment ' + source.partition(':')[2]
    path, separator, field = source.partition('#')
    filename = Path(path).name or path
    if separator:
        return f'{filename} → {field}'
    return filename


def render_subagent_model_inventory(report):
    installed = sum(client['runtime_status'] == 'INSTALLED' for client in report['clients'])
    lines = [
        'AEC subagent model check',
        f"Clients checked: {len(report['clients'])} ({installed} CLI installed)",
        'Account entitlement: not verified; Codex uses its native model catalog when available.',
    ]
    for client in report['clients']:
        cli = 'installed' if client['runtime_status'] == 'INSTALLED' else 'not installed'
        lines.extend([
            '',
            f"{client['label']} — CLI {cli}",
        ])
        catalog = client['live_catalog']
        if client['client'] == 'codex' and catalog['status'] == 'OK':
            lines.append(f"  Codex model picker: {len(catalog['models'])} choices ({catalog['provider']} provider)")
            lines.append('  Worker compatibility: the catalog has no separate subagent-capability flag.')
            for model in catalog['models']:
                label = model['display_name']
                suffix = ' · default' if model['is_default'] else ''
                efforts = model['supported_reasoning_efforts']
                if efforts:
                    suffix += ' · effort: ' + '/'.join(efforts)
                lines.append(f"  - {model['id']}" + (f" ({label})" if label != model['id'] else '') + suffix)
        elif client['client'] == 'codex':
            lines.append('  Codex model picker: live catalog unavailable; configured values below are a fallback.')
            if catalog.get('detail'):
                lines.append('  Reason: ' + catalog['detail'])
        elif client['client'] == 'claude':
            lines.append('  Claude model list: configured choices only; live account picker is not queried.')
        if client['model_entries']:
            grouped = {}
            for entry in client['model_entries']:
                item = grouped.setdefault(entry['model'], {'details': set(), 'sources': set()})
                detail = _KIND_LABELS.get(entry['kind'], entry['kind'].replace('_', ' '))
                if entry.get('role'):
                    detail += f" · {entry['role']}"
                if entry.get('label'):
                    detail += f" · {entry['label']}"
                item['details'].add(detail)
                item['sources'].add(_friendly_source(entry['source']))
            lines.append(f"  Model values found: {len(grouped)}")
            for model, item in sorted(grouped.items(), key=lambda pair: pair[0].casefold()):
                details = ', '.join(sorted(item['details']))
                lines.append(f'  - {model} ({details})')
                sources = sorted(item['sources'])
                lines.append('    Source: ' + '; '.join(sources[:3])
                             + (f'; +{len(sources) - 3} more' if len(sources) > 3 else ''))
        else:
            lines.append('  No model IDs found in the readable local settings.')
            lines.append('  A worker may still inherit the active parent session model.')
        local = client['local_llm']
        if local['providers']:
            local_status = ('configured as default'
                            if local['status'] == 'CONFIGURED_DEFAULT'
                            else 'configured as an option')
            lines.append('  Local LLM: ' + local_status)
            for provider in local['providers']:
                detail = provider['provider']
                if provider.get('endpoint'):
                    detail += f" at {provider['endpoint']}"
                if provider['selection'] != 'default_provider':
                    detail += ' (optional provider)'
                lines.append('  - ' + detail)
        else:
            lines.append('  Local provider settings: none found in readable settings/environment')
        lines.append('  VS Code session: not inspected')
        for issue in client['issues']:
            lines.append(f"  Read warning: {Path(issue['path']).name}: {issue['reason']}")
    runtime = report.get('local_runtime', {})
    if runtime:
        lines.extend(['', 'Local model servers (localhost only):'])
        for server in runtime.get('servers', []):
            status = server['status'].replace('_', ' ').lower()
            lines.append(f"  - {server['provider']}: {status} at {server['endpoint']}")
            if server.get('available_models'):
                lines.append('    Models: ' + ', '.join(server['available_models']))
            if server.get('loaded_models'):
                lines.append('    Loaded: ' + ', '.join(server['loaded_models']))
        if runtime.get('status') == 'NOT_DETECTED':
            lines.append('  No Ollama or LM Studio server answered on its default local port.')
        elif runtime.get('status') == 'PROBE_BLOCKED':
            lines.append('  The environment blocked localhost checks; server status is unknown.')
        elif runtime.get('status') == 'UNKNOWN':
            lines.append('  A local endpoint responded unexpectedly; use --json for probe details.')
    if report['issues']:
        lines.extend(['', 'Some settings could not be read; use --json for paths and details.'])
    lines.extend([
        '',
        'Configured names and client catalogs do not guarantee account entitlement.',
        'Codex choices come from its native picker catalog; Claude choices come from local settings.',
        'Local server checks use read-only requests to localhost; they do not configure a client or prove subagent compatibility.',
        'Use --json for machine-readable details.',
    ])
    return '\n'.join(lines)
