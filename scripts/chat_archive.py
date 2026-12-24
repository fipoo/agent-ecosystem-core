"""Compact local chat messages while discarding raw event and tool logs."""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import os
import re
import tempfile
from collections import Counter
from pathlib import Path
from typing import Callable

try:
    from .chat_transcripts import (_CODEX_NON_MESSAGE_TYPES, _CODEX_RESPONSE_ITEM_TYPES,
                                  iter_jsonl_lines)
except ImportError:
    from chat_transcripts import (_CODEX_NON_MESSAGE_TYPES, _CODEX_RESPONSE_ITEM_TYPES,
                                  iter_jsonl_lines)


_DATA_URI = re.compile(r"^data:([^;,]+)?;base64,(.*)$", re.DOTALL)
_TOOL_BLOCKS = {"tool_use", "tool_result", "function_call", "function_output"}
_CALL_TYPES = {"custom_tool_call", "function_call", "tool_use"}
_OUTPUT_TYPES = {"function_output", "tool_result", "function_call_output", "custom_tool_call_output"}


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name == "posix":
        path.parent.chmod(0o700)
    fd, temporary = tempfile.mkstemp(prefix=".aec-image-", dir=path.parent)
    try:
        if hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _read_image(path: Path) -> bytes:
    return gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()


def _save_image(image_root: Path, mime_type: str, encoded: str) -> dict:
    if len(encoded) > 96 * 1024 * 1024:
        raise ValueError("embedded image exceeds the 64 MiB decoded-size limit")
    try:
        data = base64.b64decode(encoded, validate=True)
    except (ValueError, base64.binascii.Error) as exc:
        raise ValueError("embedded image is not valid base64") from exc
    if len(data) > 64 * 1024 * 1024:
        raise ValueError("embedded image exceeds the 64 MiB decoded-size limit")
    digest = hashlib.sha256(data).hexdigest()
    compressed = gzip.compress(data, compresslevel=6, mtime=0)
    use_gzip = len(compressed) < len(data)
    path = image_root / f"{digest}.{'gz' if use_gzip else 'bin'}"
    other = image_root / f"{digest}.{'bin' if use_gzip else 'gz'}"
    if other.exists() and not other.is_symlink():
        existing = _read_image(other)
        if hashlib.sha256(existing).hexdigest() != digest:
            raise OSError("existing AEC image blob failed its content hash")
        path = other
        use_gzip = path.suffix == ".gz"
    elif path.exists():
        if path.is_symlink() or hashlib.sha256(_read_image(path)).hexdigest() != digest:
            raise OSError("existing AEC image blob failed its content hash")
    else:
        _write_atomic(path, compressed if use_gzip else data)
    return {"sha256": digest, "mime_type": mime_type or "application/octet-stream",
            "size": len(data), "path": path.relative_to(image_root.parent).as_posix(),
            "encoding": "gzip" if use_gzip else "identity"}


def _text_and_images(content: object, image_root: Path, attachments: list[dict]) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(part for item in content
                          if (part := _text_and_images(item, image_root, attachments)))
    if not isinstance(content, dict):
        return ""
    kind = str(content.get("type") or "")
    if kind in _TOOL_BLOCKS:
        return ""
    if kind in {"input_image", "output_image", "image"}:
        image_url = content.get("image_url") or content.get("url")
        source = content.get("source") if isinstance(content.get("source"), dict) else {}
        if isinstance(source.get("data"), str):
            mime, encoded = str(source.get("media_type") or "application/octet-stream"), source["data"]
        elif isinstance(image_url, str):
            match = _DATA_URI.match(image_url)
            if not match:
                raise ValueError("image reference has no embedded data")
            mime, encoded = match.group(1) or "application/octet-stream", match.group(2)
        else:
            raise ValueError("image block has no embedded data")
        attachments.append(_save_image(image_root, mime, encoded))
        return ""
    if isinstance(content.get("text"), str):
        return content["text"]
    if "content" in content:
        return _text_and_images(content["content"], image_root, attachments)
    if isinstance(content.get("image_url"), str):
        return _text_and_images({"type": "image", "image_url": content["image_url"]}, image_root, attachments)
    return ""


def _event_payload(event: dict) -> dict:
    payload = event.get("payload")
    return payload if isinstance(payload, dict) else event


