"""External, explicit-registration index for horizontally linked Graphify shards.

The parent registry stores only root/shard metadata and stable node references. It
never discovers projects, crawls source roots, or copies child graph contents.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import unicodedata
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Mapping, Sequence

from file_locks import file_lock


SCHEMA_VERSION = 1
# A 2 GiB per-root ceiling keeps measured stage projections plus retained
# rollback history within bounds while the 8 GiB aggregate cap remains the
# tighter limit for multi-project installations.
PER_ROOT_LIMIT_BYTES = 2 * 1024**3
MAX_AGGREGATE_LIMIT_BYTES = 8 * 1024**3
WARNING_PERCENT = 75
MIN_FREE_SPACE_RESERVE_BYTES = 1 * 1024**3
MAX_FREE_SPACE_RESERVE_BYTES = 10 * 1024**3
MAX_REGISTRY_BYTES = 16 * 1024 * 1024
MAX_PARENT_GRAPH_BYTES = 32 * 1024 * 1024
MAX_LINK_SOURCE_BYTES = 32 * 1024 * 1024
MAX_SEMANTIC_CACHE_SNAPSHOT_BYTES = 64 * 1024 * 1024
MAX_LATERAL_SHARDS = 4
_SEMANTIC_SUFFIXES = {
    ".md", ".mdx", ".qmd", ".skill", ".txt", ".rst", ".html", ".j2", ".jinja", ".jinja2", ".tpl",
    ".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".docx", ".xlsx",
    ".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v", ".mp3", ".wav", ".m4a", ".ogg",
}
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SENSITIVE_SOURCE = re.compile(
    r"(^|[._-])(secret|secrets|credential|credentials|password|token|private[-_]?key|id_rsa|id_ed25519)([._-]|$)",
    re.IGNORECASE,
)
_SENSITIVE_DIRS = {".ssh", ".gnupg", "credentials", "secrets", "private", "certs"}
_ROOT_STATUSES = {"READY", "MISSING_ROOT", "MISSING_SHARD", "STALE"}
_FRESHNESS_STATUSES = {"UNKNOWN", "CURRENT", "STALE", "MISSING"}
_QUOTA_STATUSES = {"OK", "WARNING", "LIMIT", "UNKNOWN", "MISSING"}
_LINK_STATUSES = {"EXTRACTED", "INFERRED", "AMBIGUOUS", "USER_VERIFIED"}
_AEC_SOURCE_ROOT = Path(__file__).resolve().parents[1]
_AEC_ARCHITECTURE_DOC_INCLUDES = (
    "!docs/architecture-updates/",
    "!docs/architecture-updates/*.md",
)


class GraphifyRegistryError(ValueError):
    """A registry, identity, or containment rule rejected the request."""


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _valid_timestamp(value: Any) -> bool:
    if not isinstance(value, str) or not value:
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None


def resolve_graph_root(
    environ: Mapping[str, str] | None = None,
    home: str | Path | None = None,
    system: str | None = None,
) -> Path:
    """Resolve the external Graphify data root without creating it."""
    env = os.environ if environ is None else environ
    home_path = Path.home() if home is None else Path(home).expanduser()
    explicit_root = env.get("AEC_GRAPH_HOME")
    if explicit_root:
        graph_root = Path(explicit_root).expanduser()
        if not graph_root.is_absolute():
            raise GraphifyRegistryError("AEC_GRAPH_HOME must be an absolute path")
        return graph_root.resolve(strict=False)

    host = platform.system() if system is None else system
    configured = env.get("XDG_DATA_HOME")
    if configured:
        data_home = Path(configured).expanduser()
        if not data_home.is_absolute():
            raise GraphifyRegistryError("XDG_DATA_HOME must be an absolute path")
        product_dir = "AI Engineering" if host in {"Windows", "Darwin"} else "ai-engineering"
    elif host == "Windows":
        local_app_data = Path(env.get("LOCALAPPDATA") or home_path / "AppData" / "Local").expanduser()
        if not local_app_data.is_absolute():
            raise GraphifyRegistryError("LOCALAPPDATA must be an absolute path")
        data_home = local_app_data
        product_dir = "AI Engineering"
    elif host == "Darwin":
        data_home = home_path / "Library" / "Application Support"
        product_dir = "AI Engineering"
    else:
        data_home = home_path / ".local" / "share"
        product_dir = "ai-engineering"
    return (data_home / product_dir / "graphs").resolve(strict=False)


def default_registry_path(
    graph_root: str | Path | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    home: str | Path | None = None,
) -> Path:
    base = Path(graph_root).expanduser().resolve(strict=False) if graph_root is not None else resolve_graph_root(environ, home)
    return base / "parent" / "registry.json"


def canonical_root(root: str | Path, *, strict: bool = True) -> Path:
    path = Path(root).expanduser()
    try:
        resolved = path.resolve(strict=strict)
    except OSError as exc:
        raise GraphifyRegistryError(f"project root cannot be resolved: {path}") from exc
    if strict and not resolved.is_dir():
        raise GraphifyRegistryError(f"project root is not an existing directory: {resolved}")
    if not resolved.is_absolute():
        raise GraphifyRegistryError("project root must resolve to an absolute path")
    return resolved


def _canonical_identity_text(root: str | Path, *, strict: bool = True) -> str:
    path = canonical_root(root, strict=strict)
    normalized = unicodedata.normalize("NFC", os.path.normcase(str(path)))
    return normalized.replace("\\", "/")


def project_id_for_root(root: str | Path) -> str:
    """Return the stable SHA-256 identity of a strictly resolved project root."""
    return hashlib.sha256(_canonical_identity_text(root).encode("utf-8")).hexdigest()


def _registry_file(
    path: str | Path | None,
    graph_root: str | Path | None,
    environ: Mapping[str, str] | None,
    home: str | Path | None,
) -> tuple[Path, Path]:
    base = Path(graph_root).expanduser().resolve(strict=False) if graph_root is not None else resolve_graph_root(environ, home)
    candidate = Path(path).expanduser() if path is not None else default_registry_path(base)
    if candidate.is_symlink():
        raise GraphifyRegistryError("parent registry cannot be a symlink")
    resolved = candidate.resolve(strict=False)
    try:
        resolved.relative_to(base)
    except ValueError as exc:
        raise GraphifyRegistryError("parent registry path must stay inside the external Graphify data root") from exc
    return base, resolved


@contextmanager
def _registry_write_lock(graph_root: str | Path) -> Iterator[None]:
    """Serialize registry read-modify-write operations across registered roots."""
    base = Path(graph_root).expanduser().resolve(strict=False)
    lock_root = base / ".aec-locks"
    if lock_root.is_symlink():
        raise GraphifyRegistryError("Graphify lock directory cannot be a symlink")
    lock_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        lock_root.resolve(strict=True).relative_to(base)
    except ValueError as exc:
        raise GraphifyRegistryError("Graphify lock directory escapes external storage") from exc
    with file_lock(lock_root / "registry.lock", blocking=True) as acquired:
        if not acquired:
            raise GraphifyRegistryError("another Graphify registry write is already running")
        yield


def _empty_registry() -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "updated_at": _timestamp(), "roots": [], "cross_shard_links": []}


def parent_graph_path(
    graph_root: str | Path | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    home: str | Path | None = None,
) -> Path:
    """Return the external parent Graphify index path without creating it."""
    base = Path(graph_root).expanduser().resolve(strict=False) if graph_root is not None else resolve_graph_root(environ, home)
    return base / "parent" / "graphify-out" / "graph.json"


_PARENT_MEMBERSHIP_FIELDS = (
    "project_id", "root_path", "label", "shard_path", "status", "freshness",
    "graph_sha256", "graph_revision", "node_count", "edge_count", "coverage", "quota",
)


def _parent_membership_digest(registry: Mapping[str, Any]) -> str:
    roots = [
        {key: row.get(key) for key in _PARENT_MEMBERSHIP_FIELDS}
        for row in sorted(registry.get("roots", []), key=lambda item: item["project_id"])
    ]
    payload = json.dumps({"roots": roots}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _ensure_graph_root_external(project_root: str | Path, graph_root: str | Path) -> None:
    source = Path(project_root).expanduser().resolve(strict=False)
    storage = Path(graph_root).expanduser().resolve(strict=False)
    try:
        storage.relative_to(source)
    except ValueError:
        return
    raise GraphifyRegistryError("Graphify storage must stay outside every registered project source root")


def _parent_graph_payload(registry: Mapping[str, Any]) -> dict[str, Any]:
    membership_sha256 = _parent_membership_digest(registry)
    nodes = [{
        "id": "aec_graphify_parent",
        "label": "Registered Graphify Shards",
        "file_type": "concept",
        "node_kind": "graph_parent",
        "_origin": "ast",
        "community": 0,
        "community_name": "Registered Graphify Shards",
        "norm_label": "registered graphify shards",
        "metadata": {"membership_sha256": membership_sha256, "root_count": len(registry.get("roots", []))},
    }]
    links = []
    for index, row in enumerate(sorted(registry.get("roots", []), key=lambda item: item["project_id"])):
        project_id = row["project_id"]
        label = row.get("label") or Path(row["root_path"]).name or project_id[:12]
        shard_node_id = f"project_shard_{project_id}"
        nodes.append({
            "id": shard_node_id,
            "label": label,
            "file_type": "concept",
            "node_kind": "project_shard",
            "_origin": "ast",
            "community": 0,
            "community_name": "Registered Graphify Shards",
            "norm_label": str(label).casefold(),
            "metadata": {
                "project_id": project_id,
                "shard_path": row["shard_path"],
                "status": row["status"],
                "freshness": row["freshness"],
                "graph_sha256": row["graph_sha256"],
                "graph_revision": row["graph_revision"],
                "node_count": row["node_count"],
                "edge_count": row["edge_count"],
                "coverage": dict(row["coverage"]),
                "quota": dict(row["quota"]),
            },
        })
        links.append({
            "source": "aec_graphify_parent",
            "target": shard_node_id,
            "relation": "contains_shard",
            "confidence": "EXTRACTED",
            "confidence_score": 1.0,
            "source_file": "parent/registry.json",
            "source_location": f"roots[{index}]",
            "weight": 1.0,
        })
    return {
        "directed": False,
        "multigraph": False,
        "graph": {
            "schema_version": 1,
            "graphify_version": "aec-parent-index/1",
            "owner": "aec-parent-index",
            "membership_sha256": membership_sha256,
        },
        "nodes": nodes,
        "links": links,
        "hyperedges": [],
    }


def _sync_parent_graph(registry: Mapping[str, Any], graph_root: str | Path) -> dict[str, Any]:
    """Atomically project explicit registry membership into one compact parent graph."""
    validate_registry(registry)
    base = Path(graph_root).expanduser().resolve(strict=False)
    for row in registry["roots"]:
        _ensure_graph_root_external(row["root_path"], base)
    parent_dir = base / "parent"
    out_dir = parent_dir / "graphify-out"
    graph_path = out_dir / "graph.json"
    if parent_dir.is_symlink() or out_dir.is_symlink() or graph_path.is_symlink():
        raise GraphifyRegistryError("parent Graphify index path cannot contain symlinks")
    payload = _parent_graph_payload(registry)
    encoded = (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    if len(encoded) > MAX_PARENT_GRAPH_BYTES:
        raise GraphifyRegistryError("parent Graphify index exceeds the 32 MiB compact-index limit")
    preflight_storage(base, projected_bytes=len(encoded))
    if graph_path.is_file() and graph_path.read_bytes() == encoded:
        return {
            "status": "CURRENT", "graph_path": str(graph_path),
            "graph_sha256": hashlib.sha256(encoded).hexdigest(),
            "membership_sha256": payload["graph"]["membership_sha256"],
            "root_count": len(registry["roots"]),
        }
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    parent_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    out_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    if parent_dir.is_symlink() or out_dir.is_symlink() or graph_path.is_symlink():
        raise GraphifyRegistryError("parent Graphify index path cannot contain symlinks")
    resolved_out = out_dir.resolve(strict=True)
    try:
        resolved_out.relative_to(base)
    except ValueError as exc:
        raise GraphifyRegistryError("parent Graphify index directory escapes external storage") from exc
    _write_json_atomic(graph_path, payload)
    return {
        "status": "CURRENT", "graph_path": str(graph_path),
        "graph_sha256": hashlib.sha256(encoded).hexdigest(),
        "membership_sha256": payload["graph"]["membership_sha256"],
        "root_count": len(registry["roots"]),
    }


def parent_graph_status(
    registry_path: str | Path | None = None,
    *,
    graph_root: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
    home: str | Path | None = None,
) -> dict[str, Any]:
    """Check whether the compact parent graph matches current explicit membership."""
    base, path = _registry_file(registry_path, graph_root, environ, home)
    registry = load_registry(path, graph_root=base)
    graph_path = parent_graph_path(base)
    parent_dir = base / "parent"
    out_dir = parent_dir / "graphify-out"
    expected_digest = _parent_membership_digest(registry)
    result = {
        "status": "MISSING", "graph_path": str(graph_path),
        "membership_sha256": expected_digest, "root_count": len(registry["roots"]),
        "registered_project_ids": [row["project_id"] for row in registry["roots"]],
    }
    if parent_dir.is_symlink() or out_dir.is_symlink() or graph_path.is_symlink():
        raise GraphifyRegistryError("parent Graphify index cannot be a symlink")
    try:
        graph_path.resolve(strict=False).relative_to(base)
    except ValueError as exc:
        raise GraphifyRegistryError("parent Graphify index escapes external storage") from exc
    if not graph_path.is_file():
        return result
    try:
        if graph_path.stat().st_size > MAX_PARENT_GRAPH_BYTES:
            result.update(status="STALE", reason="parent Graphify index exceeds the 32 MiB compact-index limit")
            return result
    except OSError:
        result.update(status="STALE", reason="parent Graphify index cannot be inspected")
        return result
    try:
        data = json.loads(graph_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        result.update(status="STALE", reason="parent Graphify index is unreadable")
        return result
    metadata = data.get("graph") if isinstance(data, Mapping) else None
    expected_node_ids = {"aec_graphify_parent"} | {f"project_shard_{row['project_id']}" for row in registry["roots"]}
    nodes = data.get("nodes", []) if isinstance(data, Mapping) else []
    links = data.get("links", []) if isinstance(data, Mapping) else []
    actual_node_ids = {node.get("id") for node in nodes if isinstance(node, Mapping)}
    expected_memberships = {
        ("aec_graphify_parent", f"project_shard_{row['project_id']}", "contains_shard")
        for row in registry["roots"]
    }
    actual_memberships = {
        (link.get("source"), link.get("target"), link.get("relation"))
        for link in links if isinstance(link, Mapping)
    }
    if (
        data != _parent_graph_payload(registry)
        or not isinstance(metadata, Mapping)
        or metadata.get("owner") != "aec-parent-index"
        or metadata.get("membership_sha256") != expected_digest
        or len(actual_node_ids) != len(nodes)
        or actual_node_ids != expected_node_ids
        or actual_memberships != expected_memberships
        or len(links) != len(expected_memberships)
        or data.get("hyperedges") not in ([], None)
    ):
        result.update(status="STALE", reason="parent Graphify membership does not match the registry")
        return result
    result.update(status="CURRENT", graph_sha256=_sha256_file(graph_path))
    return result


def sync_parent_graph(
    registry_path: str | Path | None = None,
    *,
    graph_root: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
    home: str | Path | None = None,
) -> dict[str, Any]:
    """Regenerate only the parent membership graph from explicitly registered roots."""
    base, path = _registry_file(registry_path, graph_root, environ, home)
    registry = load_registry(path, graph_root=base)
    return _sync_parent_graph(registry, base)


def bootstrap_parent_graph(
    root: str | Path,
    *,
    label: str | None = None,
    dry_run: bool = False,
    registry_path: str | Path | None = None,
    graph_root: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
    home: str | Path | None = None,
) -> dict[str, Any]:
    """Install the parent membership plane and register only the selected AEC root."""
    canonical = canonical_root(root, strict=True)
    base, path = _registry_file(registry_path, graph_root, environ, home)
    _ensure_graph_root_external(canonical, base)
    registry = load_registry(path, graph_root=base)
    project_id = project_id_for_root(canonical)
    existing = next((row for row in registry["roots"] if row["project_id"] == project_id), None)
    parent_status = parent_graph_status(path, graph_root=base)
    if dry_run:
        return {
            "status": "DRY_RUN", "graph_root": str(base),
            "would_register": existing is None, "project_id": project_id,
            "parent_index": parent_status,
        }
    if existing is None:
        record = register_root(canonical, label=label, registry_path=path, graph_root=base)
        action = "REGISTERED"
        parent_status = parent_graph_status(path, graph_root=base)
    else:
        record = resolve_registered_root(canonical, registry_path=path, graph_root=base)
        action = "UNCHANGED"
        if parent_status.get("status") != "CURRENT":
            parent_status = sync_parent_graph(registry_path=path, graph_root=base)
    return {
        "status": "READY" if parent_status.get("status") == "CURRENT" else "BLOCKED",
        "action": action, "graph_root": str(base), "root": record,
        "parent_index": parent_status,
    }


def sync_registered_graphs(
    *,
    graphify_executable: str | None = None,
    registry_path: str | Path | None = None,
    graph_root: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
    home: str | Path | None = None,
) -> dict[str, Any]:
    """Refresh only explicitly registered, currently resolvable Graphify shards.

    The loop is sequential and bounded by the registry. Missing roots/shards and
    externally changed shard files are reported without adoption or discovery.
    The compact parent membership graph is reconciled after every shard result.
    """
    base, path = _registry_file(registry_path, graph_root, environ, home)
    registry = load_registry(path, graph_root=base)
    rows = sorted(registry["roots"], key=lambda row: row["project_id"])
    results: list[dict[str, Any]] = []
    for row in rows:
        try:
            current = resolve_registered_root(row["root_path"], registry_path=path, graph_root=base)
            resolution = current.get("resolution_status")
            if resolution not in {"READY", "STALE"}:
                results.append({
                    "project_id": row["project_id"], "root": row["root_path"],
                    "status": resolution or "BLOCKED",
                    "reason": "sync requires an existing registered shard; missing roots and shards need explicit recovery",
                })
                continue
            refreshed = refresh_registered_root(
                row["root_path"], graphify_executable=graphify_executable,
                registry_path=path, graph_root=base, environ=environ, home=home,
            )
            results.append({
                "project_id": row["project_id"], "root": row["root_path"],
                "status": refreshed["status"],
                "code_refresh": refreshed.get("code_refresh"),
                "semantic_documents_pending": refreshed.get("semantic_documents_pending", False),
                "rollback_snapshot": refreshed.get("rollback_snapshot"),
            })
        except (OSError, UnicodeError, GraphifyRegistryError, subprocess.SubprocessError) as exc:
            results.append({
                "project_id": row["project_id"], "root": row["root_path"],
                "status": "BLOCKED", "reason": str(exc),
            })
    parent = sync_parent_graph(registry_path=path, graph_root=base)
    latest_registry = load_registry(path, graph_root=base)
    records = {row["project_id"]: row for row in latest_registry["roots"]}
    link_results = []
    for link in latest_registry["cross_shard_links"]:
        link_status, reason = _link_current_status(link, records, base, path)
        link_results.append({
            "source": dict(link["source"]), "target": dict(link["target"]),
            "relation": link["relation"], "evidence_status": link["status"],
            "freshness_status": link_status, "reason": reason,
        })
    statuses = {row["status"] for row in results}
    if (
        statuses & {"BLOCKED", "MISSING_ROOT", "MISSING_SHARD", "STALE", "LIMIT", "PARTIAL"}
        or parent.get("status") != "CURRENT"
        or any(row["freshness_status"] != "READY" for row in link_results)
    ):
        status = "BLOCKED"
    elif "UPDATED" in statuses:
        status = "UPDATED"
    else:
        status = "CURRENT"
    return {
        "status": status, "processed_roots": len(results), "roots": results,
        "parent_index": parent, "cross_shard_links": link_results,
    }


def load_registry(
    registry_path: str | Path | None = None,
    *,
    graph_root: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
    home: str | Path | None = None,
) -> dict[str, Any]:
    """Load and validate the parent registry, returning an empty value if absent."""
    _, path = _registry_file(registry_path, graph_root, environ, home)
    if not path.exists():
        return _empty_registry()
    if path.is_symlink():
        raise GraphifyRegistryError("parent registry cannot be a symlink")
    try:
        if path.stat().st_size > MAX_REGISTRY_BYTES:
            raise GraphifyRegistryError("parent registry exceeds the 16 MiB metadata limit")
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise GraphifyRegistryError(f"parent registry is unreadable or invalid JSON: {path}") from exc
    validate_registry(data)
    return data


def _valid_project_id(value: Any) -> bool:
    return isinstance(value, str) and bool(_SHA256.fullmatch(value))


def _relative_source_path(value: Any) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        raise GraphifyRegistryError("source_file must be a non-empty, normalized relative path")
    path = Path(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in value.split("/")):
        raise GraphifyRegistryError("source_file must stay within its registered root")
    return path.as_posix()


def validate_contained_path(root: str | Path, candidate: str | Path, *, allow_missing: bool = True) -> Path:
    """Resolve a source path and reject lexical or symlink escapes without opening it."""
    canonical = canonical_root(root, strict=True)
    path = Path(candidate).expanduser()
    if not path.is_absolute():
        path = canonical / path
    # Reject a lexical escape before resolving symlinks. Path.resolve only consults
    # directory entries; it does not open or read the target file.
    lexical = Path(os.path.abspath(os.path.normpath(path)))
    try:
        lexical.relative_to(canonical)
    except ValueError as exc:
        raise GraphifyRegistryError("path escapes its registered project root") from exc
    try:
        resolved = lexical.resolve(strict=not allow_missing)
    except OSError as exc:
        raise GraphifyRegistryError(f"registered source path cannot be resolved: {lexical}") from exc
    try:
        resolved.relative_to(canonical)
    except ValueError as exc:
        raise GraphifyRegistryError("symlink target escapes its registered project root") from exc
    if not allow_missing and not resolved.exists():
        raise GraphifyRegistryError(f"registered source path is missing: {resolved}")
    return resolved


def validate_node_ref(
    ref: Mapping[str, Any], *, registered_project_ids: set[str] | None = None
) -> dict[str, str]:
    if not isinstance(ref, Mapping):
        raise GraphifyRegistryError("node reference must be an object")
    if set(ref) != {"project_id", "node_id", "source_file"}:
        raise GraphifyRegistryError("node reference contains unsupported fields")
    project_id = ref.get("project_id")
    node_id = ref.get("node_id")
    if not _valid_project_id(project_id):
        raise GraphifyRegistryError("node reference has an invalid project_id")
    if registered_project_ids is not None and project_id not in registered_project_ids:
        raise GraphifyRegistryError("node reference points to an unregistered project")
    if not isinstance(node_id, str) or not node_id.strip() or len(node_id) > 1024:
        raise GraphifyRegistryError("node reference has an invalid node_id")
    source_file = _relative_source_path(ref.get("source_file"))
    return {"project_id": project_id, "node_id": node_id, "source_file": source_file}


def validate_cross_shard_link(
    link: Mapping[str, Any], *, registered_project_ids: set[str] | None = None
) -> dict[str, Any]:
    if not isinstance(link, Mapping):
        raise GraphifyRegistryError("cross-shard link must be an object")
    if set(link) != {
        "source", "target", "relation", "confidence", "status", "source_file", "source_location", "freshness"
    }:
        raise GraphifyRegistryError("cross-shard link contains unsupported fields")
    source = validate_node_ref(link.get("source", {}), registered_project_ids=registered_project_ids)
    target = validate_node_ref(link.get("target", {}), registered_project_ids=registered_project_ids)
    if source["project_id"] == target["project_id"]:
        raise GraphifyRegistryError("cross-shard link endpoints must belong to different projects")
    relation = link.get("relation")
    if not isinstance(relation, str) or not relation.strip() or len(relation) > 128:
        raise GraphifyRegistryError("cross-shard link relation is required")
    confidence = link.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        raise GraphifyRegistryError("cross-shard link confidence must be between 0 and 1")
    status = link.get("status")
    if status not in _LINK_STATUSES:
        raise GraphifyRegistryError("cross-shard link status is invalid")
    source_file = _relative_source_path(link.get("source_file"))
    source_location = link.get("source_location")
    if not isinstance(source_location, str) or len(source_location) > 2048:
        raise GraphifyRegistryError("cross-shard link source_location must be a string")
    freshness = link.get("freshness")
    if not isinstance(freshness, Mapping):
        raise GraphifyRegistryError("cross-shard link freshness evidence is required")
    allowed_freshness = {
        "source_graph_sha256", "target_graph_sha256", "checked_at", "source_sha256", "target_sha256"
    }
    required_freshness = {"source_graph_sha256", "target_graph_sha256", "checked_at"}
    if not required_freshness <= set(freshness) or not set(freshness) <= allowed_freshness:
        raise GraphifyRegistryError("cross-shard freshness contains unsupported fields")
    source_sha = freshness.get("source_graph_sha256")
    target_sha = freshness.get("target_graph_sha256")
    checked_at = freshness.get("checked_at")
    if not _valid_project_id(source_sha) or not _valid_project_id(target_sha) or not _valid_timestamp(checked_at):
        raise GraphifyRegistryError("cross-shard link freshness requires two SHA-256 hashes and checked_at")
    source_content_sha = freshness.get("source_sha256")
    target_content_sha = freshness.get("target_sha256")
    if (source_content_sha is None) != (target_content_sha is None):
        raise GraphifyRegistryError("cross-shard source freshness requires both content hashes")
    if source_content_sha is not None and (
        not _valid_project_id(source_content_sha) or not _valid_project_id(target_content_sha)
    ):
        raise GraphifyRegistryError("cross-shard source freshness hashes must be lowercase SHA-256 values")
    normalized_freshness = {
        "source_graph_sha256": source_sha,
        "target_graph_sha256": target_sha,
        "checked_at": checked_at,
    }
    if source_content_sha is not None:
        normalized_freshness.update({"source_sha256": source_content_sha, "target_sha256": target_content_sha})
    return {
        "source": source,
        "target": target,
        "relation": relation.strip(),
        "confidence": float(confidence),
        "status": status,
        "source_file": source_file,
        "source_location": source_location,
        "freshness": normalized_freshness,
    }


def validate_registry(registry: Mapping[str, Any]) -> None:
    if not isinstance(registry, Mapping) or registry.get("schema_version") != SCHEMA_VERSION:
        raise GraphifyRegistryError("parent registry schema_version is unsupported")
    if set(registry) != {"schema_version", "updated_at", "roots", "cross_shard_links"}:
        raise GraphifyRegistryError("parent registry contains unsupported fields")
    if not _valid_timestamp(registry.get("updated_at")):
        raise GraphifyRegistryError("parent registry updated_at must be an ISO timestamp")
    roots = registry.get("roots")
    links = registry.get("cross_shard_links")
    if not isinstance(roots, list) or not isinstance(links, list):
        raise GraphifyRegistryError("parent registry roots and cross_shard_links must be arrays")
    if len(roots) > 10_000 or len(links) > 50_000:
        raise GraphifyRegistryError("parent registry exceeds its compact root/link limits")
    ids: set[str] = set()
    roots_by_id: dict[str, Mapping[str, Any]] = {}
    required_root_fields = {
        "project_id", "root_path", "label", "shard_path", "status", "freshness",
        "graph_sha256", "graph_revision", "node_count", "edge_count", "coverage", "quota", "node_refs",
    }
    for row in roots:
        if not isinstance(row, Mapping) or set(row) != required_root_fields:
            raise GraphifyRegistryError("parent registry root record is incomplete")
        project_id = row.get("project_id")
        if not _valid_project_id(project_id) or project_id in ids:
            raise GraphifyRegistryError("parent registry contains an invalid or duplicate project_id")
        ids.add(project_id)
        roots_by_id[project_id] = row
        root_path = row.get("root_path")
        if not isinstance(root_path, str) or not Path(root_path).is_absolute():
            raise GraphifyRegistryError("registered root_path must be absolute")
        if _canonical_identity_text(root_path, strict=False) != _canonical_identity_text_from_string(root_path):
            raise GraphifyRegistryError("registered root_path is not normalized")
        if _hash_identity_text(_canonical_identity_text_from_string(root_path)) != project_id:
            raise GraphifyRegistryError("project_id does not match its canonical root_path")
        if row.get("shard_path") != f"{project_id}/graphify-out/graph.json":
            raise GraphifyRegistryError("registered shard_path is not the stable project shard location")
        if row.get("status") not in _ROOT_STATUSES or row.get("freshness") not in _FRESHNESS_STATUSES:
            raise GraphifyRegistryError("registered root status or freshness is invalid")
        graph_sha = row.get("graph_sha256")
        if graph_sha is not None and not _valid_project_id(graph_sha):
            raise GraphifyRegistryError("graph_sha256 must be null or a lowercase SHA-256 value")
        for count_name in ("node_count", "edge_count"):
            value = row.get(count_name)
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
                raise GraphifyRegistryError(f"{count_name} must be a non-negative integer or null")
        label = row.get("label")
        if label is not None and (not isinstance(label, str) or len(label) > 256):
            raise GraphifyRegistryError("root label must be null or a short string")
        coverage = row.get("coverage")
        if not isinstance(coverage, Mapping):
            raise GraphifyRegistryError("root coverage metadata must be an object")
        if set(coverage) != {"file_count", "word_count", "observed_at"}:
            raise GraphifyRegistryError("root coverage contains unsupported fields")
        for name in ("file_count", "word_count"):
            value = coverage.get(name)
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
                raise GraphifyRegistryError(f"coverage {name} must be a non-negative integer or null")
        observed_at = coverage.get("observed_at")
        if observed_at is not None and not _valid_timestamp(observed_at):
            raise GraphifyRegistryError("coverage observed_at must be null or an ISO timestamp")
        quota = row.get("quota")
        if not isinstance(quota, Mapping):
            raise GraphifyRegistryError("root quota metadata must be an object")
        if set(quota) != {"allocated_bytes", "limit_bytes", "status"}:
            raise GraphifyRegistryError("root quota contains unsupported fields")
        allocated = quota.get("allocated_bytes")
        limit = quota.get("limit_bytes")
        if allocated is not None and (isinstance(allocated, bool) or not isinstance(allocated, int) or allocated < 0):
            raise GraphifyRegistryError("quota allocated_bytes must be a non-negative integer or null")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            raise GraphifyRegistryError("quota limit_bytes must be a positive integer")
        if quota.get("status") not in _QUOTA_STATUSES:
            raise GraphifyRegistryError("root quota status is invalid")
        refs = row.get("node_refs")
        if not isinstance(refs, list):
            raise GraphifyRegistryError("root node_refs must be an array")
        seen_refs: set[tuple[str, str]] = set()
        for ref in refs:
            normalized = validate_node_ref(ref, registered_project_ids=ids)
            if normalized["project_id"] != project_id:
                raise GraphifyRegistryError("node reference is stored under the wrong project")
            identity = (normalized["project_id"], normalized["node_id"])
            if identity in seen_refs:
                raise GraphifyRegistryError("duplicate node reference")
            seen_refs.add(identity)
            if Path(root_path).is_dir():
                validate_contained_path(root_path, normalized["source_file"], allow_missing=True)
    for link in links:
        normalized_link = validate_cross_shard_link(link, registered_project_ids=ids)
        for endpoint in (normalized_link["source"], normalized_link["target"]):
            registered = roots_by_id[endpoint["project_id"]]
            if Path(registered["root_path"]).is_dir():
                validate_contained_path(registered["root_path"], endpoint["source_file"], allow_missing=True)
        source_root = roots_by_id[normalized_link["source"]["project_id"]]
        if Path(source_root["root_path"]).is_dir():
            validate_contained_path(source_root["root_path"], normalized_link["source_file"], allow_missing=True)


def _canonical_identity_text_from_string(value: str) -> str:
    path = Path(value)
    normalized = unicodedata.normalize("NFC", os.path.normcase(os.path.normpath(str(path))))
    return normalized.replace("\\", "/")


def _hash_identity_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _allocated_stat_bytes(stat_result: os.stat_result) -> int:
    """Return allocated bytes, falling back to logical file size.

    On platforms without ``st_blocks``, directory ``st_size`` can reflect
    transient filesystem metadata rather than retained Graphify payload. Count
    regular-file logical sizes there and ignore directory metadata.
    """
    blocks = getattr(stat_result, "st_blocks", None)
    if isinstance(blocks, int) and blocks > 0:
        return blocks * 512
    if stat.S_ISDIR(stat_result.st_mode):
        return 0
    return stat_result.st_size


def _allocated_bytes(path: Path) -> int:
    path = Path(path)
    try:
        initial = path.lstat()
    except FileNotFoundError:
        return 0
    if not path.is_dir() or path.is_symlink():
        return _allocated_stat_bytes(initial)
    total = 0
    seen_hardlinks: set[tuple[int, int]] = set()

    def allocated_file(stat_result):
        if stat.S_ISREG(stat_result.st_mode) and getattr(stat_result, "st_nlink", 1) > 1:
            inode = getattr(stat_result, "st_ino", 0)
            if inode:
                key = (getattr(stat_result, "st_dev", 0), inode)
                if key in seen_hardlinks:
                    return 0
                seen_hardlinks.add(key)
        return _allocated_stat_bytes(stat_result)

    def fail(error):
        raise GraphifyRegistryError(f"cannot account for Graphify storage at {error.filename or path}") from error

    for directory, dirnames, filenames in os.walk(path, topdown=True, followlinks=False, onerror=fail):
        current = Path(directory)
        try:
            total += _allocated_stat_bytes(current.lstat())
        except OSError as exc:
            raise GraphifyRegistryError(f"cannot account for Graphify storage at {current}") from exc
        safe_dirs = []
        for name in dirnames:
            item = current / name
            try:
                item_stat = item.lstat()
            except OSError as exc:
                raise GraphifyRegistryError(f"cannot account for Graphify storage at {item}") from exc
            if stat.S_ISLNK(item_stat.st_mode):
                total += _allocated_stat_bytes(item_stat)
            else:
                safe_dirs.append(name)
        dirnames[:] = safe_dirs
        for name in filenames:
            item = current / name
            try:
                total += allocated_file(item.lstat())
            except OSError as exc:
                raise GraphifyRegistryError(f"cannot account for Graphify storage at {item}") from exc
    return total


def _filesystem_probe_path(path: Path) -> Path:
    candidate = Path(path).expanduser().resolve(strict=False)
    while not candidate.exists():
        parent = candidate.parent
        if parent == candidate:
            return Path.cwd()
        candidate = parent
    return candidate


def storage_usage(
    graph_root: str | Path | None = None,
    *,
    project_root: str | Path | None = None,
    project_id: str | None = None,
    projected_bytes: int = 0,
) -> dict[str, Any]:
    """Measure Graphify-owned storage without traversing project source roots."""
    base = Path(graph_root).expanduser().resolve(strict=False) if graph_root is not None else resolve_graph_root()
    if isinstance(projected_bytes, bool) or not isinstance(projected_bytes, int) or projected_bytes < 0:
        raise GraphifyRegistryError("projected storage bytes must be a non-negative integer")
    if base.is_symlink():
        raise GraphifyRegistryError("external Graphify data root cannot be a symlink")
    if project_root is not None:
        root_project_id = project_id_for_root(project_root)
        if project_id is not None and project_id != root_project_id:
            raise GraphifyRegistryError("project root and project ID do not match")
        project_id = root_project_id
    if project_id is not None and not _valid_project_id(project_id):
        raise GraphifyRegistryError("storage usage requires a valid project ID")
    project_path = base / project_id if project_id else None
    if project_path is not None and project_path.is_symlink():
        raise GraphifyRegistryError("Graphify project storage cannot be a symlink")
    aggregate_bytes = _allocated_bytes(base)
    project_bytes = _allocated_bytes(project_path) if project_path is not None else None
    disk = shutil.disk_usage(_filesystem_probe_path(base))
    aggregate_limit = min(MAX_AGGREGATE_LIMIT_BYTES, disk.total * 5 // 100)
    root_limit = min(PER_ROOT_LIMIT_BYTES, aggregate_limit)
    reserve = min(MAX_FREE_SPACE_RESERVE_BYTES, max(MIN_FREE_SPACE_RESERVE_BYTES, disk.total * 5 // 100))
    aggregate_after = aggregate_bytes + projected_bytes
    project_after = project_bytes + projected_bytes if project_bytes is not None else None
    free_after = max(0, disk.free - projected_bytes)
    aggregate_warning = aggregate_after >= aggregate_limit * WARNING_PERCENT // 100
    project_warning = project_after is not None and project_after >= root_limit * WARNING_PERCENT // 100
    over_limit = aggregate_after >= aggregate_limit or (project_after is not None and project_after >= root_limit)
    reserve_breach = free_after < reserve
    status = "LIMIT" if over_limit or reserve_breach else "WARNING" if aggregate_warning or project_warning else "OK"
    basis = "allocated_blocks" if hasattr(os.stat_result, "st_blocks") else "logical_bytes"
    return {
        "status": status,
        "project_id": project_id,
        "project": None if project_bytes is None else {
            "allocated_bytes": project_bytes, "projected_bytes": project_after,
            "limit_bytes": root_limit, "warning_threshold_bytes": root_limit * WARNING_PERCENT // 100,
            "status": "LIMIT" if project_after >= root_limit else "WARNING" if project_warning else "OK",
        },
        "aggregate": {
            "allocated_bytes": aggregate_bytes, "projected_bytes": aggregate_after,
            "limit_bytes": aggregate_limit,
            "warning_threshold_bytes": aggregate_limit * WARNING_PERCENT // 100,
            "status": "LIMIT" if aggregate_after >= aggregate_limit else "WARNING" if aggregate_warning else "OK",
        },
        "filesystem": {
            "capacity_bytes": disk.total, "available_bytes": disk.free,
            "projected_available_bytes": free_after, "free_reserve_bytes": reserve,
            "reserve_breached": reserve_breach,
        },
        "accounting_basis": basis,
    }


def preflight_storage(
    graph_root: str | Path | None = None,
    *,
    project_id: str | None = None,
    projected_bytes: int = 0,
) -> dict[str, Any]:
    """Refuse a Graphify-owned write before it crosses any configured resource limit."""
    if project_id is not None:
        if not _valid_project_id(project_id):
            raise GraphifyRegistryError("storage preflight requires a valid registered project ID")
    snapshot = storage_usage(graph_root, project_id=project_id, projected_bytes=projected_bytes)
    if snapshot["project"] is not None and snapshot["project"]["projected_bytes"] >= snapshot["project"]["limit_bytes"]:
        raise GraphifyRegistryError("storage quota per-root hard pause: projected write exceeds the project limit")
    if snapshot["aggregate"]["projected_bytes"] >= snapshot["aggregate"]["limit_bytes"]:
        raise GraphifyRegistryError("storage quota aggregate hard pause: projected write exceeds the aggregate limit")
    if snapshot["filesystem"]["reserve_breached"]:
        raise GraphifyRegistryError("storage quota hard pause: projected write would cross the filesystem free-space reserve")
    return snapshot


def _without_semantic_credentials(environ: Mapping[str, str]) -> dict[str, str]:
    """Copy an environment without API credentials that could enable extraction."""
    safe = dict(environ)
    credential_names = {
        "ANTHROPIC_API_KEY", "CLAUDE_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY",
        "MOONSHOT_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY", "AZURE_OPENAI_API_KEY",
        "COHERE_API_KEY", "MISTRAL_API_KEY", "GROQ_API_KEY", "XAI_API_KEY",
        "OPENROUTER_API_KEY", "TOGETHER_API_KEY", "FIREWORKS_API_KEY", "PERPLEXITY_API_KEY",
    }
    for key in tuple(safe):
        upper = key.upper()
        if upper in credential_names or upper.endswith(("_API_KEY", "_API_TOKEN")):
            safe.pop(key, None)
    return safe


def _graphify_python_candidates(graphify_executable: str) -> list[str]:
    """Find local Python runtimes that can invoke the installed Graphify package."""
    candidates: list[str] = []
    try:
        executable_path = Path(graphify_executable).resolve(strict=True)
        with executable_path.open("rb") as stream:
            first_line = stream.readline(512).decode("utf-8", errors="replace").strip()
        if first_line.startswith("#!"):
            shebang = shlex.split(first_line[2:].strip())
            if shebang:
                if Path(shebang[0]).name.lower() == "env":
                    interpreter = next((part for part in shebang[1:] if not part.startswith("-")), None)
                    resolved = shutil.which(interpreter) if interpreter else None
                else:
                    resolved = shebang[0]
                if resolved:
                    candidates.append(resolved)
    except (OSError, UnicodeError, ValueError):
        pass
    candidates.extend([sys.executable, shutil.which("python3"), shutil.which("python")])
    return list(dict.fromkeys(candidate for candidate in candidates if candidate))


def _semantic_refresh_links(
    existing_links: Sequence[Mapping[str, Any]],
    semantic_edges: Sequence[Mapping[str, Any]],
    replaced_sources: Sequence[str],
    root: str | Path,
) -> list[dict[str, Any]]:
    """Keep unrelated and AST links while replacing refreshed semantic links.

    Graphify's ``to_json(original_links=...)`` preserves parallel edges, but it
    writes exactly the supplied list instead of the edges in the merged graph.
    A semantic refresh therefore has to replace links from refreshed documents
    in that list as well as replacing their nodes in the graph.
    """
    root_path = Path(root).resolve(strict=False)

    def source_key(value: Any) -> str | None:
        if not isinstance(value, str) or not value:
            return None
        path = Path(value)
        if path.is_absolute():
            try:
                return path.resolve(strict=False).relative_to(root_path).as_posix()
            except (OSError, RuntimeError, ValueError):
                return None
        return path.as_posix()

    def is_ast_tier(item: Mapping[str, Any]) -> bool:
        origin = item.get("_origin")
        if origin is not None:
            return origin == "ast"
        location = item.get("source_location")
        return isinstance(location, str) and re.match(r"^L\d", location) is not None

    replacements = {key for value in replaced_sources if (key := source_key(value))}
    merged: list[dict[str, Any]] = []
    for link in existing_links:
        key = source_key(link.get("source_file"))
        if key in replacements and not is_ast_tier(link):
            continue
        copied = dict(link)
        copied.pop("_origin", None)
        if key is not None:
            copied["source_file"] = key
        merged.append(copied)

    for edge in semantic_edges:
        key = source_key(edge.get("source_file"))
        if key not in replacements:
            raise GraphifyRegistryError(
                "semantic refresh edge is outside the refreshed source set"
            )
        copied = dict(edge)
        copied.pop("_origin", None)
        copied["source_file"] = key
        merged.append(copied)
    return merged


def _preserve_semantic_cache_for_refresh(
    root: Path,
    staged_output: Path,
    snapshot_path: Path,
    pending_sources: Sequence[str],
    graphify_executable: str,
    environ: Mapping[str, str],
    *,
    action: str,
) -> dict[str, Any]:
    """Capture and restore exact-source semantic cache hits around Graphify update.

    Graphify's native incremental update may remove semantic cache entries while
    rebuilding its code graph. AEC keeps only exact current cache hits in its
    staging directory and restores them after update so the normal semantic
    merge can validate and consume them. Missing, partial, oversized, or stale
    entries remain visible blockers.
    """
    requested = sorted({str(source) for source in pending_sources})
    if not requested:
        return {"status": "CURRENT", "sources": []}
    if action not in {"capture", "restore"}:
        return {"status": "BLOCKED", "reason": "unknown semantic cache preservation action"}

    prompt_candidates = [
        environ.get("AEC_GRAPHIFY_EXTRACTION_SPEC", ""),
        str(Path.home() / ".codex/skills/graphify/references/extraction-spec.md"),
        str(Path.home() / ".claude/skills/graphify/references/extraction-spec.md"),
        str(Path.home() / ".agents/skills/graphify/references/extraction-spec.md"),
    ]
    prompt_file = next(
        (candidate for candidate in prompt_candidates if candidate and Path(candidate).is_file()),
        "",
    )
    script = r'''import hashlib, json, os, sys
from pathlib import Path

action = sys.argv[1]
root = Path(sys.argv[2]).resolve(strict=True)
out = Path(sys.argv[3]).resolve(strict=True)
snapshot = Path(sys.argv[4])
requested = json.loads(sys.argv[5])
prompt_file = sys.argv[6] or None
max_snapshot_bytes = int(sys.argv[7])

def result(status, **fields):
    print(json.dumps({"status": status, **fields}, sort_keys=True))

try:
    sources = {}
    for value in requested:
        rel = Path(value)
        if rel.is_absolute() or ".." in rel.parts:
            result("BLOCKED", reason="semantic source path is not root-relative")
            raise SystemExit(0)
        original = root / rel
        resolved = original.resolve(strict=True)
        if original.is_symlink() or not resolved.is_relative_to(root) or not resolved.is_file():
            result("BLOCKED", reason="semantic source is not a contained regular file")
            raise SystemExit(0)
        if resolved.stat().st_size > 32 * 1024 * 1024:
            result("BLOCKED", reason="semantic source exceeds the bounded cache-preservation read limit")
            raise SystemExit(0)
        sources[rel.as_posix()] = resolved

    import graphify.cache as graphify_cache
    from graphify.cache import check_semantic_cache, save_semantic_cache

    files = [str(sources[name]) for name in sorted(sources)]
    options = {"root": root, "cache_root": out}
    if prompt_file:
        options["prompt_file"] = prompt_file

    if action == "capture":
        cache_layout = "canonical"
        nodes, edges, hyperedges, uncached = check_semantic_cache(files, **options)
        if uncached:
            # Older AEC cache writes used a relative GRAPHIFY_OUT together with
            # an explicit cache_root, which placed entries one graphify-out
            # directory deeper. Read that layout only as a migration source;
            # the restore phase always writes the canonical absolute output.
            original_graphify_out = graphify_cache._GRAPHIFY_OUT
            try:
                graphify_cache._GRAPHIFY_OUT = "graphify-out"
                nodes, edges, hyperedges, uncached = check_semantic_cache(files, **options)
            finally:
                graphify_cache._GRAPHIFY_OUT = original_graphify_out
            if uncached:
                result(
                    "BLOCKED",
                    reason="current semantic cache entries are missing before native update",
                    missing_sources=requested,
                )
                raise SystemExit(0)
            cache_layout = "legacy_nested"
        source_hashes = {
            name: hashlib.sha256(path.read_bytes()).hexdigest()
            for name, path in sources.items()
        }
        payload = json.dumps({
            "source_hashes": source_hashes,
            "nodes": nodes,
            "edges": edges,
            "hyperedges": hyperedges,
            "source_cache_layout": cache_layout,
        }, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(payload) > max_snapshot_bytes:
            result("BLOCKED", reason="verified semantic cache snapshot exceeds its bounded size")
            raise SystemExit(0)
        if snapshot.is_symlink() or not snapshot.parent.is_dir():
            result("BLOCKED", reason="semantic cache snapshot location is unsafe")
            raise SystemExit(0)
        temporary = snapshot.with_name(snapshot.name + ".tmp")
        if temporary.is_symlink():
            result("BLOCKED", reason="semantic cache snapshot temporary path is unsafe")
            raise SystemExit(0)
        with temporary.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, snapshot)
        result(
            "CAPTURED",
            source_count=len(sources),
            node_count=len(nodes),
            edge_count=len(edges),
            source_cache_layout=cache_layout,
        )
        raise SystemExit(0)

    if snapshot.is_symlink() or not snapshot.is_file() or snapshot.stat().st_size > max_snapshot_bytes:
        result("BLOCKED", reason="verified semantic cache snapshot is unavailable or oversized")
        raise SystemExit(0)
    data = json.loads(snapshot.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not all(
        isinstance(data.get(key), list) for key in ("nodes", "edges", "hyperedges")
    ):
        result("BLOCKED", reason="verified semantic cache snapshot has an invalid schema")
        raise SystemExit(0)
    expected_hashes = data.get("source_hashes")
    if not isinstance(expected_hashes, dict) or set(expected_hashes) != set(sources):
        result("BLOCKED", reason="verified semantic cache snapshot source set changed")
        raise SystemExit(0)
    for name, path in sources.items():
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if expected_hashes.get(name) != digest:
            result("BLOCKED", reason="semantic source changed during native update", source=name)
            raise SystemExit(0)
    saved = save_semantic_cache(
        data["nodes"], data["edges"], data["hyperedges"],
        root=root,
        allowed_source_files=files,
        prompt_file=prompt_file,
        cache_root=out,
    )
    if saved != len(sources):
        result("BLOCKED", reason="Graphify did not restore every verified semantic cache entry", saved=saved)
        raise SystemExit(0)
    _, _, _, uncached = check_semantic_cache(files, **options)
    if uncached:
        result("BLOCKED", reason="restored semantic cache entries did not validate", missing_sources=requested)
        raise SystemExit(0)
    snapshot.unlink()
    result(
        "RESTORED",
        source_count=len(sources),
        node_count=len(data["nodes"]),
        edge_count=len(data["edges"]),
        source_cache_layout=data.get("source_cache_layout", "canonical"),
    )
except SystemExit:
    raise
except Exception as exc:
    result("BLOCKED", reason=f"semantic cache preservation failed: {type(exc).__name__}: {exc}")
'''

    env = _without_semantic_credentials(environ)
    env.update({"GRAPHIFY_OUT": str(staged_output), "GRAPHIFY_NO_TIPS": "1"})
    if prompt_file:
        env["AEC_GRAPHIFY_EXTRACTION_SPEC"] = prompt_file
    last_reason = "Graphify semantic cache runtime is unavailable"
    for python in _graphify_python_candidates(graphify_executable):
        try:
            run = subprocess.run(
                [
                    python, "-c", script, action, str(root), str(staged_output),
                    str(snapshot_path), json.dumps(requested), prompt_file,
                    str(MAX_SEMANTIC_CACHE_SNAPSHOT_BYTES),
                ],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=300,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            last_reason = str(exc)
            continue
        payload = None
        for line in reversed([line.strip() for line in run.stdout.splitlines() if line.strip()]):
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, Mapping) and parsed.get("status") in {"CAPTURED", "RESTORED", "BLOCKED"}:
                payload = dict(parsed)
                break
        if payload is not None:
            if run.returncode != 0 and payload.get("status") != "BLOCKED":
                return {"status": "BLOCKED", "reason": "Graphify cache preservation process exited unsuccessfully"}
            return payload
        last_reason = (run.stderr or run.stdout or last_reason)[-1200:].strip()
    return {"status": "BLOCKED", "reason": last_reason, "missing_sources": requested}


def _merge_cached_semantic_documents(
    root: Path,
    staged_output: Path,
    pending_sources: Sequence[str],
    graphify_executable: str,
    environ: Mapping[str, str],
) -> dict[str, Any]:
    """Merge exact-source Graphify semantic cache hits into a staged graph.

    Graphify's native ``update`` command refreshes code only. A host agent can
    extract changed documents into Graphify's cache; this helper then applies
    those verified cache entries with Graphify's own tier-aware merge and
    manifest APIs. Cache misses or incomplete per-file output remain blockers.
    """
    requested = sorted({str(source) for source in pending_sources})
    if not requested:
        return {"status": "CURRENT", "merged_sources": []}
    cache_dir = staged_output / "cache" / "semantic"
    if cache_dir.is_symlink() or not cache_dir.is_dir():
        return {
            "status": "BLOCKED",
            "reason": "Graphify semantic cache is unavailable",
            "missing_sources": requested,
        }

    prompt_candidates = [
        environ.get("AEC_GRAPHIFY_EXTRACTION_SPEC", ""),
        str(Path.home() / ".codex/skills/graphify/references/extraction-spec.md"),
        str(Path.home() / ".claude/skills/graphify/references/extraction-spec.md"),
        str(Path.home() / ".agents/skills/graphify/references/extraction-spec.md"),
    ]
    prompt_file = next(
        (candidate for candidate in prompt_candidates if candidate and Path(candidate).is_file()),
        "",
    )
    script = r'''import hashlib, json, sys
from pathlib import Path

root = Path(sys.argv[1]).resolve(strict=True)
out = Path(sys.argv[2]).resolve(strict=True)
requested = json.loads(sys.argv[3])
prompt_file = sys.argv[4] or None
aec_scripts = Path(sys.argv[5]).resolve(strict=True)

def result(status, **fields):
    print(json.dumps({"status": status, **fields}, sort_keys=True))

try:
    sources = {}
    before_hashes = {}
    for value in requested:
        rel = Path(value)
        if rel.is_absolute() or ".." in rel.parts:
            result("BLOCKED", reason="semantic source path is not root-relative", source=value)
            raise SystemExit(0)
        original = root / rel
        resolved = original.resolve(strict=True)
        if original.is_symlink() or not resolved.is_relative_to(root) or not resolved.is_file():
            result("BLOCKED", reason="semantic source is not a contained regular file", source=value)
            raise SystemExit(0)
        normalized = rel.as_posix()
        sources[normalized] = resolved
        before_hashes[normalized] = hashlib.md5(resolved.read_bytes(), usedforsecurity=False).hexdigest()

    from graphify.cache import check_semantic_cache
    from graphify.build import build_merge
    from graphify.cluster import cluster
    from graphify.export import to_json
    from graphify.detect import detect, save_manifest
    from graphify.cli import _stamped_manifest_files

    if not (aec_scripts / "graphify_registry.py").is_file():
        result("BLOCKED", reason="AEC Graphify registry module is unavailable", module_root=str(aec_scripts))
        raise SystemExit(0)
    sys.path.insert(0, str(aec_scripts))
    from graphify_registry import _semantic_refresh_links

    files = [str(sources[name]) for name in sorted(sources)]
    options = {"root": root, "cache_root": out}
    if prompt_file:
        options["prompt_file"] = prompt_file
    nodes, edges, hyperedges, uncached = check_semantic_cache(files, **options)
    if uncached:
        result(
            "BLOCKED",
            reason="current semantic cache entries are missing",
            missing_sources=sorted(Path(value).relative_to(root).as_posix() for value in uncached),
            cache_root=str(out),
            prompt_file=prompt_file,
        )
        raise SystemExit(0)

    def source_key(item):
        value = item.get("source_file")
        if not isinstance(value, str) or not value:
            return None
        path = Path(value)
        if path.is_absolute():
            try:
                return path.resolve(strict=False).relative_to(root).as_posix()
            except (OSError, ValueError):
                return None
        return path.as_posix()

    node_counts = {name: 0 for name in sources}
    for node in nodes:
        key = source_key(node)
        if key not in node_counts or not isinstance(node.get("id"), str) or not node.get("id"):
            result("BLOCKED", reason="semantic cache contains an invalid or out-of-scope node", source=key)
            raise SystemExit(0)
        node_counts[key] += 1
        node["_origin"] = "semantic"
    for edge in edges:
        key = source_key(edge)
        if key not in node_counts:
            result("BLOCKED", reason="semantic cache contains an invalid or out-of-scope edge", source=key)
            raise SystemExit(0)
        edge["_origin"] = "semantic"
    if any(count == 0 for count in node_counts.values()):
        result("BLOCKED", reason="semantic cache has no nodes for one or more changed documents", empty_sources=sorted(name for name, count in node_counts.items() if count == 0))
        raise SystemExit(0)

    extraction = {"nodes": nodes, "edges": edges, "hyperedges": hyperedges, "input_tokens": 0, "output_tokens": 0}
    graph_path = out / "graph.json"
    old_data = json.loads(graph_path.read_text(encoding="utf-8"))
    graph = build_merge([extraction], graph_path=graph_path, root=root)
    merged_links = _semantic_refresh_links(
        old_data.get("links") or old_data.get("edges") or [],
        edges,
        sorted(sources),
        root,
    )
    communities = cluster(graph, cache_dir=out / "cache")
    written = to_json(
        graph,
        communities,
        str(graph_path),
        force=True,
        built_at_commit=old_data.get("built_at_commit"),
        original_links=merged_links,
    )
    if not written:
        result("BLOCKED", reason="Graphify refused to write the merged semantic graph")
        raise SystemExit(0)

    for name, path in sources.items():
        if hashlib.md5(path.read_bytes(), usedforsecurity=False).hexdigest() != before_hashes[name]:
            result("BLOCKED", reason="semantic source changed while refresh was staged", source=name)
            raise SystemExit(0)

    detected = detect(root, cache_root=out)
    selected_by_type = {"document": [], "paper": [], "image": []}
    for category in selected_by_type:
        for candidate in detected.get("files", {}).get(category, []):
            candidate_path = Path(candidate)
            if not candidate_path.is_absolute():
                candidate_path = root / candidate_path
            try:
                rel = candidate_path.resolve(strict=True).relative_to(root).as_posix()
            except (OSError, ValueError):
                continue
            if rel in sources:
                selected_by_type[category].append(str(sources[rel]))
    classified = {Path(value).resolve(strict=True).relative_to(root).as_posix() for values in selected_by_type.values() for value in values}
    if classified != set(sources):
        result("BLOCKED", reason="Graphify detector did not classify every changed semantic source", missing_sources=sorted(set(sources) - classified))
        raise SystemExit(0)
    manifest_files = _stamped_manifest_files(selected_by_type, extraction, root)
    stamped = set()
    for values in manifest_files.values():
        for value in values:
            path = Path(value)
            if path.is_absolute():
                try:
                    stamped.add(path.resolve(strict=True).relative_to(root).as_posix())
                except (OSError, ValueError):
                    continue
            else:
                stamped.add(path.as_posix())
    if stamped != set(sources):
        result("BLOCKED", reason="Graphify manifest filter did not stamp every complete semantic extraction", missing_sources=sorted(set(sources) - stamped))
        raise SystemExit(0)
    save_manifest(manifest_files, manifest_path=str(out / "manifest.json"), kind="semantic", root=root)
    result("MERGED", merged_sources=sorted(sources), node_count=len(nodes), edge_count=len(edges))
except SystemExit:
    raise
except Exception as exc:
    result("BLOCKED", reason=f"Graphify semantic cache merge failed: {type(exc).__name__}: {exc}")
'''

    env = _without_semantic_credentials(environ)
    env.update({"GRAPHIFY_OUT": str(staged_output), "GRAPHIFY_NO_TIPS": "1"})
    if prompt_file:
        env["AEC_GRAPHIFY_EXTRACTION_SPEC"] = prompt_file
    aec_scripts = Path(__file__).resolve(strict=True).parent
    last_reason = "Graphify semantic cache runtime is unavailable"
    for python in _graphify_python_candidates(graphify_executable):
        try:
            run = subprocess.run(
                [python, "-c", script, str(root), str(staged_output), json.dumps(requested), prompt_file, str(aec_scripts)],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=300,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            last_reason = str(exc)
            continue
        lines = [line.strip() for line in run.stdout.splitlines() if line.strip()]
        payload = None
        for line in reversed(lines):
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, Mapping) and parsed.get("status") in {"MERGED", "BLOCKED"}:
                payload = dict(parsed)
                break
        if payload is not None:
            if run.returncode != 0 and payload.get("status") == "MERGED":
                return {"status": "BLOCKED", "reason": "Graphify semantic merge process exited unsuccessfully"}
            return payload
        last_reason = (run.stderr or run.stdout or last_reason)[-1200:].strip()
    return {"status": "BLOCKED", "reason": last_reason, "missing_sources": requested}


def _run_graphify_detect(
    root: Path,
    staged_output: Path,
    graphify_executable: str,
    environ: Mapping[str, str],
) -> str | None:
    """Refresh compact Graphify coverage metadata in an external staging directory.

    Return a blocker string if the installed Graphify detector cannot provide a
    valid count. Detection is local-only and the helper verifies its output path
    before writing, so source roots remain untouched.
    """
    detect_path = staged_output / ".graphify_detect.json"
    if detect_path.is_symlink() or (detect_path.exists() and not detect_path.is_file()):
        raise GraphifyRegistryError("Graphify coverage metadata path is not a regular file")
    detect_path.unlink(missing_ok=True)

    script = r'''# AEC_GRAPHIFY_DETECT
import json, os, sys, tempfile
from pathlib import Path
from graphify.detect import detect
from graphify.paths import out_path
from graphify.watch import _read_build_excludes, _read_build_gitignore

root = Path(sys.argv[1]).resolve(strict=True)
expected_out = Path(sys.argv[2]).resolve(strict=True)
output = out_path()
if output.is_symlink() or output.resolve(strict=True) != expected_out:
    raise SystemExit("Graphify detection output escaped its external staging directory")
result = detect(
    root,
    extra_excludes=_read_build_excludes(output),
    gitignore=_read_build_gitignore(output),
)
file_count = result.get("total_files")
word_count = result.get("total_words")
if isinstance(file_count, bool) or not isinstance(file_count, int) or file_count < 0:
    raise SystemExit("Graphify detector returned an invalid file count")
if isinstance(word_count, bool) or not isinstance(word_count, int) or word_count < 0:
    raise SystemExit("Graphify detector returned an invalid word count")
sidecar = output / ".graphify_detect.json"
fd, temporary = tempfile.mkstemp(prefix=".aec-detect-", suffix=".tmp", dir=output)
try:
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump({"total_files": file_count, "total_words": word_count}, stream, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, sidecar)
except BaseException:
    try:
        os.unlink(temporary)
    except OSError:
        pass
    raise
print(json.dumps({"total_files": file_count, "total_words": word_count}))
'''
    env = _without_semantic_credentials(environ)
    env.update({"GRAPHIFY_OUT": str(staged_output), "GRAPHIFY_NO_TIPS": "1"})
    last_error = "Graphify detector did not produce valid coverage metadata"
    for python in _graphify_python_candidates(graphify_executable):
        try:
            run = subprocess.run(
                [python, "-c", script, str(root), str(staged_output)],
                cwd=root, env=env, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=300,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            last_error = str(exc)
            continue
        if run.returncode != 0:
            last_error = (run.stderr or run.stdout or last_error)[-1000:].strip()
            continue
        if detect_path.is_symlink() or not detect_path.is_file():
            continue
        try:
            data = json.loads(detect_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            data = None
        if isinstance(data, Mapping):
            file_count = data.get("total_files")
            word_count = data.get("total_words")
            if (
                isinstance(file_count, int) and not isinstance(file_count, bool) and file_count >= 0
                and isinstance(word_count, int) and not isinstance(word_count, bool) and word_count >= 0
            ):
                return None
        if detect_path.exists() and not detect_path.is_symlink() and detect_path.is_file():
            detect_path.unlink()
    return last_error or "Graphify detector runtime is unavailable"


def _coverage_complete(snapshot: Mapping[str, Any]) -> bool:
    coverage = snapshot.get("coverage")
    if not isinstance(coverage, Mapping):
        return False
    for field in ("file_count", "word_count"):
        value = coverage.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            return False
    return True


def _without_refresh_metadata(rows: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    metadata_paths = {".graphify_detect.json", "needs_update"}
    return [row for row in rows if row.get("path") not in metadata_paths]


def _sync_detect_sidecar(staged_output: Path, active_output: Path, graph_root: Path, project_id: str) -> None:
    """Persist metadata-only detection changes without snapshotting the full graph."""
    staged_path = staged_output / ".graphify_detect.json"
    active_path = active_output / ".graphify_detect.json"
    if active_path.is_symlink() or (active_path.exists() and not active_path.is_file()):
        raise GraphifyRegistryError("active Graphify coverage metadata path is not a regular file")
    if staged_path.exists():
        if staged_path.is_symlink() or not staged_path.is_file():
            raise GraphifyRegistryError("staged Graphify coverage metadata path is not a regular file")
        try:
            metadata = json.loads(staged_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise GraphifyRegistryError("staged Graphify coverage metadata is unreadable") from exc
        if not _coverage_complete({"coverage": {
            "file_count": metadata.get("total_files") if isinstance(metadata, Mapping) else None,
            "word_count": metadata.get("total_words") if isinstance(metadata, Mapping) else None,
        }}):
            raise GraphifyRegistryError("staged Graphify coverage metadata is incomplete")
        preflight_storage(graph_root, project_id=project_id, projected_bytes=staged_path.stat().st_size + 64 * 1024)
        _write_json_atomic(active_path, metadata)
    elif active_path.exists():
        active_path.unlink()


def _validate_semantic_pending_marker(path: Path) -> None:
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise GraphifyRegistryError("Graphify pending marker must be a regular file")
    if not path.exists():
        return
    try:
        size = path.stat().st_size
        contents = path.read_bytes() if size in {2, 3} else b""
    except OSError as exc:
        raise GraphifyRegistryError("Graphify pending marker is unreadable") from exc
    if contents not in {b"1\n", b"1\r\n"}:
        raise GraphifyRegistryError("Graphify pending marker has unrecognized contents")


def _create_semantic_pending_marker(path: Path) -> None:
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        _validate_semantic_pending_marker(path)
        return
    with os.fdopen(fd, "wb") as stream:
        stream.write(b"1\n")
        stream.flush()
        os.fsync(stream.fileno())


def _set_semantic_pending_marker(output: Path, pending: bool) -> None:
    marker = output / "needs_update"
    _validate_semantic_pending_marker(marker)
    if pending and not marker.exists():
        _create_semantic_pending_marker(marker)
    elif not pending and marker.exists():
        marker.unlink()


def _sync_semantic_pending_marker(staged_output: Path, active_output: Path) -> None:
    staged_marker = staged_output / "needs_update"
    active_marker = active_output / "needs_update"
    _validate_semantic_pending_marker(staged_marker)
    _validate_semantic_pending_marker(active_marker)
    if staged_marker.exists() and not active_marker.exists():
        _create_semantic_pending_marker(active_marker)
    elif not staged_marker.exists() and active_marker.exists():
        active_marker.unlink()


def _graph_snapshot(graph_path: Path, project_id: str, graph_root: Path) -> dict[str, Any]:
    if not graph_path.exists():
        return {
            "status": "MISSING_SHARD", "freshness": "MISSING", "graph_sha256": None,
            "graph_revision": None, "node_count": None, "edge_count": None,
            "coverage": {"file_count": None, "word_count": None, "observed_at": None},
        }
    if graph_path.is_symlink():
        raise GraphifyRegistryError("Graphify shard graph.json cannot be a symlink")
    size = graph_path.stat().st_size
    if size > PER_ROOT_LIMIT_BYTES:
        raise GraphifyRegistryError("Graphify graph.json exceeds the per-root size limit")
    digest = hashlib.sha256()
    with graph_path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    try:
        data = json.loads(graph_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise GraphifyRegistryError("registered Graphify shard is not readable graph JSON") from exc
    nodes = data.get("nodes") if isinstance(data, dict) else None
    edges = data.get("links", data.get("edges", [])) if isinstance(data, dict) else None
    metadata = data.get("graph", {}) if isinstance(data, dict) else {}
    if not isinstance(nodes, list) or not isinstance(edges, list) or not isinstance(metadata, Mapping):
        raise GraphifyRegistryError("registered Graphify shard has an invalid graph shape")
    revision = metadata.get("graphify_version") or metadata.get("schema_version")
    detect_path = graph_path.parent / ".graphify_detect.json"
    detect_data: Mapping[str, Any] = {}
    if detect_path.exists() and not detect_path.is_symlink():
        try:
            loaded = json.loads(detect_path.read_text(encoding="utf-8"))
            if isinstance(loaded, Mapping):
                detect_data = loaded
        except (OSError, UnicodeError, json.JSONDecodeError):
            detect_data = {}
    file_count = detect_data.get("total_files")
    word_count = detect_data.get("total_words")
    if isinstance(file_count, bool) or not isinstance(file_count, int) or file_count < 0:
        file_count = None
    if isinstance(word_count, bool) or not isinstance(word_count, int) or word_count < 0:
        word_count = None
    return {
        "status": "READY", "freshness": "UNKNOWN", "graph_sha256": digest.hexdigest(),
        "graph_revision": str(revision) if revision is not None else None,
        "node_count": len(nodes), "edge_count": len(edges),
        "coverage": {"file_count": file_count, "word_count": word_count,
                     "observed_at": detect_data.get("observed_at") if _valid_timestamp(detect_data.get("observed_at")) else None},
    }


def save_registry(
    registry: Mapping[str, Any],
    registry_path: str | Path | None = None,
    *,
    graph_root: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
    home: str | Path | None = None,
) -> None:
    validate_registry(registry)
    try:
        payload = json.dumps(registry, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    except (TypeError, ValueError) as exc:
        raise GraphifyRegistryError("parent registry values must be JSON serializable") from exc
    encoded_payload = payload.encode("utf-8")
    if len(encoded_payload) > MAX_REGISTRY_BYTES:
        raise GraphifyRegistryError("parent registry exceeds the 16 MiB metadata limit")
    base, path = _registry_file(registry_path, graph_root, environ, home)
    for row in registry["roots"]:
        _ensure_graph_root_external(row["root_path"], base)
    parent_payload = _parent_graph_payload(registry)
    parent_encoded = (json.dumps(parent_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    preflight_storage(base, projected_bytes=len(encoded_payload) + len(parent_encoded))
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Recheck after directory creation so a symlinked parent cannot redirect a write.
    resolved_parent = path.parent.resolve(strict=True)
    try:
        resolved_parent.relative_to(base)
    except ValueError as exc:
        raise GraphifyRegistryError("parent registry directory escapes external Graphify storage") from exc
    fd, temporary = tempfile.mkstemp(prefix=".registry-", suffix=".tmp", dir=resolved_parent)
    try:
        if hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(encoded_payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, resolved_parent / path.name)
        try:
            dir_fd = os.open(resolved_parent, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass
    except BaseException:
        try:
            os.close(fd)
        except OSError:
            pass
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    # The registry is authoritative. If the derived graph write fails, callers
    # see the error and parent_graph_status() reports STALE until a later sync.
    _sync_parent_graph(registry, base)


def register_root(
    root: str | Path,
    *,
    label: str | None = None,
    source_observed_at: str | None = None,
    registry_path: str | Path | None = None,
    graph_root: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
    home: str | Path | None = None,
) -> dict[str, Any]:
    canonical = canonical_root(root, strict=True)
    if source_observed_at is not None and not _valid_timestamp(source_observed_at):
        raise GraphifyRegistryError("source observation time must be a timezone-aware ISO timestamp")
    base, path = _registry_file(registry_path, graph_root, environ, home)
    _ensure_graph_root_external(canonical, base)
    with _registry_write_lock(base):
        return _register_root_unlocked(
            canonical, label=label, registry_path=path, graph_root=base,
            environ=environ, home=home, source_observed_at=source_observed_at,
        )


def _register_root_unlocked(
    root: str | Path,
    *,
    label: str | None = None,
    source_observed_at: str | None = None,
    registry_path: str | Path | None = None,
    graph_root: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
    home: str | Path | None = None,
) -> dict[str, Any]:
    canonical = canonical_root(root, strict=True)
    project_id = project_id_for_root(canonical)
    base, path = _registry_file(registry_path, graph_root, environ, home)
    # Refuse a project-local data plane before mkdir, quota checks, or any other
    # operation can leave a directory behind inside the source checkout.
    _ensure_graph_root_external(canonical, base)
    registry = load_registry(path, graph_root=base)
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    relative_shard = f"{project_id}/graphify-out/graph.json"
    shard_dir = base / project_id
    if shard_dir.is_symlink():
        raise GraphifyRegistryError("Graphify shard directory cannot be a symlink")
    if (shard_dir / "graphify-out").is_symlink():
        raise GraphifyRegistryError("Graphify output directory cannot be a symlink")
    shard_path = validate_contained_path(base, base / relative_shard, allow_missing=True)
    existing = next((row for row in registry["roots"] if row["project_id"] == project_id), None)
    snapshot = _graph_snapshot(shard_path, project_id, base)
    quota_state = storage_usage(base, project_id=project_id)
    allocated = quota_state["project"]["allocated_bytes"] if quota_state["project"] else None
    quota_status = quota_state["status"]
    if quota_status == "OK" and snapshot["status"] == "MISSING_SHARD":
        quota_status = "MISSING"
    if source_observed_at is not None and snapshot["status"] == "READY":
        snapshot["freshness"] = "CURRENT"
        snapshot["coverage"]["observed_at"] = source_observed_at
    record = {
        "project_id": project_id,
        "root_path": str(canonical),
        "label": label if label is not None else (existing.get("label") if existing else canonical.name),
        "shard_path": relative_shard,
        **snapshot,
        "quota": {"allocated_bytes": allocated, "limit_bytes": quota_state["project"]["limit_bytes"], "status": quota_status},
        "node_refs": list(existing.get("node_refs", [])) if existing else [],
    }
    # Preserve each link's epistemic status. Graph and source freshness are
    # derived from hashes at query time, so a refresh cannot erase provenance.
    if existing:
        registry["roots"] = [record if row["project_id"] == project_id else row for row in registry["roots"]]
    else:
        registry["roots"].append(record)
    registry["updated_at"] = _timestamp()
    save_registry(registry, path, graph_root=base)
    return record


def resolve_registered_root(
    root: str | Path,
    *,
    registry_path: str | Path | None = None,
    graph_root: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
    home: str | Path | None = None,
) -> dict[str, Any]:
    base, path = _registry_file(registry_path, graph_root, environ, home)
    registry = load_registry(path, graph_root=base)
    supplied = Path(root).expanduser()
    if supplied.exists():
        canonical_text = _canonical_identity_text(supplied, strict=True)
    else:
        canonical_text = _canonical_identity_text_from_string(str(supplied if supplied.is_absolute() else supplied.absolute()))
    project_id = _hash_identity_text(canonical_text)
    record = next((row for row in registry["roots"] if row["project_id"] == project_id), None)
    if record is None:
        raise GraphifyRegistryError("project root is not explicitly registered")
    result = dict(record)
    result["resolved_shard_path"] = str((base / record["shard_path"]).resolve(strict=False))
    if not Path(record["root_path"]).is_dir():
        result["resolution_status"] = "MISSING_ROOT"
        return result
    raw_shard_path = base / record["shard_path"]
    shard_dir = base / record["project_id"]
    if shard_dir.is_symlink() or raw_shard_path.is_symlink():
        raise GraphifyRegistryError("registered Graphify shard path cannot be a symlink")
    shard_path = validate_contained_path(base, raw_shard_path, allow_missing=True)
    if not shard_path.is_file():
        result["resolution_status"] = "MISSING_SHARD"
        return result
    digest = hashlib.sha256()
    with shard_path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    current_hash = digest.hexdigest()
    if record.get("graph_sha256") != current_hash:
        result["resolution_status"] = "STALE"
        return result
    result["resolution_status"] = "READY"
    return result


def _shard_graph_path(graph_root: Path, record: Mapping[str, Any]) -> Path:
    relative = record.get("shard_path")
    if not isinstance(relative, str) or relative != f"{record.get('project_id')}/graphify-out/graph.json":
        raise GraphifyRegistryError("registered shard path is not canonical")
    shard_dir = graph_root / str(record.get("project_id"))
    raw = graph_root / relative
    if shard_dir.is_symlink() or raw.is_symlink():
        raise GraphifyRegistryError("registered Graphify shard path cannot be a symlink")
    if (shard_dir / "graphify-out").is_symlink():
        raise GraphifyRegistryError("registered Graphify output directory cannot be a symlink")
    path = validate_contained_path(graph_root, raw, allow_missing=True)
    if path.exists() and not path.is_file():
        raise GraphifyRegistryError("registered graph path is not a regular file")
    return path


def _read_graph_data(graph_path: Path) -> dict[str, Any]:
    if graph_path.is_symlink():
        raise GraphifyRegistryError("Graphify shard graph.json cannot be a symlink")
    if not graph_path.is_file():
        raise GraphifyRegistryError(f"Graphify shard is missing: {graph_path}")
    if graph_path.stat().st_size > PER_ROOT_LIMIT_BYTES:
        raise GraphifyRegistryError("Graphify graph.json exceeds the per-root size limit")
    try:
        data = json.loads(graph_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise GraphifyRegistryError("Graphify shard is not readable graph JSON") from exc
    if not isinstance(data, dict) or not isinstance(data.get("nodes"), list):
        raise GraphifyRegistryError("Graphify shard has an invalid node list")
    if not isinstance(data.get("links", data.get("edges", [])), list):
        raise GraphifyRegistryError("Graphify shard has an invalid edge list")
    return data


def _graph_source_relative(root: str | Path, value: Any) -> str:
    if not isinstance(value, str) or not value:
        raise GraphifyRegistryError("Graphify node has no source_file")
    path = Path(value)
    if path.is_absolute():
        try:
            path = path.resolve(strict=False).relative_to(canonical_root(root)).as_posix()
        except ValueError as exc:
            raise GraphifyRegistryError("Graphify node source_file escapes its registered root") from exc
        return _relative_source_path(path)
    return _relative_source_path(value)


def _is_sensitive_source(relative: str) -> bool:
    parts = Path(relative).parts
    lowered = [part.casefold() for part in parts]
    if any(part in _SENSITIVE_DIRS for part in lowered):
        return True
    filename = lowered[-1] if lowered else ""
    if filename.startswith(".env") or Path(filename).suffix in {".pem", ".p12", ".pfx", ".key", ".kdbx"}:
        return True
    return bool(_SENSITIVE_SOURCE.search(filename))


def _verified_source_path(root: str | Path, relative: str) -> Path:
    if _is_sensitive_source(relative):
        raise GraphifyRegistryError("sensitive files cannot be used as cross-shard evidence")
    canonical = canonical_root(root, strict=True)
    candidate = canonical / relative
    current = canonical
    for part in Path(relative).parts:
        current = current / part
        if current.is_symlink():
            raise GraphifyRegistryError("symlinked source files cannot be used as cross-shard evidence")
    resolved = validate_contained_path(canonical, candidate, allow_missing=False)
    if not resolved.is_file():
        raise GraphifyRegistryError("cross-shard source evidence must be a regular file")
    if resolved.stat().st_size > MAX_LINK_SOURCE_BYTES:
        raise GraphifyRegistryError("cross-shard source evidence exceeds the 32 MiB limit")
    return resolved


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _semantic_pending_documents(root: str | Path, graph_path: Path) -> list[str]:
    """Return pending indexed or explicitly included semantic sources.

    Manifest sources are checked without crawling. For AEC only, also detect new
    top-level Markdown files under the explicitly included architecture-update
    directory so their exact-source caches can be captured before native update.
    The Graphify manifest stores MD5 content hashes for change detection.
    """
    manifest_path = graph_path.parent / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        return ["UNVERIFIED_MANIFEST"]
    try:
        if manifest_path.stat().st_size > MAX_REGISTRY_BYTES:
            return ["UNVERIFIED_MANIFEST"]
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return ["UNVERIFIED_MANIFEST"]
    if not isinstance(manifest, Mapping):
        return ["UNVERIFIED_MANIFEST"]
    canonical = canonical_root(root, strict=True)
    pending: list[str] = []
    manifest_sources: set[str] = set()
    for source, stamp in manifest.items():
        if not isinstance(source, str) or not isinstance(stamp, Mapping):
            continue
        path = Path(source)
        if path.is_absolute() or path.suffix.lower() not in _SEMANTIC_SUFFIXES:
            continue
        try:
            relative = _relative_source_path(source)
        except GraphifyRegistryError:
            continue
        if _is_sensitive_source(relative):
            continue
        manifest_sources.add(relative)
        try:
            resolved = _verified_source_path(canonical, relative)
            if resolved.stat().st_size > MAX_LINK_SOURCE_BYTES:
                pending.append(relative)
                continue
            expected = stamp.get("semantic_hash")
            # Graphify uses a 32-character MD5 here; accept only its stamp shape.
            if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{32}", expected):
                pending.append(relative)
                continue
            digest = hashlib.md5(usedforsecurity=False)
            with resolved.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(block)
            if digest.hexdigest() != expected:
                pending.append(relative)
        except (OSError, GraphifyRegistryError):
            pending.append(relative)
    if canonical == canonical_root(_AEC_SOURCE_ROOT, strict=True):
        architecture_updates = canonical / "docs" / "architecture-updates"
        if architecture_updates.is_dir() and not architecture_updates.is_symlink():
            for candidate in sorted(architecture_updates.glob("*.md")):
                try:
                    relative = candidate.relative_to(canonical).as_posix()
                except ValueError:
                    continue
                if relative in manifest_sources or _is_sensitive_source(relative):
                    continue
                try:
                    _verified_source_path(canonical, relative)
                except (OSError, GraphifyRegistryError):
                    continue
                pending.append(relative)
    return sorted(set(pending))


def _manifest_pending_sources(root: str | Path, graph_path: Path) -> list[str]:
    """Return every indexed source whose current bytes are not manifest-verified.

    The Graphify manifest is the freshness boundary for code and semantic inputs.
    Verify only its listed, non-sensitive paths inside the selected root, and also
    require every source referenced by a graph node to have a usable manifest row.
    """
    manifest_path = graph_path.parent / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        return ["UNVERIFIED_MANIFEST"]
    try:
        if manifest_path.stat().st_size > MAX_REGISTRY_BYTES:
            return ["UNVERIFIED_MANIFEST"]
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return ["UNVERIFIED_MANIFEST"]
    if not isinstance(manifest, Mapping):
        return ["UNVERIFIED_MANIFEST"]

    canonical = canonical_root(root, strict=True)
    pending: set[str] = set()
    verified_rows: set[str] = set()
    for source, stamp in manifest.items():
        if not isinstance(source, str) or not isinstance(stamp, Mapping):
            pending.add("UNVERIFIED_MANIFEST")
            continue
        try:
            relative = _relative_source_path(source)
        except GraphifyRegistryError:
            pending.add("UNVERIFIED_MANIFEST")
            continue
        if _is_sensitive_source(relative):
            continue
        verified_rows.add(relative)
        expected_primary = "semantic_hash" if Path(relative).suffix.lower() in _SEMANTIC_SUFFIXES else "ast_hash"
        primary = stamp.get(expected_primary)
        if not isinstance(primary, str) or not re.fullmatch(r"[0-9a-f]{32}", primary):
            pending.add(relative)
            continue
        expected_hashes = [primary]
        for field in ("ast_hash", "semantic_hash"):
            value = stamp.get(field)
            if field == expected_primary or value in (None, ""):
                continue
            if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{32}", value):
                pending.add(relative)
                continue
            expected_hashes.append(value)
        try:
            resolved = _verified_source_path(canonical, relative)
            if resolved.stat().st_size > MAX_LINK_SOURCE_BYTES:
                pending.add(relative)
                continue
            digest = hashlib.md5(usedforsecurity=False)
            with resolved.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(block)
            if any(digest.hexdigest() != expected for expected in expected_hashes):
                pending.add(relative)
        except (OSError, GraphifyRegistryError):
            pending.add(relative)

    try:
        graph_data = _read_graph_data(graph_path)
    except (OSError, GraphifyRegistryError):
        pending.add("UNVERIFIED_GRAPH_SOURCES")
    else:
        for node in graph_data.get("nodes", []):
            if not isinstance(node, Mapping) or not node.get("source_file"):
                continue
            try:
                relative = _graph_source_relative(canonical, node.get("source_file"))
            except GraphifyRegistryError:
                pending.add("UNVERIFIED_GRAPH_SOURCES")
                continue
            source_path = canonical / relative
            # Graphify can use extensionless package/module identifiers as
            # source_file labels. Treat only file-like paths as source evidence.
            file_like = bool(Path(relative).suffix) or source_path.is_file()
            if file_like and not _is_sensitive_source(relative) and relative not in verified_rows:
                pending.add(relative)
    return sorted(pending)


def _root_readiness_blockers(
    root: str | Path, state: Mapping[str, Any], graph_path: Path,
) -> tuple[list[str], list[str]]:
    """Return readiness blockers and pending source paths for one registered shard."""
    blockers: list[str] = []
    if state.get("resolution_status") != "READY":
        blockers.append(f"Graphify shard is {state.get('resolution_status', 'UNKNOWN')}")
    if state.get("freshness") != "CURRENT":
        blockers.append(f"source freshness is {state.get('freshness', 'UNKNOWN')}")
    coverage = state.get("coverage", {})
    if not isinstance(coverage, Mapping) or not _valid_timestamp(coverage.get("observed_at")):
        blockers.append("source coverage observation time is missing or invalid")
    elif not _coverage_complete(state):
        blockers.append("source coverage counts are unknown")
    if (graph_path.parent / "needs_update").exists():
        blockers.append("Graphify reports semantic documents pending refresh")
    pending = _manifest_pending_sources(root, graph_path) if graph_path.is_file() else ["UNAVAILABLE_SHARD"]
    if pending:
        blockers.append("indexed source hashes are missing or stale")
    return blockers, pending


def _find_graph_node(data: Mapping[str, Any], root: str | Path, ref: Mapping[str, Any]) -> Mapping[str, Any]:
    wanted_id = ref.get("node_id")
    wanted_source = _relative_source_path(ref.get("source_file"))
    for node in data.get("nodes", []):
        if not isinstance(node, Mapping) or node.get("id") != wanted_id:
            continue
        if _graph_source_relative(root, node.get("source_file")) != wanted_source:
            break
        return node
    raise GraphifyRegistryError("cross-shard node reference does not match a node in its Graphify shard")


def _registered_record(registry: Mapping[str, Any], project_id: str) -> Mapping[str, Any] | None:
    return next((row for row in registry.get("roots", []) if row.get("project_id") == project_id), None)


def add_cross_shard_link(
    source_root: str | Path,
    source_node: str,
    source_file: str,
    target_root: str | Path,
    target_node: str,
    target_file: str,
    relation: str,
    confidence: float,
    status: str,
    source_location: str,
    *,
    registry_path: str | Path | None = None,
    graph_root: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
    home: str | Path | None = None,
) -> dict[str, Any]:
    source = canonical_root(source_root, strict=True)
    target = canonical_root(target_root, strict=True)
    base, path = _registry_file(registry_path, graph_root, environ, home)
    _ensure_graph_root_external(source, base)
    _ensure_graph_root_external(target, base)
    with _registry_write_lock(base):
        return _add_cross_shard_link_unlocked(
            source, source_node, source_file, target, target_node, target_file,
            relation, confidence, status, source_location,
            registry_path=path, graph_root=base, environ=environ, home=home,
        )


def _add_cross_shard_link_unlocked(
    source_root: str | Path,
    source_node: str,
    source_file: str,
    target_root: str | Path,
    target_node: str,
    target_file: str,
    relation: str,
    confidence: float,
    status: str,
    source_location: str,
    *,
    registry_path: str | Path | None = None,
    graph_root: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
    home: str | Path | None = None,
) -> dict[str, Any]:
    """Persist one link only when both nodes and their non-sensitive sources exist."""
    base, path = _registry_file(registry_path, graph_root, environ, home)
    registry = load_registry(path, graph_root=base)
    source_id = project_id_for_root(source_root)
    target_id = project_id_for_root(target_root)
    if source_id == target_id:
        raise GraphifyRegistryError("cross-shard link endpoints must belong to different projects")
    roots = {row["project_id"]: row for row in registry["roots"]}
    if source_id not in roots or target_id not in roots:
        raise GraphifyRegistryError("both cross-shard roots must be explicitly registered")
    source_record = resolve_registered_root(source_root, registry_path=path, graph_root=base)
    target_record = resolve_registered_root(target_root, registry_path=path, graph_root=base)
    if source_record["resolution_status"] != "READY" or target_record["resolution_status"] != "READY":
        raise GraphifyRegistryError("both registered Graphify shards must be current before linking")
    source_rel = _relative_source_path(source_file)
    target_rel = _relative_source_path(target_file)
    if source_file != source_rel:
        raise GraphifyRegistryError("link source_file must be the normalized source endpoint path")
    source_data = _read_graph_data(_shard_graph_path(base, roots[source_id]))
    target_data = _read_graph_data(_shard_graph_path(base, roots[target_id]))
    source_ref = {"project_id": source_id, "node_id": source_node, "source_file": source_rel}
    target_ref = {"project_id": target_id, "node_id": target_node, "source_file": target_rel}
    _find_graph_node(source_data, roots[source_id]["root_path"], source_ref)
    _find_graph_node(target_data, roots[target_id]["root_path"], target_ref)
    source_path = _verified_source_path(roots[source_id]["root_path"], source_rel)
    target_path = _verified_source_path(roots[target_id]["root_path"], target_rel)
    link = validate_cross_shard_link({
        "source": source_ref,
        "target": target_ref,
        "relation": relation,
        "confidence": confidence,
        "status": status,
        "source_file": source_rel,
        "source_location": source_location,
        "freshness": {
            "source_graph_sha256": source_record["graph_sha256"],
            "target_graph_sha256": target_record["graph_sha256"],
            "source_sha256": _sha256_file(source_path),
            "target_sha256": _sha256_file(target_path),
            "checked_at": _timestamp(),
        },
    }, registered_project_ids=set(roots))
    identity = (
        link["source"]["project_id"], link["source"]["node_id"],
        link["target"]["project_id"], link["target"]["node_id"],
        link["relation"], link["source_file"], link["source_location"],
    )
    registry["cross_shard_links"] = [
        existing for existing in registry["cross_shard_links"]
        if (
            existing["source"]["project_id"], existing["source"]["node_id"],
            existing["target"]["project_id"], existing["target"]["node_id"],
            existing["relation"], existing["source_file"], existing["source_location"],
        ) != identity
    ]
    registry["cross_shard_links"].append(link)
    registry["updated_at"] = _timestamp()
    save_registry(registry, path, graph_root=base)
    return link


def _query_shard(
    executable: str,
    root: Path,
    graph_path: Path,
    question: str,
    depth: int,
    budget: int,
    *,
    seeds: Sequence[str] = (),
) -> dict[str, Any]:
    env = _without_semantic_credentials(os.environ)
    env["GRAPHIFY_NO_TIPS"] = "1"
    command = [executable, "query", question, "--graph", str(graph_path), "--depth", str(depth), "--budget", str(budget)]
    for seed in seeds:
        command.extend(("--seed", seed))
    result = subprocess.run(
        command, cwd=root, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60
    )
    output = result.stdout + "\n" + result.stderr
    return {
        "returncode": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "truncated": "[!] TRUNCATED:" in output,
        "budget_exceeded": _query_output_exceeds_budget(output),
    }


def _query_result_is_truncated(result: Mapping[str, Any]) -> bool:
    if result.get("truncated") is True:
        return True
    return any("[!] TRUNCATED:" in str(result.get(field, "")) for field in ("stdout", "stderr"))


def _query_output_exceeds_budget(output: str) -> bool:
    return "[i] Complete answer over budget:" in output


def _query_result_exceeds_budget(result: Mapping[str, Any]) -> bool:
    if result.get("budget_exceeded") is True:
        return True
    return any(
        _query_output_exceeds_budget(str(result.get(field, "")))
        for field in ("stdout", "stderr")
    )


GRAPHIFY_QUERY_BUDGET_LIMIT = 20_000
GRAPHIFY_QUERY_RETRY_LIMIT = 3


def _query_shard_with_recovery(
    executable: str,
    root: Path,
    graph_path: Path,
    question: str,
    depth: int,
    budget: int,
    *,
    seeds: Sequence[str] = (),
    allow_budget_increase: bool = True,
) -> dict[str, Any]:
    """Recover output-limited queries with at most three bounded retries."""
    def run_query(query_depth: int, query_budget: int) -> dict[str, Any]:
        if seeds:
            return _query_shard(
                executable, root, graph_path, question, query_depth, query_budget, seeds=seeds,
            )
        return _query_shard(executable, root, graph_path, question, query_depth, query_budget)

    current = run_query(depth, budget)
    initial_truncated = _query_result_is_truncated(current)
    initial_over_budget = _query_result_exceeds_budget(current)
    if current.get("returncode") != 0 or not (initial_truncated or initial_over_budget):
        current["effective_budget"] = budget
        return current

    current_depth = depth
    current_budget = budget
    attempts: list[dict[str, Any]] = []
    stop_reason = "retry_attempt_limit_reached"
    retry_error: str | None = None
    while len(attempts) < GRAPHIFY_QUERY_RETRY_LIMIT:
        if current_depth > 1:
            retry_depth = 1
            retry_budget = current_budget
            strategy = "reduce_depth"
        elif allow_budget_increase and current_budget < GRAPHIFY_QUERY_BUDGET_LIMIT:
            retry_depth = current_depth
            retry_budget = min(
                GRAPHIFY_QUERY_BUDGET_LIMIT,
                max(current_budget * 2, current_budget + 600),
            )
            strategy = "bounded_budget_increase"
        elif allow_budget_increase:
            stop_reason = "retry_budget_limit_reached"
            break
        else:
            stop_reason = "budget_increase_disabled"
            break

        attempt: dict[str, Any] = {
            "strategy": strategy,
            "initial_depth": current_depth,
            "initial_budget": current_budget,
            "retry_depth": retry_depth,
            "retry_budget": retry_budget,
        }
        try:
            retried = run_query(retry_depth, retry_budget)
        except (OSError, subprocess.SubprocessError) as exc:
            retry_error = str(exc)[:300]
            attempt["retry_error"] = retry_error
            attempts.append(attempt)
            stop_reason = "retry_failed"
            break

        retry_truncated = _query_result_is_truncated(retried)
        retry_over_budget = _query_result_exceeds_budget(retried)
        attempt.update({
            "retry_returncode": retried.get("returncode"),
            "retry_truncated": retry_truncated,
            "retry_budget_exceeded": retry_over_budget,
            "resolved": retried.get("returncode") == 0 and not retry_truncated and not retry_over_budget,
        })
        attempts.append(attempt)
        current = retried
        current_depth = retry_depth
        current_budget = retry_budget
        if current.get("returncode") != 0:
            stop_reason = "retry_query_failed"
            break
        if not retry_truncated and not retry_over_budget:
            stop_reason = "resolved"
            break
    else:
        stop_reason = "retry_attempt_limit_reached"

    final_truncated = _query_result_is_truncated(current)
    final_over_budget = _query_result_exceeds_budget(current)
    recovery: dict[str, Any] = {
        "attempted": bool(attempts),
        "resolved": current.get("returncode") == 0 and not final_truncated and not final_over_budget,
        "initial_depth": depth,
        "initial_budget": budget,
        "initial_truncated": initial_truncated,
        "initial_budget_exceeded": initial_over_budget,
        "attempts": attempts,
    }
    if attempts:
        recovery.update({
            "strategy": attempts[0]["strategy"],
            "retry_depth": attempts[-1]["retry_depth"],
            "retry_budget": attempts[-1]["retry_budget"],
            "retry_truncated": attempts[-1].get("retry_truncated"),
            "retry_budget_exceeded": attempts[-1].get("retry_budget_exceeded"),
        })
    if stop_reason != "resolved":
        recovery["reason"] = stop_reason
        failure_class = (
            "retry_error" if retry_error else
            "query_process_failed" if current.get("returncode") != 0 else
            "truncated_and_over_budget" if final_truncated and final_over_budget else
            "output_truncated" if final_truncated else
            "budget_exceeded" if final_over_budget else
            "unknown_query_failure"
        )
        recovery["diagnostic_required"] = True
        recovery["diagnostic"] = {
            "status": "ROOT_CAUSE_REVIEW_REQUIRED",
            "root_cause_status": "UNCONFIRMED",
            "failure_class": failure_class,
            "retry_count": len(attempts),
            "retry_limit": GRAPHIFY_QUERY_RETRY_LIMIT,
            "last_depth": current_depth,
            "last_budget": current_budget,
            "returncode": current.get("returncode"),
            "truncated": final_truncated,
            "budget_exceeded": final_over_budget,
            "next_action": (
                "Stop automatic retries. Inspect the query and seeds, current graph coverage, and the last Graphify result; "
                "confirm the source, graph, or query-scope cause before fixing it and rerunning."
            ),
        }
    if retry_error:
        recovery["retry_error"] = retry_error
    current["recovery"] = recovery
    current["effective_budget"] = current_budget
    return current


def _query_output_contains_node(output: str, node: Mapping[str, Any], root: str | Path) -> bool:
    label = str(node.get("label", ""))
    source = _graph_source_relative(root, node.get("source_file"))
    for line in output.splitlines():
        if not line.startswith("NODE "):
            continue
        marker = line.find(" [src=")
        if marker < 0:
            continue
        rendered_label = line[5:marker].strip()
        source_tail = line[marker + len(" [src="):]
        rendered_source = re.split(r"\s+(?:loc|community)=", source_tail, maxsplit=1)[0].rstrip("]")
        if rendered_source != source:
            continue
        if rendered_label == label or label.startswith(rendered_label.rstrip("…")) or rendered_label.startswith(label):
            return True
    return False


def _link_current_status(
    link: Mapping[str, Any], roots: Mapping[str, Mapping[str, Any]], graph_root: Path, registry_path: Path
) -> tuple[str, str]:
    source_record = roots.get(link["source"]["project_id"])
    target_record = roots.get(link["target"]["project_id"])
    if source_record is None or target_record is None:
        return "MISSING_ROOT", "a linked project is not registered"
    try:
        source_state = resolve_registered_root(source_record["root_path"], registry_path=registry_path, graph_root=graph_root)
        target_state = resolve_registered_root(target_record["root_path"], registry_path=registry_path, graph_root=graph_root)
    except (OSError, ValueError) as exc:
        return "STALE", str(exc)
    for state in (source_state, target_state):
        if state.get("resolution_status") != "READY":
            return str(state.get("resolution_status")), f"linked shard is {state.get('resolution_status')}"
    freshness = link.get("freshness", {})
    if freshness.get("source_graph_sha256") != source_record.get("graph_sha256") or freshness.get("target_graph_sha256") != target_record.get("graph_sha256"):
        return "STALE", "one or both Graphify shard hashes changed"
    if not freshness.get("source_sha256") or not freshness.get("target_sha256"):
        return "UNVERIFIED_SOURCE", "link has no source content hashes"
    try:
        source_path = _verified_source_path(source_record["root_path"], link["source"]["source_file"])
        target_path = _verified_source_path(target_record["root_path"], link["target"]["source_file"])
        if _sha256_file(source_path) != freshness["source_sha256"] or _sha256_file(target_path) != freshness["target_sha256"]:
            return "STALE", "one or both linked source files changed"
    except (OSError, ValueError) as exc:
        return "STALE", str(exc)
    for record, state in ((source_record, source_state), (target_record, target_state)):
        shard_path = _shard_graph_path(graph_root, record)
        blockers, _pending = _root_readiness_blockers(record["root_path"], state, shard_path)
        if blockers:
            return "BLOCKED", "; ".join(blockers)
    return "READY", "graph and source hashes match"


def query_parent_first(
    root: str | Path,
    question: str,
    *,
    depth: int = 1,
    budget: int = 10_000,
    seeds: Sequence[str] = (),
    max_shards: int = MAX_LATERAL_SHARDS,
    temporary_view: bool = False,
    graphify_executable: str | None = None,
    registry_path: str | Path | None = None,
    graph_root: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
    home: str | Path | None = None,
) -> dict[str, Any]:
    """Query the selected shard first, then only fresh linked siblings present in its result."""
    if not isinstance(question, str) or not question.strip() or len(question) > 4096:
        raise GraphifyRegistryError("Graphify query must be non-empty and at most 4096 characters")
    if isinstance(depth, bool) or not isinstance(depth, int) or not 1 <= depth <= 6:
        raise GraphifyRegistryError("Graphify query depth must be between 1 and 6")
    if isinstance(budget, bool) or not isinstance(budget, int) or not 1 <= budget <= GRAPHIFY_QUERY_BUDGET_LIMIT:
        raise GraphifyRegistryError("Graphify query budget must be between 1 and 20000")
    if isinstance(seeds, (str, bytes)) or not isinstance(seeds, Sequence) or len(seeds) > 20:
        raise GraphifyRegistryError("Graphify query seeds must be a sequence of at most 20 node IDs")
    normalized_seeds = []
    for seed in seeds:
        if not isinstance(seed, str) or not seed.strip() or len(seed) > 512:
            raise GraphifyRegistryError("each Graphify query seed must be a non-empty string of at most 512 characters")
        normalized_seed = seed.strip()
        if normalized_seed not in normalized_seeds:
            normalized_seeds.append(normalized_seed)
    if isinstance(max_shards, bool) or not isinstance(max_shards, int) or not 1 <= max_shards <= MAX_LATERAL_SHARDS:
        raise GraphifyRegistryError(f"max_shards must be between 1 and {MAX_LATERAL_SHARDS}")
    canonical = canonical_root(root, strict=True)
    project_id = project_id_for_root(canonical)
    base, path = _registry_file(registry_path, graph_root, environ, home)
    registry = load_registry(path, graph_root=base)
    parent_index = parent_graph_status(path, graph_root=base)
    records = {row["project_id"]: row for row in registry["roots"]}
    registered = records.get(project_id)
    membership_status = "REGISTERED" if registered is not None else "UNREGISTERED"
    graph_path = _shard_graph_path(base, registered or {
        "project_id": project_id, "shard_path": f"{project_id}/graphify-out/graph.json"
    })

    def grounding_metadata(
        query_status: str,
        root_status: str,
        query_truncated: bool = False,
        query_budget_exceeded: bool = False,
        pending_sources: Sequence[str] = (),
    ) -> dict[str, Any]:
        freshness = str(registered.get("freshness", "UNKNOWN")) if registered is not None else "UNKNOWN"
        raw_coverage = registered.get("coverage", {}) if registered is not None else {}
        coverage = dict(raw_coverage) if isinstance(raw_coverage, Mapping) else {}
        reasons = []
        if registered is None:
            reasons.append("selected project root is not explicitly registered")
        if root_status != "READY":
            reasons.append(f"selected Graphify shard is {root_status}")
        if parent_index.get("status") != "CURRENT":
            reasons.append(f"parent membership index is {parent_index.get('status', 'UNKNOWN')}")
        if freshness != "CURRENT":
            reasons.append(f"source freshness is {freshness}")
        if not _valid_timestamp(coverage.get("observed_at")):
            reasons.append("source coverage observation time is missing or invalid")
        for field in ("file_count", "word_count"):
            value = coverage.get(field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                reasons.append(f"source coverage {field} is unknown")
        if (graph_path.parent / "needs_update").exists():
            reasons.append("Graphify reports semantic documents pending refresh")
        if pending_sources:
            reasons.append("indexed source hashes are missing or stale")
        if query_status != "READY":
            reasons.append(f"Graphify query status is {query_status}")
        if query_truncated:
            reasons.append("Graphify query output was truncated")
        if query_budget_exceeded:
            reasons.append("Graphify query answer exceeded the requested output budget")
        return {
            "freshness": freshness,
            "coverage": coverage,
            "truncated": bool(query_truncated),
            "budget_exceeded": bool(query_budget_exceeded),
            "pending_indexed_sources": list(pending_sources),
            "grounded_status": "READY" if not reasons else "BLOCKED",
            "grounded_reasons": reasons,
        }

    if not graph_path.is_file():
        result = {"status": "BLOCKED", "project_id": project_id, "root": str(canonical),
                  "graph_path": str(graph_path), "membership": membership_status, "parent_index": parent_index,
                  "siblings": [], "skipped_links": []}
        result.update(grounding_metadata("BLOCKED", "MISSING_SHARD"))
        return result
    if registered is not None:
        current = resolve_registered_root(canonical, registry_path=path, graph_root=base)
        if current.get("resolution_status") != "READY":
            status = str(current.get("resolution_status", "STALE"))
            result = {"status": "BLOCKED", "project_id": project_id, "root": str(canonical),
                      "graph_path": str(graph_path), "membership": membership_status,
                      "parent_index": parent_index, "root_resolution": status,
                      "siblings": [], "skipped_links": []}
            result.update(grounding_metadata("BLOCKED", status))
            return result
    blockers = []
    if registered is None:
        blockers.append("selected project root is not explicitly registered")
    if parent_index.get("status") != "CURRENT":
        blockers.append(f"parent membership index is {parent_index.get('status', 'UNKNOWN')}")
    root_blockers, pending_sources = _root_readiness_blockers(
        canonical, current if registered is not None else {}, graph_path,
    )
    blockers.extend(root_blockers)
    if blockers:
        result = {
            "status": "BLOCKED", "project_id": project_id, "root": str(canonical),
            "graph_path": str(graph_path), "membership": membership_status,
            "parent_index": parent_index, "blockers": blockers,
            "depth": depth, "budget": budget, "siblings": [], "skipped_links": [],
            "truncated": False, "budget_exceeded": False,
        }
        if pending_sources:
            result["pending_indexed_sources"] = pending_sources
        result.update(grounding_metadata("BLOCKED", "READY", pending_sources=pending_sources))
        return result
    executable = graphify_executable or shutil.which("graphify")
    if not executable:
        result = {"status": "BLOCKED", "project_id": project_id, "root": str(canonical),
                  "reason": "Graphify CLI is unavailable", "membership": membership_status,
                  "parent_index": parent_index}
        result.update(grounding_metadata("BLOCKED", "READY", pending_sources=pending_sources))
        return result
    connected = [
        link for link in registry["cross_shard_links"]
        if project_id in {link["source"]["project_id"], link["target"]["project_id"]}
    ]
    parent_budget = max(1, budget // 2) if depth > 1 and connected else budget
    try:
        if normalized_seeds:
            parent_result = _query_shard_with_recovery(
                executable, canonical, graph_path, question.strip(), depth, parent_budget,
                seeds=normalized_seeds,
            )
        else:
            parent_result = _query_shard_with_recovery(
                executable, canonical, graph_path, question.strip(), depth, parent_budget,
            )
    except (OSError, subprocess.SubprocessError) as exc:
        result = {"status": "BLOCKED", "project_id": project_id, "root": str(canonical),
                  "reason": f"parent Graphify query failed: {exc}", "membership": membership_status,
                  "parent_index": parent_index}
        result.update(grounding_metadata("BLOCKED", "READY"))
        return result
    parent_truncated = _query_result_is_truncated(parent_result)
    parent_budget_exceeded = _query_result_exceeds_budget(parent_result)
    parent_result["truncated"] = parent_truncated
    parent_result["budget_exceeded"] = parent_budget_exceeded
    parent_effective_budget = parent_result.get("effective_budget", parent_budget)
    if (isinstance(parent_effective_budget, bool) or not isinstance(parent_effective_budget, int)
            or not parent_budget <= parent_effective_budget <= GRAPHIFY_QUERY_BUDGET_LIMIT):
        parent_effective_budget = parent_budget
    parent_recovery_delta = parent_effective_budget - parent_budget
    total_budget_limit = min(GRAPHIFY_QUERY_BUDGET_LIMIT, budget + parent_recovery_delta)
    result: dict[str, Any] = {
        "status": "READY" if parent_result["returncode"] == 0 and not parent_truncated and not parent_budget_exceeded else "BLOCKED",
        "project_id": project_id,
        "root": str(canonical),
        "graph_path": str(graph_path),
        "membership": membership_status,
        "parent_index": parent_index,
        "query": question.strip(),
        "depth": depth,
        "budget": budget,
        "budget_limit": total_budget_limit,
        "budget_assigned": parent_effective_budget,
        "parent": parent_result,
        "truncated": parent_truncated,
        "budget_exceeded": parent_budget_exceeded,
        "siblings": [],
        "skipped_links": [],
    }
    recovery_attempts: list[dict[str, Any]] = []
    parent_recovery = parent_result.get("recovery")
    if isinstance(parent_recovery, Mapping) and parent_recovery.get("attempted") is True:
        recovery_attempts.append({"scope": "selected_shard", **dict(parent_recovery)})
        result["recovery"] = {
            "attempted": True,
            "resolved": parent_recovery.get("resolved") is True,
            "attempts": recovery_attempts,
        }
    if parent_index.get("status") != "CURRENT":
        result["status"] = "BLOCKED"
        result["parent_index_warning"] = "parent membership index is " + str(parent_index.get("status"))
    if registered is None:
        result["status"] = "BLOCKED"
        result["membership_warning"] = "selected root is not registered; lateral sibling routing is disabled"
    if (graph_path.parent / "needs_update").exists():
        result["status"] = "BLOCKED"
        result["parent_documents_pending"] = True
    result.update(grounding_metadata(result["status"], "READY", result["truncated"], result["budget_exceeded"]))
    if parent_result["returncode"] != 0 or parent_truncated or parent_budget_exceeded or depth <= 1 or not connected or parent_index.get("status") != "CURRENT" or registered is None:
        return result
    if registered is not None:
        latest_parent = resolve_registered_root(canonical, registry_path=path, graph_root=base)
        if latest_parent.get("resolution_status") != "READY":
            result["status"] = "BLOCKED"
            result["skipped_links"].append({"status": latest_parent.get("resolution_status"), "reason": "parent shard changed during query"})
            result.update(grounding_metadata(result["status"], str(latest_parent.get("resolution_status", "STALE"))))
            return result
    try:
        parent_data = _read_graph_data(graph_path)
    except (OSError, ValueError) as exc:
        result["status"] = "BLOCKED"
        result["skipped_links"].append({"status": "STALE", "reason": f"parent shard changed after query: {exc}"})
        result.update(grounding_metadata(result["status"], "STALE"))
        return result
    parent_nodes = {
        str(node.get("id")): node for node in parent_data.get("nodes", [])
        if isinstance(node, Mapping) and isinstance(node.get("id"), str)
    }
    target_links: dict[str, list[dict[str, Any]]] = {}
    for link in connected:
        selected = link["source"] if link["source"]["project_id"] == project_id else link["target"]
        node = parent_nodes.get(selected["node_id"])
        if node is None or _graph_source_relative(canonical, node.get("source_file")) != selected["source_file"]:
            result["skipped_links"].append({"status": "STALE", "reason": "selected endpoint is missing from the parent graph", "source_location": link.get("source_location")})
            result["status"] = "BLOCKED"
            continue
        if not _query_output_contains_node(parent_result["stdout"], node, canonical):
            continue
        if link.get("status") == "AMBIGUOUS":
            result["skipped_links"].append({"status": "AMBIGUOUS", "reason": "ambiguous link was not traversed", "source_location": link.get("source_location")})
            result["status"] = "BLOCKED"
            continue
        if link.get("status") == "INFERRED" and float(link.get("confidence", 0)) < 0.75:
            result["skipped_links"].append({"status": "LOW_CONFIDENCE", "reason": "inferred link confidence is below 0.75", "source_location": link.get("source_location")})
            result["status"] = "BLOCKED"
            continue
        freshness_status, freshness_reason = _link_current_status(link, records, base, path)
        if freshness_status != "READY":
            result["skipped_links"].append({"status": freshness_status, "reason": freshness_reason, "source_location": link.get("source_location")})
            result["status"] = "BLOCKED"
            continue
        neighbor = link["target"] if link["source"]["project_id"] == project_id else link["source"]
        routed = {
            "link_status": link["status"], "relation": link["relation"],
            "confidence": link["confidence"], "source_location": link["source_location"],
            "source_file": link["source_file"], "selected_endpoint": dict(selected),
            "neighbor_endpoint": dict(neighbor),
        }
        target_links.setdefault(neighbor["project_id"], []).append(routed)
    ordered_targets = sorted(target_links, key=lambda pid: (-max(x["confidence"] for x in target_links[pid]), pid))
    if len(ordered_targets) > max_shards:
        result["status"] = "BLOCKED"
        result["skipped_links"].append({"status": "LATERAL_LIMIT", "reason": f"only {max_shards} sibling shards may be queried per request"})
        ordered_targets = ordered_targets[:max_shards]
    remaining_budget = max(0, total_budget_limit - parent_effective_budget)
    if remaining_budget < len(ordered_targets):
        result["status"] = "BLOCKED"
        result["skipped_links"].append({"status": "BUDGET_LIMIT", "reason": "remaining token budget cannot cover each related shard"})
        ordered_targets = ordered_targets[:remaining_budget]
    child_budget = remaining_budget // max(1, len(ordered_targets)) if ordered_targets else 0
    if temporary_view and ordered_targets:
        sibling_depth = max(1, depth - 1)
        try:
            with temporary_merged_view(
                canonical, ordered_targets, graphify_executable=executable,
                registry_path=path, graph_root=base, environ=environ, home=home,
            ) as view:
                merged_result = _query_shard_with_recovery(
                    executable, canonical, Path(view["graph_path"]),
                    question.strip(), sibling_depth, remaining_budget,
                    allow_budget_increase=False,
                )
            result["temporary_view"] = {
                "view_id": view["view_id"], "graph_sha256": view["graph_sha256"],
                "sources": view["sources"], "node_refs": view["node_refs"],
                "depth": sibling_depth, "budget": remaining_budget,
                "query": merged_result,
            }
            merged_recovery = merged_result.get("recovery")
            if isinstance(merged_recovery, Mapping) and merged_recovery.get("attempted") is True:
                recovery_attempts.append({"scope": "temporary_view", **dict(merged_recovery)})
            temporary_query_truncated = _query_result_is_truncated(merged_result)
            temporary_query_budget_exceeded = _query_result_exceeds_budget(merged_result)
            merged_result["truncated"] = temporary_query_truncated
            merged_result["budget_exceeded"] = temporary_query_budget_exceeded
            result["truncated"] = result["truncated"] or temporary_query_truncated
            result["budget_exceeded"] = result["budget_exceeded"] or temporary_query_budget_exceeded
            result["budget_assigned"] += remaining_budget
            result["siblings"] = [
                {"project_id": pid, "label": records[pid].get("label"),
                 "status": "INCLUDED_IN_TEMPORARY_VIEW", "links": target_links[pid]}
                for pid in ordered_targets
            ]
            if recovery_attempts:
                result["recovery"] = {
                    "attempted": True,
                    "resolved": all(item.get("resolved") is True for item in recovery_attempts),
                    "attempts": recovery_attempts,
                }
            if merged_result["returncode"] != 0 or temporary_query_truncated or temporary_query_budget_exceeded:
                result["status"] = "BLOCKED"
        except (OSError, subprocess.SubprocessError, GraphifyRegistryError) as exc:
            result["status"] = "BLOCKED"
            result["skipped_links"].append({"status": "TEMPORARY_VIEW_FAILED", "reason": str(exc)})
        result.update(grounding_metadata(result["status"], "READY", result["truncated"], result["budget_exceeded"]))
        return result
    for target_id in ordered_targets:
        target_record = records[target_id]
        target_state = resolve_registered_root(target_record["root_path"], registry_path=path, graph_root=base)
        if target_state.get("resolution_status") != "READY":
            result["siblings"].append({
                "project_id": target_id, "label": target_record.get("label"),
                "status": target_state.get("resolution_status", "STALE"),
                "links": target_links[target_id],
            })
            result["status"] = "BLOCKED"
            continue
        target_path = _shard_graph_path(base, target_record)
        sibling_depth = max(1, depth - 1)
        child_seeds = []
        for routed_link in target_links[target_id]:
            endpoint = routed_link.get("neighbor_endpoint")
            node_id = endpoint.get("node_id") if isinstance(endpoint, Mapping) else None
            if isinstance(node_id, str) and node_id not in child_seeds:
                child_seeds.append(node_id)
        if len(child_seeds) > 20:
            result["status"] = "BLOCKED"
            result["skipped_links"].append({
                "status": "LATERAL_SEED_LIMIT",
                "reason": "more than 20 verified endpoints target one sibling shard",
                "project_id": target_id,
            })
            child_seeds = child_seeds[:20]
        try:
            child = _query_shard_with_recovery(
                executable, Path(target_record["root_path"]), target_path,
                question.strip(), sibling_depth, child_budget,
                seeds=child_seeds,
                allow_budget_increase=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            child = {"returncode": 2, "stdout": "", "stderr": str(exc)}
        child_truncated = _query_result_is_truncated(child)
        child_budget_exceeded = _query_result_exceeds_budget(child)
        child["truncated"] = child_truncated
        child["budget_exceeded"] = child_budget_exceeded
        result["truncated"] = result["truncated"] or child_truncated
        result["budget_exceeded"] = result["budget_exceeded"] or child_budget_exceeded
        result["budget_assigned"] += child_budget
        row = {
            "project_id": target_id, "label": target_record.get("label"),
            "status": "READY" if child["returncode"] == 0 and not child_truncated and not child_budget_exceeded else "BLOCKED",
            "depth": sibling_depth, "budget": child_budget, "seeds": child_seeds,
            "links": target_links[target_id], "query": child,
        }
        result["siblings"].append(row)
        child_recovery = child.get("recovery")
        if isinstance(child_recovery, Mapping) and child_recovery.get("attempted") is True:
            recovery_attempts.append({"scope": f"sibling:{target_id}", **dict(child_recovery)})
        if child["returncode"] != 0 or child_truncated or child_budget_exceeded:
            result["status"] = "BLOCKED"
    if recovery_attempts:
        result["recovery"] = {
            "attempted": True,
            "resolved": all(item.get("resolved") is True for item in recovery_attempts),
            "attempts": recovery_attempts,
        }
    result.update(grounding_metadata(result["status"], "READY", result["truncated"], result["budget_exceeded"]))
    return result


def render_query_summary(result: Mapping[str, Any], *, max_findings: int = 8, max_chars: int = 2800) -> str:
    """Render a bounded Graphify result while preserving grounding and source pointers."""
    if not isinstance(result, Mapping):
        return "Graphify query: status=BLOCKED; grounded_status=BLOCKED; result unavailable."

    def short(value: Any, limit: int = 220) -> str:
        text = " ".join(str(value or "").split())
        return text if len(text) <= limit else text[:limit - 1] + "…"

    status = short(result.get("status", "UNKNOWN"), 32)
    grounded = short(result.get("grounded_status", "BLOCKED"), 32)
    depth = result.get("depth", "unknown")
    budget = result.get("budget", "unknown")
    lines = [
        f"Graphify query: status={status}; grounded_status={grounded}; depth={depth}; budget={budget}; "
        f"truncated={str(bool(result.get('truncated', False))).lower()}; "
        f"budget_exceeded={str(bool(result.get('budget_exceeded', False))).lower()}."
    ]
    if result.get("budget_assigned") is not None:
        lines[0] = lines[0][:-1] + f"; budget_assigned={result.get('budget_assigned')}."
    recovery = result.get("recovery")
    if isinstance(recovery, Mapping) and recovery.get("attempted") is True:
        attempts = recovery.get("attempts", [])
        strategies: list[str] = []
        budget_steps: list[str] = []
        if isinstance(attempts, (list, tuple)):
            for item in attempts:
                if not isinstance(item, Mapping):
                    continue
                retry_attempts = item.get("attempts")
                if isinstance(retry_attempts, (list, tuple)) and retry_attempts:
                    steps = [item.get("initial_budget")]
                    for retry_attempt in retry_attempts:
                        if not isinstance(retry_attempt, Mapping):
                            continue
                        strategies.append(short(retry_attempt.get("strategy", "unknown"), 40))
                        steps.append(retry_attempt.get("retry_budget"))
                    numeric_steps = [str(step) for step in steps if isinstance(step, int)]
                    if numeric_steps:
                        budget_steps.append("->".join(numeric_steps))
                else:
                    strategies.append(short(item.get("strategy", "unknown"), 40))
        lines.append(
            "Automatic query recovery: attempted; resolved="
            + str(bool(recovery.get("resolved"))).lower()
            + "; strategies=" + (", ".join(strategies) if strategies else "unknown")
            + ("; budget_steps=" + ", ".join(budget_steps) if budget_steps else "") + "."
        )
        diagnostic_rows = [
            item.get("diagnostic") for item in attempts
            if isinstance(item, Mapping) and isinstance(item.get("diagnostic"), Mapping)
        ]
        for diagnostic in diagnostic_rows:
            lines.append(
                "Retry recovery exhausted; root-cause review required: "
                + "failure=" + short(diagnostic.get("failure_class", "unknown"), 48)
                + "; retries=" + str(diagnostic.get("retry_count", "unknown"))
                + "/" + str(diagnostic.get("retry_limit", "unknown"))
                + "; last_depth=" + str(diagnostic.get("last_depth", "unknown"))
                + "; last_budget=" + str(diagnostic.get("last_budget", "unknown"))
                + ". Confirm the cause from query, seed, coverage, and last-result evidence before fixing."
            )

    freshness = short(result.get("freshness", "UNKNOWN"), 40)
    coverage = result.get("coverage") if isinstance(result.get("coverage"), Mapping) else {}
    lines.append(
        "Coverage: freshness=" + freshness
        + "; files=" + str(coverage.get("file_count", "unknown"))
        + "; words=" + str(coverage.get("word_count", "unknown"))
        + "; observed_at=" + short(coverage.get("observed_at", "unknown"), 40) + "."
    )
    if result.get("root"):
        lines.append("Selected root: " + short(result.get("root"), 300))
    if isinstance(result.get("seeds"), (list, tuple)):
        seeds = result["seeds"]
        lines.append("Task seeds: " + (", ".join(short(seed, 120) for seed in seeds) if seeds else "none (no unambiguous match)") + ".")

    reasons = result.get("grounded_reasons")
    if isinstance(reasons, (list, tuple)) and reasons:
        lines.append("Grounding reasons:")
        lines.extend("- " + short(reason) for reason in reasons[:3])

    findings: list[str] = []
    parent = result.get("parent")
    if isinstance(parent, Mapping):
        for line in str(parent.get("stdout", "")).splitlines():
            candidate = line.strip()
            if candidate.startswith(("NODE ", "EDGE ")):
                findings.append(candidate)
    for sibling in result.get("siblings", ()) if isinstance(result.get("siblings"), (list, tuple)) else ():
        if not isinstance(sibling, Mapping):
            continue
        query = sibling.get("query")
        if isinstance(query, Mapping):
            for line in str(query.get("stdout", "")).splitlines():
                candidate = line.strip()
                if candidate.startswith(("NODE ", "EDGE ")):
                    findings.append(candidate)
    temporary_view = result.get("temporary_view")
    if isinstance(temporary_view, Mapping) and isinstance(temporary_view.get("query"), Mapping):
        query = temporary_view["query"]
        for line in str(query.get("stdout", "")).splitlines():
            candidate = line.strip()
            if candidate.startswith(("NODE ", "EDGE ")):
                findings.append(candidate)
    if findings:
        lines.append(f"Source findings ({min(len(findings), max_findings)} of {len(findings)} shown):")
        lines.extend("- " + short(item, 280) for item in findings[:max_findings])
    elif status == "READY":
        lines.append("Source findings: none returned.")

    summary = "\n".join(lines)
    if len(summary) <= max_chars:
        return summary
    return summary[:max_chars - 40].rstrip() + "\n[summary clipped; use --json for full result]"


def _tree_file_manifest(directory: Path) -> list[dict[str, Any]]:
    """Hash regular files in one owned Graphify directory; reject symlink entries."""
    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        raise GraphifyRegistryError("Graphify snapshot directory is missing or symlinked")
    rows: list[dict[str, Any]] = []
    for current, dirnames, filenames in os.walk(directory, topdown=True, followlinks=False):
        base = Path(current)
        for name in list(dirnames):
            item = base / name
            if item.is_symlink():
                raise GraphifyRegistryError("Graphify snapshot contains a symlinked directory")
        for name in filenames:
            item = base / name
            if item.is_symlink() or not item.is_file():
                raise GraphifyRegistryError("Graphify snapshot contains a symlink or non-file entry")
            rows.append({
                "path": item.relative_to(directory).as_posix(),
                "bytes": item.stat().st_size,
                "sha256": _sha256_file(item),
            })
    return sorted(rows, key=lambda row: row["path"])


def _snapshot_payload(graphify_out: Path, project_id: str) -> dict[str, Any]:
    files = _tree_file_manifest(graphify_out)
    graph_file = graphify_out / "graph.json"
    if not graph_file.is_file() or graph_file.is_symlink():
        raise GraphifyRegistryError("cannot snapshot a Graphify output without a regular graph.json")
    return {
        "schema_version": 1,
        "owner": "aec-verified-graphify-rollback",
        "project_id": project_id,
        "created_at": _timestamp(),
        "graph_sha256": _sha256_file(graph_file),
        "files": files,
    }


def _write_json_atomic(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(prefix=".aec-write-", suffix=".tmp", dir=path.parent)
    try:
        if hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        try:
            dir_fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass
    except BaseException:
        try:
            os.close(fd)
        except OSError:
            pass
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _verify_rollback_snapshot(snapshot_dir: Path, project_id: str) -> dict[str, Any]:
    if snapshot_dir.is_symlink() or not snapshot_dir.is_dir():
        raise GraphifyRegistryError("rollback snapshot is missing or symlinked")
    metadata_path = snapshot_dir / "snapshot.json"
    if metadata_path.is_symlink() or not metadata_path.is_file() or metadata_path.stat().st_size > MAX_REGISTRY_BYTES:
        raise GraphifyRegistryError("rollback snapshot metadata is missing or invalid")
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise GraphifyRegistryError("rollback snapshot metadata is unreadable") from exc
    if not isinstance(metadata, Mapping) or metadata.get("schema_version") != 1 or metadata.get("owner") != "aec-verified-graphify-rollback":
        raise GraphifyRegistryError("rollback snapshot metadata has an unsupported schema")
    if metadata.get("project_id") != project_id or not isinstance(metadata.get("files"), list):
        raise GraphifyRegistryError("rollback snapshot belongs to another project or is incomplete")
    graphify_out = snapshot_dir / "graphify-out"
    actual = _tree_file_manifest(graphify_out)
    expected = metadata["files"]
    if actual != expected:
        raise GraphifyRegistryError("rollback snapshot checksum verification failed")
    graph_path = graphify_out / "graph.json"
    if not graph_path.is_file() or _sha256_file(graph_path) != metadata.get("graph_sha256"):
        raise GraphifyRegistryError("rollback snapshot checksum verification failed")
    return {"metadata": dict(metadata), "graphify_out": graphify_out}


def deduplicate_rollback_snapshot_files(
    project_store: str | Path,
    project_id: str,
    *,
    snapshot_ids: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Share byte-identical immutable rollback files without removing snapshots.

    With no IDs, every candidate snapshot is checksum-verified before any link
    changes. Supplying IDs is the incremental path for a newly published
    snapshot: selected snapshots are fully verified, while prior candidates
    are checked by safe path, metadata, mode, ownership, size, and file hash.
    """
    store = Path(project_store).expanduser()
    if store.is_symlink() or not store.is_dir() or not _valid_project_id(project_id):
        raise GraphifyRegistryError("rollback deduplication requires a real registered project store")
    rollback_root = store / ".aec-graphify-rollback"
    if rollback_root.is_symlink():
        raise GraphifyRegistryError("rollback directory cannot be a symlink")
    if not rollback_root.is_dir():
        return {
            "status": "COMPLETE", "snapshots_verified": 0, "snapshots_skipped": 0,
            "files_linked": 0, "bytes_reclaimed": 0, "link_errors": 0,
        }

    all_dirs = {
        item.name: item for item in rollback_root.iterdir()
        if not item.is_symlink() and item.is_dir()
        and re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}", item.name)
    }
    if snapshot_ids is None:
        selected_ids = sorted(all_dirs)
        full_scan = True
    else:
        if isinstance(snapshot_ids, (str, bytes)):
            raise GraphifyRegistryError("rollback snapshot IDs must be a sequence")
        raw_ids = list(snapshot_ids)
        if any(not isinstance(value, str) or not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}", value) for value in raw_ids):
            raise GraphifyRegistryError("rollback snapshot ID is invalid")
        selected_ids = sorted(set(raw_ids))
        if any(value not in all_dirs for value in selected_ids):
            raise GraphifyRegistryError("selected rollback snapshot is missing")
        full_scan = False

    verified: dict[str, dict[str, Any]] = {}
    skipped = 0
    if full_scan:
        # Validate the complete history before changing any selected file.
        for snapshot_id in selected_ids:
            try:
                verified[snapshot_id] = _verify_rollback_snapshot(all_dirs[snapshot_id], project_id)
            except (OSError, UnicodeError, GraphifyRegistryError):
                skipped += 1
    else:
        for snapshot_id in selected_ids:
            verified[snapshot_id] = _verify_rollback_snapshot(all_dirs[snapshot_id], project_id)

    candidates: dict[tuple[str, int], list[tuple[Path, dict[str, Any]]]] = {}
    candidate_ids = selected_ids if full_scan else sorted(all_dirs, reverse=True)
    for snapshot_id in candidate_ids:
        snapshot_dir = all_dirs[snapshot_id]
        snapshot = verified.get(snapshot_id)
        if snapshot is None:
            if full_scan:
                continue
            metadata_path = snapshot_dir / "snapshot.json"
            try:
                if metadata_path.is_symlink() or not metadata_path.is_file() or metadata_path.stat().st_size > MAX_REGISTRY_BYTES:
                    continue
                metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                continue
            if (
                not isinstance(metadata, Mapping)
                or metadata.get("schema_version") != 1
                or metadata.get("owner") != "aec-verified-graphify-rollback"
                or metadata.get("project_id") != project_id
                or not isinstance(metadata.get("files"), list)
            ):
                continue
        else:
            metadata = snapshot["metadata"]
        for row in metadata["files"]:
            if not isinstance(row, Mapping):
                continue
            digest = row.get("sha256")
            size = row.get("bytes")
            relative = row.get("path")
            if (
                not isinstance(digest, str) or not _SHA256.fullmatch(digest)
                or isinstance(size, bool) or not isinstance(size, int) or size < 0
                or not isinstance(relative, str) or not relative or "\\" in relative
            ):
                continue
            parts = relative.split("/")
            if any(part in {"", ".", ".."} for part in parts):
                continue
            output = snapshot_dir / "graphify-out"
            if output.is_symlink() or not output.is_dir():
                continue
            candidate = output.joinpath(*parts)
            parent = output
            unsafe = False
            for part in parts[:-1]:
                parent = parent / part
                if parent.is_symlink() or not parent.is_dir():
                    unsafe = True
                    break
            if unsafe or candidate.is_symlink() or not candidate.is_file():
                continue
            candidates.setdefault((digest, size), []).append((candidate, dict(row)))

    before_bytes = _allocated_bytes(store)
    temp_dir: Path | None = None
    files_linked = 0
    link_errors = 0
    checked_candidates: dict[tuple[Path, str, int], tuple[int, int, int, int, int, int] | None] = {}
    try:
        target_entries = []
        for snapshot_id in selected_ids:
            selected = verified.get(snapshot_id)
            if selected is None:
                continue
            for row in selected["metadata"]["files"]:
                target_entries.append((snapshot_id, selected["graphify_out"], row))
        for snapshot_id, output, row in target_entries:
            target = output.joinpath(*row["path"].split("/"))
            try:
                target_stat = target.lstat()
            except OSError:
                skipped += 1
                continue
            if stat.S_ISLNK(target_stat.st_mode) or not stat.S_ISREG(target_stat.st_mode):
                skipped += 1
                continue
            for candidate, _ in candidates.get((row["sha256"], row["bytes"]), []):
                if candidate == target or candidate.is_relative_to(output.parent):
                    continue
                try:
                    candidate_stat = candidate.lstat()
                    candidate_key = (candidate, row["sha256"], row["bytes"])
                    validated = checked_candidates.get(candidate_key)
                    if candidate_key not in checked_candidates:
                        compatible = (
                            not stat.S_ISLNK(candidate_stat.st_mode)
                            and stat.S_ISREG(candidate_stat.st_mode)
                            and candidate_stat.st_size == row["bytes"]
                            and stat.S_IMODE(candidate_stat.st_mode) == stat.S_IMODE(target_stat.st_mode)
                            and getattr(candidate_stat, "st_uid", None) == getattr(target_stat, "st_uid", None)
                            and getattr(candidate_stat, "st_gid", None) == getattr(target_stat, "st_gid", None)
                            and _sha256_file(candidate) == row["sha256"]
                        )
                        checked_candidates[candidate_key] = (
                            (
                                candidate_stat.st_dev, candidate_stat.st_ino, candidate_stat.st_mode,
                                candidate_stat.st_size, getattr(candidate_stat, "st_uid", -1),
                                getattr(candidate_stat, "st_gid", -1),
                            )
                            if compatible else None
                        )
                        validated = checked_candidates[candidate_key]
                    if (
                        validated is None or stat.S_IMODE(validated[2]) != stat.S_IMODE(target_stat.st_mode)
                        or validated[3] != target_stat.st_size
                        or validated[4] != getattr(target_stat, "st_uid", -1)
                        or validated[5] != getattr(target_stat, "st_gid", -1)
                    ):
                        continue
                    if (candidate_stat.st_dev, candidate_stat.st_ino) == (target_stat.st_dev, target_stat.st_ino):
                        break
                    if temp_dir is None:
                        temp_dir = Path(tempfile.mkdtemp(prefix=".aec-rollback-dedupe-", dir=store))
                    link_path = temp_dir / f"{files_linked:08d}.link"
                    os.link(candidate, link_path, follow_symlinks=False)
                    os.replace(link_path, target)
                    files_linked += 1
                    break
                except OSError:
                    link_errors += 1
                    continue
    finally:
        if temp_dir is not None:
            shutil.rmtree(temp_dir, ignore_errors=True)

    # Every changed manifest is checked again before the operation is reported.
    for snapshot_id, snapshot in verified.items():
        _verify_rollback_snapshot(all_dirs[snapshot_id], project_id)
    bytes_reclaimed = max(0, before_bytes - _allocated_bytes(store))
    partial = bool(skipped or link_errors)
    return {
        "status": "BLOCKED" if partial else "COMPLETE",
        "snapshots_verified": len(verified), "snapshots_skipped": skipped,
        "files_linked": files_linked, "bytes_reclaimed": bytes_reclaimed,
        "link_errors": link_errors,
    }


