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
from paths import resolve_codex_home, resolve_state_home, resolve_agents_skills_home


NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MAX_FILES = 2000
MAX_BYTES = 40 * 1024 * 1024
AEC_FIRST_PARTY_SKILLS = {"aec-career-profile", "aec-context-efficiency"}


def _rights_handling(name):
    """Conservative publication class; lifecycle ownership does not imply authorship."""
    return "aec_first_party_focus" if name in AEC_FIRST_PARTY_SKILLS else "third_party_handling"


def _digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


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
        data = {"schema_version": 1, "managed": {}}
    if not isinstance(data, dict) or data.get("schema_version") != 1 or not isinstance(data.get("managed"), dict):
        raise ValueError("AEC global skill registry is malformed; preserve it and repair it before continuing")
    for name, entry in data["managed"].items():
        if not NAME_RE.fullmatch(name) or not isinstance(entry, dict) or not isinstance(entry.get("files"), dict):
            raise ValueError("AEC global skill registry contains a malformed managed-skill entry")
        if any(not isinstance(rel, str) or not isinstance(digest, str) for rel, digest in entry["files"].items()):
            raise ValueError("AEC global skill registry contains malformed file digests")
    return path, data


def _links(home, name):
    return [resolve_agents_skills_home(home) / name, resolve_codex_home(home) / "skills" / name]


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


def inventory(root, home):
    root = Path(root); home = Path(home); path, state = _state(root)
    rows = []
    seen = set()
    managed_files = _managed_file_hashes(root)
    skill_root = root / "skills"
    for source in sorted(skill_root.iterdir()) if skill_root.is_dir() else []:
        if not source.is_dir() or not (source / "SKILL.md").is_file():
            continue
        seen.add(source.name)
        links = _links(home, source.name)
        managed = state["managed"].get(source.name)
        integrity = _skill_integrity(root, source.name, state, managed_files)
        qa = _skill_qa(source, source.name)
        rows.append({"name": source.name, "owner": "AEC", "managed_lifecycle": source.name in state["managed"],
                     "origin": "managed_addition" if managed else "aec_builtin",
                     "rights_handling": _rights_handling(source.name),
                     "source": managed.get("source") if managed else "AEC release",
                     "description": qa.get("description", ""), "integrity": integrity, "qa": qa,
                     "activation": "not_checked",
                     "agents_link": _link_status(links[0], source), "codex_compat_link": _link_status(links[1], source)})
    external = {}
    for client_name, directory in (("agents", resolve_agents_skills_home(home)),
                                   ("codex", resolve_codex_home(home) / "skills")):
        if directory.is_dir():
            for entry in sorted(directory.iterdir()):
                if entry.name in seen or not (entry / "SKILL.md").is_file():
                    continue
                external.setdefault(entry.name, {})[client_name] = entry
    for name, entries in sorted(external.items()):
        seen.add(name)
        resolved = {client: entry.resolve() for client, entry in entries.items()}
        source_paths = sorted({str(value) for value in resolved.values()})
        qa_results = [_skill_qa(value, name) for value in resolved.values()]
        qa = next((result for result in qa_results if result["status"] != "format_passed"), qa_results[0])
        if len(source_paths) > 1:
            qa = {"status": "format_failed", "error": "client discovery paths point to different skill copies"}
        rows.append({"name": name, "owner": "external", "managed_lifecycle": False,
                     "origin": "discovered_external", "rights_handling": _rights_handling(name),
                     "source": "; ".join(source_paths),
                     "description": qa.get("description", ""),
                     "integrity": {"status": "not_managed", "added_files": [], "deleted_files": [], "modified_files": []},
                     "qa": qa, "activation": "not_checked", "discovery_conflict": len(source_paths) > 1,
                     "agents_link": "present" if "agents" in entries else "missing",
                     "codex_compat_link": "present" if "codex" in entries else "missing"})
    normalized_managed_paths = {key.replace("\\", "/") for key in (managed_files or {})}
    built_in_names = {key.split("/")[1] for key in normalized_managed_paths
                      if key.startswith("skills/") and key.endswith("/SKILL.md")}
    for name in sorted(built_in_names - set(state["managed"]) - seen):
        links = _links(home, name)
        rows.append({"name": name, "owner": "AEC", "managed_lifecycle": False,
                     "origin": "aec_builtin", "rights_handling": _rights_handling(name),
                     "source": "AEC release", "description": "",
                     "integrity": _skill_integrity(root, name, state, managed_files),
                     "qa": {"status": "format_failed", "error": "AEC skill directory is missing"},
                     "activation": "not_checked",
                     "agents_link": _link_status(links[0], skill_root / name),
                     "codex_compat_link": _link_status(links[1], skill_root / name)})
    for name, entry in sorted(state["managed"].items()):
        if name not in seen:
            links = _links(home, name)
            rows.append({"name": name, "owner": "AEC", "managed_lifecycle": True,
                         "origin": "managed_addition", "rights_handling": _rights_handling(name),
                         "source": entry.get("source", ""),
                         "description": "", "integrity": _skill_integrity(root, name, state, managed_files),
                         "qa": {"status": "format_failed", "error": "managed skill directory is missing"},
                         "activation": "not_checked",
                         "agents_link": _link_status(links[0], root / "skills" / name),
                         "codex_compat_link": _link_status(links[1], root / "skills" / name)})
    rows.sort(key=lambda row: row["name"])
    return {"skills": rows, "count": len(rows), "registry": str(path)}


