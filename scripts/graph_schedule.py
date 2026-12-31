"""Portable, opt-in user-level scheduling for bounded AEC Graphify sweeps."""

from __future__ import annotations

import json
import os
import plistlib
import platform
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Callable, Sequence

try:
    from .graphify_registry import resolve_graph_root, sync_registered_graphs
except ImportError:  # AEC's single-file launcher adds scripts/ to sys.path.
    from graphify_registry import resolve_graph_root, sync_registered_graphs


MANAGED_MARKER = "Managed by AEC graph schedule v1."
LINUX_SERVICE = "aec-graph-sync.service"
LINUX_TIMER = "aec-graph-sync.timer"
MAC_LABEL = "com.agent-ecosystem-core.graph-sync"
WINDOWS_TASK = "AEC-Graphify-Sync"
MAX_INTERVAL_HOURS = 23
Runner = Callable[..., Any]


class GraphScheduleError(ValueError):
    """A scheduler install, ownership, or platform operation failed safely."""


def _run(args: Sequence[str], *, runner: Runner, timeout: int = 15, **kwargs: Any) -> Any:
    try:
        return runner(list(args), capture_output=True, text=True, timeout=timeout, **kwargs)
    except (OSError, subprocess.SubprocessError) as exc:
        raise GraphScheduleError(f"scheduler command failed: {str(exc)[:200]}") from exc


def _run_checked(args: Sequence[str], *, runner: Runner, timeout: int = 15) -> Any:
    result = _run(args, runner=runner, timeout=timeout)
    if getattr(result, "returncode", 1) != 0:
        detail = str(getattr(result, "stderr", "") or getattr(result, "stdout", "")).strip()
        code = getattr(result, "returncode", "unknown")
        raise GraphScheduleError(f"scheduler command exited {code}: {detail[:180]}")
    return result


def _home(home: str | Path | None) -> Path:
    path = Path.home() if home is None else Path(home).expanduser()
    if not path.is_absolute():
        raise GraphScheduleError("user home must be an absolute path")
    return path.resolve(strict=False)


def _paths(home: Path, system: str) -> tuple[Path, ...]:
    if system == "Linux":
        return (home / ".config" / "systemd" / "user" / LINUX_SERVICE,
                home / ".config" / "systemd" / "user" / LINUX_TIMER)
    if system == "Darwin":
        return (home / "Library" / "LaunchAgents" / f"{MAC_LABEL}.plist",)
    if system == "Windows":
        return ()
    raise GraphScheduleError(f"unsupported scheduler platform: {system}")


def _aec_script(aec_executable: str | Path | None) -> Path:
    path = (Path(__file__).resolve().parents[1] / "scripts" / "aec"
            if aec_executable is None else Path(aec_executable).expanduser())
    path = path.resolve(strict=False)
    if not path.is_file():
        raise GraphScheduleError(f"AEC CLI is unavailable: {path}")
    return path


def _graph_home(graph_home: str | Path | None) -> Path:
    path = resolve_graph_root() if graph_home is None else Path(graph_home).expanduser()
    if not path.is_absolute():
        raise GraphScheduleError("Graphify storage root must be absolute")
    return path.resolve(strict=False)


def _command(aec_script: Path, graph_home: Path) -> list[str]:
    values = (sys.executable, str(aec_script), str(graph_home), os.environ.get("PATH", ""))
    if any("\n" in value or "\r" in value or "\x00" in value for value in values):
        raise GraphScheduleError("scheduler paths and PATH cannot contain line breaks or NUL")
    return [sys.executable, "-B", str(aec_script), "graph", "schedule", "run",
            "--graph-home", str(graph_home), "--aec-schedule-owner", "aec-graph-schedule-v1"]


def _inside_home(path: Path, home: Path) -> bool:
    try:
        path.resolve(strict=False).relative_to(home)
        return True
    except ValueError:
        return False


def _read_owned(path: Path) -> bool:
    if path.is_symlink() or not path.is_file():
        return False
    try:
        return MANAGED_MARKER in path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return False