def _verified_rollback_snapshot_for_hash(
    project_store: Path, project_id: str, expected_graph_sha256: str,
) -> dict[str, Any] | None:
    """Find a checksum-verified rollback matching the registry's last trusted graph."""
    rollback_root = project_store / ".aec-graphify-rollback"
    if rollback_root.is_symlink():
        raise GraphifyRegistryError("rollback directory cannot be a symlink")
    if not rollback_root.is_dir():
        return None
    candidates = []
    for snapshot_dir in rollback_root.iterdir():
        if (
            snapshot_dir.is_symlink()
            or not snapshot_dir.is_dir()
            or not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}", snapshot_dir.name)
        ):
            continue
        metadata_path = snapshot_dir / "snapshot.json"
        if metadata_path.is_symlink() or not metadata_path.is_file() or metadata_path.stat().st_size > MAX_REGISTRY_BYTES:
            continue
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if isinstance(metadata, Mapping) and metadata.get("graph_sha256") == expected_graph_sha256:
            candidates.append(snapshot_dir)
    for snapshot_dir in sorted(candidates, key=lambda item: item.name, reverse=True):
        try:
            verified = _verify_rollback_snapshot(snapshot_dir, project_id)
            graph = _graph_snapshot(verified["graphify_out"] / "graph.json", project_id, project_store.parent)
        except (OSError, UnicodeError, GraphifyRegistryError):
            continue
        if graph.get("graph_sha256") == expected_graph_sha256:
            return {
                "snapshot_id": snapshot_dir.name,
                "snapshot_dir": snapshot_dir,
                "graphify_out": verified["graphify_out"],
                "graph_sha256": expected_graph_sha256,
                "metadata": dict(verified["metadata"]),
            }
    return None


