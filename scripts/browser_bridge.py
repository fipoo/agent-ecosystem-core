"""Optional, local Chrome DevTools MCP bridge for AEC clients."""

from __future__ import annotations

import json
import ntpath
import os
import platform
import re
import shutil
import subprocess
import time
import tomllib
from pathlib import Path

try:
    from .file_locks import file_lock
    from .paths import resolve_default_state_home, resolve_codex_home
except ImportError:  # The portable AEC launcher adds scripts/ directly to sys.path.
    from file_locks import file_lock
    from paths import resolve_default_state_home, resolve_codex_home


SERVER_NAME = "aec-browser"
MCP_PACKAGE = "chrome-devtools-mcp@1.16.0"
DEFAULT_IDLE_TIMEOUT = "10m"
_TIMEOUT_PATTERN = re.compile(r"^([1-9][0-9]*)(s|m|h)$")
_NODE_VERSION_PATTERN = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")


def _profile_path(home: Path, environ: dict[str, str], system: str) -> Path:
    override = environ.get("AEC_BROWSER_PROFILE")
    if override:
        supplied = Path(override).expanduser()
        if not supplied.is_absolute():
            raise ValueError("AEC_BROWSER_PROFILE must be an absolute path")
        candidate = Path(os.path.abspath(supplied))
    else:
        candidate = Path(os.path.abspath(resolve_default_state_home(home, environ, system) /
                                         "browser" / "chrome-profile"))

    if candidate.is_symlink():
        raise ValueError("AEC browser profile directory must not be a symlink")
    candidate = candidate.resolve()

    for chrome_root in _default_chrome_roots(home, environ, system):
        chrome_root = chrome_root.resolve()
        if (candidate == chrome_root or candidate in chrome_root.parents or
                chrome_root in candidate.parents):
            raise ValueError("AEC browser profile must be separate from the normal Chrome user-data directory")
    if candidate == home.resolve():
        raise ValueError("AEC browser profile cannot be the user's home directory")
    if _inside_git_worktree(candidate):
        raise ValueError("AEC browser profile must be outside Git worktrees so site data cannot be committed")
    return candidate


def _default_chrome_roots(home: Path, environ: dict[str, str], system: str) -> list[Path]:
    if system == "Windows":
        local = Path(environ.get("LOCALAPPDATA") or home / "AppData" / "Local")
        return [local / "Google" / "Chrome" / "User Data"]
    if system == "Darwin":
        return [home / "Library" / "Application Support" / "Google" / "Chrome"]
    config = Path(environ.get("XDG_CONFIG_HOME") or home / ".config")
    return [config / "google-chrome", config / "chromium"]


def _inside_git_worktree(path: Path) -> bool:
    existing = path
    while not existing.exists() and existing != existing.parent:
        existing = existing.parent
    git = shutil.which("git")
    if git:
        try:
            result = subprocess.run([git, "-C", str(existing), "rev-parse", "--show-toplevel"],
                                    capture_output=True, text=True, timeout=3, check=False)
        except (OSError, subprocess.TimeoutExpired):
            result = None
        if result and result.returncode == 0:
            root = Path(result.stdout.strip()).resolve()
            return path == root or root in path.parents

    # If Git is unavailable or its discovery is blocked, recognize only normal
    # worktree markers. An inaccessible empty .git placeholder is insufficient.
    return any((parent / ".git").is_file() or
               ((parent / ".git").is_dir() and (parent / ".git" / "HEAD").is_file())
               for parent in (path, *path.parents))


