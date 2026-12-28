"""Portable capability contracts for active-client, browser, and desktop work.

AEC only negotiates from a short-lived report supplied by the current host
session. It does not execute browser/native actions or call AI provider APIs.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Any, Mapping, Sequence


MAX_REPORT_BYTES = 64 * 1024
MAX_REPORT_AGE_SECONDS = 300
MAX_FUTURE_SKEW_SECONDS = 60
MAX_REQUESTED_CAPABILITIES = 20


class CapabilityAdapterError(ValueError):
    """A capability request or host report violates the portable contract."""


_SPECS: tuple[dict[str, Any], ...] = (
    {
        "id": "ai.session",
        "adapter": "active_client_session",
        "category": "ai",
        "owner": "active_client",
        "permission_prerequisites": ["client_policy", "network"],
        "data_flow": "The prompt and selected context go only through the provider already selected by the active client. AEC makes no provider API call.",
        "fallback": "Continue with the current coordinator session or pause; never change provider or model.",
    },
    {
        "id": "ai.delegate",
        "adapter": "native_client_workers",
        "category": "ai",
        "owner": "active_client",
        "permission_prerequisites": ["client_policy", "network"],
        "data_flow": "Only the coordinator-approved task packet and source pointers are sent through client-native workers; model, provider, tools, and permissions remain client-controlled.",
        "fallback": "Work sequentially or coordinator-only; never simulate a worker or silently switch provider/model.",
    },
    {
        "id": "browser.read",
        "adapter": "active_client_browser",
        "category": "browser",
        "owner": "active_client",
        "permission_prerequisites": ["browser_session"],
        "data_flow": "Only the selected page content read by the active client enters its current session. AEC does not attach to everyday Chrome or transmit page data itself.",
        "fallback": "Use a project-local CLI/API or ask the user to inspect the page.",
    },
    {
        "id": "browser.interact",
        "adapter": "active_client_browser",
        "category": "browser",
        "owner": "active_client",
        "permission_prerequisites": ["browser_session", "site_write", "task_scope_authorized"],
        "data_flow": "Browser input can change a remote site. The active client owns the browser session and authentication; AEC performs no action.",
        "fallback": "Leave the page unchanged and use read-only project evidence or user-operated steps.",
    },
    {
        "id": "native.discover",
        "adapter": "host_native_desktop",
        "category": "native",
        "owner": "active_client_host",
        "permission_prerequisites": ["desktop_discovery"],
        "data_flow": "Window/app metadata is exposed only to the active client if its host permits discovery; AEC has no native-app backend.",
        "fallback": "Use an app-specific CLI/API or ask the user to identify the target app.",
    },
    {
        "id": "native.capture",
        "adapter": "host_native_desktop",
        "category": "native",
        "owner": "active_client_host",
        "permission_prerequisites": ["screen_capture", "window_scoped_capture"],
        "data_flow": "Only a capture scoped to the identified target window may enter the active session; display-wide or unscoped images are not accepted.",
        "fallback": "Use an app-native test or user-operated inspection; do not broaden capture scope.",
    },
    {
        "id": "native.input",
        "adapter": "host_native_desktop",
        "category": "native",
        "owner": "active_client_host",
        "permission_prerequisites": ["accessibility", "input_control", "task_scope_authorized"],
        "data_flow": "Input is delegated to the active client host for the named app and task; AEC does not click, type, or bypass an OS prompt.",
        "fallback": "Stop at the missing permission and ask the user to operate the app or grant access through the OS flow.",
    },
)
_BY_ID = {row["id"]: row for row in _SPECS}
_CAPABILITY_STATES = {"available", "unavailable", "not_checked"}
_PERMISSION_STATES = {"granted", "denied", "not_checked"}
_ACCOUNT_STATES = {"authenticated", "unavailable", "not_checked"}
_PROVIDER_SCOPES = {"remote", "local", "unknown"}
_CREDENTIAL_VALUE_PATTERNS = (
    re.compile(r"(?i)\b(?:bearer|basic)\s+[A-Za-z0-9._~+/=-]{12,}"),
    re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{30,}|gh[pousr]_[A-Za-z0-9]{20,}|xox[baprs]-[A-Za-z0-9-]{20,}|AKIA[0-9A-Z]{16})\b"),
)
_SESSION_FIELDS = {
    "client", "surface", "observed_at", "provider_scope", "provider", "model", "effort",
    "account_status", "max_concurrent_workers",
}
_ROOT_FIELDS = {"schema_version", "session", "capabilities", "permissions"}
_PERMISSIONS = {
    "network", "client_policy", "browser_session", "site_write", "task_scope_authorized", "immediate_confirmation",
    "desktop_discovery", "screen_capture", "window_scoped_capture", "accessibility", "input_control",
}


def capability_catalog() -> list[dict[str, Any]]:
    """Return a JSON-safe copy of capability contracts, without runtime claims."""
    return [
        {**spec, "permission_prerequisites": list(spec["permission_prerequisites"]),
         "runtime_status": "NOT_VERIFIED", "execution": "NEGOTIATION_ONLY"}
        for spec in _SPECS
    ]


def session_report_contract() -> dict[str, Any]:
    """Return the portable JSON contract expected from an active client host."""
    return {
        "schema_version": 1,
        "required_top_level_fields": ["schema_version", "session", "capabilities", "permissions"],
        "required_session_fields": ["client", "surface", "observed_at", "provider_scope", "account_status"],
        "optional_session_fields": ["provider", "model", "effort", "max_concurrent_workers"],
        "maximum_concurrent_workers": 3,
        "clients": ["codex", "claude"],
        "provider_scopes": sorted(_PROVIDER_SCOPES),
        "account_states": sorted(_ACCOUNT_STATES),
        "capability_states": sorted(_CAPABILITY_STATES),
        "capability_ids": sorted(_BY_ID),
        "permission_states": sorted(_PERMISSION_STATES),
        "permission_ids": sorted(_PERMISSIONS),
        "maximum_report_bytes": MAX_REPORT_BYTES,
        "maximum_report_age_seconds": MAX_REPORT_AGE_SECONDS,
        "maximum_future_clock_skew_seconds": MAX_FUTURE_SKEW_SECONDS,
        "credential_fields_allowed": False,
        "source_requirement": "current active client/host only; static configuration does not prove live activation",
        "evidence_limit": "caller-reported; AEC validates shape and freshness but cannot independently verify the host report",
    }


def read_session_report(
    source: str | Path | None,
    *,
    stdin_text: str | None = None,
) -> Mapping[str, Any] | None:
    """Read a bounded no-secret JSON report from a selected file or stdin."""
    if source is None:
        return None
    if str(source) == "-":
        if stdin_text is None:
            raise CapabilityAdapterError("session report '-' requires bounded stdin content")
        raw = stdin_text
    else:
        path = Path(source).expanduser()
        if path.is_symlink() or not path.is_file():
            raise CapabilityAdapterError("session report must be an existing regular, non-symlink file")
        if path.stat().st_size > MAX_REPORT_BYTES:
            raise CapabilityAdapterError("session report exceeds the 64 KiB limit")
        raw = path.read_text(encoding="utf-8")
    if len(raw.encode("utf-8")) > MAX_REPORT_BYTES:
        raise CapabilityAdapterError("session report exceeds the 64 KiB limit")
    try:
        report = json.loads(raw)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise CapabilityAdapterError("session report is not valid UTF-8 JSON") from exc
    if not isinstance(report, Mapping):
        raise CapabilityAdapterError("session report must be a JSON object")
    return report


def resolve_capabilities(
    needs: Sequence[str],
    session_report: Mapping[str, Any] | None,
    *,
    consequential: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Negotiate requested capabilities from a recent active-session report.

    The result reports caller-provided state and never executes or dispatches an
    action. Provider and model preferences are intentionally not inputs.
    """
    requested = _normalize_needs(needs)
    if not isinstance(consequential, bool):
        raise CapabilityAdapterError("consequential must be a boolean")
    if session_report is None:
        results = [_unverified_result(_BY_ID[name], "active client capability report was not provided") for name in requested]
        return _result_payload("NOT_VERIFIED", requested, results, None, "NOT_PROVIDED")

    try:
        session, capabilities, permissions = _validate_session_report(session_report, now=now)
    except _StaleSessionReport as exc:
        results = [_blocked_result(_BY_ID[name], str(exc)) for name in requested]
        return _result_payload("BLOCKED", requested, results, None, "REJECTED_STALE")

    results = [
        _resolve_one(_BY_ID[name], session, capabilities, permissions, consequential=consequential)
        for name in requested
    ]
    states = {row["status"] for row in results}
    if states == {"READY"}:
        overall = "READY"
    elif "READY" in states:
        overall = "PARTIAL"
    elif states == {"NOT_VERIFIED"}:
        overall = "NOT_VERIFIED"
    else:
        overall = "BLOCKED"
    return _result_payload(
        overall, requested, results, session, "CALLER_REPORTED_NOT_INDEPENDENTLY_VERIFIED",
    )