def _write_latest_snapshot(base: Path, project_id: str, snapshot_id: str) -> None:
    pointer = base / project_id / ".aec-graphify-rollback" / "latest.json"
    _write_json_atomic(pointer, {"schema_version": 1, "project_id": project_id, "snapshot_id": snapshot_id})


def _latest_snapshot_id(base: Path, project_id: str) -> str:
    pointer = base / project_id / ".aec-graphify-rollback" / "latest.json"
    if pointer.is_symlink() or not pointer.is_file() or pointer.stat().st_size > 4096:
        raise GraphifyRegistryError("no verified rollback snapshot is registered")
    try:
        data = json.loads(pointer.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise GraphifyRegistryError("rollback snapshot pointer is unreadable") from exc
    if not isinstance(data, Mapping):
        raise GraphifyRegistryError("rollback snapshot pointer is invalid")
    snapshot_id = data.get("snapshot_id")
    if data.get("project_id") != project_id or not isinstance(snapshot_id, str) or not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}", snapshot_id):
        raise GraphifyRegistryError("rollback snapshot pointer is invalid")
    return snapshot_id


def _create_stage(project_store: Path, project_id: str) -> tuple[Path, Path]:
    stage_id = uuid.uuid4().hex
    stage_root = project_store / f".aec-staging-{stage_id}"
    stage_root.mkdir(mode=0o700)
    _write_json_atomic(stage_root / "owner.json", {"owner": "aec-graphify-staging", "project_id": project_id, "stage_id": stage_id})
    return stage_root, stage_root / "graphify-out"


