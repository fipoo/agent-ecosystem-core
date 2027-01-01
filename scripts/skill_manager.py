"""Safe lifecycle operations for AEC-managed global agent skills."""
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import time
from pathlib import Path
from paths import (resolve_codex_home, resolve_state_home, resolve_agents_skills_home,
                   resolve_claude_config_dir, resolve_external_skills_home)
from skill_components import validate_skill_distribution_rights


NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
PINNED_REVISION_RE = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
FILE_DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")
MAX_FILES = 2000
MAX_BYTES = 40 * 1024 * 1024
UPSTREAM_LICENSE_UNRESOLVED = {"graphify"}
GENERATED_OUTPUT_NO_LICENSE = "generated_output_no_license_grant"
VERIFIED_RIGHTS_HANDLING = {
    "upstream_license_retained",
    "aec_authored_license_verified",
    "user_authored_license_verified",
    "generated_output_license_verified",
}


def _rights_handling(name, skill_path=None, metadata=None, aec_source=False):
    """Report per-copy rights evidence; names and storage locations are not provenance."""
    metadata = metadata if isinstance(metadata, dict) else {}
    if aec_source and metadata.get("creation_origin") == "assistant_generated":
        if metadata.get("rights_scope") != "generated_output":
            return "rights_metadata_conflict"
        if metadata.get("distribution_scope") == "aec_local_only":
            if metadata.get("rights_review_status") != GENERATED_OUTPUT_NO_LICENSE:
                return "rights_metadata_conflict"
            return GENERATED_OUTPUT_NO_LICENSE
        if (metadata.get("distribution_scope") != "aec_bundle"
                or metadata.get("rights_review_status") != "generated_output_license_verified"
                or not skill_path):
            return "generated_output_license_pending"
        try:
            from skill_components import validate_skill_release_rights
            validate_skill_release_rights(metadata, Path(skill_path).parent.parent)
        except (OSError, ValueError):
            return "generated_output_license_pending"
        return "generated_output_license_verified"
    if aec_source and metadata.get("creation_origin") == "project_created_for_aec":
        if (metadata.get("rights_scope") != "unresolved"
                or metadata.get("rights_review_status") != "project_created_rights_pending"):
            return "rights_metadata_conflict"
        return "project_created_rights_pending"
    if name in UPSTREAM_LICENSE_UNRESOLVED and not metadata:
        return "upstream_license_unresolved"
    skill_path = Path(skill_path) if skill_path else None
    files = metadata.get("files") if isinstance(metadata.get("files"), dict) else {}
    license_names = ("LICENSE", "LICENSE.txt", "LICENSE.md", "COPYING")
    license_candidates = ([skill_path / item for item in license_names if skill_path] if skill_path else [])
    unsafe_license = any(path.is_symlink() for path in license_candidates)
    license_file = next((path for path in license_candidates
                         if not path.is_symlink() and path.is_file()), None)
    source = metadata.get("source", "")
    source_revision = metadata.get("source_revision", "")
    license_name = metadata.get("license", "")
    if (license_file and not unsafe_license and license_file.name in files and license_name
            and isinstance(source_revision, str) and PINNED_REVISION_RE.fullmatch(source_revision)
            and _source_matches_revision(source, source_revision)
            and _digest(license_file) == files[license_file.name]):
        return "upstream_license_retained"
    if license_file or unsafe_license:
        return "license_file_source_unverified"
    return "authorship_unresolved"


def _digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _source_matches_revision(source, revision):
    """Require a GitHub tree URL to name the same immutable commit as metadata."""
    if not isinstance(source, str) or not isinstance(revision, str):
        return False
    match = re.fullmatch(
        r"https://github\.com/[^/]+/[^/]+/tree/([0-9a-f]{40})(?:/.*)?",
        source,
    )
    return bool(match and match.group(1) == revision)


def _manifest_fields(manifest):
    text = Path(manifest).read_text(encoding="utf-8")
    header = text.split("---", 2)
    if len(header) < 3 or header[0].strip():
        raise ValueError("SKILL.md must start with YAML front matter")
    fields = {}
    manifest_lines = header[1].splitlines()
    for index, line in enumerate(manifest_lines):
        match = re.match(r"^(name|description):\s*(.*?)\s*$", line)
        if match:
            key, value = match.groups()
            value = value.strip('"\'')
            if key == "description" and value in {">", "|", ">-", "|-", ">+", "|+"}:
                block = []
                for continuation in manifest_lines[index + 1:]:
                    if continuation and not continuation[0].isspace():
                        break
                    block.append(continuation.strip())
                separator = "\n" if value.startswith("|") else " "
                value = separator.join(part for part in block if part)
            fields[key] = value
    if not fields.get("name") or not NAME_RE.fullmatch(fields["name"]):
        raise ValueError("SKILL.md requires a safe lowercase name field")
    if len(fields.get("description", "")) < 12:
        raise ValueError("SKILL.md requires a useful description of at least 12 characters")
    if not header[2].strip():
        raise ValueError("SKILL.md requires a nonempty Markdown body")
    return fields


def _skill_files(source):
    source = Path(source).expanduser()
    if source.is_symlink():
        raise ValueError("skill source must be a real local directory")
    source = source.resolve(strict=True)
    if not source.is_dir():
        raise ValueError("skill source must be a real local directory")
    files = []
    total = 0
    for path in source.rglob("*"):
        if path.is_symlink():
            raise ValueError("skill source may not contain symlinks: " + str(path.relative_to(source)))
        if path.is_file():
            rel = path.relative_to(source)
            if rel.parts[0].startswith(".") or ".." in rel.parts:
                raise ValueError("hidden or traversal paths are not allowed in a skill source")
            total += path.stat().st_size
            files.append((rel, path))
    if len(files) > MAX_FILES or total > MAX_BYTES:
        max_mib = MAX_BYTES // (1024 * 1024)
        raise ValueError(f"skill source exceeds limits ({MAX_FILES} files, {max_mib} MiB)")
    manifest = source / "SKILL.md"
    if not manifest.is_file():
        raise ValueError("skill source must contain SKILL.md")
    fields = _manifest_fields(manifest)
    return source, fields["name"], files


