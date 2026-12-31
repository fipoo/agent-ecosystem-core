"""Automatic, local skill routing for Codex and Claude UserPromptSubmit hooks."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Mapping

try:
    from .graphify_registry import (
        _root_readiness_blockers,
        load_registry,
        parent_graph_status,
        query_parent_first,
        refresh_registered_root,
        resolve_registered_root,
        sync_parent_graph,
    )
    from .skill_router import route_task
    from .task_capture import capture_prompt_tasks, render_capture_note
except ImportError:  # AEC's single-file launcher adds scripts/ to sys.path.
    from graphify_registry import (
        _root_readiness_blockers,
        load_registry,
        parent_graph_status,
        query_parent_first,
        refresh_registered_root,
        resolve_registered_root,
        sync_parent_graph,
    )
    from skill_router import route_task
    from task_capture import capture_prompt_tasks, render_capture_note


_MAX_PROMPT = 32_000
_MAX_PATH = 4_096
_MAX_INPUT = 1_000_000
_MAX_CONTEXT = 6_000
_MAX_CONTEXT_WORDS = 120
_MAX_SEED_GRAPH_BYTES = 32 * 1024 * 1024
_QUERY_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "but", "by", "can",
    "cannot", "could", "did", "do", "does", "for", "from", "had", "has", "have", "he",
    "help", "i", "if", "in", "into", "is", "it", "its", "make", "may", "might", "must",
    "my", "of", "on", "or", "our", "please", "project", "should", "so", "that", "the",
    "their", "then", "there", "these", "this", "those", "through", "to", "under", "up", "was",
    "we", "were", "what", "when", "where", "which", "while", "who", "why", "will", "with",
    "would", "you", "your", "query", "partial", "unknown", "still", "root", "cause", "issue",
    "bug", "error", "problem", "fix", "change", "add", "remove", "update", "create", "build",
    "task", "graph", "grounded", "analysis", "claim", "claims", "verified", "directly", "findings",
    "source", "against", "result", "results", "current", "status", "answer", "report", "need",
    "want", "use", "using", "work", "working", "thing", "things", "get", "set", "like", "also",
    "aku", "anda", "apa", "biar", "bisa", "belum", "boleh", "dah", "dalam", "dan", "dari",
    "dengan", "dimana", "diverifikasi", "engga", "gak", "gimana", "gua", "gue", "karena", "kok",
    "kita", "langsung", "lu", "masih", "maka", "mau", "mengklaim", "merupakan", "oleh", "pada",
    "saja", "sangat", "saya", "sebagai", "sedang", "serta", "sudah", "temuan", "terhadap", "terus",
    "tidak", "untuk", "yang", "jadi",
}
_COORDINATOR_PREFLIGHT = (
    "AEC: Query selected-root Graphify first (before planning); verify sources. "
    "Missing/stale/incomplete/PARTIAL blocks grounding. Routes are scoped advice; client controls loading/model/permissions, never substitute. "
    "Preserve intent/scope; track owner/dependencies/output. Test/fix each task before next; refresh/query Graphify; record status. "
    "Parallelize independent work within client capacity (max 3)."
)
_INDONESIAN_MARKERS = {
    "aku", "anda", "apa", "apakah", "bagaimana", "belum", "bisa", "buat", "coba", "dah", "dan",
    "dengan", "di", "dimana", "engga", "enggak", "gak", "gua", "gue", "gimana", "ini", "itu",
    "jadi", "jangan", "karena", "ke", "kenapa", "kita", "kok", "lu", "masih", "mau", "mengapa",
    "untuk", "yang", "sudah", "tolong", "terus", "tidak", "ya",
}
_INDONESIAN_QUERY_ALIASES = {
    "masih digunakan": "currently used", "masih dipakai": "currently used",
    "statusnya": "status",
    "belum digunakan": "not used", "belum dipakai": "not used", "ke depan": "future",
    "akar masalah": "root cause", "penyebab utama": "root cause", "penyebab": "cause",
    "baca": "read", "diuji": "tested", "pengujian": "test", "tes": "test", "uji": "test",
    "perbaiki": "fix", "memperbaiki": "fix", "perbaikan": "fix", "perbaiki": "fix",
    "masalah": "issue", "kesalahan": "error", "kegagalan": "failure", "gagal": "fail",
    "sekarang": "current", "kondisi": "status", "keadaan": "status", "status": "status",
    "digunakan": "used", "dipakai": "used", "terhubung": "connected", "terkait": "related",
    "kemungkinan": "possibility", "alur": "flow", "sumber": "source", "berkas": "file",
    "file": "file", "graphify": "graphify", "raphify": "graphify", "partial": "partial", "coverage": "coverage",
    "blocker": "blocker", "penghambat": "blocker", "skill": "skill", "routing": "routing",
    "task": "task", "model": "model", "agent": "agent", "token": "token", "ukuran": "size",
    "efisien": "efficient", "optimasi": "optimization", "optimalkan": "optimize", "future": "future",
}
_ENGLISH_QUERY_TERMS = {
    "active", "aec", "agent", "architecture", "available", "blocker", "bug", "cause", "check", "client", "currently",
    "code", "connected", "coverage", "current", "debug", "design", "error", "evidence", "fail", "failure",
    "file", "fix", "flow", "future", "graph", "graphify", "hook", "implement", "index", "issue", "model",
    "node", "optimize", "optimization", "partial", "performance", "portable", "project", "query", "read",
    "related", "result", "root", "route", "routing", "run", "setup", "size", "skill", "source", "state",
    "status", "storage", "sync", "task", "test", "token", "trace", "used", "verify", "worker",
}
_ENGLISH_LANGUAGE_MARKERS = {"and", "can", "for", "from", "make", "please", "the", "this", "when", "with"}


_SKILL_GAP_QUERY = re.compile(
    r"\b(?:skill gap|missing skill|skill yang kurang|skill yang belum ada|kebutuhan skill baru)\b",
    re.IGNORECASE,
)

_DIAGNOSTIC_TOPICS = (
    (re.compile(r"\b(?:linux boot|optimasi linux|optimize linux|linux diagnostics|linux troubleshooting)\b", re.I),
     ("linux", "process")),
    (re.compile(r"\b(?:fix|repair|perbaiki|benahi)\b[^.!?;\n]{0,80}\bbug\b", re.I),
     ("test", "runner")),
    (re.compile(r"\b(?:pop!_os|pop os|linux)\s+(?:lemot|lambat|slow|freeze|performance|memory pressure)\b", re.I),
     ("linux", "process")),
    (re.compile(r"\b(?:versi python beda|beda versi python|python version mismatch)\b", re.I),
     ("python", "version")),
    (re.compile(r"\b(?:perbaikan berulang gagal|repeated failed fixes|difficult bug|akar masalah belum jelas)\b", re.I),
     ("test", "runner")),
)

_GRAPHIFY_LOW_SIGNAL_TERMS = {
    "actually", "behavior", "check", "explain", "explanation", "fix", "instead",
    "issue", "jangan", "make", "previously", "rather", "repair", "tests", "testing",
    "validate", "validation", "verified", "verify", "jelaskan", "saja",
}
_SUPERSESSION_MARKER = re.compile(
    r"(?:^|[.;\n])\s*(?:instead|rather|actually|correction|scratch that|new request|new goal|"
    r"maksudnya|sebenarnya|sebaliknya|ganti(?:kan)?(?:\s+(?:menjadi|ke))?|ubah(?:\s+(?:menjadi|ke))?)\b"
    r"\s*[:,]?\s*|,\s*(?:instead|rather|actually|maksudnya|sebenarnya|sebaliknya)\b\s*[:,]?\s*",
    re.IGNORECASE,
)
_NEGATED_QUERY_ACTION = re.compile(
    r"\b(?:do\s+not|don't|never|jangan)\s+(?:(?:run|perform|do|menjalankan|melakukan)\s+)?"
    r"(?:tests?|testing|verify|verification|validate|validation|check|implement|fix)\b",
    re.IGNORECASE,
)
_EXPLICIT_NAMED_SKILL = re.compile(
    r"\b(?:use|apply|activate|enable|load|follow|pakai|gunakan|aktifkan)\s+(?:the\s+|skill\s+)?"
    r"([a-z][a-z0-9]*(?:[-_][a-z0-9]+){1,})\b",
    re.IGNORECASE,
)
_DEFINITION_QUESTION = re.compile(
    r"^\s*(?:what\s+is|define|describe|apa\s+itu|jelaskan\s+tentang)\s+(.+?)\s*[?!.]?\s*$",
    re.IGNORECASE,
)
_MAX_QUERY_SEED_DEGREE = 12


def _diagnostic_topic(prompt):
    return next((terms for pattern, terms in _DIAGNOSTIC_TOPICS if pattern.search(prompt)), ())


def _current_goal_text(prompt: str) -> str:
    """Return only the newest clause after a clear user correction or supersession."""
    matches = list(_SUPERSESSION_MARKER.finditer(prompt))
    if not matches:
        return prompt
    current = prompt[matches[-1].end():].strip(" \t,;:-")
    return current if current else prompt


def _is_aec_root(project: Path) -> bool:
    try:
        return Path(project).resolve() == Path(__file__).resolve().parents[1]
    except (OSError, RuntimeError):
        return False


_SKILL_ACTIONS = {
    "aec-linux-diagnostics": "measure host pressure",
    "aec-dev-environment": "compare runtimes",
    "mattpocock-diagnosing-bugs": "reproduce and isolate",
    "systematic-debugging": "isolate cause",
    "graphify": "trace sources",
    "aec-skill-gap": "check coverage",
    "aec-project-discovery": "map project",
    "aec-product-requirements": "define acceptance",
    "aec-architecture": "trace boundaries",
    "aec-engineering-governance": "scope tasks",
    "aec-implementation": "implement change",
    "aec-quality-assurance": "verify behavior",
    "aec-security-performance": "measure risk",
    "aec-release-readiness": "check evidence",
    "aec-uiux-browser": "verify interaction",
    "aec-desktop-bridge": "check target",
    "aec-image-generation": "prepare image",
    "aec-context-efficiency": "reuse evidence",
    "aec-career-profile": "review profile",
}


def _context_recommendations(recommendations):
    """Keep the hook context to skills intended for the current task phase."""
    return [item for item in recommendations if isinstance(item, Mapping)
            and item.get("load_when", "now") == "now"][:3]


def _context_skill_path(path, project_root):
    """Render project-owned skills relative to the selected project root."""
    safe_path = re.sub(r"\s+", "%20", path)[:512]
    if not isinstance(project_root, str) or not project_root:
        return safe_path
    try:
        return Path(path).relative_to(Path(project_root)).as_posix()[:512]
    except (TypeError, ValueError):
        return safe_path


def render_route_context(
    result: Mapping[str, object],
    graphify_preflight: Mapping[str, object] | None = None,
    *,
    reserved_context: str = "",
) -> str:
    """Render only bounded routing metadata, never skill bodies or the prompt."""
    reserved_words = len(reserved_context.split()) if isinstance(reserved_context, str) else 0
    reserved_chars = len(reserved_context) if isinstance(reserved_context, str) else 0
    word_limit = max(1, _MAX_CONTEXT_WORDS - reserved_words)
    char_limit = max(1, _MAX_CONTEXT - reserved_chars - (1 if reserved_context else 0))
    recommendations = result.get("recommendations")
    recommendations = recommendations if isinstance(recommendations, list) else []
    context_recommendations = _context_recommendations(recommendations)
    project = result.get("project")
    project_root = project.get("root") if isinstance(project, Mapping) else None
    if not isinstance(project_root, str) and isinstance(graphify_preflight, Mapping):
        project_root = graphify_preflight.get("root")
    unavailable = result.get("unavailable_requested_skills")
    unavailable = unavailable if isinstance(unavailable, list) else []
    conflicts = result.get("blocking_conflicts")
    conflicts = conflicts if isinstance(conflicts, list) else []
    omitted = result.get("omitted_recommendations")
    omitted = omitted if isinstance(omitted, list) else []
    deferred_recommendations = result.get("deferred_recommendations")
    deferred_recommendations = deferred_recommendations if isinstance(deferred_recommendations, list) else []
    omitted_count = result.get("omitted_recommendation_count", 0)
    omitted_count = omitted_count if isinstance(omitted_count, int) and not isinstance(omitted_count, bool) else 0
    catalog_summary = result.get("catalog_summary")
    catalog_truncated = isinstance(catalog_summary, Mapping) and catalog_summary.get("truncated") is True
    lines = [_COORDINATOR_PREFLIGHT]
    graph_status_line = None
    if isinstance(graphify_preflight, Mapping):
        selected_root = graphify_preflight.get("root")
        graph_status = graphify_preflight.get("status", "BLOCKED")
        grounded_status = graphify_preflight.get("grounded_status", "BLOCKED")
        freshness = graphify_preflight.get("freshness", "UNKNOWN")
        grounding_label = "READY" if grounded_status == "READY" else "NOT_READY"
        safe_root = re.sub(r"\s+", "%20", str(selected_root or "unresolved"))[:512]
        graph_status_line = f"Graphify {graph_status}; grounding={grounding_label}; freshness={freshness}; root={safe_root}."
        lines.append(graph_status_line)
        reasons = graphify_preflight.get("grounded_reasons")
        if grounded_status != "READY":
            if not recommendations:
                lines.append("Grounding is NOT_READY; no graph-grounded claim is supported.")
            if isinstance(reasons, list):
                lines.append("Graphify reason: " + "; ".join(str(reason)[:100] for reason in reasons[:2]))

    for item in context_recommendations:
        name = item.get("name")
        path = item.get("path")
        role = item.get("role")
        scope = item.get("component_scope")
        rights = item.get("rights_review_status")
        if not all(isinstance(value, str) and value for value in (name, path, role, scope, rights)):
            continue
        rights_scope = item.get("rights_scope")
        safe_path = _context_skill_path(path, project_root)
        name = re.sub(r"\s+", "_", name)[:128]
        details = f"component_scope={scope[:64]}"
        if isinstance(rights_scope, str) and rights_scope:
            details += f" | rights_scope={rights_scope[:64]}"
        details += f" | rights_review_status={rights[:64]}"
        creation_origin = item.get("creation_origin")
        if isinstance(creation_origin, str) and creation_origin:
            details += f" | creation_origin={creation_origin[:64]}"
        lines.append(f"- {role}: {name} | {safe_path} | {details}")

    deferred = [item for item in (*recommendations, *omitted, *deferred_recommendations) if isinstance(item, Mapping)
                and (item.get("load_when") == "task_close"
                     or (item.get("load_when") is None
                         and item.get("name") == "aec-quality-assurance"
                         and item.get("role") == "supporting"))]
    for item in deferred[:2]:
        name = item.get("name")
        path = item.get("path")
        scope = item.get("component_scope")
        rights = item.get("rights_review_status")
        if all(isinstance(value, str) and value for value in (name, path, scope, rights)):
            safe_path = re.sub(r"\s+", "%20", path)[:512]
            action = _SKILL_ACTIONS.get(name, "verify acceptance")
            lines.append(f"- task close: {name} | {safe_path} | {action} | component_scope={scope[:64]} | rights_review_status={rights[:64]}")

    if omitted_count:
        lines.append(f"Shortlist cap: {omitted_count} additional distinct skill match(es) were omitted from the five primary recommendations.")
        for item in omitted[:5]:
            if not isinstance(item, Mapping):
                continue
            name, path = item.get("name"), item.get("path")
            if not isinstance(name, str) or not isinstance(path, str):
                continue
            scope = item.get("component_scope")
            rights = item.get("rights_review_status")
            details = ""
            if isinstance(scope, str) and scope:
                details += f" | component_scope={scope}"
            if isinstance(rights, str) and rights:
                details += f" | rights_review_status={rights}"
            lines.append(f"- omitted supporting match: {name} | {path}{details}")

    if catalog_truncated:
        lines.append("Skill catalog scan reached its 256-entry limit; additional skills were not inspected for this route.")

    if unavailable:
        names = ", ".join(str(name) for name in unavailable[:10])
        lines.append(f"ASK_CLIENT: explicitly requested skill unavailable: {names}. Do not substitute a similar skill.")
    if conflicts:
        names = ", ".join(str(name) for name in conflicts[:10])
        lines.append(f"ASK_CLIENT: relevant same-name skill copies conflict: {names}. Do not choose a copy silently.")
    if recommendations:
        if isinstance(graphify_preflight, Mapping) and graphify_preflight.get("grounded_status") != "READY":
            lines.append("Graphify is not ready: no grounded claims. Routes are unverified advice, unopened until source check; no tool approval. User/project/AEC rules govern.")
        else:
            lines.append("Skill routes are unopened, scoped advice; user/project/AEC rules govern; no tool approval.")
    context = "\n".join(lines)
    if len(context.split()) > word_limit and recommendations:
        disclaimer = next((line for line in lines if line.startswith((
            "Skill routes are unopened, scoped advice;", "Graphify is not ready:",
        ))), "")
        core = [_COORDINATOR_PREFLIGHT, disclaimer]
        if graph_status_line:
            core.insert(2, graph_status_line)
        reason_line = next((line for line in lines if line.startswith("Graphify reason:")), None)
        if reason_line:
            core.insert(3, reason_line)
        warning_parts = []
        if unavailable:
            names = ",".join(re.sub(r"\s+", "_", str(name))[:48] for name in unavailable[:5])
            warning_parts.append(f"unavailable={names}")
        if conflicts:
            names = ",".join(re.sub(r"\s+", "_", str(name))[:48] for name in conflicts[:5])
            warning_parts.append(f"conflicts={names}")
        if warning_parts:
            core.append("ASK_CLIENT: " + "; ".join(warning_parts) + "; do not substitute/choose silently.")
        for item in context_recommendations:
            name, path = item.get("name"), item.get("path")
            scope, rights, role = item.get("component_scope"), item.get("rights_review_status"), item.get("role")
            if not all(isinstance(value, str) and value for value in (name, path, scope, rights, role)):
                continue
            safe_path = _context_skill_path(path, project_root)[:256]
            rights_scope = item.get("rights_scope")
            compact = f"- {role[:16]}: {name[:64]}|{safe_path}|component_scope={scope[:48]}"
            if isinstance(rights_scope, str) and rights_scope:
                compact += f"|rights_scope={rights_scope[:48]}"
            compact += f"|rights_review_status={rights[:48]}"
            origin = item.get("creation_origin")
            if isinstance(origin, str) and origin:
                compact += f"|creation_origin={origin[:48]}"
            core.append(compact)
        for item in deferred[:1]:
            name, path = item.get("name"), item.get("path")
            scope, rights = item.get("component_scope"), item.get("rights_review_status")
            if all(isinstance(value, str) and value for value in (name, path, scope, rights)):
                action = _SKILL_ACTIONS.get(name, "verify acceptance")
                safe_path = _context_skill_path(path, project_root)[:160]
                core.append(f"- task close: {name}|{safe_path}|{action}|component_scope={scope[:40]}|rights_review_status={rights[:40]}")
        context = "\n".join(core)
    if isinstance(graphify_preflight, Mapping) and graphify_preflight.get("grounded_status") != "READY":
        return context[:char_limit]
    extras = []
    missing = result.get("missing_capabilities")
    if isinstance(missing, list) and missing:
        names = [name for name in missing[:5] if isinstance(name, str) and re.fullmatch(r"[a-z0-9-]+", name)]
        if names:
            reviewer = " via aec-skill-gap" if result.get("gap_review_skill") == "aec-skill-gap" else ""
            extras.append("Missing skills (review before adding): " + ",".join(names) + reviewer)
    visible_names = {item.get("name") for item in context_recommendations}
    hidden_recommendations = [item for item in recommendations
                              if isinstance(item, Mapping) and item.get("name") not in visible_names]
    if hidden_recommendations:
        more_matches = [item["name"] for item in hidden_recommendations[:2]
                        if isinstance(item.get("name"), str)
                        and re.fullmatch(r"[a-z0-9-]+", item["name"])]
        if more_matches:
            extras.append("More matches: " + ",".join(more_matches))
    actions = [_SKILL_ACTIONS[item["name"]] for item in context_recommendations
               if isinstance(item, Mapping) and isinstance(item.get("name"), str)
               and item["name"] in _SKILL_ACTIONS]
    if actions:
        extras.append("Apply relevant steps: " + " → ".join(actions))
    for extra in extras:
        candidate = context + "\n" + extra
        if len(candidate.split()) <= word_limit and len(candidate) <= char_limit:
            context = candidate
    return context[:char_limit]


def build_intent_packet(prompt: str, *, selected_root: Path | None = None) -> dict[str, object]:
    """Build bounded routing/query fields without copying the user prompt downstream."""
    if not isinstance(prompt, str):
        raise TypeError("prompt must be text")
    current_goal = _current_goal_text(prompt)
    query_text = _NEGATED_QUERY_ACTION.sub(" ", current_goal)
    raw_terms = re.findall(r"[a-z0-9]+", query_text.casefold())
    indonesian_hits = sum(term in _INDONESIAN_MARKERS for term in raw_terms)
    has_indonesian = indonesian_hits >= 2
    english_language_hits = sum(term in _ENGLISH_LANGUAGE_MARKERS for term in raw_terms)
    language = "mixed" if has_indonesian and english_language_hits >= 2 else "id" if has_indonesian else "en"
    normalized = query_text.casefold()
    for phrase, canonical in sorted(_INDONESIAN_QUERY_ALIASES.items(), key=lambda item: -len(item[0])):
        normalized = re.sub(r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])", canonical, normalized)
    identifiers = re.findall(
        r"(?<![A-Za-z0-9])(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.(?:py|js|jsx|ts|tsx|md|json|toml|yaml|yml|sh|cmd)(?![A-Za-z0-9])"
        r"|(?<![A-Za-z0-9])[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+(?![A-Za-z0-9])",
        query_text,
    )
    terms = []
    for term in re.findall(r"[a-z0-9]+", normalized):
        if (term in _QUERY_STOP_WORDS and term not in {"current", "currently", "query", "status", "used"}) or len(term) < 3:
            continue
        if term in _GRAPHIFY_LOW_SIGNAL_TERMS:
            continue
        if not has_indonesian or term in _ENGLISH_QUERY_TERMS:
            if term not in terms:
                terms.append(term)
    for identifier in identifiers:
        if identifier not in terms:
            terms.append(identifier)
    if {"partial", "coverage", "unknown"}.issubset(set(raw_terms)):
        for term in ("graphify", "partial", "coverage", "unknown"):
            if term not in terms:
                terms.append(term)
    if _SKILL_GAP_QUERY.search(normalized):
        terms = list(dict.fromkeys(["skill", "catalog", *terms]))
    topic = _diagnostic_topic(query_text)
    if topic:
        terms = list(dict.fromkeys([*(term for term in topic if term not in _GRAPHIFY_LOW_SIGNAL_TERMS), *terms]))
    terms = terms[:24]
    identifier_parts = {
        part.casefold() for identifier in identifiers
        for part in re.findall(r"[a-z0-9]+", identifier.casefold())
    }
    focus_terms = tuple(term for term in terms if term not in identifiers and term not in identifier_parts)
    question = "Find relevant source nodes for AEC task: " + " ".join(terms)
    numbered_items = re.findall(r"(?m)^\s*(?:\d+[.)]|[-*])\s+\S", current_goal)
    acceptance = bool(re.search(
        r"\b(?:test|tests|verify|verified|validate|validation|pass|passes|make sure|ensure|check)\b|"
        r"\b(?:tes|uji|pastikan|verifikasi|validasi|teruji)\b", query_text, re.IGNORECASE,
    ))
    constraints = bool(re.search(
        r"\b(?:must|only|without|except|unless|do not|don't|make sure|ensure|keep|preserve|jangan|hanya|tanpa|kecuali|tetap)\b",
        prompt, re.IGNORECASE,
    ))
    explicit_skill_request = bool(_EXPLICIT_NAMED_SKILL.search(current_goal))
    definition_question = bool(_DEFINITION_QUESTION.match(current_goal.strip()))
    return {
        "response_language": language,
        "goal_terms": tuple(terms),
        "graphify_terms": tuple(terms),
        "graphify_focus_terms": focus_terms,
        "graphify_query_eligible": bool(focus_terms or identifiers or topic or explicit_skill_request or definition_question),
        "graphify_question": question[:512] if terms else "",
        "task_item_count": min(len(numbered_items), 100),
        "acceptance_requested": acceptance,
        "constraints_present": constraints,
        "critical_unknowns": [] if selected_root is not None else ["selected project root"],
        "unknowns_status": "ROOT_RESOLVED_ONLY" if selected_root is not None else "ROOT_UNRESOLVED",
    }


def _parse_graphify_evidence(root: Path, output: str, max_items: int = 8) -> list[dict[str, str]]:
    """Parse bounded Graphify node pointers and reject paths outside the selected root."""
    canonical_root = Path(root).resolve(strict=True)
    evidence = []
    seen = set()
    for line in str(output)[:32_768].splitlines():
        if len(evidence) >= max_items or not line.startswith("NODE "):
            continue
        marker = line.find(" [src=")
        if marker < 0:
            continue
        label = line[5:marker].strip().rstrip("…")[:160]
        tail = line[marker + len(" [src="):]
        source_file = re.split(r"\s+(?:loc|community)=", tail, maxsplit=1)[0].rstrip("]")[:240]
        source_path = Path(source_file)
        if not label or not source_file or source_path.is_absolute() or ".." in source_path.parts:
            continue
        try:
            resolved = (canonical_root / source_path).resolve(strict=False)
            resolved.relative_to(canonical_root)
        except (OSError, ValueError, RuntimeError):
            continue
        if not resolved.is_file():
            continue
        key = (label, source_path.as_posix())
        if key in seen:
            continue
        seen.add(key)
        evidence.append({"label": label, "source_file": source_path.as_posix()})
    return evidence


def route_metrics(
    user_prompt: str,
    hook_context: str,
    graphify_result: Mapping[str, object] | None = None,
    routing_result: Mapping[str, object] | None = None,
    token_usage: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Measure observable route sizes; report native token counts only when supplied."""
    parent = graphify_result.get("parent") if isinstance(graphify_result, Mapping) else None
    output = ""
    if isinstance(parent, Mapping):
        output = str(parent.get("stdout", "")) + str(parent.get("stderr", ""))
    routing_ms = routing_result.get("routing_ms") if isinstance(routing_result, Mapping) else None
    result: dict[str, object] = {
        "user_prompt_words": len(user_prompt.split()),
        "user_prompt_bytes": len(user_prompt.encode("utf-8")),
        "hook_context_words": len(hook_context.split()),
        "hook_context_bytes": len(hook_context.encode("utf-8")),
        "graphify_output_bytes": len(output.encode("utf-8")),
        "graphify_status": graphify_result.get("status", "UNKNOWN") if isinstance(graphify_result, Mapping) else "UNKNOWN",
        "routing_ms": routing_ms if isinstance(routing_ms, (int, float)) and not isinstance(routing_ms, bool) else None,
        "token_usage_status": "UNMEASURED",
        "input_tokens": None,
        "output_tokens": None,
        "cached_tokens": None,
    }
    if isinstance(token_usage, Mapping):
        counts = {key: token_usage.get(key) for key in ("input_tokens", "output_tokens", "cached_tokens")}
        if all(value is None or (isinstance(value, int) and not isinstance(value, bool) and value >= 0)
               for value in counts.values()) and any(value is not None for value in counts.values()):
            result.update(counts)
            result["token_usage_status"] = "MEASURED"
    return result