def _normalize_needs(needs: Sequence[str]) -> list[str]:
    if isinstance(needs, (str, bytes)) or not isinstance(needs, Sequence) or not needs:
        raise CapabilityAdapterError("request at least one capability in a sequence")
    if len(needs) > MAX_REQUESTED_CAPABILITIES:
        raise CapabilityAdapterError("at most 20 capabilities may be requested")
    requested: list[str] = []
    for name in needs:
        if not isinstance(name, str) or name not in _BY_ID:
            raise CapabilityAdapterError(f"unsupported capability: {name!r}")
        if name not in requested:
            requested.append(name)
    return requested


class _StaleSessionReport(ValueError):
    pass


def _reject_credential_fields(value: Any) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            lowered = str(key).casefold()
            if any(marker in lowered for marker in ("api_key", "apikey", "token", "password", "credential", "secret")):
                raise CapabilityAdapterError("session report contains a credential-like field")
            _reject_credential_fields(child)
    elif isinstance(value, list):
        for child in value:
            _reject_credential_fields(child)
    elif isinstance(value, str) and any(pattern.search(value) for pattern in _CREDENTIAL_VALUE_PATTERNS):
        raise CapabilityAdapterError("session report contains a credential-shaped value")


def _text_field(value: Any, name: str, *, required: bool = False) -> str | None:
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > 128 or any(ord(ch) < 32 for ch in value):
        raise CapabilityAdapterError(f"session report field {name} must be a non-empty string of at most 128 characters")
    return value.strip()