def _atomic_user_file(path: Path, content: str, home: Path) -> None:
    _validate_user_file_target(path, home)
    parent = path.parent
    parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temp_name = tempfile.mkstemp(prefix=".aec-graph-schedule-", dir=parent)
    temp_path = Path(temp_name)
    try:
        # mkstemp already creates private files on POSIX. Windows uses the
        # containing user's ACL and does not expose os.fchmod.
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    finally:
        try:
            temp_path.unlink()
        except FileNotFoundError:
            pass


def _validate_user_file_target(path: Path, home: Path) -> None:
    if not _inside_home(path, home):
        raise GraphScheduleError("scheduler file escaped the user home")
    ancestor = path.parent
    while ancestor != home and ancestor != ancestor.parent:
        if ancestor.is_symlink():
            raise GraphScheduleError("scheduler configuration path cannot contain a symlink")
        ancestor = ancestor.parent
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise GraphScheduleError("scheduler target is not a regular AEC-owned file")
    if path.exists() and not _read_owned(path):
        raise GraphScheduleError(f"scheduler target is not AEC-owned: {path}")


def _systemd_quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _linux_files(interval_hours: int, command: Sequence[str], graph_home: Path, path_env: str) -> tuple[str, str]:
    executable = " ".join(_systemd_quote(part) for part in command)
    service = (
        f"# {MANAGED_MARKER}\n"
        "[Unit]\nDescription=AEC registered Graphify root sweep\n\n"
        "[Service]\nType=oneshot\n"
        f"Environment={_systemd_quote('AEC_GRAPH_HOME=' + str(graph_home))}\n"
        f"Environment={_systemd_quote('PATH=' + path_env)}\n"
        "Environment=PYTHONDONTWRITEBYTECODE=1\n"
        f"ExecStart={executable}\n"
    )
    timer = (
        f"# {MANAGED_MARKER}\n"
        "[Unit]\nDescription=Periodic AEC registered Graphify root sweep\n\n"
        "[Timer]\nOnBootSec=5min\n"
        f"OnUnitActiveSec=PT{interval_hours}H\n"
        "Persistent=true\nUnit=aec-graph-sync.service\n\n"
        "[Install]\nWantedBy=timers.target\n"
    )
    return service, timer


def _mac_file(interval_hours: int, command: Sequence[str], graph_home: Path, path_env: str) -> str:
    data = {
        "Label": MAC_LABEL,
        "ProgramArguments": list(command),
        "StartInterval": interval_hours * 3600,
        "RunAtLoad": False,
        "EnvironmentVariables": {
            "AEC_GRAPH_HOME": str(graph_home),
            "PATH": path_env,
            "PYTHONDONTWRITEBYTECODE": "1",
        },
        "AECManagedBy": MANAGED_MARKER,
    }
    payload = plistlib.dumps(data, fmt=plistlib.FMT_XML, sort_keys=True).decode("utf-8")
    return payload


def _windows_query(*, runner: Runner, aec_executable: str | Path | None = None) -> tuple[bool, bool, str]:
    result = _run(["schtasks.exe", "/Query", "/TN", WINDOWS_TASK, "/XML"], runner=runner)
    if getattr(result, "returncode", 1) != 0:
        return False, False, ""
    try:
        root = ET.fromstring(getattr(result, "stdout", ""))
    except ET.ParseError:
        return True, False, "Task Scheduler returned invalid XML"
    command = root.findtext(".//Actions/Exec/Command", default="")
    arguments = root.findtext(".//Actions/Exec/Arguments", default="")
    expected_command = os.path.normcase(os.path.normpath(sys.executable))
    actual_command = os.path.normcase(os.path.normpath(command)) if command else ""
    expected_prefix = subprocess.list2cmdline(["-B", str(_aec_script(aec_executable)), "graph", "schedule", "run"])
    suffix = "--aec-schedule-owner aec-graph-schedule-v1"
    remaining = arguments[len(expected_prefix):].strip() if arguments.startswith(expected_prefix) else ""
    managed = (actual_command == expected_command and remaining.startswith("--graph-home ")
               and remaining.endswith(suffix))
    return True, managed, arguments


