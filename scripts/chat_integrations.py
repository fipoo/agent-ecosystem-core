"""Reversible, user-level hook registration for Codex and Claude Code."""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

try:
    from .file_locks import file_lock as _file_lock
except ImportError:  # AEC's single-file launcher adds scripts/ to sys.path.
    from file_locks import file_lock as _file_lock


_EVENTS = ("PreCompact", "SessionEnd", "UserPromptSubmit", "SessionStart", "PostToolUse")


@contextmanager
def client_hooks_lock(root: Path):
    """Serialize AEC updates to Codex and Claude hook configuration files."""
    root = Path(root).expanduser()
    with _file_lock(root / "client-hooks.lock"):
        yield


@contextmanager
def import_worker_lock(root: Path, *, blocking: bool = True):
    """Serialize local transcript workers across concurrent AEC invocations."""
    with _file_lock(Path(root).expanduser() / "import-worker.lock", blocking=blocking) as acquired:
        yield acquired


@dataclass(frozen=True)
class IntegrationResult:
    client: str
    status: str
    path: Path
    changed: bool
    message: str = ""


def hook_command(client: str, python_executable: Path, aec_script: Path, *, windows: bool | None = None) -> str:
    if client not in {"codex", "claude"}:
        raise ValueError("client must be codex or claude")
    args = [str(python_executable), str(aec_script), "memory", "hook", client]
    if windows is None:
        windows = os.name == "nt"
    return subprocess.list2cmdline(args) if windows else shlex.join(args)


def skill_route_hook_command(client: str, python_executable: Path, aec_script: Path,
                             *, windows: bool | None = None) -> str:
    if client not in {"codex", "claude"}:
        raise ValueError("client must be codex or claude")
    args = [str(python_executable), str(aec_script), "skill", "route-hook", client]
    if windows is None:
        windows = os.name == "nt"
    return subprocess.list2cmdline(args) if windows else shlex.join(args)


def token_usage_hook_command(python_executable: Path, aec_script: Path,
                             *, windows: bool | None = None) -> str:
    args = [str(python_executable), str(aec_script), "usage", "hook", "codex"]
    if windows is None:
        windows = os.name == "nt"
    return subprocess.list2cmdline(args) if windows else shlex.join(args)


def workspace_write_hook_command(client: str, python_executable: Path, aec_script: Path,
                                 *, windows: bool | None = None) -> str:
    if client not in {"codex", "claude"}:
        raise ValueError("client must be codex or claude")
    args = [str(python_executable), str(aec_script), "workspace", "write", "hook", client]
    if windows is None:
        windows = os.name == "nt"
    return subprocess.list2cmdline(args) if windows else shlex.join(args)


def _config_path(client: str, home: Path) -> Path:
    if client == "codex":
        base = Path(os.environ.get("CODEX_HOME", str(home / ".codex"))).expanduser()
        return base / "hooks.json"
    if client == "claude":
        base = Path(os.environ.get("CLAUDE_CONFIG_DIR", str(home / ".claude"))).expanduser()
        return base / "settings.json"
    raise ValueError("client must be codex or claude")