def _chrome_executable(home: Path, environ: dict[str, str], system: str) -> Path | None:
    override = environ.get("AEC_BROWSER_EXECUTABLE")
    if override:
        path = Path(override).expanduser()
        if not path.is_absolute() or not path.is_file():
            raise ValueError("AEC_BROWSER_EXECUTABLE must be an absolute path to an existing Chrome executable")
        return path.resolve()

    if system == "Windows":
        candidates = [
            Path(environ.get("PROGRAMFILES") or "C:/Program Files") / "Google/Chrome/Application/chrome.exe",
            Path(environ.get("PROGRAMFILES(X86)") or "C:/Program Files (x86)") / "Google/Chrome/Application/chrome.exe",
            Path(environ.get("LOCALAPPDATA") or home / "AppData/Local") / "Google/Chrome/Application/chrome.exe",
        ]
        found = shutil.which("chrome.exe")
        if found:
            candidates.insert(0, Path(found))
    elif system == "Darwin":
        candidates = [
            Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            home / "Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        ]
        for name in ("google-chrome", "chrome"):
            found = shutil.which(name)
            if found:
                candidates.insert(0, Path(found))
    else:
        candidates = []
        for name in ("google-chrome", "google-chrome-stable", "chrome", "chromium", "chromium-browser"):
            found = shutil.which(name)
            if found:
                candidates.append(Path(found))
    return next((path.resolve() for path in candidates if path.is_file()), None)


def _validate_idle_timeout(value: str) -> str:
    match = _TIMEOUT_PATTERN.fullmatch(value)
    if not match:
        raise ValueError("idle timeout must be a positive integer followed by s, m, or h (for example 10m)")
    amount, unit = int(match.group(1)), match.group(2)
    seconds = amount * {"s": 1, "m": 60, "h": 3600}[unit]
    if seconds > 596 * 3600:
        raise ValueError("idle timeout cannot exceed 596h")
    return value


def _node_version() -> str | None:
    node = shutil.which("node")
    if not node:
        return None
    try:
        result = subprocess.run([node, "--version"], capture_output=True, text=True,
                                timeout=3, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def _node_supported(version: str | None) -> bool:
    match = _NODE_VERSION_PATTERN.fullmatch(version or "")
    if not match:
        return False
    major, minor = int(match.group(1)), int(match.group(2))
    return ((major == 20 and minor >= 19) or
            (major == 22 and minor >= 12) or major >= 23)


def _mcp_args(profile: Path, timeout: str, executable: Path | None) -> list[str]:
    args = [
        "-y",
        MCP_PACKAGE,
        f"--userDataDir={profile}",
        f"--idleTimeout={timeout}",
        "--no-performance-crux",
        "--no-usage-statistics",
    ]
    if executable is not None:
        args.insert(3, f"--executablePath={executable}")
    return args


def _codex_config(home: Path, environ: dict[str, str]) -> tuple[Path, dict]:
    path = resolve_codex_home(home, environ) / "config.toml"
    if not path.exists():
        return path, {}
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(f"refusing to edit malformed Codex MCP config: {path}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"refusing Codex config that is not a TOML table: {path}")
    servers = data.get("mcp_servers", {})
    if not isinstance(servers, dict):
        raise ValueError(f"refusing malformed Codex mcp_servers table: {path}")
    return path, servers


def _claude_config(home: Path) -> tuple[Path, dict]:
    path = home / ".claude.json"
    if not path.exists():
        return path, {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"refusing to edit malformed Claude MCP config: {path}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"refusing Claude config that is not a JSON object: {path}")
    servers = data.get("mcpServers", {})
    if not isinstance(servers, dict):
        raise ValueError(f"refusing malformed Claude mcpServers object: {path}")
    return path, servers


def _entry_matches(entry: object, args: list[str], system: str) -> bool:
    if not isinstance(entry, dict):
        return False
    command = entry.get("command")
    stored_args = entry.get("args")
    if not isinstance(command, str) or not isinstance(stored_args, list):
        return False
    command_name = ntpath.basename(command).lower()
    if system == "Windows":
        return (command_name in {"cmd", "cmd.exe"} and
                stored_args == ["/c", "npx", *args])
    return command_name in {"npx", "npx.cmd", "npx.exe"} and stored_args == args


def _entry_is_aec_browser(entry: object, profile: Path) -> bool:
    if not isinstance(entry, dict):
        return False
    command = entry.get("command")
    args = entry.get("args")
    if not isinstance(command, str) or not isinstance(args, list):
        return False
    command_name = ntpath.basename(command).lower()
    if command_name in {"cmd", "cmd.exe"}:
        if len(args) < 3 or args[:2] != ["/c", "npx"]:
            return False
        args = args[2:]
    elif command_name not in {"npx", "npx.cmd", "npx.exe"}:
        return False
    if MCP_PACKAGE not in args:
        return False
    if f"--userDataDir={profile}" not in args:
        return False
    return not any(str(arg).lower() in {"--autoconnect", "--auto-connect", "--browserurl", "--browser-url"}
                   for arg in args)


def _backup(path: Path) -> str | None:
    if not path.exists():
        return None
    stamp = time.strftime("%Y%m%d-%H%M%S") + f"-{time.time_ns() % 1_000_000:06d}"
    target = path.with_name(path.name + ".aec-browser-backup-" + stamp)
    shutil.copy2(path, target)
    return str(target)


def _prepare_profile(profile: Path, dry_run: bool) -> None:
    marker = profile / ".aec-managed-browser-profile.json"
    if profile.is_symlink():
        raise ValueError("AEC browser profile directory must not be a symlink")
    if profile.exists() and not profile.is_dir():
        raise ValueError("AEC browser profile path exists but is not a directory")
    if marker.is_symlink():
        raise ValueError("AEC browser profile marker must not be a symlink")
    if marker.exists():
        try:
            data = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError("AEC browser profile marker is unreadable; refusing to use this profile") from exc
        if not isinstance(data, dict) or data.get("kind") != "aec-chrome-profile" or data.get("schema") != 1:
            raise ValueError("AEC browser profile marker is invalid; refusing to use this profile")
        return
    if profile.exists() and any(profile.iterdir()):
        raise ValueError("refusing to use a non-empty unmarked profile; choose an empty AEC-only directory")
    if dry_run:
        return
    profile.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name != "nt":
        os.chmod(profile, 0o700)
    marker.write_text(json.dumps({"schema": 1, "kind": "aec-chrome-profile"}, indent=2) + "\n", encoding="utf-8")
    if os.name != "nt":
        os.chmod(marker, 0o600)


def _client_status(client: str, home: Path, environ: dict[str, str], profile: Path,
                   args: list[str], system: str) -> dict:
    executable = shutil.which(client)
    if not executable:
        return {"client": client, "status": "NOT_INSTALLED"}
    if client == "codex":
        path, servers = _codex_config(home, environ)
    else:
        path, servers = _claude_config(home)
    entry = servers.get(SERVER_NAME)
    if entry is None:
        status = "NOT_CONFIGURED"
    elif _entry_matches(entry, args, system):
        status = "DISABLED" if entry.get("enabled") is False else "CONFIGURED"
    elif _entry_is_aec_browser(entry, profile):
        status = "CUSTOMIZED"
    else:
        status = "CONFLICT"
    return {"client": client, "status": status, "config": str(path)}


def _client_command(client: str, executable: str, args: list[str], system: str) -> list[str]:
    launcher = ["cmd", "/c", "npx", *args] if system == "Windows" else ["npx", *args]
    if client == "codex":
        return [executable, "mcp", "add", SERVER_NAME, "--", *launcher]
    return [executable, "mcp", "add", "--scope", "user", "--transport", "stdio",
            SERVER_NAME, "--", *launcher]


def _remove_command(client: str, executable: str) -> list[str]:
    if client == "codex":
        return [executable, "mcp", "remove", SERVER_NAME]
    return [executable, "mcp", "remove", SERVER_NAME, "--scope", "user"]


def _windows_command_shell(environ: dict[str, str]) -> str | None:
    configured = environ.get("COMSPEC", "")
    if ntpath.isabs(configured) and ntpath.basename(configured).lower() == "cmd.exe":
        return configured
    system_root = environ.get("SystemRoot", "")
    if ntpath.isabs(system_root):
        return ntpath.join(system_root, "System32", "cmd.exe")
    return None


def _run_client(command: list[str]) -> tuple[int, str]:
    try:
        # Windows may resolve npm-installed Codex/Claude commands to .cmd
        # shims. Python documents shell=True for this case so arguments are
        # escaped before cmd.exe parses them; native executables stay shell-free.
        uses_windows_shim = (os.name == "nt" and
                             ntpath.splitext(command[0])[1].lower() in {".cmd", ".bat"})
        shell_executable = _windows_command_shell(os.environ) if uses_windows_shim else None
        if uses_windows_shim and shell_executable is None:
            return 2, "WindowsShellUnavailable"
        result = subprocess.run(command, capture_output=True, text=True, timeout=30,
                                check=False, shell=uses_windows_shim,
                                executable=shell_executable)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 2, type(exc).__name__
    return result.returncode, ""


def browser_command(action: str, *, client: str = "all", home: Path | None = None,
                    environ: dict[str, str] | None = None, system: str | None = None,
                    idle_timeout: str = DEFAULT_IDLE_TIMEOUT, dry_run: bool = False) -> dict:
    """Inspect, install, or remove AEC's opt-in local browser MCP entry."""
    home = Path.home() if home is None else Path(home)
    environ = os.environ if environ is None else environ
    system = platform.system() if system is None else system
    timeout = _validate_idle_timeout(idle_timeout)
    profile = _profile_path(home, environ, system)
    executable_override = environ.get("AEC_BROWSER_EXECUTABLE")
    executable = _chrome_executable(home, environ, system) if executable_override else None
    args = _mcp_args(profile, timeout, executable)
    selected = ("codex", "claude") if client == "all" else (client,)
    if any(name not in {"codex", "claude"} for name in selected):
        raise ValueError("client must be codex, claude, or all")

    if action == "status":
        node_version = _node_version()
        return {
            "profile": str(profile),
            "profile_exists": profile.is_dir(),
            "chrome_available": _chrome_executable(home, environ, system) is not None,
            "npx_available": shutil.which("npx") is not None,
            "node_version": node_version,
            "node_compatible": _node_supported(node_version),
            "idle_timeout": timeout,
            "clients": [_client_status(name, home, dict(environ), profile, args, system) for name in selected],
        }

    if action not in {"setup", "remove"}:
        raise ValueError("unsupported browser action")

    if action == "setup":
        if not shutil.which("npx"):
            raise ValueError("Node.js/npm npx is required; install Node.js on this device, then rerun aec browser setup")
        node_version = _node_version()
        if not _node_supported(node_version):
            raise ValueError("Chrome DevTools MCP requires Node.js 20.19+, 22.12+, or 23+; found " +
                             (node_version or "no working node executable"))
        if not _chrome_executable(home, environ, system):
            raise ValueError("Google Chrome was not found; install Chrome or set AEC_BROWSER_EXECUTABLE to its absolute path")

    results = []
    pending = []
    for name in selected:
        executable = shutil.which(name)
        if not executable:
            results.append({"client": name, "status": "NOT_INSTALLED"})
            continue
        state = _client_status(name, home, dict(environ), profile, args, system)
        state["config"] = state.get("config", "")
        if action == "setup":
            if state["status"] == "CONFIGURED":
                results.append(state)
            elif state["status"] == "DISABLED":
                state["message"] = "AEC bridge exists but is disabled; enable it in the client MCP settings"
                results.append(state)
            elif state["status"] == "CUSTOMIZED":
                state["message"] = "AEC bridge has local changes; left unchanged"
                results.append(state)
            elif state["status"] == "CONFLICT":
                state["message"] = "server name exists with different settings; left unchanged"
                results.append(state)
            else:
                pending.append((name, executable, state))
        else:
            if state["status"] == "NOT_CONFIGURED":
                results.append(state)
            elif state["status"] == "CUSTOMIZED":
                state["message"] = "AEC bridge has local changes; remove it from the client manually if desired"
                results.append(state)
            elif state["status"] == "CONFLICT":
                state["message"] = "server name is not an AEC-owned configuration; left unchanged"
                results.append(state)
            else:
                pending.append((name, executable, state))

    if action == "setup" and pending and dry_run:
        _prepare_profile(profile, dry_run)
    if dry_run:
        results.extend({"client": name, "status": "DRY_RUN", "profile": str(profile)}
                       for name, _, _ in pending)
        return {
            "action": action,
            "status": "DRY_RUN",
            "profile": str(profile),
            "idle_timeout": timeout,
            "package": MCP_PACKAGE,
            "clients": results,
        }

    lock_path = resolve_default_state_home(home, environ, system) / "browser" / "setup.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with file_lock(lock_path):
        if action == "setup" and pending:
            _prepare_profile(profile, False)
        for name, executable, state in pending:
            config_path = Path(state.get("config") or (resolve_codex_home(home, environ) / "config.toml" if name == "codex" else home / ".claude.json"))
            backup = _backup(config_path)
            command = (_client_command(name, executable, args, system) if action == "setup"
                       else _remove_command(name, executable))
            code, error_kind = _run_client(command)
            after = _client_status(name, home, dict(environ), profile, args, system)
            expected = after["status"] == ("CONFIGURED" if action == "setup" else "NOT_CONFIGURED")
            outcome = ("CONFIGURED" if action == "setup" else "REMOVED") if expected else ("FAILED" if code == 0 else "BLOCKED")
            item = {"client": name, "status": outcome}
            if backup:
                item["backup"] = backup
            if not expected and error_kind:
                item["error"] = error_kind
            if outcome in {"BLOCKED", "FAILED"}:
                item["message"] = "client config did not reach the requested state; original MCP entries were not rewritten"
            results.append(item)

    statuses = [item["status"] for item in results]
    if not results:
        overall = "NOT_INSTALLED"
    elif any(status in {"BLOCKED", "FAILED", "CONFLICT"} for status in statuses):
        overall = "PARTIAL" if any(status in {"CONFIGURED", "REMOVED", "NOT_INSTALLED"} for status in statuses) else "BLOCKED"
    elif any(status == "CONFIGURED" for status in statuses):
        overall = "CONFIGURED"
    elif any(status == "REMOVED" for status in statuses):
        overall = "REMOVED"
    else:
        overall = "UNCHANGED"
    return {
        "action": action,
        "status": overall,
        "profile": str(profile),
        "profile_preserved": action == "remove",
        "idle_timeout": timeout,
        "package": MCP_PACKAGE,
        "clients": results,
    }