def schedule_status(
    *, home: str | Path | None = None, system: str | None = None,
    aec_executable: str | Path | None = None, runner: Runner = subprocess.run,
) -> dict[str, Any]:
    host = platform.system() if system is None else system
    user_home = _home(home)
    try:
        paths = _paths(user_home, host)
    except GraphScheduleError as exc:
        return {"status": "UNSUPPORTED", "platform": host, "reason": str(exc)}
    if host == "Windows":
        try:
            exists, managed, detail = _windows_query(runner=runner, aec_executable=aec_executable)
        except GraphScheduleError as exc:
            return {"status": "UNKNOWN", "platform": host, "reason": str(exc)}
        return {"status": "INSTALLED" if exists and managed else "CONFLICT" if exists else "NOT_INSTALLED",
                "platform": host, "task": WINDOWS_TASK,
                "detail": "AEC Graphify schedule task" if managed else detail or None}
    present = [path.exists() or path.is_symlink() for path in paths]
    owned = [_read_owned(path) for path in paths]
    if not any(present):
        return {"status": "NOT_INSTALLED", "platform": host, "paths": [str(p) for p in paths]}
    if not all(present) or not all(owned):
        return {"status": "CONFLICT", "platform": host, "paths": [str(p) for p in paths],
                "reason": "scheduler files are incomplete or not AEC-owned"}
    if host == "Linux":
        try:
            enabled = _run(["systemctl", "--user", "is-enabled", "aec-graph-sync.timer"], runner=runner)
            active = _run(["systemctl", "--user", "is-active", "aec-graph-sync.timer"], runner=runner)
            enabled_text = getattr(enabled, "stdout", "").strip() == "enabled"
            active_text = getattr(active, "stdout", "").strip() == "active"
            return {"status": "INSTALLED" if enabled_text else "FILES_INSTALLED_NOT_ENABLED",
                    "platform": host, "active": active_text, "paths": [str(p) for p in paths]}
        except GraphScheduleError as exc:
            return {"status": "FILES_INSTALLED_NOT_ENABLED", "platform": host,
                    "paths": [str(p) for p in paths], "reason": str(exc)}
    uid = str(os.getuid()) if hasattr(os, "getuid") else "501"
    try:
        loaded = _run(["launchctl", "print", f"gui/{uid}/{MAC_LABEL}"], runner=runner)
    except GraphScheduleError as exc:
        return {"status": "FILES_INSTALLED_NOT_ENABLED", "platform": host,
                "paths": [str(p) for p in paths], "reason": str(exc)}
    active = getattr(loaded, "returncode", 1) == 0
    return {"status": "INSTALLED" if active else "FILES_INSTALLED_NOT_ENABLED",
            "platform": host, "active": active, "paths": [str(p) for p in paths]}


def install_schedule(
    interval_hours: int, *, home: str | Path | None = None, system: str | None = None,
    aec_executable: str | Path | None = None, graph_home: str | Path | None = None,
    runner: Runner = subprocess.run,
) -> dict[str, Any]:
    host = platform.system() if system is None else system
    if isinstance(interval_hours, bool) or not isinstance(interval_hours, int) or not 1 <= interval_hours <= MAX_INTERVAL_HOURS:
        raise GraphScheduleError(f"interval must be between 1 and {MAX_INTERVAL_HOURS} hours")
    user_home = _home(home)
    paths = _paths(user_home, host)
    cli_path = _aec_script(aec_executable)
    graph_root = _graph_home(graph_home)
    path_env = os.environ.get("PATH", "")
    command = _command(cli_path, graph_root)
    if host == "Linux":
        service, timer = _linux_files(interval_hours, command, graph_root, path_env)
        for path in paths:
            _validate_user_file_target(path, user_home)
        _atomic_user_file(paths[0], service, user_home)
        _atomic_user_file(paths[1], timer, user_home)
        _run_checked(["systemctl", "--user", "daemon-reload"], runner=runner)
        _run_checked(["systemctl", "--user", "enable", "--now", "aec-graph-sync.timer"], runner=runner)
    elif host == "Darwin":
        _validate_user_file_target(paths[0], user_home)
        _atomic_user_file(paths[0], _mac_file(interval_hours, command, graph_root, path_env), user_home)
        uid = str(os.getuid()) if hasattr(os, "getuid") else "501"
        domain = f"gui/{uid}"
        _run(["launchctl", "bootout", domain, str(paths[0])], runner=runner)
        _run_checked(["launchctl", "bootstrap", domain, str(paths[0])], runner=runner)
    elif host == "Windows":
        exists, managed, _detail = _windows_query(runner=runner, aec_executable=cli_path)
        if exists and not managed:
            raise GraphScheduleError("Windows scheduled task name is already owned by another task")
        task_command = subprocess.list2cmdline(command)
        _run_checked(["schtasks.exe", "/Create", "/TN", WINDOWS_TASK, "/SC", "HOURLY", "/MO",
                      str(interval_hours), "/TR", task_command, "/F", "/IT"], runner=runner)
    else:
        raise GraphScheduleError(f"unsupported scheduler platform: {host}")
    state = schedule_status(home=user_home, system=host, aec_executable=cli_path, runner=runner)
    if state.get("status") != "INSTALLED":
        raise GraphScheduleError(f"scheduler install could not be verified: {state.get('status')}")
    return {"status": "INSTALLED", "platform": host, "interval_hours": interval_hours,
            "graph_home": str(graph_root), "state": state}


