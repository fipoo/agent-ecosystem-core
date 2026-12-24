# ADR 0002: Store compact chat messages, reports, and search indexes

- Status: Accepted
- Date: 2026-12-13
- Supersedes: [ADR 0001](0001-jsonl-chat-memory.md) for transcript payload storage

## Context

The byte-exact gzip archive retained client event metadata, tool calls and results, usage records, and other raw log data that the user did not want kept in AEC memory. A local inventory measured 149 raw archive files from 134 Codex sessions: about 305.9 MB compressed and 643.7 MB uncompressed. The AEC request-point index already held searchable user-request points, but every search reread and tokenized all points. Embedded image data also lived inline in the raw event logs.

## Decision

- Keep normalized user and assistant messages, timestamps, message IDs, and source provenance in per-session gzip-compressed JSONL.
- Recover readable user messages present only in Codex compaction replacement history. Merge identical messages across source snapshots; preserve divergent snapshots and content versions.
- Store embedded images by SHA-256 and reference them from messages. Preserve bytes losslessly and use standard-library gzip only when it reduces size.
- Discard raw event, tool stdout/stderr, and usage logs. Keep a compact per-session report with source sizes, parser warning counts, tool call/output counts, explicit error/exit fields, recovered compaction messages, and image counts. Do not infer success from a completed event.
- Store compressed per-session inverted indexes containing token postings and offsets into append-only point JSONL. Rebuild a session index when the point file's size or tail checksum changes.
- Migrate existing local archives in a staged transaction. Validate raw archive checksums, compact messages, image hashes, report counts, and search parity before activating schema version 2. Remove only the AEC archive copies after activation; leave the source files under Codex/Claude untouched.
- Export produces normalized compact conversation JSONL with local image references, not the original client event stream.

## Alternatives

- Keep raw transcripts and only gzip them: simpler and reversible, but retains log payloads the user asked to omit and leaves AEC memory comparatively large.
- Store only request points: smaller, but loses assistant responses and earlier readable conversation messages not already indexed as points.
- Add a database or image-processing dependency: offers more query and image transformations, but conflicts with the portable standard-library store and would add operational dependencies.

## Consequences

- User/assistant chat remains locally searchable and exportable, while tool output and raw event details are intentionally not recoverable from the AEC archive after migration.
- Images remain byte-exact; already-compressed image formats may receive little or no additional compression. Identical blobs are stored once.
- Per-session search indexes reduce repeated full JSONL scans; a cold session index load still costs more than a warm in-process lookup.
- The migration requires temporary local disk space for the compact candidate. If any verification fails before activation, old manifests and raw copies remain available.
- Future machines use compact format for new captures. Existing version-1 stores require `aec memory compact --confirm`; preview with `--dry-run` first.