def _outcomes(value: object, explicit_codes: Counter, explicit_errors: int) -> int:
    """Collect only explicit machine outcome fields; never infer success from completion."""
    if isinstance(value, dict):
        for key, item in value.items():
            normalized = key.casefold()
            if normalized == "exit_code" and isinstance(item, int) and not isinstance(item, bool):
                explicit_codes[str(item)] += 1
                explicit_errors += int(item != 0)
            elif normalized in {"is_error", "error"} and item is True:
                explicit_errors += 1
            elif isinstance(item, (dict, list)):
                explicit_errors = _outcomes(item, explicit_codes, explicit_errors)
    elif isinstance(value, list):
        for item in value:
            explicit_errors = _outcomes(item, explicit_codes, explicit_errors)
    return explicit_errors


def compact_transcript(client: str, raw: bytes, source_ref: str | None, image_root: Path) -> dict:
    """Return normalized user/assistant messages and aggregate handling data.

    Raw event lines, prompts embedded in tool results, and stdout/stderr are not
    returned. Images are stored as local content-addressed blobs.
    """
    if client not in {"codex", "claude", "claude-code"}:
        raise ValueError("client must be codex or claude")
    normalized = "claude" if client == "claude-code" else client
    session_id = ""
    project_root = None
    messages: list[dict] = []
    message_line_bytes = 0
    record_count = 0
    direct_message_count = 0
    recovered_user_count = 0
    warnings: Counter = Counter()
    tool_calls: Counter = Counter()
    tool_outputs: Counter = Counter()
    exit_codes: Counter = Counter()
    explicit_errors = 0
    recovered_hashes: set[str] = set()
    direct_hashes: set[str] = set()
    input_sha256 = hashlib.sha256(raw).hexdigest()
    source_key = hashlib.sha256((source_ref or input_sha256).encode("utf-8", "replace")).hexdigest()

    def add_message(role: object, content: object, message_ref: object, timestamp: object,
                    source_offset: int, recovered: bool = False) -> bool:
        nonlocal recovered_user_count
        if role not in {"user", "assistant"}:
            return False
        attachments: list[dict] = []
        text = _text_and_images(content, image_root, attachments)
        if not text and not attachments and role == "user":
            return False
        ref = str(message_ref or f"line:{record_count}")
        if recovered and role == "user":
            recovered_user_count += 1
        attachments = list({item["sha256"]: item for item in attachments}.values())
        identity = {"role": str(role), "message_ref": str(message_ref or f"line:{record_count}"),
                    "text": text, "attachments": [{"sha256": item["sha256"],
                                                     "mime_type": item["mime_type"], "size": item["size"]}
                                                    for item in attachments]}
        identity_hash = hashlib.sha256(json.dumps(identity, ensure_ascii=False, sort_keys=True,
                                                   separators=(",", ":")).encode("utf-8")).hexdigest()
        messages.append({"role": str(role), "message_ref": ref,
                         "timestamp": str(timestamp or ""), "source_offset": source_offset,
                         "text": text, "attachments": attachments, "source_refs": [source_key],
                         "direct_source_refs": [] if recovered else [source_key],
                         "compaction_source_refs": [source_key] if recovered else [],
                         "recovered_from_compaction": bool(recovered)})
        if recovered:
            recovered_hashes.add(identity_hash)
        else:
            direct_hashes.add(identity_hash)
        return True

    offset = 0
    for line_number, line in enumerate(iter_jsonl_lines(raw), 1):
        body = line.rstrip(b"\r\n")
        record_count += 1
        if not body.strip():
            offset += len(line)
            continue
        try:
            event = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            warnings["malformed_jsonl"] += 1
            offset += len(line)
            continue
        if not isinstance(event, dict):
            warnings["unsupported_record"] += 1
            offset += len(line)
            continue
        payload = _event_payload(event)
        event_type = str(event.get("type") or "")
        payload_type = str(payload.get("type") or "")
        record_type = (payload_type or event_type) if normalized == "codex" and event_type in {"response_item", "compaction"} else (event_type or payload_type)
        if normalized == "codex":
            if record_type == "session_meta":
                session_id = str(payload.get("id") or payload.get("session_id") or session_id)
                project_root = payload.get("cwd") or payload.get("project_root") or project_root
            elif record_type == "compacted":
                for index, item in enumerate(payload.get("replacement_history") or []):
                    if not isinstance(item, dict) or item.get("role") != "user":
                        continue
                    if add_message("user", item.get("content", []),
                                   item.get("id") or f"compacted:{payload.get('window_id', line_number)}:{index}",
                                   event.get("timestamp") or payload.get("timestamp"), offset, recovered=True):
                        pass
            elif record_type in _CALL_TYPES:
                tool_calls[record_type] += 1
            elif record_type in _OUTPUT_TYPES:
                tool_outputs[record_type] += 1
                explicit_errors = _outcomes(payload, exit_codes, explicit_errors)
            elif record_type in {"response_item", "message"}:
                if event.get("type") != "response_item" and payload.get("type") not in {"message", "response_item"}:
                    offset += len(line)
                    continue
                role = payload.get("role")
                before = len(messages)
                if add_message(role, payload.get("content", []),
                               payload.get("id") or event.get("id"),
                               event.get("timestamp") or payload.get("timestamp"), offset):
                    direct_message_count += 1
                    message_line_bytes += len(line)
                elif role in {"user", "assistant"}:
                    # An empty assistant response is retained; an empty user event is not.
                    if role == "assistant" and len(messages) == before:
                        add_message(role, "", payload.get("id") or event.get("id"),
                                    event.get("timestamp") or payload.get("timestamp"), offset)
                        direct_message_count += 1
                        message_line_bytes += len(line)
            elif record_type not in (_CODEX_NON_MESSAGE_TYPES | _CODEX_RESPONSE_ITEM_TYPES |
                                     {"response_item", "message"}):
                warnings["unknown_codex_record"] += 1
        else:
            session_id = str(event.get("sessionId") or event.get("session_id") or session_id)
            project_root = event.get("cwd") or event.get("project_root") or project_root
            role = event.get("type")
            if role in {"user", "assistant"}:
                message = event.get("message") if isinstance(event.get("message"), dict) else event
                content = message.get("content", "")
                before = len(messages)
                if add_message(role, content, event.get("uuid") or event.get("id"),
                               event.get("timestamp"), offset):
                    direct_message_count += 1
                    message_line_bytes += len(line)
                elif role == "assistant" and len(messages) == before:
                    add_message(role, "", event.get("uuid") or event.get("id"), event.get("timestamp"), offset)
                    direct_message_count += 1
                    message_line_bytes += len(line)
                # Claude tool_use/tool_result blocks are counted, but their payloads are never stored.
                for block in content if isinstance(content, list) else []:
                    if isinstance(block, dict) and block.get("type") in _CALL_TYPES:
                        tool_calls[str(block["type"])] += 1
                    if isinstance(block, dict) and block.get("type") in _OUTPUT_TYPES:
                        tool_outputs[str(block["type"])] += 1
                        explicit_errors = _outcomes(block, exit_codes, explicit_errors)

        offset += len(line)

    if not session_id:
        warnings["missing_session_id"] += 1
    if not messages and record_count:
        warnings["no_messages_recovered"] += 1
    # Deduplicate repeated IDs/content within a single source. Source merging is
    # handled by MemoryStore so changed snapshots can replace only that source.
    unique: dict[str, dict] = {}
    for message in messages:
        identity = {"role": message["role"], "message_ref": message["message_ref"],
                    "text": message["text"],
                    "attachments": [{"sha256": item["sha256"], "mime_type": item["mime_type"],
                                     "size": item["size"]} for item in message["attachments"]]}
        encoded = json.dumps(identity, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        key = hashlib.sha256(encoded).hexdigest()
        current = unique.get(key)
        if current is None:
            unique[key] = message
        else:
            current["direct_source_refs"] = sorted(set(current.get("direct_source_refs", []) + message.get("direct_source_refs", [])))
            current["compaction_source_refs"] = sorted(set(current.get("compaction_source_refs", []) + message.get("compaction_source_refs", [])))
            current["recovered_from_compaction"] = bool(current["compaction_source_refs"] and not current["direct_source_refs"])
    compact_messages = sorted(unique.values(), key=lambda item: (item.get("timestamp", ""), item["source_offset"], item["message_ref"]))
    return {
        "session_id": session_id,
        "project_root": str(project_root) if project_root else None,
        "source_key": source_key,
        "source_sha256": input_sha256,
        "messages": compact_messages,
        "report": {
            "source_key": source_key,
            "source_sha256": input_sha256,
            "raw_bytes": len(raw),
            "raw_records": record_count,
            "direct_messages": direct_message_count,
            "unique_messages": len(compact_messages),
            "recovered_compaction_user_messages": len(recovered_hashes - direct_hashes),
            "omitted_raw_records": max(0, record_count - direct_message_count),
            "omitted_raw_bytes": max(0, len(raw) - message_line_bytes),
            "tool_calls": dict(sorted(tool_calls.items())),
            "tool_outputs": dict(sorted(tool_outputs.items())),
            "explicit_error_flags_or_nonzero_exit_codes": explicit_errors,
            "explicit_exit_codes": dict(sorted(exit_codes.items())),
            "parser_warning_counts": dict(sorted(warnings.items())),
            "image_references": sum(len(row["attachments"]) for row in compact_messages),
            "unique_images": len({attachment["sha256"] for row in compact_messages for attachment in row["attachments"]}),
        },
    }