def _state(root):
    path = resolve_state_home(root) / "installation" / "skills.json"
    if path.is_symlink():
        raise ValueError("AEC global skill registry must not be a symlink")
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        data = {"schema_version": 1, "managed": {}, "disabled_for_routing": []}
    if not isinstance(data, dict) or data.get("schema_version") != 1 or not isinstance(data.get("managed"), dict):
        raise ValueError("AEC global skill registry is malformed; preserve it and repair it before continuing")
    for name, entry in data["managed"].items():
        if not NAME_RE.fullmatch(name) or not isinstance(entry, dict) or not isinstance(entry.get("files"), dict):
            raise ValueError("AEC global skill registry contains a malformed managed-skill entry")
        if any(not isinstance(rel, str) or not isinstance(digest, str) for rel, digest in entry["files"].items()):
            raise ValueError("AEC global skill registry contains malformed file digests")
    disabled = data.get("disabled_for_routing", [])
    if (not isinstance(disabled, list) or any(not isinstance(name, str) or not NAME_RE.fullmatch(name)
                                              for name in disabled)
            or len({name.casefold() for name in disabled}) != len(disabled)):
        raise ValueError("AEC global skill registry contains malformed disabled-skill routing state")
    client_external = data.get("client_external", {})
    if not isinstance(client_external, dict):
        raise ValueError("AEC global skill registry contains malformed client-external evidence")
    for name, entry in client_external.items():
        if not NAME_RE.fullmatch(name) or not isinstance(entry, dict):
            raise ValueError("AEC global skill registry contains malformed client-external evidence")
        required = entry.get("required_evidence_files")
        if (not isinstance(required, list) or not required
                or any(not isinstance(rel, str) for rel in required)
                or len(set(required)) != len(required)):
            raise ValueError("AEC global skill registry contains malformed required client-external evidence")
        for rel in required:
            normalized = rel.replace("\\", "/")
            parts = normalized.split("/")
            if (not normalized or normalized.startswith("/") or ".." in parts
                    or any(part in {"", "."} for part in parts)):
                raise ValueError("AEC global skill registry contains unsafe required client-external evidence")
        for field in ("verified_files", "evidence_files"):
            files = entry.get(field)
            if not isinstance(files, dict):
                raise ValueError("AEC global skill registry contains malformed client-external file evidence")
            for rel, digest in files.items():
                normalized = rel.replace("\\", "/") if isinstance(rel, str) else ""
                parts = normalized.split("/")
                if (not normalized or normalized.startswith("/") or ".." in parts
                        or any(part in {"", "."} for part in parts)
                        or not isinstance(digest, str) or not FILE_DIGEST_RE.fullmatch(digest)):
                    raise ValueError("AEC global skill registry contains unsafe client-external file evidence")
    return path, data


def _client_external_evidence_context(name, skill_path, registry_path, state):
    """Return rights evidence only when the discovered copy and stored notices still match."""
    name = name.casefold()
    entry = state.get("client_external", {}).get(name)
    if not entry:
        return None
    context = {
        "rights_scope": "unresolved",
        "rights_review_status": "client_external_provenance_unverified",
    }
    source = entry.get("source", "")
    revision = entry.get("source_revision", "")
    license_name = entry.get("license", "")
    if entry.get("rights_scope") != "third_party":
        context["rights_review_status"] = "rights_metadata_conflict"
        return context
    if (not isinstance(source, str) or not isinstance(revision, str)
            or not PINNED_REVISION_RE.fullmatch(revision)
            or not _source_matches_revision(source, revision)
            or not isinstance(license_name, str) or not license_name.strip()):
        return context
    evidence_dir = Path(registry_path).parent / "client-external-rights" / name
    evidence_files = entry.get("evidence_files")
    required = entry.get("required_evidence_files", [])
    if (not evidence_files or not required
            or any(rel not in evidence_files for rel in required)
            or not any(rel in {"LICENSE", "LICENSE.txt", "LICENSE.md", "COPYING"} for rel in required)):
        return context
    try:
        if (_current_hashes(skill_path) != entry.get("verified_files")
                or _current_hashes(evidence_dir) != evidence_files):
            return context
        metadata = {**entry, "files": evidence_files}
        status = _rights_handling(name, evidence_dir, metadata)
    except OSError:
        return context
    context["rights_review_status"] = status
    if status == "upstream_license_retained":
        context.update({"provenance_source": source, "source_revision": revision})
        context["rights_scope"] = "third_party"
        context["license"] = license_name.strip()
    return context


def client_external_evidence_context(root, name, skill_path):
    """Look up verified rights metadata for a client-discovered skill copy."""
    registry_path, state = _state(root)
    return _client_external_evidence_context(name, skill_path, registry_path, state)


def _client_targets(clients=None):
    if clients is None or clients == "all":
        return ("codex", "claude")
    if isinstance(clients, str):
        clients = (clients,)
    if not isinstance(clients, (list, tuple, set)):
        raise ValueError("client targets must be Codex, Claude, or both")
    selected = tuple(dict.fromkeys(clients))
    if not selected or any(name not in {"codex", "claude"} for name in selected):
        raise ValueError("client targets must be Codex, Claude, or both")
    return selected


def _links(home, name, clients=None):
    selected = _client_targets(clients)
    links = [resolve_agents_skills_home(home) / name]
    if "codex" in selected:
        links.append(resolve_codex_home(home) / "skills" / name)
    if "claude" in selected:
        links.append(resolve_claude_config_dir(home) / "skills" / name)
    return links


def _current_hashes(skill_dir):
    result = {}
    for path in sorted(Path(skill_dir).rglob("*")):
        relative = path.relative_to(skill_dir).as_posix()
        if path.is_symlink():
            target = os.fsencode(os.readlink(path))
            result[relative] = "symlink:" + hashlib.sha256(target).hexdigest()
        elif path.is_dir():
            continue
        elif path.is_file():
            result[relative] = _digest(path)
        else:
            try:
                result[relative] = "special:" + str(stat.S_IFMT(path.lstat().st_mode))
            except FileNotFoundError:
                continue
    return result


