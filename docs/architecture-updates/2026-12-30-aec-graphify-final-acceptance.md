# Final Graphify portability and AEC acceptance

- **Task:** GFAR-06 (`atm_66a045fce21442eb`), depends on verified GFAR-05.
- **Ref:** `testing-ai` at `57fb1b21750db2641c2420936343f3514e9d4a1a`, with uncommitted changes; no commit, push, or merge.
- **Status:** Full local suite and focused documentation regressions pass. Final all-root Graphify state, hash, and query are recorded in the GFAR-06 task record after the documentation refresh.
- **Rights:** The existing scheduler module is recorded as assistant-generated output with no license grant. No third-party payload, dependency, or license text was added.
- **Hosted CI:** `NOT RUN` for this uncommitted candidate. Native macOS and Windows runs were not available on the Linux host.

## Acceptance flow

```mermaid
flowchart TD
    T[Run the complete local AEC suite] --> P{All tests pass?}
    P -->|no| D[Read failure output and trace the source or contract mismatch]
    D --> F[Make the smallest evidence-based correction]
    F --> R[Run affected focused regressions]
    R --> T
    P -->|yes| C[Run diff and Python compilation checks]
    C --> U[Update parent, README, release skill, status, index, and evidence]
    U --> G[Sync explicitly registered Graphify roots]
    G --> Q[Run focused English query and inspect root/parent readiness]
    Q -->|blocked, stale, pending, or ungrounded| D
    Q -->|all current and grounded| A[Record final acceptance and platform limits]
```

## Verification

- Complete local test suite: **610/610 passed** in **121.887 seconds**, exit 0, AEC run `11e837b58a5a40bb9c68cd298de071fd`, cleanup complete.
- Focused documentation regressions: **2/2 passed** in 0.003 seconds, AEC run `20e8c5a795964102a9192e934dd46213`, cleanup complete.
- The first full run exposed two docs contract mismatches. `aec-project-discovery` used “missing/stale” while the shared gate requires “missing or stale”; the architecture lifecycle diagram also reused a refresh phrase before the documentation node, so the ordering contract test saw the wrong diagram. The skill wording now matches the shared gate. The high-level flow says “changed graph sources”, while the detailed final flow puts “Refresh affected AEC Graphify sources” after documentation. Both regressions pass.
- `git diff --check` and Python compilation passed. The existing `core/ENGINEERING_RULES.md` already requires exact release file inventories and fail-closed packaging; the focused setup regression and manifest entry now enforce that contract for the portable scheduler.
- The final Graphify result is stored in the GFAR-06 task record: all registered roots and parent, source freshness, pending counts, graph hashes, aggregate quota, and the focused grounded query. Hosted CI and native macOS/Windows execution remain unrun for the uncommitted candidate.
