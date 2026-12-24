"""User-facing `aec memory` lifecycle and read-only hook command interface."""

from __future__ import annotations

import json
import errno
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from chat_hooks import handle_hook
from chat_import import ImportCursor, import_batch, run_import_worker
from chat_memory_backup import (MemoryBackupError, create_memory_backup,
                               parse_project_root_mappings, restore_memory_backup)
from chat_integrations import (_config_path, client_hooks_configured, client_hooks_lock,
                               import_worker_lock,
                               install_client_hooks, remove_client_hooks)
from chat_memory import MemoryStore, memory_root
try:
    from .paths import resolve_state_home
except ImportError:  # AEC's single-file launcher adds scripts/ to sys.path.
    from paths import resolve_state_home


def _root() -> Path:
    return memory_root(os.environ, Path.home(), platform.system())


def _store() -> MemoryStore:
    root = _root()
    legacy_database = root / "memory.sqlite3"
    if legacy_database.exists():
        try:
            from chat_memory_migrate import migrate_legacy_store
        except ImportError:
            from .chat_memory_migrate import migrate_legacy_store
        with import_worker_lock(root):
            migrate_legacy_store(root)
    return MemoryStore(root)


def _client_root(client: str) -> Path:
    if client == "codex":
        return Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))).expanduser()
    return Path(os.environ.get("CLAUDE_CONFIG_DIR", str(Path.home() / ".claude"))).expanduser()


def _has_transcript_root(client: str) -> bool:
    return (_client_root(client) / ("sessions" if client == "codex" else "projects")).is_dir()


def _hook_operation(client: str, operation, *args):
    try:
        result = operation(client, *args)
        return {"client": client, "status": result.status, "path": str(result.path)}
    except OSError as exc:
        if exc.errno not in {errno.EACCES, errno.EPERM, errno.EROFS}:
            return {"client": client, "status": "ERROR", "path": str(_config_path(client, Path(args[0]))),
                    "error": "MALFORMED_OR_UNREADABLE_CONFIG"}
        return {"client": client, "status": "ERROR", "path": str(_config_path(client, Path(args[0]))),
                "error": "CLIENT_CONFIG_PERMISSION_DENIED"}
    except ValueError:
        return {"client": client, "status": "ERROR", "path": str(_config_path(client, Path(args[0]))),
                "error": "MALFORMED_OR_UNREADABLE_CONFIG"}