def remove_schedule(
    *, home: str | Path | None = None, system: str | None = None,
    aec_executable: str | Path | None = None, runner: Runner = subprocess.run,
) -> dict[str, Any]:
    host = platform.system() if system is None else system
    user_home = _home(home)
    paths = _paths(user_home, host)
    if host == "Windows":
        exists, managed, detail = _windows_query(runner=runner, aec_executable=aec_executable)
        if not exists:
            return {"status": "NOT_INSTALLED", "platform": host}
        if not managed:
            raise GraphScheduleError(f"refusing to remove an unowned Windows scheduled task: {detail[:160]}")
        _run_checked(["schtasks.exe", "/Delete", "/TN", WINDOWS_TASK, "/F"], runner=runner)
        return {"status": "REMOVED", "platform": host}
    present = [path.exists() or path.is_symlink() for path in paths]
    if not any(present):
        return {"status": "NOT_INSTALLED", "platform": host}
    if any(p and not _read_owned(path) for p, path in zip(present, paths)):
        raise GraphScheduleError("refusing to remove scheduler files not marked as AEC-owned")
    if host == "Linux":
        _run_checked(["systemctl", "--user", "disable", "--now", "aec-graph-sync.timer"], runner=runner)
        _run_checked(["systemctl", "--user", "daemon-reload"], runner=runner)
    elif host == "Darwin":
        uid = str(os.getuid()) if hasattr(os, "getuid") else "501"
        loaded = _run(["launchctl", "print", f"gui/{uid}/{MAC_LABEL}"], runner=runner)
        if getattr(loaded, "returncode", 1) == 0:
            _run_checked(["launchctl", "bootout", f"gui/{uid}", str(paths[0])], runner=runner)
    else:
        raise GraphScheduleError(f"unsupported scheduler platform: {host}")
    for path in paths:
        if path.exists() and _read_owned(path):
            path.unlink()
    return {"status": "REMOVED", "platform": host}


def run_registered_sync(graph_home: str | Path) -> tuple[dict[str, Any], int]:
    """Internal scheduler entrypoint; it performs only the existing bounded sweep."""
    root = Path(graph_home).expanduser()
    if not root.is_absolute():
        raise GraphScheduleError("scheduled Graphify storage path must be absolute")
    result = sync_registered_graphs(graph_root=root)
    code = 0 if result.get("status") == "READY" else 2 if result.get("status") == "BLOCKED" else 3
    return result, code


def cli_main(args: Any) -> int:
    try:
        if args.schedule_action == "status":
            result = schedule_status()
        elif args.schedule_action == "install":
            result = install_schedule(args.interval_hours)
        elif args.schedule_action == "remove":
            result = remove_schedule()
        elif args.schedule_action == "run":
            if args.aec_schedule_owner not in (None, "aec-graph-schedule-v1"):
                raise GraphScheduleError("scheduled run ownership marker is missing or invalid")
            result, code = run_registered_sync(args.graph_home)
            print(json.dumps(result, indent=2))
            return code
        else:
            raise GraphScheduleError("unknown schedule action")
    except (OSError, UnicodeError, GraphScheduleError, ValueError) as exc:
        print(f"AEC Graphify scheduler refused: {str(exc)[:240]}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result.get("status") in {"NOT_INSTALLED", "INSTALLED", "FILES_INSTALLED_NOT_ENABLED", "REMOVED"} else 3