def _resolve_registered_workspace_root(project: Path, prompt: str = "") -> Path | None:
    """Resolve from the active workspace or a unique project named in the prompt."""
    candidate = project.expanduser().resolve(strict=True)
    registry = load_registry()
    roots = registry.get("roots", [])
    matches = []
    for row in roots:
        raw_root = row.get("root_path") if isinstance(row, Mapping) else None
        if not isinstance(raw_root, str):
            continue
        registered_root = Path(raw_root).expanduser().resolve(strict=False)
        try:
            candidate.relative_to(registered_root)
        except ValueError:
            continue
        matches.append(registered_root)
    if candidate not in matches and _is_git_checkout(candidate):
        return candidate
    if matches:
        return max(matches, key=lambda path: len(path.parts))

    prompt_text = prompt.casefold()
    prompt_terms = set(re.findall(r"[a-z0-9]+", prompt_text))
    aec_root = Path(__file__).resolve().parents[1]
    aec_registered = False
    mentioned_projects = []
    for row in roots:
        raw_root = row.get("root_path") if isinstance(row, Mapping) else None
        if not isinstance(raw_root, str):
            continue
        registered_root = Path(raw_root).expanduser().resolve(strict=False)
        if registered_root == aec_root:
            aec_registered = True
            continue
        label = row.get("label") if isinstance(row, Mapping) else None
        aliases = set(re.findall(r"[a-z0-9]+", registered_root.name.casefold()))
        if isinstance(label, str):
            aliases.update(re.findall(r"[a-z0-9]+", label.casefold()))
        if any(len(alias) >= 4 and alias in prompt_terms for alias in aliases):
            mentioned_projects.append(registered_root)
    if len(mentioned_projects) == 1:
        return mentioned_projects[0]
    if len(mentioned_projects) > 1:
        return None

    aec_task = (
        "aec" in prompt_terms
        or "graphify" in prompt_terms
        or "agent ecosystem core" in prompt_text
        or ("partial" in prompt_terms and "coverage" in prompt_terms and "unknown" in prompt_terms)
    )
    try:
        home = Path.home().expanduser().resolve(strict=False)
    except OSError:
        home = None
    if candidate == home:
        if aec_registered and aec_task:
            return aec_root
        return None
    return candidate


