# GSFI-03: Fresh install and existing-state recovery

- **State:** Local fault matrix and full AEC suite passed; final Graphify closeout is recorded in the verification record.
- **Branch/ref:** `testing-ai` at `57fb1b21750db2641c2420936343f3514e9d4a1a`; the worktree remains uncommitted.
- **Scope:** Verified first setup, repeat setup, installed-CLI preflight, external graph storage, read-only sources, and recovery from registered Graphify state. Added a regression proving re-registration preserves the existing registry link and user-owned data.
- **Rights/provenance:** `NO_NEW_COMPONENTS`. No third-party skills, payloads, or dependencies were added.

## Verified behavior

- A clean first setup seeds AEC state and registers only AEC in the external parent membership index. A repeat setup preserves user-authored instruction text and remains idempotent.
- Project queries block when Graphify is missing or returns an incompatible command error. AEC does not install Graphify or a skill, retry a failed CLI command, mutate the active graph, or create `graphify-out` under the source root.
- If the external graph store is unavailable, registration fails without writing under the project source or changing existing external user data.
- A read-only source root can register against the independently writable external store. Re-registering an existing root preserves its sibling membership, cross-shard provenance link, graph hash, and user-owned files.
- An interrupted refresh removes only its own stage and keeps the active last-known-good graph. A verified rollback snapshot restores by checksum. An unverified legacy snapshot remains untouched and is never treated as trusted recovery input.
- Existing user state is preserved by the tested supported schema. Unsupported or unverified state is not silently rewritten or promoted.

The Mermaid flow in [ARCHITECTURE.md](../../ARCHITECTURE.md#fresh-install-and-existing-state-recovery) is the current parent view. This record describes the change and its fault matrix.

## QA evidence

- Focused acceptance: **15/15 tests passed** across clean/repeat setup, interrupted update and recovery, missing/incompatible Graphify, unavailable external storage, AEC-only registration, existing registry/link preservation, snapshot preservation/restore, and read-only sources. The separate GSFI-00 retry-seed fix added relevance and degree ordering from existing query output.
- Focused run `f43c5dd11aa74210b9a88aa16390453e`: 14 tests passed, exit 0, cleanup complete.
- Existing-registry preservation regression run `caa65841b25e4864808a7a69a41a0222`: 1 test passed, exit 0, cleanup complete.
- GSFI-00 focused retry suite `417bd792b48b4cb6a5692ac10a58a95c`: **6/6 passed**, exit 0, cleanup complete.
- Final full local AEC suite run `8ba89a24318847638aa5a3191e6c00e1`: **632/632 passed** in 90.905 seconds, exit 0, cleanup complete.
- Final docs/template, Graphify-gate, and retry checks run `ca910b690faa49748ab308168119d0c3`: **41/41 passed**, exit 0, cleanup complete.
- Hosted CI is `NOT RUN` for this uncommitted worktree. No commit, push, merge, or publication occurred.

Final AEC Graphify status, hash, focused English query, and source pointers are in the [GSFI-03 verification entry](../VERIFICATION_RECORD.md#gsfi-03-fresh-install-and-existing-state-recovery-2026-12-31). The final query is verified against canonical source and test files.