def _managed_file_hashes(root):
    path = resolve_state_home(root) / "installation" / "managed-files.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        files = data.get("files", {})
        return files if isinstance(files, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def _skill_component_metadata(root):
    try:
        data = json.loads((Path(root) / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    components = data.get("components") if isinstance(data, dict) else None
    if not isinstance(components, list):
        return {}
    result = {}
    for component in components:
        if not isinstance(component, dict) or component.get("type") != "skill":
            continue
        name = component.get("name")
        if (isinstance(name, str) and component.get("path") == f"skills/{name}/SKILL.md"
                and component.get("distribution_scope") in {"aec_bundle", "aec_local_only", "local_external"}):
            result[name] = component
    return result


def _component_distribution_scopes(root):
    """Read explicit release, local-only, or local-external scope from metadata."""
    metadata = _skill_component_metadata(root)
    for name, component in metadata.items():
        validate_skill_distribution_rights(name, component["distribution_scope"],
                                           component.get("rights_scope"),
                                           component.get("creation_origin"))
    return {name: component["distribution_scope"] for name, component in metadata.items()}


def _managed_skill_path(root, name):
    """Keep AEC-owned components in the checkout and every added skill outside it."""
    root = Path(root).resolve()
    scope = _component_distribution_scopes(root).get(name)
    if scope in {"aec_bundle", "aec_local_only"}:
        return root / "skills" / name
    return resolve_external_skills_home(root) / name


def _external_skill_integrity(directory, expected):
    directory = Path(directory)
    if directory.is_symlink():
        return {"status": "unsafe_symlink", "added_files": [], "deleted_files": [], "modified_files": []}
    if not directory.is_dir():
        return {"status": "missing", "added_files": [], "deleted_files": [], "modified_files": []}
    actual = _current_hashes(directory)
    expected = expected if isinstance(expected, dict) else {}
    added = sorted(set(actual) - set(expected))
    deleted = sorted(set(expected) - set(actual))
    modified = sorted(key for key in set(actual) & set(expected) if actual[key] != expected[key])
    status = "clean" if not (added or deleted or modified) else "modified" if modified else "added" if added else "deleted"
    return {"status": status, "added_files": added, "deleted_files": deleted, "modified_files": modified}


def _skill_integrity(root, name, state, managed_files):
    skill_root = Path(root) / "skills"
    directory = skill_root / name
    if skill_root.is_symlink() or directory.is_symlink():
        return {"status": "unsafe_symlink", "added_files": [], "deleted_files": [], "modified_files": []}
    if not directory.is_dir():
        return {"status": "missing", "added_files": [], "deleted_files": [], "modified_files": []}
    if name in state["managed"]:
        expected = state["managed"][name].get("files", {})
        owner = "skill_registry"
    elif managed_files is not None:
        prefix = f"skills/{name}/"
        expected = {normalized[len(prefix):]: value for key, value in managed_files.items()
                    if (normalized := key.replace("\\", "/")).startswith(prefix)}
        owner = "aec_release"
        if not expected:
            return {"status": "untracked", "added_files": [], "deleted_files": [], "modified_files": []}
    else:
        return {"status": "unavailable", "added_files": [], "deleted_files": [], "modified_files": []}
    actual = _current_hashes(directory)
    added = sorted(set(actual) - set(expected))
    deleted = sorted(set(expected) - set(actual))
    modified = sorted(key for key in set(actual) & set(expected) if actual[key] != expected[key])
    if not (added or deleted or modified):
        status = "clean"
    elif modified:
        status = "modified"
    elif added:
        status = "added"
    else:
        status = "deleted"
    return {"status": status, "baseline": owner, "added_files": added,
            "deleted_files": deleted, "modified_files": modified}


def _skill_qa(skill_dir, expected_name):
    try:
        skill_dir = Path(skill_dir)
        if skill_dir.parent.is_symlink() or skill_dir.is_symlink():
            raise ValueError("AEC skill root and skill directories must not be symlinks")
        fields = _manifest_fields(skill_dir / "SKILL.md")
        if fields["name"] != expected_name:
            raise ValueError("SKILL.md name does not match installed directory")
        return {"status": "format_passed", "description": fields["description"]}
    except (OSError, ValueError, UnicodeError) as exc:
        return {"status": "format_failed", "error": str(exc)}


def _cleanup_warning(path):
    try:
        shutil.rmtree(path)
    except OSError as exc:
        return f"could not remove committed-operation staging directory {path}: {exc}"
    return None


def _atomic_json(path, data):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".aec-skills-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2); stream.write("\n"); stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _link_status(path, target):
    if path.is_symlink() and path.resolve() == target.resolve():
        return "linked" if (path / "SKILL.md").is_file() else "missing"
    if path.exists() or path.is_symlink():
        return "conflict"
    return "missing"


def _client_link_status(path, target, client_root):
    """Treat an absent client profile as unconfigured, not as a broken AEC link."""
    client_root = Path(client_root)
    if not client_root.exists() and not client_root.is_symlink():
        return "not_configured"
    return _link_status(path, target)


def inventory(root, home):
    root = Path(root); home = Path(home); path, state = _state(root)
    rows = []
    seen = set()
    managed_files = _managed_file_hashes(root)
    skill_root = root / "skills"
    distribution_scopes = _component_distribution_scopes(root)
    component_metadata = _skill_component_metadata(root)
    disabled_for_routing = {name.casefold() for name in state.get("disabled_for_routing", [])}
    routing_status = lambda name: "DISABLED" if name.casefold() in disabled_for_routing else "ENABLED"
    built_in_names = {name for name, scope in distribution_scopes.items()
                      if scope in {"aec_bundle", "aec_local_only"}}
    central_rows = {}
    central_paths = {}
    for source in sorted(skill_root.iterdir()) if skill_root.is_dir() else []:
        if not source.is_dir() or not (source / "SKILL.md").is_file():
            continue
        seen.add(source.name.casefold())
        links = _links(home, source.name)
        client_roots = (resolve_agents_skills_home(home),
                        resolve_codex_home(home) / "skills",
                        resolve_claude_config_dir(home) / "skills")
        managed = state["managed"].get(source.name)
        distribution_scope = distribution_scopes.get(source.name)
        if managed:
            integrity = _skill_integrity(root, source.name, state, managed_files)
        elif distribution_scope != "aec_bundle":
            integrity = {"status": "not_managed", "added_files": [], "deleted_files": [], "modified_files": []}
        else:
            integrity = _skill_integrity(root, source.name, state, managed_files)
        qa = _skill_qa(source, source.name)
        source_ref = managed.get("source") if managed else (
            "AEC release" if distribution_scope == "aec_bundle" else
            "AEC local-only source" if distribution_scope == "aec_local_only" else
            "registered local external component" if distribution_scope == "local_external" else
            "unregistered local skill")
        management_scope = ("third_party_component" if distribution_scope == "local_external" else
                            "aec_source_tree" if managed or distribution_scope in {"aec_bundle", "aec_local_only"} else
                            "unregistered_local")
        origin = ("managed_addition" if managed else "aec_builtin" if distribution_scope == "aec_bundle" else
                  "aec_local_only" if distribution_scope == "aec_local_only" else
                  "external_component" if distribution_scope == "local_external" else "unregistered_local")
        rights_metadata = component_metadata.get(source.name, {}) if distribution_scope in {"aec_bundle", "aec_local_only"} else managed
        row = {"name": source.name, "management_scope": management_scope,
                     "managed_lifecycle": source.name in state["managed"],
                     "origin": origin,
                     "distribution_scope": distribution_scope or "",
                     "creation_origin": component_metadata.get(source.name, {}).get("creation_origin", ""),
                     "rights_scope": component_metadata.get(source.name, {}).get("rights_scope", "unresolved"),
                     "rights_handling": _rights_handling(source.name, source, rights_metadata,
                                                         aec_source=distribution_scope in {"aec_bundle", "aec_local_only"}),
                     "license": managed.get("license", "") if managed else "",
                     "source_revision": managed.get("source_revision", "") if managed else "",
                     "source": source_ref,
                     "description": qa.get("description", ""), "integrity": integrity, "qa": qa,
                     "activation": "not_checked",
                     "aec_routing_status": routing_status(source.name),
                     "agents_link": _client_link_status(links[0], source, client_roots[0]),
                     "codex_compat_link": _client_link_status(links[1], source, client_roots[1]),
                     "claude_link": _client_link_status(links[2], source, client_roots[2])}
        rows.append(row)
        central_rows[source.name.casefold()] = row
        central_paths[source.name.casefold()] = source
    for name in sorted(built_in_names - set(state["managed"]) - seen):
        links = _links(home, name)
        client_roots = (resolve_agents_skills_home(home),
                        resolve_codex_home(home) / "skills",
                        resolve_claude_config_dir(home) / "skills")
        row = {"name": name, "management_scope": "aec_source_tree", "managed_lifecycle": False,
               "origin": "aec_local_only" if component_metadata.get(name, {}).get("distribution_scope") == "aec_local_only" else "aec_builtin",
               "distribution_scope": component_metadata.get(name, {}).get("distribution_scope", ""),
               "creation_origin": component_metadata.get(name, {}).get("creation_origin", ""),
               "rights_scope": component_metadata.get(name, {}).get("rights_scope", "unresolved"),
               "rights_handling": _rights_handling(name, aec_source=True,
                                                   metadata=component_metadata.get(name)),
               "source": "AEC local-only source" if component_metadata.get(name, {}).get("distribution_scope") == "aec_local_only" else "AEC release", "description": "", "license": "", "source_revision": "",
               "integrity": _skill_integrity(root, name, state, managed_files),
               "qa": {"status": "format_failed", "error": "AEC skill directory is missing"},
               "activation": "not_checked",
               "aec_routing_status": routing_status(name),
               "agents_link": _client_link_status(links[0], skill_root / name, client_roots[0]),
               "codex_compat_link": _client_link_status(links[1], skill_root / name, client_roots[1]),
               "claude_link": _client_link_status(links[2], skill_root / name, client_roots[2])}
        rows.append(row)
        central_rows[name.casefold()] = row
        central_paths[name.casefold()] = skill_root / name
        seen.add(name.casefold())
    for name, entry in sorted(state["managed"].items()):
        if name.casefold() not in seen:
            links = _links(home, name)
            client_roots = (resolve_agents_skills_home(home),
                            resolve_codex_home(home) / "skills",
                            resolve_claude_config_dir(home) / "skills")
            managed_path = _managed_skill_path(root, name)
            component = component_metadata.get(name, {})
            metadata = {**component, **entry}
            external_managed = managed_path.parent == resolve_external_skills_home(root)
            exists = managed_path.is_dir() and not managed_path.is_symlink()
            qa = _skill_qa(managed_path, name) if exists else {
                "status": "format_failed", "error": "managed skill directory is missing"}
            rights_scope = component.get("rights_scope", entry.get("rights_scope", "unresolved"))
            row = {"name": name,
                   "management_scope": "aec_managed_external" if external_managed else "aec_source_tree",
                   "managed_lifecycle": True,
                   "origin": "managed_addition",
                   "distribution_scope": component.get("distribution_scope", "local_external" if external_managed else ""),
                   "creation_origin": component.get("creation_origin", ""),
                   "rights_scope": rights_scope,
                   "rights_handling": _rights_handling(name, managed_path if exists else None, metadata),
                   "source": entry.get("source", component.get("source", "")),
                   "license": entry.get("license", component.get("license", "")),
                   "source_revision": entry.get("source_revision", component.get("source_revision", "")),
                   "description": qa.get("description", ""),
                   "integrity": ({"status": "unsafe_symlink", "added_files": [],
                                  "deleted_files": [], "modified_files": []}
                                 if external_managed and skill_root.is_symlink() else
                                 _external_skill_integrity(managed_path, entry.get("files", {}))
                                 if external_managed else _skill_integrity(root, name, state, managed_files)),
                   "qa": qa,
                   "activation": "not_checked",
                   "aec_routing_status": routing_status(name),
                   "agents_link": _client_link_status(links[0], managed_path, client_roots[0]),
                   "codex_compat_link": _client_link_status(links[1], managed_path, client_roots[1]),
                   "claude_link": _client_link_status(links[2], managed_path, client_roots[2])}
            rows.append(row)
            central_rows[name.casefold()] = row
            central_paths[name.casefold()] = managed_path
            seen.add(name.casefold())
    external = {}
    for client_name, directory in (("agents", resolve_agents_skills_home(home)),
                                   ("codex", resolve_codex_home(home) / "skills"),
                                   ("claude", resolve_claude_config_dir(home) / "skills")):
        if directory.is_dir():
            for entry in sorted(directory.iterdir()):
                if not (entry / "SKILL.md").is_file():
                    continue
                central = central_rows.get(entry.name.casefold())
                if central:
                    central_path = central_paths[entry.name.casefold()].resolve()
                    client_path = entry.resolve()
                    if client_path != central_path:
                        central["discovery_conflict"] = True
                        central["discovery_conflict_reason"] = "AEC source and client discovery paths point to different skill copies"
                        central["conflicting_client_paths"] = sorted(set(
                            central.get("conflicting_client_paths", []) + [str(client_path)]))
                        central["qa"] = {"status": "format_failed", "error": central["discovery_conflict_reason"]}
                    continue
                if entry.name.casefold() in seen:
                    continue
                bucket = external.setdefault(entry.name.casefold(), {"name": entry.name, "entries": {}})
                bucket["entries"][client_name] = entry
    for _, bucket in sorted(external.items()):
        name = bucket["name"]
        entries = bucket["entries"]
        seen.add(name.casefold())
        resolved = {client: entry.resolve() for client, entry in entries.items()}
        source_paths = sorted({str(value) for value in resolved.values()})
        qa_results = [_skill_qa(value, name) for value in resolved.values()]
        qa = next((result for result in qa_results if result["status"] != "format_passed"), qa_results[0])
        conflict_reason = "client discovery paths point to different skill copies" if len(source_paths) > 1 else None
        if conflict_reason:
            qa = {"status": "format_failed", "error": conflict_reason}
        skill_path = next(iter(resolved.values()))
        rights_context = _client_external_evidence_context(name, skill_path, path, state)
        rights_status = (rights_context["rights_review_status"] if rights_context
                         else _rights_handling(name, skill_path))
        rows.append({"name": name, "management_scope": "client_external", "managed_lifecycle": False,
                     "origin": "discovered_external", "rights_handling": rights_status,
                     "rights_scope": rights_context.get("rights_scope", "unresolved") if rights_context else "unresolved",
                     "license": rights_context.get("license", "") if rights_context else "",
                     "source_revision": rights_context.get("source_revision", "") if rights_context else "",
                     "provenance_source": rights_context.get("provenance_source", "") if rights_context else "",
                     "source": "; ".join(source_paths),
                     "description": qa.get("description", ""),
                     "integrity": {"status": "not_managed", "added_files": [], "deleted_files": [], "modified_files": []},
                     "qa": qa, "activation": "not_checked", "aec_routing_status": routing_status(name),
                     "discovery_conflict": len(source_paths) > 1,
                     "discovery_conflict_reason": conflict_reason,
                     "agents_link": "present" if "agents" in entries else "missing",
                     "codex_compat_link": "present" if "codex" in entries else "missing",
                     "claude_link": "present" if "claude" in entries else "missing"})
    rows.sort(key=lambda row: row["name"])
    return {"skills": rows, "count": len(rows), "registry": str(path),
            "disabled_for_routing": sorted(state.get("disabled_for_routing", []), key=str.casefold),
            "routing_control": "AEC recommendations only; native client skill activation remains client-controlled"}


def check(root, home):
    report = inventory(root, home)
    issues = []
    rights_counts = {}
    rights_blockers = []
    rights_pending = []
    rights_out_of_distribution_scope = []
    for row in report["skills"]:
        rights_status = row["rights_handling"]
        rights_counts[rights_status] = rights_counts.get(rights_status, 0) + 1
        if row["management_scope"] == "third_party_component":
            issues.append(row["name"] + ": third-party skill payload must remain outside the AEC source tree")
        if rights_status not in VERIFIED_RIGHTS_HANDLING:
            entry = {
                "name": row["name"],
                "management_scope": row["management_scope"],
                "distribution_scope": row.get("distribution_scope", ""),
                "status": rights_status,
            }
            if row.get("distribution_scope") == "aec_bundle":
                rights_pending.append(entry)
                rights_blockers.append(entry)
            else:
                rights_out_of_distribution_scope.append(entry)
        if row["qa"]["status"] != "format_passed":
            issues.append(row["name"] + ": skill format check failed")
        if row["integrity"]["status"] in {"missing", "modified", "added", "deleted", "untracked", "unavailable", "unsafe_symlink"}:
            issues.append(row["name"] + ": integrity is " + row["integrity"]["status"])
        if ((row["managed_lifecycle"] or row["management_scope"] in {"aec_source_tree", "third_party_component"})
                and any(status not in {"linked", "not_configured"}
                        for status in (row["agents_link"], row["codex_compat_link"], row["claude_link"]))):
            issues.append(row["name"] + ": AEC skill discovery link is not valid")
        if row.get("discovery_conflict"):
            issues.append(row["name"] + ": " + row["discovery_conflict_reason"])
    report["summary"] = {
        "managed": sum(row["management_scope"] == "aec_source_tree" for row in report["skills"]),
        "managed_lifecycle": sum(row["managed_lifecycle"] for row in report["skills"]),
        "aec_source_tree": sum(row["management_scope"] == "aec_source_tree" for row in report["skills"]),
        "third_party_components": sum(row["management_scope"] == "third_party_component" for row in report["skills"]),
        "external": sum(row["management_scope"] == "client_external" for row in report["skills"]),
        "format_passed": sum(row["qa"]["status"] == "format_passed" for row in report["skills"]),
        "integrity_clean": sum(row["integrity"]["status"] == "clean" for row in report["skills"]),
        "integrity_drift": sum(row["integrity"]["status"] in {"modified", "added", "deleted", "missing", "unsafe_symlink"} for row in report["skills"]),
        "activation_checked": 0,
        "disabled_for_routing": len(report.get("disabled_for_routing", [])),
    }
    report["rights_review"] = {
        "status": "BLOCKED" if rights_blockers else "NO_DISTRIBUTION_BLOCKERS",
        "scope": "AEC bundle entries only; local-only and external copies are reported separately and do not create AEC package blockers",
        "blocker_count": len(rights_blockers),
        "counts": dict(sorted(rights_counts.items())),
        "blockers": rights_blockers,
        "pending_count": len(rights_pending),
        "pending": rights_pending,
        "out_of_distribution_scope_count": len(rights_out_of_distribution_scope),
        "out_of_distribution_scope": rights_out_of_distribution_scope,
    }
    report.update({"status": "ATTENTION" if issues else "HEALTHY", "issues": issues,
                   "format_checks": "frontmatter, directory-name match, nonempty Markdown body",
                   "activation_checks": "not performed; requires a fresh supported client session",
                   "routing_control": "disabled_for_routing suppresses AEC recommendations only; native client skill activation remains client-controlled",
                   "semantic_quality_checks": "not automated; review report is separate"})
    return report


def sync_catalog(root, home):
    """Refresh the generated catalog from the installed and discovered skill inventory."""
    rows = inventory(root, home)["skills"]
    lines = [
        "# Installed skills catalog",
        "",
        f"AEC currently discovers **{len(rows)} skills** across its central source and global client skill directories.",
        "",
        "`aec skill check` compares managed files with their recorded baseline, validates skill front matter and checks AEC discovery links for configured clients. An absent client profile is reported as `not_configured`; it does not fail another client's check. The command does not test semantic quality or prove fresh-session client activation; those require review and live client checks.",
        "",
        "`aec skill disable NAME` suppresses AEC recommendations only; native Codex and Claude skill activation remains client-controlled.",
        "",
        "Skill selection is per request: the active agent orders applicable skills by required process sequence and task relevance. Installation order is not routing priority.",
        "",
        "| Skill | Origin | AEC routing | Client activation | Rights handling | Source | Manage | Integrity | Format QA | Discovery links | Description |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        name = row["name"].replace("|", "\\|")
        origin = row["origin"].replace("_", " ")
        rights_handling = row["rights_handling"].replace("_", " ")
        source = str(row.get("source", "")).replace("|", "\\|").replace("\n", " ")
        if row["managed_lifecycle"]:
            manage = f"`aec skill update {name}` / `aec skill remove {name}`"
        elif row["origin"] == "aec_builtin":
            manage = "reviewed `aec update --source DIR`"
        else:
            manage = "managed outside AEC"
        integrity = row["integrity"]["status"]
        links = f"agents: {row['agents_link']}; codex: {row['codex_compat_link']}; claude: {row['claude_link']}"
        description = row.get("description", "").replace("|", "\\|").replace("\n", " ")
        lines.append(f"| `{name}` | {origin} | {row['aec_routing_status']} | {row.get('activation', 'not_checked')} | {rights_handling} | {source} | {manage} | {integrity} | {row['qa']['status']} | {links} | {description} |")
    lines.extend(["", "Management scope and origin describe where AEC stores or discovers a copy; they do not prove authorship or rights. `upstream_license_retained` requires an HTTPS GitHub source, a resolved full commit SHA, declared license, and a license file matching its recorded hash. A license file without that evidence is marked source-unverified. AEC-created skills still need a license assignment, and unresolved entries are not presumed user-owned or third-party. Review docs/LICENSING.md and docs/skill-provenance-audit.md for the current scope and evidence. External skill contents are inspected read-only and are not eligible for AEC update or remove commands.", ""])
    path = resolve_state_home(root) / "reports" / "SKILLS_CATALOG.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".aec-skills-catalog-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write("\n".join(lines))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return path


def manage(root, home, operation, name=None, source=None, dry_run=False, confirm=False, force=False, backup_fn=None, source_reference=None, clients=None, local_patches=None, external_metadata=None):
    root = Path(root).resolve(); home = Path(home).resolve()
    aec_skill_root = root / "skills"
    registry_path, state = _state(root)
    if operation == "list":
        return inventory(root, home)
    if aec_skill_root.is_symlink():
        raise ValueError("AEC skills directory is a symlink; inspect and repair it before changing skills")
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise ValueError("skill name must use lowercase letters, digits, and single hyphens")
    dest = _managed_skill_path(root, name)
    skill_root = dest.parent
    source_tree_copy = aec_skill_root / name
    links = _links(home, name, clients)
    tracked = name in state["managed"]

    if dest != source_tree_copy and (source_tree_copy.exists() or source_tree_copy.is_symlink()):
        raise ValueError("third-party or external skill payload exists inside the AEC source tree; move it outside before managing it")

    if operation in ("disable", "enable"):
        disabled = list(state.get("disabled_for_routing", []))
        existing = next((value for value in disabled if value.casefold() == name.casefold()), None)
        if operation == "disable":
            if not any(row["name"].casefold() == name.casefold() for row in inventory(root, home)["skills"]):
                raise ValueError("skill is not currently discovered; AEC cannot disable an unknown skill")
            if existing is None:
                disabled.append(name)
                disabled.sort(key=str.casefold)
            result_status = "DISABLED"
        else:
            if existing is not None:
                disabled.remove(existing)
            result_status = "ENABLED"
        if dry_run:
            return {"status": "DRY_RUN", "operation": operation, "name": name,
                    "paths": [str(registry_path)],
                    "effect": "AEC recommendation routing only",
                    "native_client_activation": "client controlled and unchanged"}
        if disabled != state.get("disabled_for_routing", []):
            if backup_fn:
                backup_fn([registry_path], "skill-routing-" + operation)
            state["disabled_for_routing"] = disabled
            _atomic_json(registry_path, state)
        return {"status": result_status, "name": name,
                "aec_routing_status": "DISABLED" if operation == "disable" else "ENABLED",
                "effect": "AEC recommendation routing only",
                "native_client_activation": "client controlled and unchanged"}

    if operation in ("add", "update"):
        if source is None:
            raise ValueError("provide a trusted local skill source directory")
        src, manifest_name, files = _skill_files(source)
        if manifest_name != name:
            raise ValueError(f"SKILL.md name {manifest_name!r} does not match requested name {name!r}")
        if operation == "add" and dest.exists():
            raise ValueError("skill already exists in AEC; use `aec skill update` only for AEC-managed additions")
        if operation == "update" and dest.is_symlink():
            raise ValueError("installed skill directory is a symlink; inspect and repair it before updating")
        if operation == "update" and (not tracked or not dest.is_dir()):
            raise ValueError("only a skill previously added by `aec skill add` can be updated this way")
        if dest.exists() and (src == dest.resolve() or dest.resolve() in src.parents):
            raise ValueError("skill update source must be outside the installed skill directory")
        if operation == "update" and not force and _current_hashes(dest) != state["managed"][name].get("files", {}):
            raise ValueError("installed skill has local edits; inspect them and pass --force to replace")
        # Some upstream skill folders omit the repository's license file. Keep
        # the license recorded at install time rather than replacing it with an
        # empty placeholder from the upstream folder.
        if operation == "update" and not force and state["managed"][name].get("license"):
            source_paths = {rel.as_posix() for rel, _ in files}
            license_file = dest / "LICENSE"
            if license_file.is_file() and "LICENSE" in state["managed"][name].get("files", {}):
                incoming = next((path for rel, path in files if rel.as_posix() == "LICENSE"), None)
                if "LICENSE" not in source_paths or (incoming and incoming.stat().st_size == 0):
                    files = [(rel, path) for rel, path in files if rel.as_posix() != "LICENSE"]
                    files.append((Path("LICENSE"), license_file))
        conflicts = [str(p) for p in links if _link_status(p, dest) == "conflict"]
        if conflicts:
            raise ValueError("global skill path belongs to another skill and will be preserved: " + ", ".join(conflicts))
        planned = [str(dest / rel) for rel, _ in files] + [str(p) for p in links] + [str(registry_path)]
        if dry_run:
            return {"status": "DRY_RUN", "operation": operation, "name": name,
                    "source": source_reference or str(src), "paths": planned}
        if backup_fn:
            old_files = [p for p in dest.rglob("*") if p.is_symlink() or p.is_file()] if dest.exists() else []
            snapshot = list(dict.fromkeys([*old_files, *planned_paths(links, registry_path, dest, files)]))
            backup_fn(snapshot, "skill-" + operation)
        skill_root.mkdir(parents=True, exist_ok=True)
        stage = Path(tempfile.mkdtemp(prefix=".aec-skill-stage-", dir=skill_root))
        old = None
        try:
            for rel, source_file in files:
                out = stage / rel
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source_file, out)
            if dest.exists():
                old = Path(tempfile.mkdtemp(prefix=".aec-skill-old-", dir=skill_root))
                old.rmdir()
                os.replace(dest, old)
            os.replace(stage, dest)
        except Exception:
            if old is not None and old.exists() and not dest.exists():
                os.replace(old, dest)
            raise
        finally:
            if stage.exists(): shutil.rmtree(stage)
        created_links = []
        try:
            for link in links:
                link.parent.mkdir(parents=True, exist_ok=True)
                if not link.exists() and not link.is_symlink():
                    link.symlink_to(dest, target_is_directory=True); created_links.append(link)
            managed_entry = {**state["managed"].get(name, {}),
                                      "distribution_scope": _component_distribution_scopes(root).get(name, "local_external"),
                                      "rights_scope": _skill_component_metadata(root).get(name, {}).get(
                                          "rights_scope", state["managed"].get(name, {}).get("rights_scope", "unresolved")),
                                      "source": source_reference or str(src),
                                      "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                                      "files": _current_hashes(dest)}
            if local_patches is not None:
                managed_entry["local_patches"] = local_patches
            if external_metadata is not None:
                allowed_metadata = {key: external_metadata[key] for key in
                                    ("license", "source_revision", "rights_holder", "rights_review_status")
                                    if key in external_metadata}
                managed_entry.update(allowed_metadata)
            state["managed"][name] = managed_entry
            _atomic_json(registry_path, state)
        except Exception:
            for link in created_links:
                if link.is_symlink(): link.unlink()
            if dest.exists(): shutil.rmtree(dest)
            if old is not None and old.exists(): os.replace(old, dest)
            raise
        cleanup_warning = _cleanup_warning(old) if old is not None and old.exists() else None
        result = {"status": "ADDED" if operation == "add" else "UPDATED", "name": name,
                "source": source_reference or str(src),
                "files": len(files), "integrated_clients": [".agents/skills", ".codex/skills", ".claude/skills"]}
        if cleanup_warning:
            result["cleanup_warning"] = cleanup_warning
        return result

    if operation == "remove":
        if dest.is_symlink():
            raise ValueError("installed skill directory is a symlink; inspect and repair it before removal")
        if not tracked or not dest.is_dir():
            raise ValueError("only an AEC-managed skill added with `aec skill add` can be removed")
        if not force and _current_hashes(dest) != state["managed"][name].get("files", {}):
            raise ValueError("installed skill has local edits; inspect them and pass --force to remove")
        managed_links = [p for p in links if _link_status(p, dest) == "linked"]
        files = [p for p in dest.rglob("*") if p.is_symlink() or p.is_file()]
        plan = [str(p) for p in [*files, *managed_links, registry_path]]
        if dry_run:
            return {"status": "DRY_RUN", "operation": operation, "name": name, "paths": plan,
                    "preserved_conflicts": [str(p) for p in links if _link_status(p, dest) == "conflict"]}
        if not confirm:
            raise ValueError("removal requires explicit confirmation")
        if backup_fn:
            backup_fn([*files, *managed_links, registry_path], "skill-remove")
        retired = Path(tempfile.mkdtemp(prefix=".aec-skill-remove-", dir=skill_root)); retired.rmdir()
        os.replace(dest, retired)
        try:
            for link in managed_links:
                link.unlink()
            del state["managed"][name]
            _atomic_json(registry_path, state)
        except Exception:
            if not dest.exists() and retired.exists(): os.replace(retired, dest)
            for link in managed_links:
                if not link.exists() and not link.is_symlink(): link.symlink_to(dest, target_is_directory=True)
            raise
        cleanup_warning = _cleanup_warning(retired)
        result = {"status": "REMOVED", "name": name, "removed_links": len(managed_links),
                "preserved_conflicts": [str(p) for p in links if _link_status(p, dest) == "conflict"]}
        if cleanup_warning:
            result["cleanup_warning"] = cleanup_warning
        return result
    raise ValueError("unknown skill operation")


def install_registered_skills(root, home, names, clients=None, dry_run=False, backup_fn=None):
    """Install selected pinned third-party skills from AEC provenance metadata.

    Callers select registered names only. Payloads are fetched from their pinned
    upstream and stored outside the AEC checkout in the per-user skill store.
    """
    root = Path(root).resolve()
    home = Path(home).resolve()
    selected_clients = _client_targets(clients)
    if isinstance(names, str):
        names = (names,)
    if not isinstance(names, (list, tuple)) or not names:
        raise ValueError("select one or more registered external skill names")
    if any(not isinstance(name, str) or not NAME_RE.fullmatch(name) for name in names):
        raise ValueError("external skill names must use exact lowercase registered names")
    if len({name.casefold() for name in names}) != len(names):
        raise ValueError("external skill selection contains duplicate names")

    metadata = _skill_component_metadata(root)
    registry_path, state = _state(root)
    prepared = []
    existing = []
    missing_sources = {}
    for name in names:
        component = metadata.get(name)
        if not isinstance(component, dict) or component.get("distribution_scope") != "local_external":
            raise ValueError(f"{name} is not an exact registered local_external skill")
        revision = component.get("source_revision")
        source = component.get("source")
        if (component.get("rights_scope") != "third_party"
                or component.get("rights_review_status") != "upstream_license_retained"
                or not component.get("rights_holder") or not component.get("license")
                or not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision)
                or not _source_matches_revision(source, revision)):
            raise ValueError(f"{name} lacks verified pinned upstream/license metadata")
        from skill_sources import parse_github_tree_url
        try:
            _, _, source_ref, _ = parse_github_tree_url(source)
        except ValueError as exc:
            raise ValueError(f"{name} has an unsupported pinned upstream source") from exc
        if source_ref != revision:
            raise ValueError(f"{name} source revision does not match its pinned URL")

        destination = _managed_skill_path(root, name)
        links = _links(home, name, selected_clients)
        link_conflicts = [str(link) for link in links if _link_status(link, destination) == "conflict"]
        if link_conflicts:
            raise ValueError(f"{name} has conflicting client skill paths; preserved: " + ", ".join(link_conflicts))
        entry = state["managed"].get(name)
        if destination.exists() or destination.is_symlink():
            if destination.is_symlink() or not destination.is_dir() or not isinstance(entry, dict):
                raise ValueError(f"{name} already exists as an unmanaged or unsafe skill; preserved")
            if entry.get("source") != source:
                raise ValueError(f"{name} is managed from a different source; preserved")
            integrity = _external_skill_integrity(destination, entry.get("files", {}))
            if integrity.get("status") != "clean":
                raise ValueError(f"{name} has local edits or integrity changes; preserved")
            existing.append((name, destination, links))
            prepared.append({"name": name, "status": "UNCHANGED", "source": source,
                             "license": component["license"], "rights_holder": component["rights_holder"]})
        else:
            missing_sources[name] = source
            prepared.append({"name": name, "status": "WILL_INSTALL", "source": source,
                             "license": component["license"], "rights_holder": component["rights_holder"]})

    if dry_run:
        return {"status": "DRY_RUN", "skills": prepared, "clients": list(selected_clients),
                "external_store": str(_managed_skill_path(root, names[0]).parent),
                "network_requested": False}

    linked = []
    for name, destination, links in existing:
        missing_links = [link for link in links if _link_status(link, destination) == "missing"]
        if not missing_links:
            linked.append({"name": name, "status": "UNCHANGED"})
            continue
        if backup_fn:
            backup_fn([*missing_links, registry_path], "skill-setup-link-" + name)
        created = []
        try:
            for link in missing_links:
                link.parent.mkdir(parents=True, exist_ok=True)
                link.symlink_to(destination, target_is_directory=True)
                created.append(link)
        except OSError as exc:
            for link in reversed(created):
                if link.is_symlink() and link.resolve() == destination.resolve():
                    link.unlink()
            return {"status": "PARTIAL", "skills": linked, "failed_skill": name,
                    "error": str(exc), "created_links": [str(path) for path in created]}
        linked.append({"name": name, "status": "LINKED", "links": [str(path) for path in created]})

    if not missing_sources:
        return {"status": "UNCHANGED", "skills": prepared, "clients": list(selected_clients),
                "linked": linked, "external_store": str(_managed_skill_path(root, names[0]).parent)}

    from skill_sources import materialize_github_skills
    with tempfile.TemporaryDirectory(prefix="aec-core-skills-") as staging:
        resolved = materialize_github_skills(missing_sources, Path(staging) / "downloads")
        for name, source_dir in resolved.items():
            component = metadata[name]
            local_patches = component.get("setup_patches", [])
            if local_patches:
                from skill_sources import apply_local_patches
                apply_local_patches(source_dir, local_patches)
            files_source, manifest_name, files = _skill_files(source_dir)
            if manifest_name != name:
                raise ValueError(f"upstream SKILL.md name {manifest_name!r} does not match {name!r}")
            if not any(path.name.casefold() in {"license", "license.txt", "license.md", "copying"}
                       and path.is_file() and not path.is_symlink() and path.stat().st_size > 0
                       for _, path in files):
                raise ValueError(f"{name} upstream archive did not retain a license file")
            resolved[name] = files_source
        for name, source_dir in resolved.items():
            preview = manage(root, home, "add", name, source_dir, dry_run=True,
                             source_reference=missing_sources[name], clients=selected_clients)
            if preview.get("status") != "DRY_RUN":
                raise ValueError(f"{name} install preflight did not return DRY_RUN")
        installed = []
        try:
            for name, source_dir in resolved.items():
                installed.append(manage(root, home, "add", name, source_dir,
                                        backup_fn=backup_fn,
                                        source_reference=missing_sources[name],
                                        clients=selected_clients,
                                        local_patches=metadata[name].get("setup_patches", []),
                                        external_metadata={
                                            "license": metadata[name]["license"],
                                            "source_revision": metadata[name]["source_revision"],
                                            "rights_holder": metadata[name]["rights_holder"],
                                            "rights_review_status": metadata[name]["rights_review_status"],
                                        }))
        except (OSError, ValueError) as exc:
            return {"status": "PARTIAL", "skills": installed, "failed_skill": name,
                    "error": str(exc), "remaining_skills": [item for item in resolved if item != name]}
    return {"status": "ADDED_ALL", "skills": prepared, "clients": list(selected_clients),
            "installed": list(resolved), "linked": linked,
            "external_store": str(_managed_skill_path(root, names[0]).parent)}


def manage_all(root, home, operation, source_root, dry_run=False, force=False, backup_fn=None):
    """Add every immediate skill folder or update every AEC-managed skill from a local bundle."""
    if operation not in ("add-all", "update-all"):
        raise ValueError("unknown batch skill operation")
    bundle = Path(source_root).expanduser()
    if bundle.is_symlink():
        raise ValueError("skill bundle must be a real local directory")
    bundle = bundle.resolve(strict=True)
    if not bundle.is_dir():
        raise ValueError("skill bundle must be a real local directory")
    sources = {p.name: p for p in sorted(bundle.iterdir())
               if p.is_dir() and (p / "SKILL.md").is_file()}
    if not sources:
        raise ValueError("skill bundle must contain skill subdirectories with SKILL.md")

    root = Path(root).resolve()
    _, state = _state(root)
    if operation == "add-all":
        selected = sources
        action = "add"
    else:
        managed = sorted(state["managed"])
        missing = sorted(set(managed) - set(sources))
        if missing:
            raise ValueError("skill bundle is missing source directories for managed skills: " + ", ".join(missing))
        selected = {name: sources[name] for name in managed}
        action = "update"

    # Validate the complete batch before the first write so a bad source, local edit,
    # or conflicting discovery link cannot leave an avoidable partial installation.
    preview = []
    failures = []
    for name, source in selected.items():
        try:
            preview.append(manage(root, home, action, name, source, dry_run=True, force=force,
                                  source_reference=str(source)))
        except (OSError, ValueError) as exc:
            failures.append(f"{name}: {exc}")
    if failures:
        raise ValueError("batch skill preflight failed; no files changed: " + "; ".join(failures))
    if dry_run:
        return {"status": "DRY_RUN", "operation": operation, "count": len(selected),
                "skills": preview, "ignored_bundle_skills": sorted(set(sources) - set(selected))}
    if action == "update":
        return _update_all(root, home, selected, force=force, backup_fn=backup_fn)

    results = []
    for name, source in selected.items():
        try:
            results.append(manage(root, home, action, name, source, force=force, backup_fn=backup_fn,
                                  source_reference=str(source)))
        except (OSError, ValueError) as exc:
            return {"status": "PARTIAL", "operation": operation, "completed": results,
                    "failed_skill": name, "error": str(exc),
                    "remaining_skills": [item for item in selected if item not in {r["name"] for r in results}]}
    return {"status": "ADDED_ALL" if action == "add" else "UPDATED_ALL",
            "count": len(results), "skills": results,
            "ignored_bundle_skills": sorted(set(sources) - set(selected))}


def _snapshot_update_batch(root, home, names):
    root = Path(root)
    transaction_root = resolve_external_skills_home(root).parent / "skill-batch-transactions"
    transaction_root.mkdir(parents=True, exist_ok=True)
    registry_path, _ = _state(root)
    transaction = Path(tempfile.mkdtemp(prefix=".aec-skill-batch-", dir=transaction_root))
    try:
        for name in names:
            source = _managed_skill_path(root, name)
            if source.is_symlink() or not source.is_dir():
                raise ValueError(f"managed skill changed after preflight: {name}")
            shutil.copytree(source, transaction / name, symlinks=True)
        links = {}
        for name in names:
            for link in _links(home, name):
                links[link] = os.readlink(link) if link.is_symlink() else None
        registry_bytes = registry_path.read_bytes()
        registry_mode = stat.S_IMODE(registry_path.stat().st_mode)
        registry_snapshot = transaction / ".registry.json"
        registry_snapshot.write_bytes(registry_bytes)
        registry_snapshot.chmod(registry_mode)
        return transaction, links, registry_bytes, registry_mode
    except Exception:
        shutil.rmtree(transaction, ignore_errors=True)
        raise


def _restore_update_batch(root, names, transaction, links, registry_bytes, registry_mode):
    root = Path(root)
    errors = []
    for name in reversed(names):
        dest = _managed_skill_path(root, name)
        saved = transaction / name
        displaced = transaction / (".current-" + name)
        try:
            if dest.exists() or dest.is_symlink():
                os.replace(dest, displaced)
            try:
                os.replace(saved, dest)
            except Exception:
                if displaced.exists() or displaced.is_symlink():
                    os.replace(displaced, dest)
                raise
        except Exception as exc:
            errors.append(f"{name}: {exc}")
    for link, target in links.items():
        try:
            if link.exists() and not link.is_symlink():
                raise OSError("discovery path changed to a non-symlink during rollback")
            if link.is_symlink():
                link.unlink()
            if target is not None:
                link.parent.mkdir(parents=True, exist_ok=True)
                link.symlink_to(target, target_is_directory=True)
        except Exception as exc:
            errors.append(f"{link}: {exc}")
    registry_path, _ = _state(root)
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix=".aec-skills-restore-", dir=registry_path.parent)
        with os.fdopen(fd, "wb") as stream:
            stream.write(registry_bytes)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, registry_mode)
        os.replace(temporary, registry_path)
        temporary = None
    except Exception as exc:
        errors.append(f"{registry_path}: {exc}")
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)
    return errors