def _load(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"refusing malformed client config: {path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"refusing client config that is not an object: {path}")
    hooks = value.get("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError(f"refusing malformed hooks section: {path}")
    for event, entries in hooks.items():
        if not isinstance(entries, list):
            raise ValueError(f"refusing malformed hook event {event}: {path}")
    return value


def _commands(config: dict):
    hooks = config.get("hooks", {})
    for event, entries in hooks.items():
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            for child in entry.get("hooks", []):
                if isinstance(child, dict) and (isinstance(child.get("command"), str) or isinstance(child.get("args"), list)):
                    yield event, entry, child


def _is_owned(command: str | dict, client: str, aec_root: Path, *, windows: bool | None = None) -> bool:
    if windows is None:
        windows = os.name == "nt"
    if isinstance(command, dict):
        if client == "claude" and isinstance(command.get("args"), list):
            args = command["args"]
            executable = command.get("command")
            if (not isinstance(executable, str) or len(args) != 4 or
                    not all(isinstance(arg, str) for arg in args) or
                    args[1:] != ["memory", "hook", "claude"] or
                    not Path(executable).name.lower().startswith(("python", "pypy"))):
                return False
            try:
                expected_script = (Path(aec_root).resolve() / "scripts" / "aec").resolve()
                return Path(args[0]).expanduser().resolve() == expected_script
            except OSError:
                return False
        if client == "codex" and windows and isinstance(command.get("commandWindows"), str):
            command = command["commandWindows"]
        else:
            command = command.get("command")
    if not isinstance(command, str):
        return False
    try:
        tokens = shlex.split(command, posix=not windows)
    except ValueError:
        return False
    if windows:
        tokens = [token[1:-1] if len(token) >= 2 and token[0] == token[-1] == '"' else token
                  for token in tokens]
    if len(tokens) != 5 or tokens[2:] != ["memory", "hook", client]:
        return False
    try:
        command_script = Path(tokens[1]).expanduser().resolve()
        expected_script = (Path(aec_root).resolve() / "scripts" / "aec").resolve()
    except OSError:
        return False
    return command_script == expected_script


def _is_skill_route_owned(command: str | dict, client: str, aec_root: Path,
                          *, windows: bool | None = None) -> bool:
    if windows is None:
        windows = os.name == "nt"
    if isinstance(command, dict):
        if client == "claude" and isinstance(command.get("args"), list):
            args = command["args"]
            executable = command.get("command")
            if (not isinstance(executable, str) or len(args) != 4 or
                    not all(isinstance(arg, str) for arg in args) or
                    args[1:] != ["skill", "route-hook", "claude"] or
                    not Path(executable).name.lower().startswith(("python", "pypy"))):
                return False
            try:
                expected_script = (Path(aec_root).resolve() / "scripts" / "aec").resolve()
                return Path(args[0]).expanduser().resolve() == expected_script
            except OSError:
                return False
        if client == "codex" and windows and isinstance(command.get("commandWindows"), str):
            command = command["commandWindows"]
        else:
            command = command.get("command")
    if not isinstance(command, str):
        return False
    try:
        tokens = shlex.split(command, posix=not windows)
    except ValueError:
        return False
    if windows:
        tokens = [token[1:-1] if len(token) >= 2 and token[0] == token[-1] == '"' else token
                  for token in tokens]
    if len(tokens) != 5 or tokens[2:] != ["skill", "route-hook", client]:
        return False
    try:
        command_script = Path(tokens[1]).expanduser().resolve()
        expected_script = (Path(aec_root).resolve() / "scripts" / "aec").resolve()
    except OSError:
        return False
    return command_script == expected_script


def _is_token_usage_owned(command: str | dict, aec_root: Path, *, windows: bool | None = None) -> bool:
    if windows is None:
        windows = os.name == "nt"
    if isinstance(command, dict):
        if windows and isinstance(command.get("commandWindows"), str):
            command = command["commandWindows"]
        else:
            command = command.get("command")
    if not isinstance(command, str):
        return False
    try:
        tokens = shlex.split(command, posix=not windows)
    except ValueError:
        return False
    if windows:
        tokens = [token[1:-1] if len(token) >= 2 and token[0] == token[-1] == '"' else token
                  for token in tokens]
    if len(tokens) != 5 or tokens[2:] != ["usage", "hook", "codex"]:
        return False
    try:
        command_script = Path(tokens[1]).expanduser().resolve()
        expected_script = (Path(aec_root).resolve() / "scripts" / "aec").resolve()
    except OSError:
        return False
    return command_script == expected_script


def _is_workspace_write_owned(command: str | dict, client: str, aec_root: Path,
                              *, windows: bool | None = None) -> bool:
    if client not in {"codex", "claude"}:
        return False
    if windows is None:
        windows = os.name == "nt"
    if isinstance(command, dict):
        if client == "claude" and isinstance(command.get("args"), list):
            args = command["args"]
            executable = command.get("command")
            if (not isinstance(executable, str) or len(args) != 5
                    or not all(isinstance(arg, str) for arg in args)
                    or args[1:] != ["workspace", "write", "hook", "claude"]
                    or not Path(executable).name.lower().startswith(("python", "pypy"))):
                return False
            try:
                expected_script = (Path(aec_root).resolve() / "scripts" / "aec").resolve()
                return Path(args[0]).expanduser().resolve() == expected_script
            except OSError:
                return False
        if client == "codex" and windows and isinstance(command.get("commandWindows"), str):
            command = command["commandWindows"]
        else:
            command = command.get("command")
    if not isinstance(command, str):
        return False
    try:
        tokens = shlex.split(command, posix=not windows)
    except ValueError:
        return False
    if windows:
        tokens = [token[1:-1] if len(token) >= 2 and token[0] == token[-1] == '"' else token
                  for token in tokens]
    if len(tokens) != 6 or tokens[2:] != ["workspace", "write", "hook", client]:
        return False
    try:
        command_script = Path(tokens[1]).expanduser().resolve()
        expected_script = (Path(aec_root).resolve() / "scripts" / "aec").resolve()
    except OSError:
        return False
    return command_script == expected_script


def _backup(path: Path) -> None:
    if not path.exists():
        return
    backup = path.with_name(path.name + ".aec-backup-" + time.strftime("%Y%m%d-%H%M%S") + f"-{time.time_ns() % 1_000_000:06d}")
    shutil.copy2(path, backup)


def _write(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o600
    fd, temp_name = tempfile.mkstemp(prefix=".aec-hooks-", dir=path.parent)
    try:
        os.chmod(temp_name, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def _owned_entry(event: str, client: str, command: str, *, command_windows: str | None = None,
                 args: list[str] | None = None, matcher: str = "", async_hook: bool = False) -> dict:
    inner = {"type": "command", "command": command,
             "timeout": 3 if client == "codex" and event == "SessionEnd" else 5}
    if async_hook:
        inner["async"] = True
    if client == "codex":
        if event in {"UserPromptSubmit", "SessionStart"}:
            inner["additionalContextLimit"] = 2500
        if command_windows is not None:
            inner["commandWindows"] = command_windows
    elif args is not None:
        inner["args"] = args
    return {"matcher": matcher, "hooks": [inner]}


def _remove_owned(config: dict, client: str, aec_root: Path) -> bool:
    hooks = config.setdefault("hooks", {})
    changed = False
    for event in list(hooks):
        kept = []
        for entry in hooks[event]:
            commands = [child for child in entry.get("hooks", []) if isinstance(child, dict)] if isinstance(entry, dict) else []
            if commands and all(_is_owned(command, client, aec_root) for command in commands):
                changed = True
                continue
            if isinstance(entry, dict) and isinstance(entry.get("hooks"), list):
                inner = [child for child in entry["hooks"] if not (isinstance(child, dict) and _is_owned(child, client, aec_root))]
                if len(inner) != len(entry["hooks"]):
                    entry = dict(entry, hooks=inner)
                    changed = True
                    if not inner:
                        continue
            kept.append(entry)
        if kept:
            hooks[event] = kept
        else:
            hooks.pop(event, None)
    if not hooks:
        config.pop("hooks", None)
    return changed


def install_client_hooks(client: str, home: Path, aec_root: Path, dry_run: bool = False) -> IntegrationResult:
    if client not in {"codex", "claude"}:
        raise ValueError("client must be codex or claude")
    path = _config_path(client, Path(home))
    config = _load(path)
    _remove_owned(config, client, aec_root)
    executable = Path(sys.executable)
    script = Path(aec_root) / "scripts" / "aec"
    command = hook_command(client, executable, script, windows=False)
    command_windows = hook_command(client, executable, script, windows=True) if client == "codex" else None
    claude_args = [str(script), "memory", "hook", client] if client == "claude" else None
    hooks = config.setdefault("hooks", {})
    for event in _EVENTS:
        base_command = str(executable) if client == "claude" else command
        if event == "SessionStart":
            entries = [
                _owned_entry(event, client, base_command, command_windows=command_windows,
                             args=claude_args,
                             matcher="^compact$" if client == "codex" else "compact"),
                _owned_entry(event, client, base_command, command_windows=command_windows,
                             args=claude_args, matcher="^(startup|resume|clear|fork)$",
                             async_hook=True),
            ]
        elif event == "PostToolUse":
            entries = [_owned_entry(event, client, base_command, command_windows=command_windows,
                                    args=claude_args, matcher="^Bash$" if client == "codex" else "Bash",
                                    async_hook=True)]
        else:
            entries = [_owned_entry(event, client, base_command,
                                    command_windows=command_windows, args=claude_args)]
        hooks.setdefault(event, []).extend(entries)
    if dry_run:
        return IntegrationResult(client, "DRY_RUN", path, False)
    # Recompute against original config to avoid making a backup for idempotent setup.
    original = _load(path)
    desired = json.dumps(config, sort_keys=True, ensure_ascii=False)
    if json.dumps(original, sort_keys=True, ensure_ascii=False) == desired:
        return IntegrationResult(client, "UNCHANGED", path, False)
    _backup(path)
    _write(path, config)
    return IntegrationResult(client, "INSTALLED", path, True)


def remove_client_hooks(client: str, home: Path, aec_root: Path, dry_run: bool = False) -> IntegrationResult:
    path = _config_path(client, Path(home))
    config = _load(path)
    changed = _remove_owned(config, client, aec_root)
    if dry_run or not changed:
        return IntegrationResult(client, "DRY_RUN" if dry_run else "UNCHANGED", path, False)
    _backup(path)
    _write(path, config)
    return IntegrationResult(client, "REMOVED", path, True)


def _remove_skill_route_owned(config: dict, client: str, aec_root: Path) -> bool:
    hooks = config.setdefault("hooks", {})
    changed = False
    for event in list(hooks):
        kept = []
        for entry in hooks[event]:
            children = entry.get("hooks", []) if isinstance(entry, dict) else []
            kept_children = [child for child in children if not (
                isinstance(child, dict) and _is_skill_route_owned(child, client, aec_root)
            )]
            if len(kept_children) != len(children):
                changed = True
                if kept_children:
                    entry = dict(entry, hooks=kept_children)
                else:
                    continue
            kept.append(entry)
        if kept:
            hooks[event] = kept
        else:
            hooks.pop(event, None)
    if not hooks:
        config.pop("hooks", None)
    return changed


def _skill_route_entry(client: str, python_executable: Path, aec_script: Path) -> dict:
    command = skill_route_hook_command(client, python_executable, aec_script, windows=False)
    args = [str(aec_script), "skill", "route-hook", client] if client == "claude" else None
    command_windows = (skill_route_hook_command(client, python_executable, aec_script, windows=True)
                       if client == "codex" else None)
    hook = {"type": "command", "command": str(python_executable) if client == "claude" else command,
            "timeout": 3}
    if client == "claude":
        hook["args"] = args
    else:
        hook["commandWindows"] = command_windows
        hook["additionalContextLimit"] = 1200
    return {"matcher": "", "hooks": [hook]}


def install_skill_route_hook(client: str, home: Path, aec_root: Path,
                             dry_run: bool = False) -> IntegrationResult:
    if client not in {"codex", "claude"}:
        raise ValueError("client must be codex or claude")
    path = _config_path(client, Path(home))
    config = _load(path)
    _remove_skill_route_owned(config, client, aec_root)
    config.setdefault("hooks", {}).setdefault("UserPromptSubmit", []).append(
        _skill_route_entry(client, Path(sys.executable), Path(aec_root) / "scripts" / "aec")
    )
    if dry_run:
        return IntegrationResult(client, "DRY_RUN", path, False)
    original = _load(path)
    if json.dumps(original, sort_keys=True, ensure_ascii=False) == json.dumps(config, sort_keys=True, ensure_ascii=False):
        return IntegrationResult(client, "UNCHANGED", path, False)
    _backup(path)
    _write(path, config)
    return IntegrationResult(client, "INSTALLED", path, True)


def remove_skill_route_hook(client: str, home: Path, aec_root: Path,
                            dry_run: bool = False) -> IntegrationResult:
    if client not in {"codex", "claude"}:
        raise ValueError("client must be codex or claude")
    path = _config_path(client, Path(home))
    config = _load(path)
    changed = _remove_skill_route_owned(config, client, aec_root)
    if dry_run or not changed:
        return IntegrationResult(client, "DRY_RUN" if dry_run else "UNCHANGED", path, False)
    _backup(path)
    _write(path, config)
    return IntegrationResult(client, "REMOVED", path, True)


_WORKSPACE_WRITE_MATCHER = r"^mcp__aec_workspace__(write_probe|write_file)$"
_WORKSPACE_WRITE_EVENTS = {
    "codex": ("PreToolUse", "PermissionRequest"),
    "claude": ("PreToolUse",),
}


def _remove_workspace_write_owned(config: dict, client: str, aec_root: Path) -> bool:
    hooks = config.setdefault("hooks", {})
    changed = False
    for event in _WORKSPACE_WRITE_EVENTS[client]:
        entries = hooks.get(event, [])
        kept = []
        for entry in entries:
            if not isinstance(entry, dict) or entry.get("matcher") != _WORKSPACE_WRITE_MATCHER:
                kept.append(entry)
                continue
            children = entry.get("hooks", [])
            if not isinstance(children, list):
                kept.append(entry)
                continue
            remaining = [child for child in children if not (
                isinstance(child, dict) and _is_workspace_write_owned(child, client, aec_root)
            )]
            if len(remaining) == len(children):
                kept.append(entry)
                continue
            changed = True
            if remaining:
                kept.append(dict(entry, hooks=remaining))
        if kept:
            hooks[event] = kept
        else:
            hooks.pop(event, None)
    if not hooks:
        config.pop("hooks", None)
    return changed


def _workspace_write_hook_entry(client: str, event: str, python_executable: Path,
                                aec_script: Path) -> dict:
    hook: dict = {"type": "command", "timeout": 5}
    if client == "codex":
        hook["command"] = workspace_write_hook_command(client, python_executable, aec_script, windows=False)
        hook["commandWindows"] = workspace_write_hook_command(client, python_executable, aec_script, windows=True)
        hook["statusMessage"] = "Checking AEC workspace write scope"
    else:
        hook["command"] = str(python_executable)
        hook["args"] = [str(aec_script), "workspace", "write", "hook", client]
        hook["statusMessage"] = "Checking AEC workspace write approval"
    return {"matcher": _WORKSPACE_WRITE_MATCHER, "hooks": [hook]}


def install_workspace_write_hooks(client: str, home: Path, aec_root: Path,
                                  dry_run: bool = False) -> IntegrationResult:
    if client not in _WORKSPACE_WRITE_EVENTS:
        raise ValueError("client must be codex or claude")
    path = _config_path(client, Path(home))
    config = _load(path)
    _remove_workspace_write_owned(config, client, aec_root)
    script = Path(aec_root) / "scripts" / "aec"
    hooks = config.setdefault("hooks", {})
    for event in _WORKSPACE_WRITE_EVENTS[client]:
        hooks.setdefault(event, []).append(
            _workspace_write_hook_entry(client, event, Path(sys.executable), script)
        )
    if dry_run:
        return IntegrationResult(client, "DRY_RUN", path, False)
    original = _load(path)
    if json.dumps(original, sort_keys=True, ensure_ascii=False) == json.dumps(config, sort_keys=True, ensure_ascii=False):
        return IntegrationResult(client, "UNCHANGED", path, False)
    _backup(path)
    _write(path, config)
    return IntegrationResult(client, "INSTALLED", path, True)


def remove_workspace_write_hooks(client: str, home: Path, aec_root: Path,
                                 dry_run: bool = False) -> IntegrationResult:
    if client not in _WORKSPACE_WRITE_EVENTS:
        raise ValueError("client must be codex or claude")
    path = _config_path(client, Path(home))
    config = _load(path)
    changed = _remove_workspace_write_owned(config, client, aec_root)
    if dry_run or not changed:
        return IntegrationResult(client, "DRY_RUN" if dry_run else "UNCHANGED", path, False)
    _backup(path)
    _write(path, config)
    return IntegrationResult(client, "REMOVED", path, True)


def workspace_write_hooks_configured(client: str, home: Path, aec_root: Path) -> tuple[bool, Path]:
    if client not in _WORKSPACE_WRITE_EVENTS:
        raise ValueError("client must be codex or claude")
    path = _config_path(client, Path(home))
    config = _load(path)
    by_event = {event: False for event in _WORKSPACE_WRITE_EVENTS[client]}
    for event, entry, child in _commands(config):
        if (event in by_event and isinstance(entry, dict)
                and entry.get("matcher") == _WORKSPACE_WRITE_MATCHER
                and _is_workspace_write_owned(child, client, aec_root)):
            by_event[event] = True
    return all(by_event.values()), path


def skill_route_hook_configured(client: str, home: Path, aec_root: Path) -> tuple[bool, Path]:
    path = _config_path(client, Path(home))
    config = _load(path)
    configured = any(_is_skill_route_owned(child, client, aec_root)
                     for _, _, child in _commands(config))
    return configured, path


def _remove_token_usage_owned(config: dict, aec_root: Path) -> bool:
    hooks = config.setdefault("hooks", {})
    changed = False
    entries = hooks.get("Stop", [])
    kept = []
    for entry in entries:
        commands = [child for child in entry.get("hooks", []) if isinstance(child, dict)] if isinstance(entry, dict) else []
        if commands and all(_is_token_usage_owned(command, aec_root) for command in commands):
            changed = True
            continue
        if isinstance(entry, dict) and isinstance(entry.get("hooks"), list):
            inner = [child for child in entry["hooks"]
                     if not (isinstance(child, dict) and _is_token_usage_owned(child, aec_root))]
            if len(inner) != len(entry["hooks"]):
                entry = dict(entry, hooks=inner)
                changed = True
                if not inner:
                    continue
        kept.append(entry)
    if kept:
        hooks["Stop"] = kept
    else:
        hooks.pop("Stop", None)
    if not hooks:
        config.pop("hooks", None)
    return changed


def install_token_usage_hook(home: Path, aec_root: Path, dry_run: bool = False) -> IntegrationResult:
    path = _config_path("codex", Path(home))
    config = _load(path)
    _remove_token_usage_owned(config, aec_root)
    command = token_usage_hook_command(Path(sys.executable), Path(aec_root) / "scripts" / "aec", windows=False)
    command_windows = token_usage_hook_command(Path(sys.executable), Path(aec_root) / "scripts" / "aec", windows=True)
    config.setdefault("hooks", {}).setdefault("Stop", []).append({
        "matcher": "",
        "hooks": [{"type": "command", "command": command,
                   "commandWindows": command_windows, "timeout": 3}],
    })
    if dry_run:
        return IntegrationResult("codex", "DRY_RUN", path, False)
    original = _load(path)
    if json.dumps(original, sort_keys=True, ensure_ascii=False) == json.dumps(config, sort_keys=True, ensure_ascii=False):
        return IntegrationResult("codex", "UNCHANGED", path, False)
    _backup(path)
    _write(path, config)
    return IntegrationResult("codex", "INSTALLED", path, True)


def remove_token_usage_hook(home: Path, aec_root: Path, dry_run: bool = False) -> IntegrationResult:
    path = _config_path("codex", Path(home))
    config = _load(path)
    changed = _remove_token_usage_owned(config, aec_root)
    if dry_run or not changed:
        return IntegrationResult("codex", "DRY_RUN" if dry_run else "UNCHANGED", path, False)
    _backup(path)
    _write(path, config)
    return IntegrationResult("codex", "REMOVED", path, True)


def token_usage_hook_configured(home: Path, aec_root: Path) -> tuple[bool, Path]:
    path = _config_path("codex", Path(home))
    config = _load(path)
    configured = any(event == "Stop" and _is_token_usage_owned(child, aec_root)
                     for event, _, child in _commands(config))
    return configured, path


def client_hooks_configured(client: str, home: Path, aec_root: Path) -> tuple[bool, Path]:
    path = _config_path(client, Path(home))
    config = _load(path)
    return any(_is_owned(command, client, aec_root) for _, _, command in _commands(config)), path