def check(root, home):
    report = inventory(root, home)
    issues = []
    for row in report["skills"]:
        if row["qa"]["status"] != "format_passed":
            issues.append(row["name"] + ": skill format check failed")
        if row["integrity"]["status"] in {"missing", "modified", "added", "deleted", "untracked", "unavailable", "unsafe_symlink"}:
            issues.append(row["name"] + ": integrity is " + row["integrity"]["status"])
        if row["owner"] == "AEC" and (row["agents_link"] != "linked" or row["codex_compat_link"] != "linked"):
            issues.append(row["name"] + ": AEC skill discovery link is not valid")
        if row.get("discovery_conflict"):
            issues.append(row["name"] + ": client discovery paths point to different skills")
    report["summary"] = {
        "managed": sum(row["owner"] == "AEC" for row in report["skills"]),
        "external": sum(row["owner"] == "external" for row in report["skills"]),
        "format_passed": sum(row["qa"]["status"] == "format_passed" for row in report["skills"]),
        "integrity_clean": sum(row["integrity"]["status"] == "clean" for row in report["skills"]),
        "integrity_drift": sum(row["integrity"]["status"] in {"modified", "added", "deleted", "missing", "unsafe_symlink"} for row in report["skills"]),
        "activation_checked": 0,
    }
    report.update({"status": "ATTENTION" if issues else "HEALTHY", "issues": issues,
                   "format_checks": "frontmatter, directory-name match, nonempty Markdown body",
                   "activation_checks": "not performed; requires a fresh supported client session",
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
        "`aec skill check` compares managed files with their recorded baseline, validates skill front matter and checks AEC discovery links. It does not test semantic quality or prove fresh-session client activation; those require review and live client checks.",
        "",
        "Skill selection is per request: the active agent orders applicable skills by required process sequence and task relevance. Installation order is not routing priority.",
        "",
        "| Skill | Origin | Rights handling | Source | Manage | Integrity | Format QA | Discovery links | Description |",
        "|---|---|---|---|---|---|---|---|",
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
        links = f"agents: {row['agents_link']}; codex: {row['codex_compat_link']}"
        description = row.get("description", "").replace("|", "\\|").replace("\n", " ")
        lines.append(f"| `{name}` | {origin} | {rights_handling} | {source} | {manage} | {integrity} | {row['qa']['status']} | {links} | {description} |")
    lines.extend(["", "Origin and lifecycle fields describe where a skill is discovered and how AEC manages it; they do not prove authorship. Only `aec-career-profile` and `aec-context-efficiency` are in the AEC first-party focus set. All other skills are classified for third-party handling; review `docs/skill-provenance-audit.md` for source and license evidence. External skill contents are inspected read-only and are not eligible for AEC update or remove commands.", ""])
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


def manage(root, home, operation, name=None, source=None, dry_run=False, confirm=False, force=False, backup_fn=None, source_reference=None):
    root = Path(root).resolve(); home = Path(home).resolve()
    skill_root = root / "skills"
    registry_path, state = _state(root)
    if operation == "list":
        return inventory(root, home)
    if skill_root.is_symlink():
        raise ValueError("AEC skills directory is a symlink; inspect and repair it before changing skills")
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise ValueError("skill name must use lowercase letters, digits, and single hyphens")
    dest = skill_root / name
    links = _links(home, name)
    tracked = name in state["managed"]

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
            state["managed"][name] = {**state["managed"].get(name, {}),
                                      "source": source_reference or str(src),
                                      "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                                      "files": _current_hashes(dest)}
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
                "files": len(files), "integrated_clients": [".agents/skills", ".codex/skills"]}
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
    skill_root = root / "skills"
    registry_path, _ = _state(root)
    transaction = Path(tempfile.mkdtemp(prefix=".aec-skill-batch-", dir=skill_root))
    try:
        for name in names:
            source = skill_root / name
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
    skill_root = root / "skills"
    errors = []
    for name in reversed(names):
        dest = skill_root / name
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
    registry_path = root / "installation" / "skills.json"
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