def _update_all(root, home, selected, source_references=None, force=False, backup_fn=None):
    names = list(selected)
    if not names:
        return {"status": "UPDATED_ALL", "count": 0, "skills": []}
    transaction, links, registry_bytes, registry_mode = _snapshot_update_batch(root, home, names)
    results = []
    failed_name = None
    failure = None
    for name, source in selected.items():
        try:
            results.append(manage(root, home, "update", name, source, force=force,
                                  backup_fn=backup_fn,
                                  source_reference=(source_references or {}).get(name, str(source))))
        except Exception as exc:
            failed_name = name
            failure = exc
            break
    if failure is not None:
        rollback_errors = _restore_update_batch(root, names, transaction, links,
                                                registry_bytes, registry_mode)
        if rollback_errors:
            result = {"status": "PARTIAL", "operation": "update-all",
                      "completed": results, "failed_skill": failed_name,
                      "error": str(failure), "rollback_errors": rollback_errors,
                      "remaining_skills": [name for name in names if name not in {r["name"] for r in results}],
                      "recovery_snapshot": str(transaction)}
        else:
            result = {"status": "ROLLED_BACK", "operation": "update-all",
                      "failed_skill": failed_name, "error": str(failure),
                      "rolled_back": names}
            cleanup_warning = _cleanup_warning(transaction) if transaction.exists() else None
            if cleanup_warning:
                result["cleanup_warning"] = cleanup_warning
        return result
    cleanup_warning = _cleanup_warning(transaction) if transaction.exists() else None
    result = {"status": "UPDATED_ALL", "count": len(results), "skills": results}
    if cleanup_warning:
        result["cleanup_warning"] = cleanup_warning
    return result


def manage_registered_all(root, home, sources, source_references, dry_run=False, force=False, backup_fn=None):
    """Update all registered skills from sources already resolved by the CLI."""
    root = Path(root).resolve(); _, state = _state(root)
    names = sorted(state["managed"])
    missing = [name for name in names if name not in sources]
    if missing:
        raise ValueError("no saved source is available for managed skills: " + ", ".join(missing))
    preview = []
    failures = []
    for name in names:
        try:
            preview.append(manage(root, home, "update", name, sources[name], dry_run=True, force=force,
                                  source_reference=source_references[name]))
        except (OSError, ValueError) as exc:
            failures.append(f"{name}: {exc}")
    if failures:
        raise ValueError("update-all preflight failed; no files changed: " + "; ".join(failures))
    if dry_run:
        return {"status": "DRY_RUN", "operation": "update-all", "count": len(names), "skills": preview}
    return _update_all(root, home,
                       {name: sources[name] for name in names},
                       source_references=source_references,
                       force=force, backup_fn=backup_fn)


def planned_paths(links, registry, dest, files):
    return [*(dest / rel for rel, _ in files), *links, registry]