def _cleanup_owned_directory(path: Path, parent: Path, *, owner: str, project_id: str, prefix: str) -> None:
    path = Path(path)
    parent = Path(parent).resolve(strict=True)
    if path.is_symlink() or not path.exists():
        if path.is_symlink():
            raise GraphifyRegistryError("refusing to clean a symlinked task-owned directory")
        return
    resolved = path.resolve(strict=True)
    if resolved.parent != parent or not path.name.startswith(prefix):
        raise GraphifyRegistryError("task-owned cleanup path escaped its designated directory")
    marker = path / "owner.json"
    if marker.is_symlink() or not marker.is_file():
        raise GraphifyRegistryError("task-owned cleanup marker is missing")
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise GraphifyRegistryError("task-owned cleanup marker is unreadable") from exc
    if not isinstance(data, Mapping) or data.get("owner") != owner or data.get("project_id") != project_id:
        raise GraphifyRegistryError("task-owned cleanup marker does not match the selected project")
    shutil.rmtree(resolved)


@contextmanager
def temporary_merged_view(
    selected_root: str | Path,
    sibling_project_ids: Sequence[str],
    *,
    graphify_executable: str | None = None,
    registry_path: str | Path | None = None,
    graph_root: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
    home: str | Path | None = None,
) -> Iterator[dict[str, Any]]:
    """Create a quota-checked merged view of explicitly linked shards and always remove it."""
    canonical = canonical_root(selected_root, strict=True)
    base, path = _registry_file(registry_path, graph_root, environ, home)
    registry = load_registry(path, graph_root=base)
    selected_id = project_id_for_root(canonical)
    records = {row["project_id"]: row for row in registry["roots"]}
    if selected_id not in records:
        raise GraphifyRegistryError("temporary views require an explicitly registered selected root")
    if not isinstance(sibling_project_ids, (list, tuple)) or not sibling_project_ids or len(sibling_project_ids) > MAX_LATERAL_SHARDS:
        raise GraphifyRegistryError(f"temporary views require between 1 and {MAX_LATERAL_SHARDS} sibling shards")
    if len(set(sibling_project_ids)) != len(sibling_project_ids) or selected_id in sibling_project_ids:
        raise GraphifyRegistryError("temporary view sibling IDs must be unique and exclude the selected root")
    selected_state = resolve_registered_root(canonical, registry_path=path, graph_root=base)
    if selected_state.get("resolution_status") != "READY":
        raise GraphifyRegistryError("temporary view selected shard is not current")
    selected_links: dict[str, list[dict[str, Any]]] = {}
    for sibling_id in sibling_project_ids:
        sibling = records.get(sibling_id)
        if sibling is None:
            raise GraphifyRegistryError("temporary view includes an unregistered sibling")
        state = resolve_registered_root(sibling["root_path"], registry_path=path, graph_root=base)
        if state.get("resolution_status") != "READY":
            raise GraphifyRegistryError("temporary view includes a missing or stale sibling shard")
        current_links = []
        for link in registry["cross_shard_links"]:
            endpoints = {link["source"]["project_id"], link["target"]["project_id"]}
            if endpoints != {selected_id, sibling_id}:
                continue
            if link.get("status") == "AMBIGUOUS" or (link.get("status") == "INFERRED" and float(link.get("confidence", 0)) < 0.75):
                continue
            status, _ = _link_current_status(link, records, base, path)
            if status == "READY":
                current_links.append(link)
        if not current_links:
            raise GraphifyRegistryError("temporary view sibling has no fresh, traversable parent link")
        selected_links[sibling_id] = current_links
    executable = graphify_executable or shutil.which("graphify")
    if not executable:
        raise GraphifyRegistryError("Graphify CLI is unavailable")
    project_store = base / selected_id
    if project_store.is_symlink():
        raise GraphifyRegistryError("Graphify project storage cannot be a symlink")
    graph_paths = [_shard_graph_path(base, records[pid]) for pid in [selected_id, *sibling_project_ids]]
    source_sizes = sum(p.stat().st_size for p in graph_paths)
    source_nodes: list[dict[str, Any]] = []
    sources: list[dict[str, Any]] = []
    for pid, graph_path in zip([selected_id, *sibling_project_ids], graph_paths):
        record = records[pid]
        graph_data = _read_graph_data(graph_path)
        refs = []
        for node in graph_data.get("nodes", []):
            if not isinstance(node, Mapping) or not isinstance(node.get("id"), str):
                continue
            ref = {"project_id": pid, "node_id": node["id"], "source_file": _graph_source_relative(record["root_path"], node["source_file"])} if node.get("source_file") else None
            if ref:
                refs.append(ref)
                merged_id = node["id"] if node.get("external") else f"{pid}::{node['id']}"
                source_nodes.append({**ref, "merged_node_id": merged_id})
        sources.append({
            "project_id": pid, "root_path": record["root_path"],
            "graph_path": str(graph_path), "graph_sha256": record["graph_sha256"],
            "node_count": len(graph_data["nodes"]), "node_refs": refs,
        })
    projected = source_sizes * 2 + len(source_nodes) * 256 + 128 * 1024
    preflight_storage(base, project_id=selected_id, projected_bytes=projected)
    temp_parent = project_store / "temporary"
    if temp_parent.is_symlink():
        raise GraphifyRegistryError("temporary Graphify view directory cannot be a symlink")
    temp_parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    view_id = uuid.uuid4().hex
    view_dir = temp_parent / f"aec-view-{view_id}"
    view_dir.mkdir(mode=0o700)
    _write_json_atomic(view_dir / "owner.json", {"owner": "aec-graphify-temporary-view", "project_id": selected_id, "view_id": view_id})
    graph_path = view_dir / "graph.json"
    provenance_path = view_dir / "provenance.json"
    env = _without_semantic_credentials(os.environ if environ is None else environ)
    env["GRAPHIFY_NO_TIPS"] = "1"
    try:
        run = subprocess.run(
            [executable, "merge-graphs", *[str(p) for p in graph_paths], "--out", str(graph_path)],
            cwd=canonical, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
        )
        if run.returncode != 0:
            tail = (run.stderr or run.stdout)[-1500:].strip()
            raise GraphifyRegistryError(f"temporary Graphify view failed (exit {run.returncode}): {tail}")
        merged = _read_graph_data(graph_path)
        merged_ids = {str(node["id"]): node for node in merged["nodes"] if isinstance(node, Mapping) and isinstance(node.get("id"), str)}
        missing_refs = [ref for ref in source_nodes if ref["merged_node_id"] not in merged_ids]
        if missing_refs:
            raise GraphifyRegistryError("temporary Graphify view lost original shard node references")
        provenance = {
            "schema_version": 1, "view_id": view_id, "selected_project_id": selected_id,
            "created_at": _timestamp(), "sources": sources, "node_refs": source_nodes,
        }
        _write_json_atomic(provenance_path, provenance)
        measured = storage_usage(base, project_id=selected_id)
        if measured["status"] == "LIMIT":
            raise GraphifyRegistryError("temporary Graphify view exceeded a storage limit after merge")
        yield {
            "view_id": view_id, "graph_path": str(graph_path),
            "graph_sha256": _sha256_file(graph_path), "provenance_path": str(provenance_path),
            "sources": sources, "node_refs": source_nodes,
        }
    except (OSError, subprocess.SubprocessError) as exc:
        raise GraphifyRegistryError(f"temporary Graphify view failed: {exc}") from exc
    finally:
        _cleanup_owned_directory(
            view_dir, temp_parent, owner="aec-graphify-temporary-view",
            project_id=selected_id, prefix="aec-view-",
        )
        try:
            temp_parent.rmdir()
        except OSError:
            pass