def _is_git_checkout(project: Path) -> bool:
    """Ignore placeholder .git directories that do not identify a real checkout."""
    marker = project / ".git"
    if marker.is_symlink():
        return False
    try:
        if marker.is_dir():
            git_dir = marker
        elif marker.is_file():
            marker_text = marker.read_text(encoding="utf-8")[:4096].strip()
            prefix, separator, target = marker_text.partition(":")
            if not separator or prefix.casefold() != "gitdir" or not target.strip():
                return False
            git_dir = Path(target.strip())
            if not git_dir.is_absolute():
                git_dir = project / git_dir
        else:
            return False
        git_dir = git_dir.resolve(strict=True)
        if not (git_dir / "HEAD").is_file():
            return False
        common_dir = git_dir
        common_file = git_dir / "commondir"
        if common_file.is_file():
            common_path = common_file.read_text(encoding="utf-8")[:4096].strip()
            if not common_path:
                return False
            common_dir = Path(common_path)
            if not common_dir.is_absolute():
                common_dir = git_dir / common_dir
            common_dir = common_dir.resolve(strict=True)
        return (common_dir / "objects").is_dir()
    except (OSError, UnicodeError, RuntimeError, ValueError):
        return False


def _rank_graphify_query_seeds(project: Path, prompt: str) -> list[tuple[int, str]]:
    """Rank task-specific Graphify nodes using compact canonical English terms."""
    packet = build_intent_packet(prompt)
    prompt_terms = set(packet.get("graphify_focus_terms", ()))
    prompt_terms.update(
        term for token in packet["graphify_focus_terms"] for term in re.findall(r"[a-z0-9]+", token)
    )
    raw_terms = set(re.findall(r"[a-z0-9]+", _current_goal_text(prompt).casefold()))
    if {"partial", "coverage", "unknown"}.issubset(raw_terms):
        prompt_terms.update(("partial", "coverage", "unknown", "graphify"))
    try:
        graph_path = Path(resolve_registered_root(project)["resolved_shard_path"])
        if graph_path.stat().st_size > _MAX_SEED_GRAPH_BYTES:
            return []
        graph_data = json.loads(graph_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError, TypeError):
        return []
    nodes = graph_data.get("nodes") if isinstance(graph_data, Mapping) else None
    if not isinstance(nodes, list):
        return []

    degrees: dict[str, int] = {}
    links = graph_data.get("links", graph_data.get("edges", []))
    if isinstance(links, list):
        for link in links:
            if not isinstance(link, Mapping):
                continue
            for endpoint in (link.get("source"), link.get("target")):
                if isinstance(endpoint, str):
                    degrees[endpoint] = degrees.get(endpoint, 0) + 1

    def unique_node(predicate):
        matches = [node for node in nodes if isinstance(node, Mapping)
                   and isinstance(node.get("id"), str) and node.get("id")
                   and predicate(node) and degrees.get(node["id"], 0) <= _MAX_QUERY_SEED_DEGREE]
        return matches[0] if len(matches) == 1 else None

    definition = _DEFINITION_QUESTION.match(_current_goal_text(prompt).strip())
    if definition:
        subject = definition.group(1).strip(" `\"'")
        subject_terms = set(re.findall(r"[a-z0-9]+", subject.casefold()))
        acronym = subject.strip()
        if re.fullmatch(r"[A-Z][A-Z0-9]{1,7}", acronym):
            node = unique_node(lambda item: item.get("file_type") == "concept"
                               and isinstance(item.get("label"), str)
                               and re.search(r"\(" + re.escape(acronym) + r"\)\s*$", item["label"]))
            if node:
                return [(100, node["id"])]
        exact_label = unique_node(lambda item: item.get("file_type") == "concept"
                                  and isinstance(item.get("label"), str)
                                  and set(re.findall(r"[a-z0-9]+", item["label"].casefold())) == subject_terms)
        if exact_label:
            return [(100, exact_label["id"])]

    if _EXPLICIT_NAMED_SKILL.search(_current_goal_text(prompt)) and _is_aec_root(project):
        node = unique_node(lambda item: item.get("source_file") == "scripts/skill_router.py"
                           and item.get("label") == "_explicit_skill_request()")
        if node:
            return [(100, node["id"])]

    if _diagnostic_topic(_current_goal_text(prompt)) and _is_aec_root(project):
        node = unique_node(lambda item: item.get("source_file") == "scripts/skill_router.py"
                           and item.get("label") == "_index_intents()")
        if node:
            return [(90, node["id"])]

    identifiers = [term for term in packet["graphify_terms"]
                   if re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+\.(?:py|js|jsx|ts|tsx|md|json|toml|yaml|yml|sh|cmd)", term)]
    if len(identifiers) == 1:
        source = identifiers[0]
        exact = [node for node in nodes if isinstance(node, Mapping)
                 and node.get("source_file") == source
                 and node.get("label") == Path(source).name
                 and node.get("_callable") is not True
                 and isinstance(node.get("id"), str) and node["id"]
                 and degrees.get(node["id"], 0) <= _MAX_QUERY_SEED_DEGREE]
        if len(exact) == 1:
            return [(100, exact[0]["id"])]
    bare_files = [term for term in packet["graphify_terms"]
                  if "/" not in term and re.fullmatch(r"[A-Za-z0-9_.-]+\.(?:py|js|jsx|ts|tsx|md|json|toml|yaml|yml|sh|cmd)", term)]
    if len(bare_files) == 1:
        paths = {node.get("source_file") for node in nodes if isinstance(node, Mapping)
                 and isinstance(node.get("source_file"), str)
                 and Path(node["source_file"]).name == bare_files[0]}
        if len(paths) > 1:
            return []
    if not prompt_terms:
        return []

    candidates: list[tuple[int, str]] = []
    explicit_sources = set(identifiers)
    for node in nodes:
        if not isinstance(node, Mapping):
            continue
        node_id = node.get("id")
        label = node.get("label")
        source_file = node.get("source_file")
        if not isinstance(node_id, str) or not node_id or len(node_id) > 512:
            continue
        if degrees.get(node_id, 0) > _MAX_QUERY_SEED_DEGREE:
            continue
        if isinstance(source_file, str) and source_file.startswith("tests/") and source_file not in explicit_sources:
            continue
        label_terms = set(re.findall(r"[a-z0-9]+", label[:512].casefold())) if isinstance(label, str) else set()
        path_terms = set(re.findall(r"[a-z0-9]+", source_file[:512].casefold())) if isinstance(source_file, str) else set()
        label_hits = prompt_terms & label_terms
        path_hits = prompt_terms & path_terms
        if len(label_hits | path_hits) < 2 and not (explicit_sources and label_hits and source_file in explicit_sources):
            continue
        score = 6 * len(label_hits) + 2 * len(path_hits) + 3 * int(node.get("_callable") is True)
        if isinstance(source_file, str) and source_file.startswith(("src/", "scripts/")):
            score += 2
        elif isinstance(source_file, str) and source_file.startswith(("docs/", "core/")):
            score += 1
        candidates.append((score, node_id))
    if not candidates:
        return []
    candidates.sort(reverse=True)
    return candidates


def _select_graphify_query_seeds(project: Path, prompt: str, max_seeds: int = 3) -> tuple[str, ...]:
    """Return one unambiguous, low-degree seed; ties stay ungrounded."""
    if not isinstance(max_seeds, int) or isinstance(max_seeds, bool) or not 1 <= max_seeds <= 3:
        raise ValueError("Graphify hook seed cap must be between one and three")
    ranked = _rank_graphify_query_seeds(project, prompt)
    if not ranked or len(ranked) > 1 and ranked[0][0] == ranked[1][0]:
        return ()
    return (ranked[0][1],)


def _select_project_orientation_seed(project: Path) -> str | None:
    """Select a unique project identity node for bounded, non-task grounding context."""
    try:
        state = resolve_registered_root(project)
        graph_path = Path(state["resolved_shard_path"])
        if graph_path.stat().st_size > _MAX_SEED_GRAPH_BYTES:
            return None
        graph_data = json.loads(graph_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError, TypeError):
        return None
    nodes = graph_data.get("nodes") if isinstance(graph_data, Mapping) else None
    if not isinstance(nodes, list):
        return None
    links = graph_data.get("links", graph_data.get("edges", []))
    degrees: dict[str, int] = {}
    if isinstance(links, list):
        for link in links:
            if isinstance(link, Mapping):
                for endpoint in (link.get("source"), link.get("target")):
                    if isinstance(endpoint, str):
                        degrees[endpoint] = degrees.get(endpoint, 0) + 1

    root_name = Path(project).name.casefold().replace("_", " ").replace("-", " ")
    matches = []
    for node in nodes:
        if not isinstance(node, Mapping) or node.get("file_type") != "concept":
            continue
        node_id, label = node.get("id"), node.get("label")
        if not isinstance(node_id, str) or not node_id or not isinstance(label, str):
            continue
        if degrees.get(node_id, 0) > _MAX_QUERY_SEED_DEGREE:
            continue
        if _is_aec_root(project):
            matches_identity = bool(re.search(r"\(AEC\)\s*$", label))
        else:
            normalized = re.sub(r"[^a-z0-9]+", " ", label.casefold()).strip()
            matches_identity = normalized == root_name
        if matches_identity:
            matches.append(node_id)
    return matches[0] if len(matches) == 1 else None


def _select_graphify_query_seed(project: Path, prompt: str) -> str | None:
    """Compatibility helper for callers needing one uniquely ranked seed."""
    ranked = _rank_graphify_query_seeds(project, prompt)
    if not ranked or (len(ranked) > 1 and ranked[0][0] == ranked[1][0]):
        return None
    return ranked[0][1]


def _query_graphify_before_routing(project: Path, prompt: str) -> dict[str, object]:
    """Run a bounded, task-seeded selected-root Graphify check before skill ranking."""
    root = _resolve_registered_workspace_root(project, prompt)
    if root is None:
        return {
            "root": None,
            "status": "UNRESOLVED_ROOT",
            "grounded_status": "BLOCKED",
            "freshness": "UNKNOWN",
            "coverage": {},
            "grounded_reasons": [
                "the hook event started from the home directory and did not identify a project root; "
                "select a project workspace or provide project_root explicitly"
            ],
        }
    packet = build_intent_packet(prompt, selected_root=root)
    seeds = _select_graphify_query_seeds(root, prompt)
    focus_terms = packet.get("graphify_focus_terms", ())
    orientation_only = False
    if not seeds and not (isinstance(focus_terms, tuple) and len(focus_terms) == 1):
        orientation_seed = _select_project_orientation_seed(root)
        if orientation_seed:
            seeds = (orientation_seed,)
        orientation_only = True
    query_text = str(packet["graphify_question"])
    if orientation_only and not query_text:
        query_text = "Orient to the selected project's purpose and current engineering workflow."
    result = query_parent_first(
        root, query_text, depth=1,
        seeds=seeds, max_shards=1,
    )
    result = dict(result)
    repair = None
    query_output_blocked = result.get("truncated") is True or result.get("budget_exceeded") is True
    if result.get("status") == "BLOCKED" and not query_output_blocked:
        repair = _repair_selected_graph_before_query(root)
        if repair.get("ready") is True:
            seeds = _select_graphify_query_seeds(root, prompt)
            focus_terms = packet.get("graphify_focus_terms", ())
            orientation_only = False
            if not seeds and not (isinstance(focus_terms, tuple) and len(focus_terms) == 1):
                orientation_seed = _select_project_orientation_seed(root)
                if orientation_seed:
                    seeds = (orientation_seed,)
                orientation_only = True
            query_text = str(packet["graphify_question"])
            if orientation_only and not query_text:
                query_text = "Orient to the selected project's purpose and current engineering workflow."
            result = dict(query_parent_first(
                root, query_text, depth=1,
                seeds=seeds, max_shards=1,
            ))
    if repair is not None and repair.get("attempted") is True:
        result["auto_repair"] = repair
        if repair.get("ready") is not True:
            reasons = result.get("grounded_reasons")
            reasons = list(reasons) if isinstance(reasons, list) else []
            repair_reason = repair.get("reason")
            if isinstance(repair_reason, str) and repair_reason:
                reasons.append(f"Selected-root automatic repair did not complete: {repair_reason[:200]}")
            result["grounded_reasons"] = reasons
            result["grounded_status"] = "BLOCKED"
    result.setdefault("query", query_text)
    result["retry_count"] = 0
    result["root"] = str(root)
    result["intent_packet"] = packet
    result["query_seed"] = seeds[0] if len(seeds) == 1 else None
    result["query_seeds"] = list(seeds)
    parent = result.get("parent")
    output = parent.get("stdout", "") if isinstance(parent, Mapping) else ""
    result["graph_evidence"] = _parse_graphify_evidence(root, str(output))
    if orientation_only:
        result["grounded_status"] = "BLOCKED"
        reasons = result.get("grounded_reasons")
        reasons = list(reasons) if isinstance(reasons, list) else []
        reasons.append("Only selected-project orientation was queried; no unique task-specific Graphify seed was available.")
        result["grounded_reasons"] = reasons
    if result.get("status") == "READY" and not result["graph_evidence"]:
        result["grounded_status"] = "BLOCKED"
        reasons = result.get("grounded_reasons")
        reasons = list(reasons) if isinstance(reasons, list) else []
        reasons.append("Graphify query returned no validated source nodes for this task.")
        result["grounded_reasons"] = reasons
    return result


def _repair_selected_graph_before_query(root: Path) -> dict[str, object]:
    """Repair only the selected registered root and parent after a readiness block."""
    result: dict[str, object] = {"attempted": False, "ready": False}
    try:
        current = resolve_registered_root(root)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result["reason"] = f"selected root is not registered or cannot be resolved: {str(exc)[:180]}"
        return result

    try:
        parent = parent_graph_status()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result["reason"] = f"parent readiness check failed: {str(exc)[:180]}"
        return result
    parent_repaired = False
    if parent.get("status") != "CURRENT":
        result["attempted"] = True
        try:
            reconciled = sync_parent_graph()
            parent_repaired = reconciled.get("status") == "CURRENT"
            parent = parent_graph_status()
        except (OSError, ValueError, KeyError, TypeError) as exc:
            result["reason"] = f"parent membership repair failed: {str(exc)[:180]}"

    resolution = current.get("resolution_status")
    root_blockers = []
    graph_path = Path(str(current.get("resolved_shard_path", "")))
    if resolution in {"READY", "STALE"}:
        try:
            root_blockers, _pending = _root_readiness_blockers(root, current, graph_path)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            root_blockers = [f"selected shard readiness check failed: {str(exc)[:180]}"]
    root_repairable = resolution in {"MISSING_SHARD", "STALE"} or bool(root_blockers)
    refresh = None
    if root_repairable:
        result["attempted"] = True
        try:
            refresh = refresh_registered_root(root)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            result["reason"] = f"selected-root refresh failed: {str(exc)[:180]}"
    if refresh is not None:
        result["root_status"] = refresh.get("status", "BLOCKED")
        result["code_refresh"] = refresh.get("code_refresh")
        if refresh.get("status") not in {"CURRENT", "UPDATED"}:
            result["reason"] = str(
                refresh.get("reason") or refresh.get("blocker_code") or "selected-root refresh did not publish a current graph"
            )[:220]

    if not result["attempted"]:
        result["reason"] = "selected root has no repairable readiness failure"
        return result
    try:
        current = resolve_registered_root(root)
        parent = parent_graph_status()
        graph_path = Path(str(current.get("resolved_shard_path", "")))
        if current.get("resolution_status") == "READY":
            blockers, _pending = _root_readiness_blockers(root, current, graph_path)
        else:
            blockers = [f"selected shard is {current.get('resolution_status', 'UNKNOWN')}"]
        result["ready"] = not blockers and parent.get("status") == "CURRENT"
        if not result["ready"] and not result.get("reason"):
            result["reason"] = "; ".join(blockers or ["parent membership index is not CURRENT"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result["ready"] = False
        result["reason"] = f"post-repair readiness check failed: {str(exc)[:180]}"
    if parent_repaired:
        result["parent_status"] = "CURRENT"
    return result


def handle_route_hook(client: str, payload: Mapping[str, object], *, include_metrics: bool = False):
    """Route a supported prompt event and return concise client context."""
    if client not in {"codex", "claude"} or not isinstance(payload, Mapping):
        return ""
    event = payload.get("event_name", payload.get("hook_event_name", ""))
    if event != "UserPromptSubmit":
        return ""
    prompt = payload.get("prompt", payload.get("user_prompt", ""))
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > _MAX_PROMPT:
        return ""
    explicit_project = payload.get("aec_project_root", payload.get("project_root"))
    raw_project = explicit_project if explicit_project is not None else payload.get("cwd")
    project = (Path(raw_project).expanduser() if isinstance(raw_project, str)
               and raw_project and len(raw_project) <= _MAX_PATH else Path.cwd())
    if not project.is_dir() and explicit_project is None:
        project = Path.cwd()
    try:
            graphify_preflight = _query_graphify_before_routing(project, prompt)
    except Exception as exc:
        graphify_preflight = {
            "root": None,
            "status": "BLOCKED",
            "grounded_status": "BLOCKED",
            "freshness": "UNKNOWN",
            "coverage": {},
            "grounded_reasons": [f"Graphify preflight failed: {str(exc)[:240]}"],
        }
    route_root = graphify_preflight.get("root")
    if not isinstance(route_root, str) or not route_root:
        context = render_route_context({"recommendations": []}, graphify_preflight)
        if include_metrics:
            return context, route_metrics(prompt, context, graphify_preflight,
                                          token_usage=payload.get("native_token_usage"))
        return context
    capture_result = capture_prompt_tasks(
        client, {**payload, "prompt": prompt}, graphify_preflight,
        aec_home=Path(__file__).resolve().parents[1],
    )
    graph_evidence = (graphify_preflight.get("graph_evidence", [])
                      if graphify_preflight.get("grounded_status") == "READY" else [])
    result = route_task(Path(route_root), _current_goal_text(prompt), graph_evidence=graph_evidence)
    capture_note = render_capture_note(capture_result) if capture_result is not None else ""
    context = render_route_context(
        result, graphify_preflight, reserved_context=capture_note,
    )
    if capture_note:
        context += "\n" + capture_note
    if include_metrics:
        return context, route_metrics(prompt, context, graphify_preflight, result,
                                      payload.get("native_token_usage"))
    return context


def cli_main(client: str) -> int:
    """Hook protocol entrypoint. Invalid input and routing failures fail open."""
    try:
        raw = sys.stdin.buffer.read(_MAX_INPUT + 1)
        if len(raw) > _MAX_INPUT:
            return 0
        payload = json.loads(raw)
        include_metrics = os.environ.get("AEC_ROUTE_METRICS", "").casefold() in {"1", "true", "yes"}
        hook_result = handle_route_hook(client, payload, include_metrics=include_metrics)
        if include_metrics and isinstance(hook_result, tuple):
            context, metrics = hook_result
            print("AEC_ROUTE_METRICS " + json.dumps(metrics, sort_keys=True), file=sys.stderr)
        else:
            context = hook_result
    except Exception:
        return 0
    if context:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": context,
        }}, ensure_ascii=True))
    return 0
