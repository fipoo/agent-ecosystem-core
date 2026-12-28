"""Client-hook guard for AEC's future scoped workspace.write MCP tools.

The guard never grants write access. It checks that a request is bound to the
registered project containing the active client's cwd and leaves valid calls
to the client's normal approval flow. The eventual writer must repeat these
checks because client hooks are a guardrail, not the filesystem boundary.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path, PurePosixPath
from typing import Any, Mapping

try:
    from .graphify_registry import GraphifyRegistryError, load_registry, validate_contained_path
except ImportError:  # AEC's single-file launcher adds scripts/ to sys.path.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from graphify_registry import GraphifyRegistryError, load_registry, validate_contained_path


MAX_HOOK_INPUT_BYTES = 64 * 1024
MAX_RELATIVE_PATH_CHARS = 4096
MAX_CONTENT_BYTES = 2 * 1024 * 1024
_PROJECT_ID = re.compile(r"^[0-9a-f]{64}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_TOOLS = {
    "mcp__aec_workspace__write_probe": "write_probe",
    "mcp__aec_workspace__write_file": "write_file",
}


class WorkspaceWriteGuardError(ValueError):
    """A workspace-write tool call violates the scoped hook contract."""


def _active_registered_root(cwd: Any) -> tuple[Path, str]:
    if not isinstance(cwd, str) or not cwd or len(cwd) > MAX_RELATIVE_PATH_CHARS:
        raise WorkspaceWriteGuardError("active client did not provide a usable workspace directory")
    try:
        active = Path(cwd).expanduser().resolve(strict=True)
        if not active.is_dir():
            raise WorkspaceWriteGuardError("active client workspace is not a directory")
        registry = load_registry()
    except (OSError, RuntimeError, ValueError, GraphifyRegistryError) as exc:
        raise WorkspaceWriteGuardError("AEC could not resolve the active workspace registry") from exc

    roots: list[tuple[Path, str]] = []
    for row in registry.get("roots", []):
        if not isinstance(row, Mapping):
            continue
        raw_root, project_id = row.get("root_path"), row.get("project_id")
        if not isinstance(raw_root, str) or not isinstance(project_id, str) or not _PROJECT_ID.fullmatch(project_id):
            continue
        try:
            root = Path(raw_root).expanduser().resolve(strict=True)
            active.relative_to(root)
        except (OSError, RuntimeError, ValueError):
            continue
        roots.append((root, project_id))

    if not roots:
        raise WorkspaceWriteGuardError("active workspace is not inside an explicitly registered AEC Graphify root")
    roots.sort(key=lambda item: len(item[0].parts), reverse=True)
    root, project_id = roots[0]
    if len(roots) > 1 and roots[0][0] == roots[1][0] and roots[0][1] != roots[1][1]:
        raise WorkspaceWriteGuardError("active workspace maps to conflicting registered roots")
    return root, project_id


def _validate_tool_input(tool: str, tool_input: Any, *, root: Path, project_id: str) -> None:
    if not isinstance(tool_input, Mapping):
        raise WorkspaceWriteGuardError("workspace.write arguments must be an object")
    operation = _TOOLS[tool]
    expected_keys = {"root_id"} if operation == "write_probe" else {
        "root_id", "relative_path", "content", "expected_sha256",
    }
    if set(tool_input) != expected_keys:
        raise WorkspaceWriteGuardError("workspace.write arguments do not match the supported scoped schema")
    if tool_input.get("root_id") != project_id:
        raise WorkspaceWriteGuardError("workspace.write root does not match the active registered project")
    if operation == "write_probe":
        return

    relative = tool_input.get("relative_path")
    if (not isinstance(relative, str) or not relative or len(relative) > MAX_RELATIVE_PATH_CHARS
            or "\\" in relative or "\x00" in relative):
        raise WorkspaceWriteGuardError("workspace.write requires a normalized root-relative path")
    rel = PurePosixPath(relative)
    if rel.is_absolute() or any(part in {"", ".", ".."} for part in relative.split("/")):
        raise WorkspaceWriteGuardError("workspace.write path must stay below the selected project root")
    candidate = root.joinpath(*rel.parts)
    try:
        resolved = validate_contained_path(root, candidate, allow_missing=True)
    except (GraphifyRegistryError, OSError, RuntimeError, ValueError) as exc:
        raise WorkspaceWriteGuardError("workspace.write path escapes or cannot be resolved within the selected root") from exc
    if resolved.exists() and resolved.is_dir():
        raise WorkspaceWriteGuardError("workspace.write target must be a file")
    cursor = root
    for part in rel.parts:
        cursor = cursor / part
        try:
            if cursor.is_symlink():
                raise WorkspaceWriteGuardError("workspace.write rejects symlink path components")
        except OSError as exc:
            raise WorkspaceWriteGuardError("workspace.write path cannot be inspected safely") from exc

    content = tool_input.get("content")
    if not isinstance(content, str):
        raise WorkspaceWriteGuardError("workspace.write content must be text")
    if len(content.encode("utf-8")) > MAX_CONTENT_BYTES:
        raise WorkspaceWriteGuardError("workspace.write content exceeds the 2 MiB hook limit")
    expected = tool_input.get("expected_sha256")
    if expected is not None and (not isinstance(expected, str) or not _SHA256.fullmatch(expected)):
        raise WorkspaceWriteGuardError("workspace.write expected_sha256 must be lowercase SHA-256 or null")
    if resolved.exists() and expected is None:
        raise WorkspaceWriteGuardError("workspace.write requires the current file hash before replacement")
    if not resolved.exists() and expected is not None:
        raise WorkspaceWriteGuardError("workspace.write must use a null expected hash when creating a file")


def _deny(client: str, event: str, reason: str) -> dict[str, Any]:
    if client == "claude":
        return {"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }}
    if event == "PermissionRequest":
        return {"hookSpecificOutput": {
            "hookEventName": "PermissionRequest",
            "decision": {"behavior": "deny", "message": reason},
        }}
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }}


def handle_workspace_write_guard(client: str, payload: Mapping[str, Any]) -> dict[str, Any] | None:
    """Return a denial/ask for AEC write tools; valid Codex requests abstain."""
    if client not in {"codex", "claude"} or not isinstance(payload, Mapping):
        return _deny(client if client in {"codex", "claude"} else "codex", "PreToolUse",
                     "AEC workspace.write hook received invalid input")
    tool = payload.get("tool_name")
    if not isinstance(tool, str):
        return _deny(client, str(payload.get("hook_event_name", "PreToolUse")),
                     "AEC workspace.write hook received an invalid tool name")
    if tool not in _TOOLS:
        return None
    event = payload.get("hook_event_name", payload.get("event_name", ""))
    if client == "claude" and event != "PreToolUse":
        return _deny(client, "PreToolUse", "AEC workspace.write requires a PreToolUse permission check")
    if client == "codex" and event not in {"PreToolUse", "PermissionRequest"}:
        return _deny(client, "PreToolUse", "AEC workspace.write received an unsupported hook event")
    try:
        root, project_id = _active_registered_root(payload.get("cwd"))
        _validate_tool_input(tool, payload.get("tool_input"), root=root, project_id=project_id)
    except WorkspaceWriteGuardError as exc:
        return _deny(client, str(event), str(exc))
    except Exception:
        # A matching writer call must never be treated as allowed when the guard
        # cannot inspect its scope. The writer itself must enforce the same gate.
        return _deny(client, str(event), "AEC workspace.write scope check failed; no write was authorized")

    if client == "claude":
        return {"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": f"Confirm this AEC workspace write within {root.name}.",
        }}
    # Codex PreToolUse does not support forcing an ask. Leave valid calls to
    # the configured MCP approval policy; PermissionRequest also abstains so
    # Codex keeps its native prompt. This hook never returns allow.
    return None


def cli_main(client: str) -> int:
    """Read one client hook event and emit a bounded decision without logging content."""
    raw = b""
    try:
        raw = sys.stdin.buffer.read(MAX_HOOK_INPUT_BYTES + 1)
        if len(raw) > MAX_HOOK_INPUT_BYTES:
            result = _deny(client, "PreToolUse", "AEC workspace.write hook input exceeds its size limit")
        else:
            payload = json.loads(raw)
            if not isinstance(payload, Mapping):
                result = _deny(client, "PreToolUse", "AEC workspace.write hook input must be an object")
            else:
                result = handle_workspace_write_guard(client, payload)
    except Exception:
        result = _deny(client, "PreToolUse", "AEC workspace.write hook could not validate this call")
    if result is not None:
        print(json.dumps(result, ensure_ascii=True, separators=(",", ":")))
    return 0