def _start_background_import(aec_root: Path) -> bool:
    store = _store()
    pending = []
    for client in ("codex", "claude"):
        state = store.import_state(client)
        if not (state and state["complete"]) and _has_transcript_root(client):
            pending.append(client)
    store.close()
    if not pending:
        return False
    with import_worker_lock(_root(), blocking=False) as acquired:
        if not acquired:
            return False
        # Older builds recorded a PID here. Since the OS file lock now owns
        # worker coordination, discard any stale marker left by those builds.
        (_root() / "import-worker.pid").unlink(missing_ok=True)
        subprocess.Popen([sys.executable, str(aec_root / "scripts" / "aec"), "memory", "import", "--resume", "--worker-loop"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=(os.name != "nt"), close_fds=True)
    return True


def _setup(aec_root: Path, home: Path, dry_run: bool = False):
    if dry_run:
        results = [_hook_operation(client, install_client_hooks, home, aec_root, True) for client in ("codex", "claude")]
        return {"enabled": "would enable", "hooks": results, "import_worker_started": False}
    store = _store()
    try:
        with client_hooks_lock(resolve_state_home(aec_root, home)):
            store.set_enabled(True)
            enabled = store.is_enabled()
            results = [_hook_operation(client, install_client_hooks, home, aec_root)
                       for client in ("codex", "claude")]
    finally:
        store.close()
    started = _start_background_import(aec_root)
    return {"enabled": enabled,
            "hooks": results,
            "import_worker_started": started}


def _status(store: MemoryStore, home: Path, aec_root: Path):
    enabled = store.is_enabled()
    clients = {}
    for client in ("codex", "claude"):
        hook_error = None
        try:
            configured, path = client_hooks_configured(client, home, aec_root)
        except (OSError, ValueError):
            configured = False
            path = _config_path(client, home)
            hook_error = "MALFORMED_OR_UNREADABLE_CONFIG"
        observed = store.last_observed(client)
        state = "DISABLED" if not enabled else ("OBSERVED_RUNNING" if configured and observed else
                                                 "CONFIGURED" if configured else
                                                 "UNAVAILABLE" if not _client_root(client).exists() else "UNAVAILABLE")
        row = store.import_state(client)
        clients[client] = {
            "status": state,
            "hooks_configured": configured,
            **({"hook_error": hook_error} if hook_error else {}),
            "last_observed": observed,
            "review_location": str(path),
            "trust_state": "UNKNOWN; client review may be required",
            "hook_warnings": store.warning_count(client),
            "import": ({"scanned": row["scanned"], "imported": row["imported"], "warnings": row["warnings"],
                        "cursor": row["cursor"], "status": "IMPORTING" if row["cursor"] else "COMPLETE" if row["complete"] else "NOT_STARTED"} if row else
                       {"scanned": 0, "imported": 0, "warnings": 0, "cursor": None, "status": "NOT_STARTED"}),
        }
    usage = store.storage_usage()
    storage_format = "jsonl+compact-gzip" if store.format_version == 2 else "jsonl+gzip"
    return {"enabled": enabled, "memory_root": str(_root()), "archive_bytes": usage["transcript_bytes"],
            "index_bytes": usage["index_bytes"], "total_bytes": usage["total_bytes"],
            "transcripts": store.transcript_count(), "sessions": store.transcript_count(),
            "request_points": store.point_count(), "storage_format": storage_format, "clients": clients}


def run_memory_command(args, aec_root: Path, home: Path) -> int:
    action = args.memory_action
    if action == "setup" and args.dry_run:
        print(json.dumps(_setup(aec_root, home, True), indent=2))
        return 0
    if action == "restore":
        try:
            mappings = parse_project_root_mappings(args.map_project_root)
            report = restore_memory_backup(args.archive, args.destination, mappings)
        except (OSError, ValueError) as exc:
            print(f"AEC memory restore failed: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(report, indent=2))
        return 0
    try:
        store = _store()
    except Exception as exc:
        if action == "hook":
            return 0
        print(f"AEC memory operation failed safely: {exc}", file=sys.stderr)
        return 1
    try:
        if action == "setup":
            print(json.dumps(_setup(aec_root, home, args.dry_run), indent=2))
            return 0
        if action == "status":
            report = _status(store, home, aec_root)
            print(json.dumps(report, indent=2) if args.json else _render_status(report))
            return 0
        if action == "compact":
            if not args.dry_run and not args.confirm:
                print("Compact migration removes AEC's raw event archives; pass --confirm to proceed.", file=sys.stderr)
                return 2
            from chat_memory_compact import compact_memory_store
            with import_worker_lock(_root()):
                report = compact_memory_store(store, dry_run=args.dry_run)
            print(json.dumps(report, indent=2))
            return 0
        if action == "import":
            if not store.is_enabled():
                print(json.dumps({"status": "DISABLED", "files_processed": 0}))
                return 0
            if args.worker_loop:
                with import_worker_lock(_root()) as acquired:
                    if not acquired:
                        return 0
                    total = 0
                    for client in ("codex", "claude"):
                        if _has_transcript_root(client):
                            total += run_import_worker(store, client, {client: _client_root(client)})
                    print(json.dumps({"files_processed": total, "status": "COMPLETE"}))
                return 0
            if args.worker:
                processed = {}
                for client in ("codex", "claude"):
                    if not _has_transcript_root(client):
                        processed[client] = {"files_processed": 0, "complete": False, "status": "UNAVAILABLE", "warnings": 0}
                        continue
                    state = store.import_state(client)
                    progress = import_batch(store, client, {client: _client_root(client)}, ImportCursor.decode(state["cursor"] if state else None), 25)
                    processed[client] = {"files_processed": progress.files_processed, "complete": progress.complete, "status": "OK",
                                         "warnings": progress.warnings}
                print(json.dumps(processed, indent=2))
                return 0
            totals = {}
            for client in ("codex", "claude"):
                if not _has_transcript_root(client):
                    totals[client] = {"files_processed": 0, "scanned": 0, "imported": 0, "warnings": 0, "status": "UNAVAILABLE"}
                    continue
                total = run_import_worker(store, client, {client: _client_root(client)})
                row = store.import_state(client)
                totals[client] = {"files_processed": total, "scanned": row["scanned"] if row else 0, "status": "OK",
                                  "imported": row["imported"] if row else 0, "warnings": row["warnings"] if row else 0}
            print(json.dumps(totals, indent=2))
            return 0
        if action == "search":
            hits = store.search_all(args.query) if args.all_projects else store.search(args.query, str(Path.cwd()))
            rows = [hit.__dict__ for hit in hits]
            if args.json:
                print(json.dumps({"untrusted_reference_data": True, "results": rows}, indent=2, ensure_ascii=False))
            else:
                for row in rows:
                    print(f"UNTRUSTED SAVED REFERENCE: {row['memory_id']} [{row['client']}/{row['session_id']}] {row['message_ref']} {row['created_at']}\n{row['text']}\n")
                if not rows:
                    print("No matching saved request points.")
            return 0
        if action == "show":
            source = store.get_source(args.memory_id)
            if not source:
                print("Memory ID not found.", file=sys.stderr)
                return 2
            report = {"untrusted_reference_data": True, "source": source.__dict__}
            print(json.dumps(report, indent=2, ensure_ascii=False) if args.json else
                  f"UNTRUSTED SAVED REFERENCE: {source.memory_id} [{source.client}/{source.session_id}] {source.message_ref}\n"
                  f"Matched point: {source.text}\nOriginal user message: {source.source_text}")
            return 0
        if action == "export":
            client, session_id = _parse_session(args.session)
            path = store.export_transcript(client, session_id, Path(args.destination))
            print(str(path))
            return 0
        if action == "backup":
            try:
                report = create_memory_backup(store, args.destination)
            except (OSError, ValueError) as exc:
                print(f"AEC memory backup failed: {exc}", file=sys.stderr)
                return 1
            print(json.dumps(report, indent=2))
            return 0
        if action == "delete":
            if not args.confirm:
                print("Deletion requires --confirm.", file=sys.stderr)
                return 2
            client, session_id = _parse_session(args.session)
            count = store.delete_session(client, session_id)
            print(json.dumps({"deleted_transcripts": count, "client": client, "session_id": session_id}))
            return 0
        if action == "supersede":
            if not args.confirm:
                print("Superseding a request point requires --confirm.", file=sys.stderr)
                return 2
            store.mark_superseded(args.old_id, args.new_id, args.reason)
            print(json.dumps({"status": "SUPERSEDED", "memory_id": args.old_id, "replacement_id": args.new_id}))
            return 0
        if action == "globalize":
            if not args.confirm:
                print("Changing a memory point to global scope requires --confirm.", file=sys.stderr)
                return 2
            store.mark_global(args.memory_id)
            print(json.dumps({"status": "GLOBAL", "memory_id": args.memory_id}))
            return 0
        if action == "enable":
            with client_hooks_lock(resolve_state_home(aec_root, home)):
                store.set_enabled(True)
                results = [_hook_operation(client, install_client_hooks, home, aec_root) for client in ("codex", "claude")]
            worker_started = _start_background_import(aec_root)
            print(json.dumps({"enabled": True, "hooks": results, "import_worker_started": worker_started}))
            return 0
        if action == "disable":
            with client_hooks_lock(resolve_state_home(aec_root, home)):
                store.set_enabled(False)
                results = [_hook_operation(client, remove_client_hooks, home, aec_root) for client in ("codex", "claude")]
            print(json.dumps({"enabled": False, "hooks": results}))
            return 0
        if action == "hook":
            raw = sys.stdin.read(1_000_001)
            if len(raw) > 1_000_000:
                return 0
            try:
                payload = json.loads(raw)
            except (ValueError, TypeError):
                return 0
            if not isinstance(payload, dict):
                return 0
            result = handle_hook(args.client, payload, store)
            output = result.to_json()
            if output:
                print(output)
            return 0
    except (OSError, ValueError, KeyError) as exc:
        if action == "hook":
            return 0
        print(f"AEC memory operation failed safely: {exc}", file=sys.stderr)
        return 1
    except Exception:
        if action == "hook":
            return 0
        raise
    finally:
        store.close()
    return 2


def _parse_session(value: str) -> tuple[str, str]:
    if not isinstance(value, str) or ":" not in value:
        raise ValueError("session must be CLIENT:SESSION_ID")
    client, session_id = value.split(":", 1)
    if client not in {"codex", "claude"} or not session_id or len(session_id) > 512:
        raise ValueError("session must be CLIENT:SESSION_ID")
    return client, session_id


def _render_status(report: dict) -> str:
    lines = [f"AEC chat memory: {'ENABLED' if report['enabled'] else 'DISABLED'}",
             f"Storage: {report['total_bytes']} bytes total ({report['archive_bytes']} compact archive and image bytes, "
             f"{report['index_bytes']} JSON index bytes) in {report['memory_root']}",
             f"Records: {report['sessions']} sessions, {report['request_points']} request points; {report['storage_format']}"]
    for client, state in report["clients"].items():
        imp = state["import"]
        lines.append(f"{client}: {state['status']}; import {imp['status']} ({imp['imported']} imported, {imp['warnings']} warnings)")
        lines.append(f"  Review hook trust in client config: {state['review_location']} (AEC cannot read trust state)")
    return "\n".join(lines)