def _prepare_rollback_snapshot(
    project_store: Path,
    active_output: Path,
    project_id: str,
    base: Path,
    *,
    registry_path: Path,
) -> tuple[str, Path, dict[str, Any]]:
    rollback_root = project_store / ".aec-graphify-rollback"
    if rollback_root.is_symlink():
        raise GraphifyRegistryError("rollback directory cannot be a symlink")
    payload = _snapshot_payload(active_output, project_id)
    encoded = (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    snapshot_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    snapshot_dir = rollback_root / snapshot_id
    if snapshot_dir.exists() or snapshot_dir.is_symlink():
        raise GraphifyRegistryError("rollback snapshot ID already exists")
    registry_extra = registry_path.stat().st_size if registry_path.is_file() else 4096
    # The stage is already included in current accounting. Reserve the snapshot
    # manifest, pointer, directory entries, and atomic parent-registry temp copy.
    preflight_storage(
        base, project_id=project_id,
        projected_bytes=len(encoded) + registry_extra + 32 * 1024,
    )
    snapshot_dir.mkdir(parents=True, mode=0o700)
    try:
        _write_json_atomic(snapshot_dir / "snapshot.json", payload)
    except BaseException:
        shutil.rmtree(snapshot_dir, ignore_errors=True)
        raise
    return snapshot_id, snapshot_dir, payload


def _prepare_stale_output_quarantine(
    project_store: Path,
    active_output: Path,
    project_id: str,
    base: Path,
    registry_path: Path,
    expected_graph_sha256: str,
) -> tuple[Path, dict[str, Any]]:
    """Reserve a non-restorable holding area for the externally changed output."""
    quarantine_root = project_store / ".aec-graphify-quarantine"
    if quarantine_root.is_symlink():
        raise GraphifyRegistryError("stale Graphify quarantine directory cannot be a symlink")
    if active_output.is_symlink() or not active_output.is_dir():
        raise GraphifyRegistryError("stale Graphify output directory is missing or symlinked")
    graph_path = active_output / "graph.json"
    observed_graph_sha256 = _sha256_file(graph_path)
    if observed_graph_sha256 == expected_graph_sha256:
        raise GraphifyRegistryError("stale Graphify output no longer differs from the registered graph")
    files = _tree_file_manifest(active_output)
    quarantine_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    quarantine_dir = quarantine_root / quarantine_id
    if quarantine_dir.exists() or quarantine_dir.is_symlink():
        raise GraphifyRegistryError("stale Graphify quarantine ID already exists")
    metadata = {
        "schema_version": 1,
        "owner": "aec-stale-graphify-quarantine",
        "project_id": project_id,
        "created_at": _timestamp(),
        "registered_graph_sha256": expected_graph_sha256,
        "observed_graph_sha256": observed_graph_sha256,
        "restorable": False,
        "files": files,
    }
    encoded_size = len((json.dumps(metadata, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8"))
    registry_extra = registry_path.stat().st_size if registry_path.is_file() else 4096
    preflight_storage(base, project_id=project_id, projected_bytes=encoded_size + registry_extra + 32 * 1024)
    quarantine_dir.mkdir(parents=True, mode=0o700)
    try:
        _write_json_atomic(quarantine_dir / "quarantine.json", metadata)
    except BaseException:
        shutil.rmtree(quarantine_dir, ignore_errors=True)
        raise
    return quarantine_dir, metadata


def _restore_registered_root_record(
    original_registry: Mapping[str, Any],
    project_id: str,
    registry_path: Path,
    graph_root: Path,
) -> None:
    """Restore one failed refresh row without discarding concurrent registry changes."""
    original = _registered_record(original_registry, project_id)
    if original is None:
        raise GraphifyRegistryError("failed refresh has no original registered-root record")
    with _registry_write_lock(graph_root):
        current = load_registry(registry_path, graph_root=graph_root)
        latest = _registered_record(current, project_id)
        restored = dict(original)
        if latest is not None:
            for field in ("label", "node_refs"):
                if field in latest:
                    restored[field] = latest[field]
        current["roots"] = [row for row in current["roots"] if row["project_id"] != project_id]
        current["roots"].append(restored)
        current["roots"].sort(key=lambda row: row["project_id"])
        current["updated_at"] = _timestamp()
        save_registry(current, registry_path=registry_path, graph_root=graph_root)


def _publish_staged_graphify_output(
    root: Path,
    base: Path,
    registry_path: Path,
    project_id: str,
    active_output: Path,
    staged_output: Path,
    *,
    stale_recovery_snapshot_id: str | None = None,
    expected_graph_sha256: str | None = None,
    source_observed_at: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    project_store = base / project_id
    quarantine_dir = None
    original_registry = None
    if stale_recovery_snapshot_id is None:
        snapshot_id, snapshot_dir, payload = _prepare_rollback_snapshot(
            project_store, active_output, project_id, base, registry_path=registry_path,
        )
        saved_output = snapshot_dir / "graphify-out"
        latest_snapshot_id = snapshot_id
    else:
        if not isinstance(expected_graph_sha256, str) or not _SHA256.fullmatch(expected_graph_sha256):
            raise GraphifyRegistryError("stale recovery requires the registered graph checksum")
        trusted_snapshot = _verified_rollback_snapshot_for_hash(project_store, project_id, expected_graph_sha256)
        if trusted_snapshot is None or trusted_snapshot["snapshot_id"] != stale_recovery_snapshot_id:
            raise GraphifyRegistryError("stale recovery snapshot is no longer checksum-verified")
        original_registry = load_registry(registry_path, graph_root=base)
        quarantine_dir, quarantine_metadata = _prepare_stale_output_quarantine(
            project_store, active_output, project_id, base, registry_path, expected_graph_sha256,
        )
        snapshot_id = stale_recovery_snapshot_id
        snapshot_dir = trusted_snapshot["snapshot_dir"]
        saved_output = quarantine_dir / "graphify-out"
        payload = trusted_snapshot["metadata"]
        latest_snapshot_id = stale_recovery_snapshot_id
    moved_old = False
    moved_new = False
    registry_update_attempted = False
    try:
        os.replace(active_output, saved_output)
        moved_old = True
        os.replace(staged_output, active_output)
        moved_new = True
        registry_update_attempted = True
        updated = register_root(
            root, registry_path=registry_path, graph_root=base,
            source_observed_at=source_observed_at,
        )
        _write_latest_snapshot(base, project_id, latest_snapshot_id)
    except BaseException:
        try:
            if moved_new and active_output.exists():
                os.replace(active_output, staged_output)
            if moved_old and saved_output.exists():
                os.replace(saved_output, active_output)
            if registry_update_attempted:
                if original_registry is not None:
                    _restore_registered_root_record(
                        original_registry, project_id, registry_path, base,
                    )
                else:
                    current = resolve_registered_root(root, registry_path=registry_path, graph_root=base)
                    if current.get("resolution_status") != "READY":
                        register_root(root, registry_path=registry_path, graph_root=base)
                    if parent_graph_status(registry_path, graph_root=base).get("status") != "CURRENT":
                        sync_parent_graph(registry_path=registry_path, graph_root=base)
            if quarantine_dir is not None and quarantine_dir.exists():
                shutil.rmtree(quarantine_dir)
            elif stale_recovery_snapshot_id is None and moved_old and snapshot_dir.exists():
                shutil.rmtree(snapshot_dir)
        except BaseException as restore_error:
            raise GraphifyRegistryError(f"Graphify publish failed and automatic recovery failed: {restore_error}")
        if not moved_old and quarantine_dir is None:
            shutil.rmtree(snapshot_dir, ignore_errors=True)
        raise
    rollback = {
        "snapshot_id": snapshot_id, "verified": True,
        "graph_sha256": payload["graph_sha256"],
        "path": str(snapshot_dir),
    }
    if stale_recovery_snapshot_id is None:
        try:
            rollback["storage_deduplication"] = deduplicate_rollback_snapshot_files(
                project_store, project_id, snapshot_ids=[snapshot_id],
            )
        except (OSError, GraphifyRegistryError) as exc:
            # Dedupe is an optimization. A filesystem or metadata issue here
            # must not turn a successfully published graph into a failed task.
            rollback["storage_deduplication"] = {
                "status": "FAILED", "reason": str(exc), "files_linked": 0,
            }
    if quarantine_dir is not None:
        rollback["selected_as_latest"] = True
        rollback["quarantined_output"] = {
            "path": str(saved_output),
            "graph_sha256": quarantine_metadata["observed_graph_sha256"],
            "restorable": False,
        }
    return updated, rollback


def restore_graph_snapshot(
    root: str | Path,
    *,
    snapshot_id: str | None = None,
    registry_path: str | Path | None = None,
    graph_root: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
    home: str | Path | None = None,
) -> dict[str, Any]:
    """Restore a checksum-verified rollback without deleting the selected snapshot."""
    canonical = canonical_root(root, strict=True)
    base, path = _registry_file(registry_path, graph_root, environ, home)
    current = resolve_registered_root(canonical, registry_path=path, graph_root=base)
    if current.get("resolution_status") != "READY":
        raise GraphifyRegistryError("rollback requires a registered root with a current Graphify shard")
    project_id = current["project_id"]
    project_store = base / project_id
    if snapshot_id is None:
        snapshot_id = _latest_snapshot_id(base, project_id)
    if not isinstance(snapshot_id, str) or not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}", snapshot_id):
        raise GraphifyRegistryError("rollback snapshot ID is invalid")
    snapshot_dir = project_store / ".aec-graphify-rollback" / snapshot_id
    snapshot = _verify_rollback_snapshot(snapshot_dir, project_id)
    active_output = _shard_graph_path(base, current).parent
    if active_output.is_symlink():
        raise GraphifyRegistryError("active Graphify output cannot be a symlink")
    source_output = snapshot["graphify_out"]
    estimated = _allocated_bytes(source_output) + 128 * 1024
    preflight_storage(base, project_id=project_id, projected_bytes=estimated)
    stage_root, staged_output = _create_stage(project_store, project_id)
    try:
        shutil.copytree(source_output, staged_output, symlinks=False)
        _graph_snapshot(staged_output / "graph.json", project_id, base)
        _tree_file_manifest(staged_output)
        registry_extra = path.stat().st_size if path.is_file() else 4096
        preflight_storage(base, project_id=project_id, projected_bytes=registry_extra + 64 * 1024)
        updated, rollback = _publish_staged_graphify_output(
            canonical, base, path, project_id, active_output, staged_output,
        )
        return {"status": "RESTORED", "root": updated, "restored_snapshot_id": snapshot_id, "rollback_snapshot": rollback}
    finally:
        if stage_root.exists():
            _cleanup_owned_directory(
                stage_root, project_store, owner="aec-graphify-staging",
                project_id=project_id, prefix=".aec-staging-",
            )


def _temporarily_stamp_preserved_sources(
    root: Path, staged_manifest: Path, sources: Sequence[str],
) -> dict[str, tuple[str, dict[str, Any] | None]]:
    """Make explicitly preserved files look unchanged to native update.

    The returned original manifest rows (or absence) must be restored before
    publishing the staged graph, so the sources remain pending and their graph
    nodes are carried forward without re-extraction.
    """
    if isinstance(sources, (str, bytes)):
        raise GraphifyRegistryError("preserved sources must be a sequence of relative paths")
    if not sources:
        return {}
    if staged_manifest.is_symlink():
        raise GraphifyRegistryError("Graphify manifest cannot be a symlink while preserving sources")
    if staged_manifest.exists():
        if not staged_manifest.is_file() or staged_manifest.stat().st_size > MAX_REGISTRY_BYTES:
            raise GraphifyRegistryError("Graphify manifest is invalid while preserving sources")
        try:
            manifest = json.loads(staged_manifest.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise GraphifyRegistryError("Graphify manifest is unreadable while preserving sources") from exc
    else:
        manifest = {}
    if not isinstance(manifest, dict):
        raise GraphifyRegistryError("Graphify manifest must be a JSON object")
    originals: dict[str, tuple[str, dict[str, Any] | None]] = {}
    seen: set[str] = set()
    for raw_source in sources:
        relative = _relative_source_path(raw_source)
        if relative in seen:
            raise GraphifyRegistryError("preserved source paths must be unique")
        seen.add(relative)
        if _is_sensitive_source(relative):
            raise GraphifyRegistryError("sensitive sources cannot be preserved or read for Graphify refresh")
        source_path = _verified_source_path(root, relative)
        matching_keys = []
        for candidate in manifest:
            if not isinstance(candidate, str):
                continue
            try:
                if _graph_source_relative(root, candidate) == relative:
                    matching_keys.append(candidate)
            except GraphifyRegistryError:
                continue
        if len(matching_keys) > 1:
            raise GraphifyRegistryError(f"preserved source has duplicate manifest identities: {relative}")
        key = matching_keys[0] if matching_keys else relative
        prior_value = manifest.get(key)
        if prior_value is not None and not isinstance(prior_value, Mapping):
            raise GraphifyRegistryError(f"preserved source has an invalid Graphify manifest row: {relative}")
        row = dict(prior_value) if isinstance(prior_value, Mapping) else None
        if source_path.stat().st_size > MAX_LINK_SOURCE_BYTES:
            raise GraphifyRegistryError(f"preserved source exceeds the bounded 32 MiB read limit: {relative}")
        digest = hashlib.md5(usedforsecurity=False)
        with source_path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        temporary_row = dict(row or {})
        temporary_row["mtime"] = source_path.stat().st_mtime
        temporary_row["ast_hash"] = digest.hexdigest()
        temporary_row.setdefault("semantic_hash", "")
        manifest[key] = temporary_row
        originals[relative] = (key, row)
    _write_json_atomic(staged_manifest, manifest)
    return originals


def _restore_preserved_manifest_rows(
    root: Path, staged_manifest: Path, originals: Mapping[str, tuple[str, dict[str, Any] | None]],
) -> None:
    if not originals:
        return
    try:
        manifest = json.loads(staged_manifest.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise GraphifyRegistryError("Graphify manifest is unreadable while restoring preserved sources") from exc
    if not isinstance(manifest, dict):
        raise GraphifyRegistryError("Graphify manifest must be a JSON object")
    for relative, (key, row) in originals.items():
        for candidate in tuple(manifest):
            if not isinstance(candidate, str):
                continue
            try:
                same_source = _graph_source_relative(root, candidate) == relative
            except GraphifyRegistryError:
                same_source = False
            if same_source:
                manifest.pop(candidate, None)
        if row is not None:
            manifest[key] = dict(row)
    _write_json_atomic(staged_manifest, manifest)


def _ensure_aec_architecture_doc_includes(root: str | Path, staged_output: Path) -> bool:
    """Keep AEC's dated architecture records in its external Graphify shard.

    Graphify's per-shard build config excludes Markdown broadly and then opts
    selected documents back in. Add only AEC's architecture-update directory;
    selected project shards keep their own configuration unchanged.
    """
    canonical = canonical_root(root, strict=True)
    if canonical != canonical_root(_AEC_SOURCE_ROOT, strict=True):
        return False

    config_path = staged_output / ".graphify_build.json"
    if config_path.is_symlink() or (config_path.exists() and not config_path.is_file()):
        raise GraphifyRegistryError("Graphify build config is not a regular file")
    if config_path.exists():
        try:
            if config_path.stat().st_size > MAX_REGISTRY_BYTES:
                raise GraphifyRegistryError("Graphify build config exceeds its size limit")
            config = json.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise GraphifyRegistryError("Graphify build config is unreadable") from exc
        if not isinstance(config, dict):
            raise GraphifyRegistryError("Graphify build config must be a JSON object")
    else:
        config = {}

    excludes = config.get("excludes", [])
    if not isinstance(excludes, list) or any(not isinstance(item, str) for item in excludes):
        raise GraphifyRegistryError("Graphify build config excludes must be a string list")
    updated = False
    for pattern in _AEC_ARCHITECTURE_DOC_INCLUDES:
        if pattern not in excludes:
            excludes.append(pattern)
            updated = True
    if updated or not config_path.exists():
        config["excludes"] = excludes
        _write_json_atomic(config_path, config)
    return updated


def refresh_registered_root(
    root: str | Path,
    *,
    graphify_executable: str | None = None,
    preserve_sources: Sequence[str] = (),
    registry_path: str | Path | None = None,
    graph_root: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
    home: str | Path | None = None,
) -> dict[str, Any]:
    """Refresh one registered Graphify root under a per-root nonblocking lock."""
    canonical = canonical_root(root, strict=True)
    base, path = _registry_file(registry_path, graph_root, environ, home)
    current = resolve_registered_root(canonical, registry_path=path, graph_root=base)
    if current.get("resolution_status") not in {"READY", "STALE"}:
        raise GraphifyRegistryError("refresh requires a registered root with an existing Graphify shard")
    project_store = base / current["project_id"]
    if project_store.is_symlink() or not project_store.is_dir():
        raise GraphifyRegistryError("registered Graphify project store is missing or symlinked")
    lock_root = base / ".aec-locks"
    if lock_root.is_symlink():
        raise GraphifyRegistryError("Graphify lock directory cannot be a symlink")
    lock_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        lock_root.resolve(strict=True).relative_to(base)
    except ValueError as exc:
        raise GraphifyRegistryError("Graphify lock directory escapes external storage") from exc
    lock_path = lock_root / f"{current['project_id']}.refresh.lock"
    with file_lock(lock_path, blocking=False) as acquired:
        if not acquired:
            raise GraphifyRegistryError("another Graphify refresh is already running for this root")
        return _refresh_registered_root_locked(
            canonical,
            graphify_executable=graphify_executable,
            preserve_sources=preserve_sources,
            registry_path=path,
            graph_root=base,
            environ=environ,
            home=home,
        )


def _refresh_registered_root_locked(
    root: str | Path,
    *,
    graphify_executable: str | None = None,
    preserve_sources: Sequence[str] = (),
    registry_path: str | Path | None = None,
    graph_root: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
    home: str | Path | None = None,
) -> dict[str, Any]:
    """Refresh a current shard or recover a stale one from a verified snapshot."""
    canonical = canonical_root(root, strict=True)
    base, path = _registry_file(registry_path, graph_root, environ, home)
    current = resolve_registered_root(canonical, registry_path=path, graph_root=base)
    resolution = current.get("resolution_status")
    if resolution not in {"READY", "STALE"}:
        raise GraphifyRegistryError("refresh requires a registered root with an existing Graphify shard")
    graph_path = _shard_graph_path(base, current)
    active_output = graph_path.parent
    project_id = current["project_id"]
    project_store = base / project_id
    if active_output.is_symlink() or project_store.is_symlink():
        raise GraphifyRegistryError("registered Graphify output cannot be a symlink")
    if not active_output.is_dir():
        raise GraphifyRegistryError("registered Graphify output directory is missing")
    recovery_snapshot = None
    seed_output = active_output
    if resolution == "STALE":
        recovery_snapshot = _verified_rollback_snapshot_for_hash(
            project_store, project_id, current["graph_sha256"],
        )
        if recovery_snapshot is None:
            raise GraphifyRegistryError(
                "no checksum-verified rollback snapshot matches the registered graph hash; "
                "preserve this shard and review an explicit rebuild"
            )
        seed_output = recovery_snapshot["graphify_out"]
    executable = graphify_executable or shutil.which("graphify")
    if not executable:
        raise GraphifyRegistryError("Graphify CLI is unavailable")
    seed_output_bytes = _allocated_bytes(seed_output)
    stage_projection = seed_output_bytes + max(seed_output_bytes // 4, 1024 * 1024) + 128 * 1024
    preflight_storage(base, project_id=project_id, projected_bytes=stage_projection)
    seed_graph = _graph_snapshot(seed_output / "graph.json", project_id, base)
    if seed_graph.get("graph_sha256") != current["graph_sha256"]:
        raise GraphifyRegistryError("Graphify refresh seed does not match the registered graph hash")
    seed_manifest = _tree_file_manifest(seed_output)
    before = current.get("graph_sha256")
    stage_root, staged_output = _create_stage(project_store, project_id)
    try:
        shutil.copytree(seed_output, staged_output, symlinks=False)
        _ensure_aec_architecture_doc_includes(canonical, staged_output)
        staged_graph = staged_output / "graph.json"
        staged_manifest = staged_output / "manifest.json"
        preserved_rows = _temporarily_stamp_preserved_sources(canonical, staged_manifest, preserve_sources)
        env = _without_semantic_credentials(os.environ if environ is None else environ)
        env.update({"GRAPHIFY_OUT": str(staged_output), "GRAPHIFY_NO_TIPS": "1"})
        pending_before_update = _semantic_pending_documents(canonical, staged_graph)
        pending_before_update = [
            source for source in pending_before_update
            if source not in {_relative_source_path(value) for value in preserve_sources}
        ]
        semantic_cache_snapshot_path = stage_root / ".aec-semantic-cache-snapshot.json"
        semantic_cache_snapshot = None
        if pending_before_update:
            semantic_cache_snapshot = _preserve_semantic_cache_for_refresh(
                canonical,
                active_output,
                semantic_cache_snapshot_path,
                pending_before_update,
                executable,
                env,
                action="capture",
            )
        try:
            run = subprocess.run(
                [executable, "update", str(canonical)], cwd=canonical, env=env,
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise GraphifyRegistryError(f"Graphify incremental refresh failed: {exc}") from exc
        finally:
            _restore_preserved_manifest_rows(canonical, staged_manifest, preserved_rows)
        if run.returncode != 0:
            tail = (run.stderr or run.stdout)[-1500:].strip()
            raise GraphifyRegistryError(f"Graphify incremental refresh failed (exit {run.returncode}): {tail}")
        _graph_snapshot(staged_graph, project_id, base)
        pending_semantic_documents = _semantic_pending_documents(canonical, staged_graph)
        semantic_cache_refresh = None
        semantic_cache_restore = None
        if semantic_cache_snapshot and semantic_cache_snapshot.get("status") == "CAPTURED":
            semantic_cache_restore = _preserve_semantic_cache_for_refresh(
                canonical,
                staged_output,
                semantic_cache_snapshot_path,
                pending_before_update,
                executable,
                env,
                action="restore",
            )
        if pending_semantic_documents:
            semantic_cache_refresh = _merge_cached_semantic_documents(
                canonical, staged_output, pending_semantic_documents, executable, env,
            )
            if semantic_cache_snapshot is not None:
                semantic_cache_refresh["cache_snapshot"] = semantic_cache_snapshot
            if semantic_cache_restore is not None:
                semantic_cache_refresh["cache_restore"] = semantic_cache_restore
            if semantic_cache_refresh.get("status") == "MERGED":
                try:
                    semantic_finalize = subprocess.run(
                        [executable, "cluster-only", str(canonical)],
                        cwd=canonical,
                        env=env,
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=300,
                    )
                except (OSError, subprocess.SubprocessError) as exc:
                    semantic_finalize = None
                    semantic_cache_refresh = {
                        "status": "BLOCKED",
                        "reason": f"Graphify semantic clustering failed: {exc}",
                    }
                if semantic_finalize is not None and semantic_finalize.returncode != 0:
                    semantic_cache_refresh = {
                        "status": "BLOCKED",
                        "reason": "Graphify semantic clustering failed: "
                        + (semantic_finalize.stderr or semantic_finalize.stdout)[-1200:].strip(),
                    }
                elif semantic_finalize is not None:
                    semantic_cache_refresh["cluster_refresh"] = "CURRENT"
                    semantic_cache_refresh["cluster_stdout"] = semantic_finalize.stdout[-1200:]
                if semantic_cache_refresh.get("status") == "MERGED":
                    pending_semantic_documents = _semantic_pending_documents(canonical, staged_graph)
        pending_indexed_sources = _manifest_pending_sources(canonical, staged_graph)
        coverage_blocker = _run_graphify_detect(canonical, staged_output, executable, env)
        staged_snapshot = _graph_snapshot(staged_graph, project_id, base)
        coverage_ready = _coverage_complete(staged_snapshot)
        if not coverage_ready and coverage_blocker is None:
            coverage_blocker = "Graphify detector did not produce valid coverage counts"
        _set_semantic_pending_marker(staged_output, bool(pending_semantic_documents))
        needs_update = staged_output / "needs_update"
        staged_file_manifest = _tree_file_manifest(staged_output)
        semantic_refresh_blocked = bool(
            semantic_cache_refresh is not None
            and semantic_cache_refresh.get("status") != "MERGED"
        )
        candidate_incomplete = (
            bool(pending_semantic_documents or pending_indexed_sources)
            or not coverage_ready
            or semantic_refresh_blocked
        )
        if (
            _without_refresh_metadata(staged_file_manifest) == _without_refresh_metadata(seed_manifest)
            and recovery_snapshot is None
        ):
            if candidate_incomplete:
                _set_semantic_pending_marker(active_output, bool(pending_semantic_documents))
                if stage_root.exists():
                    _cleanup_owned_directory(
                        stage_root, project_store, owner="aec-graphify-staging",
                        project_id=project_id, prefix=".aec-staging-",
                    )
                updated = register_root(canonical, registry_path=path, graph_root=base)
                return {
                    "status": "BLOCKED",
                    "published": False,
                    "root": updated,
                    "rollback_snapshot": None,
                    "code_refresh": "INCREMENTAL",
                    "semantic_documents_pending": bool(pending_semantic_documents),
                    "pending_semantic_documents": pending_semantic_documents,
                    "pending_indexed_sources": pending_indexed_sources,
                    "semantic_cache_refresh": semantic_cache_refresh,
                    "coverage_refresh": "CURRENT" if coverage_ready else "BLOCKED",
                    "coverage_blocker": coverage_blocker,
                    "blocker_code": (
                        "INCOMPLETE_COVERAGE" if not coverage_ready else
                        "SEMANTIC_DOCUMENTS_PENDING" if pending_semantic_documents else
                        "INDEXED_SOURCES_PENDING"
                    ),
                    "stdout": run.stdout[-4000:],
                }
            if staged_file_manifest != seed_manifest:
                _sync_detect_sidecar(staged_output, active_output, base, project_id)
                _sync_semantic_pending_marker(staged_output, active_output)
            # Remove the measured stage before recording quota metadata so the
            # registry reflects retained storage rather than temporary copies.
            if stage_root.exists():
                _cleanup_owned_directory(
                    stage_root, project_store, owner="aec-graphify-staging",
                    project_id=project_id, prefix=".aec-staging-",
                )
            # A no-op refresh can still need to reconcile policy-derived quota
            # metadata, such as a newly raised per-root ceiling, in the registry.
            updated = register_root(
                canonical, registry_path=path, graph_root=base,
                source_observed_at=_timestamp(),
            )
            return {
                "status": "CURRENT",
                "published": False,
                "root": updated,
                "rollback_snapshot": None,
                "code_refresh": "INCREMENTAL",
                "semantic_documents_pending": False,
                "pending_semantic_documents": pending_semantic_documents,
                "pending_indexed_sources": pending_indexed_sources,
                "semantic_cache_refresh": semantic_cache_refresh,
                "coverage_refresh": "CURRENT" if coverage_ready else "UNKNOWN",
                "coverage_blocker": coverage_blocker,
                "stdout": run.stdout[-4000:],
            }
        if candidate_incomplete:
            if recovery_snapshot is None:
                _set_semantic_pending_marker(active_output, bool(pending_semantic_documents))
                if stage_root.exists():
                    _cleanup_owned_directory(
                        stage_root, project_store, owner="aec-graphify-staging",
                        project_id=project_id, prefix=".aec-staging-",
                    )
                updated = register_root(canonical, registry_path=path, graph_root=base)
            else:
                updated = current
            return {
                "status": "BLOCKED",
                "published": False,
                "root": updated,
                "rollback_snapshot": None,
                "code_refresh": "INCREMENTAL",
                "semantic_documents_pending": bool(pending_semantic_documents),
                "pending_semantic_documents": pending_semantic_documents,
                "pending_indexed_sources": pending_indexed_sources,
                "semantic_cache_refresh": semantic_cache_refresh,
                "coverage_refresh": "CURRENT" if coverage_ready else "BLOCKED",
                "coverage_blocker": coverage_blocker,
                "blocker_code": (
                    "INCOMPLETE_COVERAGE" if not coverage_ready else
                    "SEMANTIC_REFRESH_FAILED" if semantic_refresh_blocked and not pending_semantic_documents else
                    "SEMANTIC_DOCUMENTS_PENDING" if pending_semantic_documents else
                    "SEMANTIC_REFRESH_FAILED" if semantic_refresh_blocked else
                    "INDEXED_SOURCES_PENDING"
                ),
                "stdout": run.stdout[-4000:],
            }
        # The candidate is now materialized; include its real allocation and the
        # registry/pointer temps before the active directory can be replaced.
        registry_extra = path.stat().st_size if path.is_file() else 4096
        preflight_storage(base, project_id=project_id, projected_bytes=registry_extra + 96 * 1024)
        updated, rollback = _publish_staged_graphify_output(
            canonical,
            base,
            path,
            project_id,
            active_output,
            staged_output,
            stale_recovery_snapshot_id=(recovery_snapshot["snapshot_id"] if recovery_snapshot else None),
            expected_graph_sha256=(current["graph_sha256"] if recovery_snapshot else None),
            source_observed_at=_timestamp(),
        )
        result = {
            "status": "UPDATED" if updated.get("graph_sha256") != before else "CURRENT",
            "published": True,
            "root": updated,
            "rollback_snapshot": rollback,
            "code_refresh": "INCREMENTAL",
            "semantic_documents_pending": False,
            "pending_semantic_documents": pending_semantic_documents,
            "pending_indexed_sources": pending_indexed_sources,
            "semantic_cache_refresh": semantic_cache_refresh,
            "coverage_refresh": "CURRENT" if coverage_ready else "UNKNOWN",
            "coverage_blocker": coverage_blocker,
            "stdout": run.stdout[-4000:],
        }
        if recovery_snapshot is not None:
            result["stale_recovered"] = True
            result["recovery_snapshot"] = {
                "snapshot_id": recovery_snapshot["snapshot_id"],
                "graph_sha256": recovery_snapshot["graph_sha256"],
            }
            result["quarantined_output"] = rollback["quarantined_output"]
        return result
    finally:
        if stage_root.exists():
            _cleanup_owned_directory(
                stage_root, project_store, owner="aec-graphify-staging",
                project_id=project_id, prefix=".aec-staging-",
            )
