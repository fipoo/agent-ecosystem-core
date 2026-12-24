# ADR 0001: Store chat memory as JSONL with compressed transcripts

- Status: Superseded by [ADR 0002](0002-compact-chat-memory.md)
- Date: 2026-12-13

## Context

The first local chat-memory implementation used a SQLite index and kept exact, uncompressed copies of every imported transcript. On this Linux profile, that occupied about 2.75 GB: approximately 636 MB of raw transcript files and a 2.11 GB database. The request-point table alone occupied about 2.09 GB; each split point repeated the full source message for its original user message.

AEC needs private local persistence, portable standard-library storage, idempotent capture/import, source provenance, keyword recall, explicit deletion/export, and recovery after interrupted writes. A separate database server is not needed for one-user local memory.

## Decision

The initial implementation used per-session JSONL files for request points and source messages, with each original user message stored once regardless of how many request points it produced. It preserved original transcript bytes in `.transcript.gz` files using Python's standard-library gzip support. Store selection and migration policy are now superseded by ADR 0002.

Existing SQLite-backed installations are converted once. The converter checks transcript SHA-256 hashes and transcript/request-point counts before deleting the former database and raw transcript copies. If verification fails, it leaves the legacy files in place.

## Alternatives

- Keep SQLite and remove duplicated source text: smallest runtime change, but keeps the database format the user rejected and leaves raw transcripts uncompressed.
- Store all memory in one JSON document: easy to inspect, but rewrites the full archive for each prompt and increases write cost.
- Drop raw transcripts and retain only request points: smaller archive, but loses exact history and transcript export.

## Consequences

- Storage is inspectable with ordinary JSONL tools; no active database or third-party dependency is required.
- Transcript history remained byte-exact and exportable in this first version; the later compact format changes that contract as documented in ADR 0002.
- Request-source text is stored once, eliminating the repeated-message bloat.
- File locking and atomic replacement protect local concurrent writes; searches read per-session JSONL files and remain scoped by project.
- Existing stores incur a one-time local migration. Migration requires enough free space for compressed copies to be written and verified before old files are removed.