def _validate_session_report(
    report: Mapping[str, Any],
    *,
    now: datetime | None = None,
) -> tuple[dict[str, Any], Mapping[str, str], Mapping[str, str]]:
    _reject_credential_fields(report)
    if set(report) != _ROOT_FIELDS:
        raise CapabilityAdapterError("session report must contain only schema_version, session, capabilities, and permissions")
    if isinstance(report.get("schema_version"), bool) or report.get("schema_version") != 1:
        raise CapabilityAdapterError("session report schema_version must be 1")
    raw_session = report.get("session")
    raw_capabilities = report.get("capabilities")
    raw_permissions = report.get("permissions")
    if not isinstance(raw_session, Mapping) or not isinstance(raw_capabilities, Mapping) or not isinstance(raw_permissions, Mapping):
        raise CapabilityAdapterError("session, capabilities, and permissions must be JSON objects")
    if not set(raw_session).issubset(_SESSION_FIELDS) or not {"client", "surface", "observed_at", "provider_scope", "account_status"}.issubset(raw_session):
        raise CapabilityAdapterError("session report has missing or unsupported session fields")

    client = _text_field(raw_session.get("client"), "client", required=True)
    if client not in {"codex", "claude"}:
        raise CapabilityAdapterError("session client must be codex or claude")
    surface = _text_field(raw_session.get("surface"), "surface", required=True)
    provider_scope = raw_session.get("provider_scope")
    if not isinstance(provider_scope, str) or provider_scope not in _PROVIDER_SCOPES:
        raise CapabilityAdapterError("provider_scope must be remote, local, or unknown")
    account_status = raw_session.get("account_status")
    if not isinstance(account_status, str) or account_status not in _ACCOUNT_STATES:
        raise CapabilityAdapterError("account_status must be authenticated, unavailable, or not_checked")
    timestamp_text = _text_field(raw_session.get("observed_at"), "observed_at", required=True)
    try:
        observed = datetime.fromisoformat(timestamp_text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise CapabilityAdapterError("observed_at must be an ISO 8601 timestamp with timezone") from exc
    if observed.tzinfo is None or observed.utcoffset() is None:
        raise CapabilityAdapterError("observed_at must include a timezone")
    observed = observed.astimezone(timezone.utc)
    current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    age = (current - observed).total_seconds()
    if age > MAX_REPORT_AGE_SECONDS:
        raise _StaleSessionReport("active client capability report is older than five minutes")
    if age < -MAX_FUTURE_SKEW_SECONDS:
        raise _StaleSessionReport("active client capability report timestamp is in the future")

    session = {
        "client": client,
        "surface": surface,
        "observed_at": observed.isoformat().replace("+00:00", "Z"),
        "provider_scope": provider_scope,
        "provider": _text_field(raw_session.get("provider"), "provider"),
        "model": _text_field(raw_session.get("model"), "model"),
        "effort": _text_field(raw_session.get("effort"), "effort"),
        "account_status": account_status,
    }
    worker_capacity = raw_session.get("max_concurrent_workers")
    if worker_capacity is not None and (
        not isinstance(worker_capacity, int) or isinstance(worker_capacity, bool)
        or worker_capacity < 1 or worker_capacity > 3
    ):
        raise CapabilityAdapterError("max_concurrent_workers must be an integer between 1 and 3")
    session["max_concurrent_workers"] = worker_capacity
    capabilities = {}
    for name, state in raw_capabilities.items():
        if not isinstance(name, str) or not isinstance(state, str) or name not in _BY_ID or state not in _CAPABILITY_STATES:
            raise CapabilityAdapterError("session report contains an unsupported capability or state")
        capabilities[name] = state
    permissions = {}
    for name, state in raw_permissions.items():
        if not isinstance(name, str) or not isinstance(state, str) or name not in _PERMISSIONS or state not in _PERMISSION_STATES:
            raise CapabilityAdapterError("session report contains an unsupported permission or state")
        permissions[name] = state
    return session, capabilities, permissions


def _resolve_one(
    spec: Mapping[str, Any],
    session: Mapping[str, Any],
    capabilities: Mapping[str, str],
    permissions: Mapping[str, str],
    *,
    consequential: bool,
) -> dict[str, Any]:
    capability = str(spec["id"])
    state = capabilities.get(capability, "not_checked")
    required_permissions = list(spec["permission_prerequisites"])
    if spec["category"] == "ai" and session["provider_scope"] == "local":
        required_permissions = [name for name in required_permissions if name != "network"]
    if consequential and capability in {"browser.interact", "native.input"}:
        required_permissions.append("immediate_confirmation")

    result = {
        **spec,
        "permission_prerequisites": list(spec["permission_prerequisites"]),
        "permissions_required": required_permissions,
        "permissions": {name: permissions.get(name, "not_checked") for name in required_permissions},
        "blocked_permissions": [],
        "status": "NOT_VERIFIED",
        "reason": "active client did not report this capability",
    }
    if state == "unavailable":
        result.update(status="UNAVAILABLE", reason="active client reported this capability unavailable")
        return result
    if state != "available":
        return result

    if spec["category"] == "ai":
        if session["provider_scope"] == "unknown" or not session.get("provider") or not session.get("model"):
            result["reason"] = "active provider scope, provider, or model is not reported"
            return result
        if session["provider_scope"] == "remote":
            if session["account_status"] == "unavailable":
                result.update(status="BLOCKED", reason="active provider account is unavailable")
                return result
            if session["account_status"] != "authenticated":
                result["reason"] = "active provider account state is not verified"
                return result

    denied = [name for name in required_permissions if permissions.get(name) == "denied"]
    result["blocked_permissions"] = denied
    if denied:
        result.update(status="BLOCKED", reason="one or more required permissions were denied")
        return result
    missing = [name for name in required_permissions if permissions.get(name) != "granted"]
    if missing:
        result["reason"] = "one or more required permissions were not checked"
        return result
    if spec["category"] == "ai" and session["provider_scope"] == "remote" and permissions.get("network") != "granted":
        result["reason"] = "network permission is not granted for the active remote provider"
        return result
    result.update(status="READY", reason="active session report lists capability and required permissions as granted")
    return result


def _unverified_result(spec: Mapping[str, Any], reason: str) -> dict[str, Any]:
    return {
        **spec,
        "permission_prerequisites": list(spec["permission_prerequisites"]),
        "permissions_required": list(spec["permission_prerequisites"]),
        "permissions": {name: "not_checked" for name in spec["permission_prerequisites"]},
        "blocked_permissions": [],
        "status": "NOT_VERIFIED",
        "reason": reason,
    }


def _blocked_result(spec: Mapping[str, Any], reason: str) -> dict[str, Any]:
    result = _unverified_result(spec, reason)
    result["status"] = "BLOCKED"
    return result


def _result_payload(
    status: str,
    requested: list[str],
    results: list[dict[str, Any]],
    session: Mapping[str, Any] | None,
    evidence: str,
) -> dict[str, Any]:
    return {
        "status": status,
        "requested": requested,
        "results": results,
        "ready_capabilities": [row["id"] for row in results if row["status"] == "READY"],
        "fallback": "Use only READY capabilities; otherwise continue coordinator-only or request user-operated steps. Never change provider/model or bypass host permissions.",
        "execution": "NEGOTIATION_ONLY",
        "provider_api_called": False,
        "report_evidence": evidence,
        "session": dict(session) if session is not None else None,
    }
